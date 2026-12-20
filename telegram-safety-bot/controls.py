#!/usr/bin/env python3
"""Seeded random controls from a captured, bounded discovery universe. GET-only; no sends/trades.
Universe = DexScreener public token-profiles/latest + token-boosts/latest (Solana rows).
This is a promotion/discovery feed sample, NOT the whole market."""
import argparse, hashlib, json, random, time
from datetime import datetime, timezone
from pathlib import Path
import observe, research

FEEDS = ['https://api.dexscreener.com/token-profiles/latest/v1',
         'https://api.dexscreener.com/token-boosts/latest/v1']
VERSION = 'controls-v1'
ROOT = Path(__file__).parent / 'observations'

def feed_mints(fetch=observe.get_json):
    out, srcs = [], []
    for u in FEEDS:
        r = fetch(u); srcs.append({k: r.get(k) for k in ('url','requested_at','retrieved_at','status','error')})
        for x in r.get('data') or []:
            if isinstance(x, dict) and x.get('chainId') == 'solana' and observe.MINT.fullmatch(str(x.get('tokenAddress',''))):
                out.append(x['tokenAddress'])
    return list(dict.fromkeys(out)), srcs

def capture(batch, root=ROOT, fetch=observe.get_json, limit=40, mints=None, sleep=1.0):
    """Capture universe for an existing pick batch. `mints` = explicit supplied universe (no feed call)."""
    base = json.loads((Path(root)/batch/'baseline.json').read_text())
    p = Path(root)/'controls'/batch/'universe.json'
    if p.exists(): return p, False
    srcs = [{'kind':'explicit_supplied_list'}] if mints is not None else None
    if mints is None: mints, srcs = feed_mints(fetch)
    mints = list(dict.fromkeys(m for m in mints if observe.MINT.fullmatch(m)))
    feed_order_truncated = mints[:limit]  # bound: first N in provider order, recorded
    recs = []
    for m in feed_order_truncated:
        recs += observe.collect([{'chain':'solana','mint':m,'role':'control_pool'}], fetch)
        if sleep: time.sleep(sleep)
    for r in recs:
        s = research.watchlist_score(r)
        r['safety'] = {'eligible_floor': s['eligible'], 'hard_blocks': s['hard_blocks'], 'unchecked': s['unchecked']}
        r['match_key'] = observe.match_key(r['market'])
    rec = {'version':VERSION, 'batch':batch, 'pick_baseline_observed_at':base['observed_at'],
           'captured_at':observe.utc(), 'universe_sources':srcs, 'chain':'solana',
           'bound':{'limit':limit,'feed_mints_seen':len(mints),'rule':'first N unique Solana mints in provider order'},
           'scope_label':'Captured DexScreener profile/boost discovery sample; NOT random over the whole market',
           'records':recs}
    return p, observe.save_once(p, rec)

def seed_for(batch): return hashlib.sha256(batch.encode()).hexdigest()

def sample(batch, root=ROOT, per_pick=3):
    root = Path(root); base = json.loads((root/batch/'baseline.json').read_text())
    uni = json.loads((root/'controls'/batch/'universe.json').read_text())
    out = root/'controls'/batch/'selection.json'
    if out.exists(): return out, False
    picks = sorted(r['mint'] for r in base.get('selection',{}).get('ranked',[]))
    excluded = {r['mint'] for r in base['records']}  # picks + all baseline candidates/handpicked controls
    pool = {}
    for r in uni['records']:
        if r['mint'] not in excluded and r['mint'] not in pool: pool[r['mint']] = r
    seed = seed_for(batch); rng = random.Random(int(seed, 16))
    bkey = {r['mint']: observe.match_key(r['market']) for r in base['records']}
    used, matched = set(), {}
    for pk in picks:
        k = bkey.get(pk)
        elig = sorted(m for m, r in pool.items() if m not in used and k is not None
                      and r['safety']['eligible_floor'] and observe.match_key(r['market']) == k)
        rng.shuffle(elig); chosen = elig[:per_pick]; used.update(chosen)
        matched[pk] = {'controls': chosen, 'eligible_available': len(elig) + 0,
                       'state': 'matched' if len(chosen) >= per_pick else ('partial' if chosen else 'no_match')}
    raw_all = sorted(m for m in pool)
    rng2 = random.Random(int(seed, 16) ^ 1); rng2.shuffle(raw_all)
    raw = raw_all[:per_pick * max(1, len(picks))]
    rec = {'version':VERSION, 'batch':batch, 'seed_sha256_batch':seed, 'sampled_at':observe.utc(),
           'inputs':{'baseline_observed_at':base['observed_at'], 'universe_captured_at':uni['captured_at']},
           'method':'sorted eligible mints, random.Random(int(sha256(batch),16)).shuffle, picks in sorted order, no reuse',
           'primary_matched_safety_floor':matched,
           'raw_unfiltered_baseline':{'mints':raw,'label':'Raw captured-universe random sample, no safety floor; secondary, not a recommendation'},
           'scope_label':uni['scope_label'], 'uses_outcomes':False}
    return out, observe.save_once(out, rec)

