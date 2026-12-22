#!/usr/bin/env python3
"""Local historical what-if report; NEVER rewrites original baseline or calls."""
import copy
import json
from pathlib import Path
import research
import observe

H=Path(__file__).resolve().parent
BATCHES=('pilot_20261106_2210','r20261107_0211','r20261107_0818')

def rescore(root=H):
    summaries=[]
    for batch in BATCHES:
        path=root/'observations'/batch/'baseline.json'
        base=json.loads(path.read_text())
        records=copy.deepcopy(base['records'])
        # Add contemporaneous narrative evidence without changing raw baseline facts.
        for ep in sorted((root/'research_drafts').glob('*/*/evidence.json')):
            ev=json.loads(ep.read_text())
            if ev.get('batch')!=batch:continue
            by_mint={c['mint']:c for c in ev.get('candidates',[])}
            for r in records:
                c=by_mint.get(r['mint'],{})
                r['flags']=c.get('flags',[]);r['unknowns']=c.get('unknowns',[])
        selection=research.ranked_watchlist(records)
        selection.update(batch=batch, retrospective=True, original_observed_at=base['observed_at'],
                         rescored_at=observe.utc(), original_watchlisted_count=0,
                         note='What-if only. Original batches made no calls. Do not combine with prospective call performance.')
        out=root/'research_drafts'/'tiered_rescores'/batch
        observe.save_once(out/'selection.json',selection)
        text=research.format_watchlist(selection)
        if not (out/'draft.txt').exists():
            with (out/'draft.txt').open('x') as f:f.write(text)
        summaries.append({'batch':batch,'ranked_count':selection['ranked_count'],
                          'eligible_count':selection['eligible_count'],
                          'ranked':[{'symbol':r['symbol'],'score':r['score'],'flags':r['flags']} for r in selection['ranked']],
                          'excluded':[{'symbol':r['symbol'],'score':r['score'],'hard_blocks':r['hard_blocks']} for r in selection['assessments'] if not r['watchlisted']]})
    observe.save_once(root/'research_drafts'/'tiered_rescores'/'summary.json',summaries)
    return summaries

if __name__=='__main__':print(json.dumps(rescore(),indent=2))
