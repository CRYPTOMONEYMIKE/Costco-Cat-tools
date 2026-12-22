"""Offline tiered watchlist regression tests; no Telegram imports or network."""
import copy
import json
import tempfile
import unittest
from pathlib import Path
import research
import observe

MINT='DKtofLM6bhb54GQy5YFSWQjQmGiZqAkjzkQJ1LTopump'

def candidate():
    return {'chain':'solana','mint':MINT,'role':'candidate',
            'market':{'fdv_usd':500000,'liquidity_usd':60000,'pair_age_hours':12,
                      'txns':{'h1':{'buys':50,'sells':40}},'raw_pair':{'baseToken':{'symbol':'TEST'}}},
            'sources':{'security':{'data':{'mint':MINT,'mintAuthority':None,'freezeAuthority':None,
                                         'totalHolders':600,'risks':[],
                                         # Nov 10 2026: realistic RugCheck reports carry totalMarketLiquidity; without it
                                         # liquidity is 'liquidity_unverified' and earns no credit (fail-safe).
                                         'totalMarketLiquidity':60000}}}}

class WatchlistTests(unittest.TestCase):
    def test_each_hard_signal_never_listed(self):
        for key in research.HARD_SIGNALS:
            r=candidate();r[key]=True
            with self.subTest(key=key):self.assertEqual(research.ranked_watchlist([r])['ranked'],[])
    def test_live_authorities_block(self):
        for key in ('mintAuthority','freezeAuthority'):
            r=candidate();r['sources']['security']['data'][key]='live'
            self.assertEqual(research.ranked_watchlist([r])['ranked'],[])
    def test_serious_warning_even_with_high_score_blocks(self):
        r=candidate();r['sources']['security']['data']['risks']=[{'name':'Unresolved heavy red flag','level':'danger'}]
        self.assertGreaterEqual(research.watchlist_score(r)['score'],50)
        self.assertEqual(research.ranked_watchlist([r])['ranked'],[])
    def test_unknown_not_disqualifying(self):
        r=candidate();r['sources']={'security':{'data':{'mint':MINT,'totalMarketLiquidity':60000}}};r['unknowns']=['Demand evidence'];r['market'].pop('pair_age_hours')
        result=research.ranked_watchlist([r]);self.assertEqual(len(result['ranked']),1)
        self.assertIn('Demand evidence',result['ranked'][0]['unchecked'])
        self.assertEqual(result['ranked'][0]['components']['reported_controls'],0)
    def test_garbage_batch_empty(self):
        r=candidate();r['market'].update(liquidity_usd=200,txns={'h1':{'buys':0,'sells':0}},pair_age_hours=0)
        s=research.ranked_watchlist([r]);self.assertEqual(s['ranked'],[]);self.assertTrue(s['empty_reason'])
    def test_controls_never_promoted(self):
        r=candidate();r['role']='control_pool'
        self.assertEqual(research.ranked_watchlist([r])['ranked'],[])
    def test_quote_authority_blocks(self):
        r=candidate();r['market']['pool']='pool'
        r['sources']['security']['data']['markets']=[{'pubkey':'pool','mintBAccount':{'mintAuthority':'live'}}]
        self.assertEqual(research.ranked_watchlist([r])['ranked'],[])
    def test_concentration_warn_also_blocks(self):
        r=candidate();r['sources']['security']['data']['risks']=[{'name':'High holder concentration','level':'warn'}]
        self.assertEqual(research.ranked_watchlist([r])['ranked'],[])
    def test_top_ten_and_deterministic(self):
        rs=[]
        for tail in '123456789ABCDEFG':
            r=candidate();r['mint']=MINT[:-1]+tail;r['sources']['security']['data']['mint']=r['mint'];rs.append(r)
        a=research.ranked_watchlist(rs);b=research.ranked_watchlist(rs[::-1])
        self.assertEqual(a['ranked'],b['ranked']);self.assertEqual(len(a['ranked']),10)
        self.assertIn('Ranked 10 of 16 eligible tokens scanned',research.format_watchlist(a))


class TrackingTests(unittest.TestCase):
    def test_structured_heavy_flag_blocks(self):
        r=candidate();r['flags']=[{'name':'Heavy red flag','severity':'serious'}]
        self.assertEqual(research.ranked_watchlist([r])['ranked'],[])
    def test_baseline_and_followup_keep_selection(self):
        from unittest.mock import patch
        def fetch(url,params=None):
            if 'dexscreener' in url:
                data=[{'chainId':'solana','baseToken':{'address':MINT,'symbol':'TEST'},
                       'pairAddress':'p','fdv':500000,'liquidity':{'usd':60000},'priceUsd':'1',
                       'txns':{'h1':{'buys':100,'sells':90}}}]
            else:data=candidate()['sources']['security']['data']
            return {'url':url,'data':data,'requested_at':observe.utc(),'retrieved_at':observe.utc(),'status':200}
        with tempfile.TemporaryDirectory() as d:
            with patch('observe.utc',return_value='2026-11-01T00:00:00+00:00'):
                p,_=observe.baseline(d,'test',[{'chain':'solana','mint':MINT,'role':'candidate'}],fetch)
            b=json.loads(p.read_text());self.assertEqual(b['selection']['ranked_count'],1)
            self.assertTrue((p.parent/'watchlist.txt').exists())
            with patch('observe.utc',return_value='2026-11-02T01:00:00+00:00'):
                fp,_=observe.followup(d,'test',24,fetch)
            f=json.loads(fp.read_text());self.assertTrue(f['measurements'][0]['watchlisted_at_baseline'])
            self.assertEqual(f['measurements'][0]['selection_version'],'tiered-v1')

if __name__=='__main__':unittest.main()
