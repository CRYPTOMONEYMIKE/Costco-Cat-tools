#!/usr/bin/env python3
"""Public GET-only observations. No bot imports, wallet, trading, moderation or sends."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
import math
import re
from pathlib import Path
import time
import requests
import research

MINT = re.compile(r'[1-9A-HJ-NP-Za-km-z]{32,44}')
BANDS = {'pair_age_hours':[0,6,24,72,168,720,float('inf')],
         'fdv_usd':[0,100000,1000000,10000000,float('inf')],
         'liquidity_usd':[0,10000,50000,200000,1000000,float('inf')]}
USDC='EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v'

def utc():return datetime.now(timezone.utc).isoformat(timespec='seconds')
def dt(s):
    d=datetime.fromisoformat(s.replace('Z','+00:00'))
    if not d.tzinfo:raise ValueError('Timezone required')
    return d

def number(v):
    try:
        n=float(v)
        return n if math.isfinite(n) and n>=0 and not isinstance(v,bool) else None
    except (ValueError,TypeError):return None

def identity(x):
    if x.get('chain')!='solana' or not MINT.fullmatch(x.get('mint','')):raise ValueError('Require exact Solana chain+mint')
    return x['mint']

def get_json(url, params=None):
    """Fixed public hosts only; no redirects, secrets or POST capability."""
    if not url.startswith(('https://api.dexscreener.com/','https://api.rugcheck.xyz/','https://api.jup.ag/swap/v2/order')):
        raise ValueError('Provider not allowlisted')
    started=utc()
    try:
        r=requests.get(url,params=params,timeout=25,allow_redirects=False)
        data=r.json() if r.status_code==200 else None
        return {'url':r.url,'requested_at':started,'retrieved_at':utc(),'provider_asof':None,
                'status':r.status_code,'data':data,'freshness':'Retrieval time only; provider observation time unavailable'}
    except (requests.RequestException,ValueError) as e:
        return {'url':url,'requested_at':started,'retrieved_at':utc(),'provider_asof':None,'error':type(e).__name__,'data':None}

def normalise(mint,response,pool=None):
    pairs=response.get('data')
    if not isinstance(pairs,list):return {'state':'source_unavailable','mint':mint,'chain':'solana'}
    valid=[p for p in pairs if p.get('chainId')=='solana' and p.get('baseToken',{}).get('address')==mint and p.get('pairAddress')]
    if pool:valid=[p for p in valid if p['pairAddress']==pool]
    if not valid:return {'state':'original_pool_not_observed' if pool else 'no_matching_pair_observed','mint':mint,'chain':'solana','pool':pool,'delisted':None}
    valid.sort(key=lambda p:(-(number((p.get('liquidity') or {}).get('usd')) or 0),p['pairAddress']))
    p=valid[0];created=number(p.get('pairCreatedAt'));age=(dt(response['retrieved_at']).timestamp()-created/1000)/3600 if created else None
    return {'state':'observed','chain':'solana','mint':mint,'pool':p['pairAddress'],'retrieved_at':response['retrieved_at'],
        'provider_asof':None,'source':response['url'],'price_usd':number(p.get('priceUsd')),
        'fdv_usd':number(p.get('fdv')),'market_cap_usd':number(p.get('marketCap')),
        'liquidity_usd':number((p.get('liquidity') or {}).get('usd')),
        'pair_age_hours':age if age is not None and age>=0 else None,'pair_created_at_ms':created,
        'volume':p.get('volume'),'txns':p.get('txns'),'raw_pair':p,
        'limitations':['Pair age is not mint age','Pool liquidity is not executable exit depth',
          'Provider as-of timestamp unknown; no freshness certification','Price is not realizable return']}

def band(value,edges):
    if value is None:return None
    for i in range(len(edges)-1):
        if edges[i]<=value<edges[i+1]:return i
    return None

def match_key(o):
    if o.get('state')!='observed':return None
    values=tuple(band(o.get(k),v) for k,v in BANDS.items())
    return ('solana',)+values if None not in values and 0<o.get('fdv_usd',0)<=10000000 else None

def matches(records):
    """Prospective matching uses baseline metrics only. No outcomes/ranks."""
    used=set();out={}
    for r in sorted((r for r in records if r['role']=='candidate'),key=lambda r:r['mint']):
        k=match_key(r['market']); available=[c for c in records if c['role']=='control_pool' and c['mint'] not in used and k is not None and match_key(c['market'])==k]
        available.sort(key=lambda c:c['mint']) # fixed lexicographic tie-break, no outcome leakage
        chosen=available[:1];out[r['mint']]=[c['mint'] for c in chosen];used.update(out[r['mint']])
    return out

def save_once(path,record):
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    # Atomic no-overwrite publication: concurrent invocations cannot overwrite history.
    import os,tempfile
    fd,tmp=tempfile.mkstemp(dir=path.parent,prefix='.observation-')
    try:
        with os.fdopen(fd,'w') as f:json.dump(record,f,indent=2,allow_nan=False)
        try:os.link(tmp,path);return True
        except FileExistsError:return False
    finally:os.unlink(tmp)

def security_facts(mint,response):
    r=response.get('data')
    if not isinstance(r,dict) or r.get('mint')!=mint:
        return {'state':'unknown_or_identity_mismatch','facts':{}}
    facts={}
    for field in ('mintAuthority','freezeAuthority','totalHolders','transferFee','token_extensions'):
        facts[field]={'state':('reported_null' if r[field] is None else 'reported_value') if field in r else 'unknown',
                      'value':r.get(field),'source':response['url'],'retrieved_at':response['retrieved_at'],
                      'provider_asof':None}
    return {'state':'identity_matched_provider_report','facts':facts,'reported_risks':r.get('risks'),
            'pool_reports':r.get('markets'),'reported_detection_time':r.get('detectedAt'),
            'limitations':['Third-party reported facts, not independent chain verification',
                'reported_null is not proof authority revoked; absent fields remain unknown',
                'No adjusted concentration without verified pool/exchange exclusions',
                'Report detection time is not necessarily current metric time']}

def collect(candidates,fetch=get_json,pools=None):
    results=[]
    for x in candidates:
        m=identity(x)
        ds=fetch('https://api.dexscreener.com/tokens/v1/solana/'+m)
        rc=fetch('https://api.rugcheck.xyz/v1/tokens/'+m+'/report')
        results.append({'chain':'solana','mint':m,'role':x['role'],
           'flags':x.get('flags', []),'unknowns':x.get('unknowns', []),
           'critical_risks':x.get('critical_risks', []),
           **{k:x[k] for k in research.HARD_SIGNALS if k in x},
           'selection_reason':x.get('selection_reason'), 'nonqualification_reason':x.get('nonqualification_reason'), 'market':normalise(m,ds,(pools or {}).get(m)),
           'sources':{'market':ds,'security':rc},'security_facts':security_facts(m,rc),
           'security_state':'provider_report_unverified_asof' if rc.get('data') else 'unknown',
           'security_warning':'Raw third-party report: authority/holder/LP fields not independently verified; reconcile pool identity',
           'extraction_state':'insufficient_evidence','durable_demand_state':'insufficient_evidence'})
    return results

def validate_input(candidates):
    seen=set()
    if not isinstance(candidates,list) or not 1<=len(candidates)<=100:raise ValueError('Require 1-100 exact candidates')
    for x in candidates:
        m=identity(x)
        if m in seen or x.get('role') not in ('candidate','control_pool'):raise ValueError('Duplicate mint or invalid role')
        seen.add(m)

def baseline(root,batch,candidates,fetch=get_json):
    validate_input(candidates);p=Path(root)/batch/'baseline.json'
    if p.exists():
        old=json.loads(p.read_text())
        before=sorted((r['mint'],r['role']) for r in old['records'])
        after=sorted((r['mint'],r['role']) for r in candidates)
        if before!=after:raise ValueError('Batch already exists with different candidate list; use new batch id')
        return p,False
    records=collect(candidates,fetch)
    end=utc();start=min(r['sources']['market']['requested_at'] for r in records)
    # Same batch <=5 minutes, not a falsely identical market instant.
    within=(dt(end)-dt(start)).total_seconds()<=300
    selection=research.ranked_watchlist(records)
    record={'selection':selection,'batch':batch,'started_at':start,'observed_at':end,'records':records,'matching':matches(records) if within else {},
       'matching_time_window_seconds':300,'matching_window_satisfied':within,
       'matching_rules':{k:[v if math.isfinite(v) else 'infinity' for v in values] for k,values in BANDS.items()},
       'control_definition':'Research nonqualifiers supplied prospectively by caller, not random market controls',
       'tie_break':'lexicographic mint, one unused control per candidate',
       'coverage':'Only explicit input list; every input retained even on failure; no marketwide claims'}
    written=save_once(p,record)
    if written:
        save_once(p.parent/'watchlist.json',selection)
        # Local text artifact only: no publication path.
        with (p.parent/'watchlist.txt').open('x') as f:f.write(research.format_watchlist(selection))
    return p,written

def compare(old,new,target,now):
    out={'state':new.get('state'),'observation_latency_seconds':(dt(now)-dt(target)).total_seconds(),
         'scheduled_cadence_hours':6,'nominal_latency_range_hours':[0,6],
         'late_beyond_cadence':(dt(now)-dt(target)).total_seconds()>21600,
         'delisted':None,'max_drawdown':None,'drawdown_reason':'No intraperiod price series collected',
         'costs':None,'slippage':None,'realized_return':None,'price_change_pct':None,'liquidity_change_pct':None}
    if old.get('pool')!=new.get('pool') or old.get('mint')!=new.get('mint') or new.get('state')!='observed':return out
    for src,dest in [('price_usd','price_change_pct'),('liquidity_usd','liquidity_change_pct')]:
        a,b=old.get(src),new.get(src)
        if a is not None and a>0 and b is not None:out[dest]=100*(b/a-1)
    out['state']='same_pool_observed'
    return out

def followup(root,batch,hours,fetch=get_json,now=None):
    base=json.loads((Path(root)/batch/'baseline.json').read_text());p=Path(root)/batch/f'followup_{hours}h.json'
    if p.exists():return p,False
    now=now or utc();target=datetime.fromtimestamp(dt(base['observed_at']).timestamp()+hours*3600,timezone.utc).isoformat()
    if dt(now)<dt(target):raise ValueError('Followup not due; cannot backfill future outcomes')
    rescore_path=Path(__file__).parent/'research_drafts'/'tiered_rescores'/batch/'selection.json'
    retrospective=json.loads(rescore_path.read_text()) if rescore_path.exists() else {}
    records=base['records'];pools={r['mint']:r['market'].get('pool') for r in records}
    # Missing baseline pools stay unmeasurable; do not turn later discovery into a baseline.
    current=collect(records,fetch,pools)
    measurements=[]
    for old,new in zip(records,current):
        if not old['market'].get('pool'):new['market']={'state':'baseline_pool_unknown','mint':old['mint'],'pool':None}
        assessment=next((r for r in base.get('selection',{}).get('assessments',[]) if r['mint']==old['mint']),None)
        measurements.append({'mint':old['mint'],'role':old['role'],
          'watchlisted_at_baseline':assessment['watchlisted'] if assessment else (False if old['role']=='control_pool' or retrospective.get('original_watchlisted_count')==0 else None),
          'selection_version':base.get('selection',{}).get('version'),
          'retrospective_watchlisted':next((r['watchlisted'] for r in retrospective.get('assessments',[]) if r['mint']==old['mint']),None),**compare(old['market'],new['market'],target,new['sources']['market']['retrieved_at'])})
    event={'target_at':target,'observed_at':utc(),'baseline':str(Path(root)/batch/'baseline.json'),'matching':base['matching'],
           'measurements':measurements,'records':current,'note':'First available observation at/after target; not exact 24h/7d historical measurement'}
    return p,save_once(p,event)

def quote(mint,amount,fetch=get_json):
    identity({'chain':'solana','mint':mint})
    if not str(amount).isdigit() or int(amount)<=0:raise ValueError('Positive raw integer amount required')
    r=fetch('https://api.jup.ag/swap/v2/order',{'inputMint':mint,'outputMint':USDC,'amount':str(amount)})
    data=r.get('data') or {}
    if data and any(data.get(k)!=v for k,v in [('inputMint',mint),('outputMint',USDC),('inAmount',str(amount))]):
        raise ValueError('Quote identity or raw amount mismatch')
    if data.get('transaction'):raise ValueError('Unexpected transaction payload: reject; never execute')
    return {'source':r,'kind':'read_only_quote_no_taker','input_raw_amount':str(amount),'output_mint':USDC,
            'quote_status':'quoted' if data.get('outAmount') and not data.get('errorCode') else 'unavailable',
            'limitation':'Indicative routed quote only, not guaranteed execution, not proof of sellability. Raw token units, not USD trade size; gas/cost assumptions not inferred.'}

def main():
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('--root',default=str(Path(__file__).parent/'observations'))
    sub=ap.add_subparsers(dest='cmd',required=True)
    sub.add_parser('due', help='List due followups locally; no network or writes')
    a=sub.add_parser('baseline');a.add_argument('--batch',required=True);a.add_argument('--input',required=True)
    a=sub.add_parser('followup');a.add_argument('--batch',required=True);a.add_argument('--hours',type=int,choices=[24,168],required=True)
    a=sub.add_parser('quote');a.add_argument('--mint',required=True);a.add_argument('--raw-amount',required=True)
    args=ap.parse_args()
    if args.cmd=='due':
        due=[]
        for p in sorted(Path(args.root).glob('*/baseline.json')):
            b=json.loads(p.read_text())
            for h in (24,168):
                target=dt(b['observed_at']).timestamp()+h*3600
                if target<=dt(utc()).timestamp() and not (p.parent/f'followup_{h}h.json').exists():
                    due.append({'batch':p.parent.name,'hours':h,'target_at':datetime.fromtimestamp(target,timezone.utc).isoformat()})
        print(json.dumps(due));return
    if args.cmd=='quote':
        data=quote(args.mint,args.raw_amount)
        p=Path(args.root)/'quotes'/(str(time.time_ns())+'.json');save_once(p,data);print(p);return
    if not re.fullmatch(r'[A-Za-z0-9_-]{1,80}',args.batch):raise ValueError('Invalid batch id')
    if args.cmd=='baseline':p,w=baseline(args.root,args.batch,json.loads(Path(args.input).read_text()))
    else:p,w=followup(args.root,args.batch,args.hours)
    print(json.dumps({'path':str(p),'newly_written':w}))

if __name__=='__main__':main()
