"""Local assembly only: input snapshots already fetched; never posts."""
import json,shutil
from pathlib import Path
from datetime import datetime
from zoneinfo import ZoneInfo
import research
H=Path(__file__).resolve().parent
now=datetime.now(ZoneInfo('America/Dawson_Creek')).isoformat(timespec='seconds')
posts=json.loads((H/'research_targeted_sample.json').read_text())
market=json.loads((H/'research_market_sample.json').read_text())
security=json.loads((H/'research_security_sample.json').read_text())
mints=['DKtofLM6bhb54GQy5YFSWQjQmGiZqAkjzkQJ1LTopump','FEFEVFRRU3RzSaRhmgv9txwspMWpxvnx4QKhVxQLpump','5pdu9jrUf9ryLzCsv3S92ikoBiK3n2zA9tMN9Rr7pump']
e={'observed_at':now,'timezone':'America/Dawson_Creek','proposed_fdv_ceiling_usd':10000000,
   'coverage':{'broad_query':'(solana OR pump.fun) ("CA" OR "contract") -is:retweet -is:reply',
   'broad_requested_window_local':'Nov 6 17:00 to 22:08 America/Dawson_Creek',
   'targeted_query':'exact OR of the three listed mints; -is:retweet -is:reply',
   'targeted_requested_window_local':'Nov 6 16:08 to 22:08 America/Dawson_Creek',
   'broad_posts_returned':25,'targeted_posts_returned':25,'pagination':'Both queries returned next_token; bounded first pages only; incomplete window coverage',
   'selection_bias':'Three recent mint-bearing candidates purposively selected from 25-post discovery sample, not all X or random cohort',
   'comparison_eligible_count':0,'watchlist_qualified_count':0,'screened_candidates':3,'percentiles':'not computed'},'candidates':[]}
lines=['DRAFT ONLY — Red Flags / Possible Mooner research',f'Observed: {now} America/Dawson_Creek',
'Coverage: 25 broad discovery posts, then 25 exact-mint posts for three purposively selected tokens. Both searches have unread pages. Not a complete six-hour or all-X scan. Proposed FDV cohort ≤$10m.',
'No risk/return ranks: 0 of 3 have complete comparable core coverage. No Possible Mooner qualifiers. Repeated promotion is not proof of paid coordination or misconduct.']
for m in mints:
 pp=[p for p in posts['data'] if m in p['text']]
 pairs=[p for p in market['pairs'] if p.get('chainId')=='solana' and p.get('baseToken',{}).get('address')==m]
 p=max(pairs,key=lambda p:(p.get('liquidity') or {}).get('usd',0)); sym=p['baseToken']['symbol']
 r=research.evaluation_schema('solana',m,now)
 r.update(symbol=sym,identity_verified=True,fdv_usd=p.get('fdv'),unknowns=['Independent chain-control completeness','Executable sell depth/slippage','Attributable deployer/promoter selling','Returning buyers/retention','Demand after promotion fades'],
          checks={},critical_risks=[],post_count=len(pp),unique_authors=len({x['author_id'] for x in pp}),posts=pp,market=p,
          security_source=security[m]['url'],security_report_status=security[m].get('status'),qualification=research.qualification({'chain':'solana','mint':m,'fdv_usd':p.get('fdv')}))
 r['dimension_status']=research.dimension_status(r)
 e['candidates'].append(r)
 lines += [f'\n{sym} — Solana mint {m}',f"Observed mentions: {len(pp)} posts / {r['unique_authors']} authors (not unique owners; retweets/replies excluded by query). FDV ${p.get('fdv',0):,.0f}; largest observed pool liquidity ${(p.get('liquidity') or {}).get('usd',0):,.0f}. Pool liquidity is NOT executable exit depth."]
 if sym=='HODL':lines += ['Several accounts advertise retrospective gains/private groups; one account repeats near-identical milestone formats. This sample does not establish three-account copied-text coordination. Claimed historical returns are not verified or realizable investor returns.']
 elif sym=='DCAT':lines += ['Multiple accounts promote claimed past gains/private groups. Shared promotional themes are evident; a same-mint three-account copied-text cluster is not established. Profit/entry claims unverified.']
 else:lines += ['RugCheck reports unlocked LP, low liquidity and concentration warnings, but its $0.05 liquidity warning conflicts with the selected current Dexscreener pool (~$38.7k). Pool/report reconciliation is REQUIRED; do not present this as confirmed current total liquidity or a sellability verdict.']
 lines += ['Observed extraction risk: insufficient evidence. Durable demand: insufficient evidence. No wallet attribution, retention series or sell simulation collected. No clean-pass inference from missing warnings.',
           'Sources:']
 lines += [x.get('url','https://x.com/i/status/'+x['id']) for x in pp[:3]]
 lines += [f'https://solscan.io/token/{m}',security[m]['url'],f'https://app.bubblemaps.io/sol/token/{m}']
lines += ['\nResults & Corrections: all three candidates retained for 24h/7d followup, including nonqualifiers. Matched nonqualifier controls not selected yet. Followups must record price/liquidity change, drawdown availability, fees/slippage assumptions and missing/delisted outcomes; no cherry-picking.',
          'No recommendation, approval, accusation or probability of holding/rising is supplied.']
jp,tp=research.save_snapshot(H/'research_drafts',e,'\n'.join(lines))
for name in ('research_initial_sample.json','research_targeted_sample.json','research_market_sample.json','research_security_sample.json'):
 shutil.copy2(H/name,Path(jp).parent/name)
for r in e['candidates']:
 research.append_result(H/'research_drafts',{'chain':'solana','mint':r['mint'],'shortlisted_at':now,'event_type':'shortlisted','observed_at':now,
   'summary':r['symbol']+' research candidate; incomplete coverage; no watchlist qualification', 'evidence_snapshot':jp,
   'baseline':r['market'],'evaluation':r,'matched_nonqualifier_cohort':r['comparison_cohort']})
print(jp);print(tp)