def followup(batch, hours, root=ROOT, fetch=observe.get_json, now=None):
    root = Path(root); uni = json.loads((root/'controls'/batch/'universe.json').read_text())
    p = root/'controls'/batch/f'followup_{hours}h.json'
    if p.exists(): return p, False
    t0 = observe.dt(uni['captured_at']).timestamp() + hours*3600
    target = datetime.fromtimestamp(t0, timezone.utc).isoformat(); now = now or observe.utc()
    if observe.dt(now).timestamp() < t0: raise ValueError('Followup not due')
    sel = json.loads((root/'controls'/batch/'selection.json').read_text())
    want = sorted({m for v in sel['primary_matched_safety_floor'].values() for m in v['controls']} | set(sel['raw_unfiltered_baseline']['mints']))
    old = {r['mint']: r for r in uni['records']}
    cur = observe.collect([{'chain':'solana','mint':m,'role':'control_pool'} for m in want], fetch,
                          {m: old[m]['market'].get('pool') for m in want})
    meas = [{'mint': m, **observe.compare(old[m]['market'], c['market'], target, c['sources']['market']['retrieved_at'])} for m, c in zip(want, cur)]
    return p, observe.save_once(p, {'target_at':target,'observed_at':observe.utc(),'measurements':meas,'records':cur})

def due(root=ROOT):
    out = []
    for u in sorted(Path(root).glob('controls/*/universe.json')):
        t = observe.dt(json.loads(u.read_text())['captured_at']).timestamp()
        for h in (24, 168):
            if t + h*3600 <= time.time() and (u.parent/'selection.json').exists() and not (u.parent/f'followup_{h}h.json').exists():
                out.append({'batch': u.parent.name, 'hours': h})
    return out

def main():
    ap = argparse.ArgumentParser(description=__doc__); ap.add_argument('--root', default=str(ROOT))
    s = ap.add_subparsers(dest='cmd', required=True)
    a = s.add_parser('capture'); a.add_argument('--batch', required=True); a.add_argument('--limit', type=int, default=40)
    a.add_argument('--mints-file', help='Explicit universe JSON list of mints instead of feed')
    a = s.add_parser('sample'); a.add_argument('--batch', required=True); a.add_argument('--per-pick', type=int, default=3)
    a = s.add_parser('followup'); a.add_argument('--batch', required=True); a.add_argument('--hours', type=int, choices=[24,168], required=True)
    s.add_parser('due')
    x = ap.parse_args()
    if x.cmd == 'due': print(json.dumps(due(x.root))); return
    if x.cmd == 'capture':
        mints = json.loads(Path(x.mints_file).read_text()) if x.mints_file else None
        p, w = capture(x.batch, x.root, limit=max(1, min(x.limit, 60)), mints=mints)
    elif x.cmd == 'sample': p, w = sample(x.batch, x.root, x.per_pick)
    else: p, w = followup(x.batch, x.hours, x.root)
    print(json.dumps({'path': str(p), 'newly_written': w}))

if __name__ == '__main__': main()
