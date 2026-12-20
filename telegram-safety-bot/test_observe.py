import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import observe as o

A='DKtofLM6bhb54GQy5YFSWQjQmGiZqAkjzkQJ1LTopump'
B='5pdu9jrUf9ryLzCsv3S92ikoBiK3n2zA9tMN9Rr7pump'
C='FEFEVFRRU3RzSaRhmgv9txwspMWpxvnx4QKhVxQLpump'

def pair(m,pool='pool',price='1',liq=30000):
 return {'chainId':'solana','baseToken':{'address':m},'pairAddress':pool,'priceUsd':price,'fdv':500000,'liquidity':{'usd':liq},'pairCreatedAt':(o.dt(o.utc()).timestamp()-3600)*1000}
def fetch(url,params=None):
 m=url.split('/')[-1]
 return {'url':url,'data':[pair(m)] if 'dexscreener' in url else {},'requested_at':o.utc(),'retrieved_at':o.utc(),'status':200}
class Tests(unittest.TestCase):
 def test_absent_security_field_not_revoked(self):
  r={'url':'source','retrieved_at':o.utc(),'data':{'mint':A,'mintAuthority':None}}
  facts=o.security_facts(A,r)['facts']
  self.assertEqual(facts['mintAuthority']['state'],'reported_null')
  self.assertEqual(facts['freezeAuthority']['state'],'unknown')
  self.assertEqual(o.security_facts(B,r)['state'],'unknown_or_identity_mismatch')
 def test_exact_list_no_displacement_failures_retained(self):
  r=o.collect([{'chain':'solana','mint':A,'role':'candidate'},{'chain':'solana','mint':B,'role':'candidate'}],lambda u:{'url':u,'data':None,'requested_at':o.utc(),'retrieved_at':o.utc()})
  self.assertEqual([x['mint'] for x in r],[A,B]);self.assertEqual(r[0]['market']['state'],'source_unavailable')
 def test_wrong_chain_quote_side_and_pool_rejected(self):
  p=pair(A);p['chainId']='ethereum'
  r={'url':'source','retrieved_at':o.utc(),'data':[p,pair(B)]}
  self.assertEqual(o.normalise(A,r)['state'],'no_matching_pair_observed')
  r['data']=[pair(A,'other')];self.assertEqual(o.normalise(A,r,'original')['state'],'original_pool_not_observed')
 def test_matching_ties_missing_and_no_hindsight(self):
  market={'state':'observed','pair_age_hours':1,'fdv_usd':500000,'liquidity_usd':30000}
  records=[{'mint':A,'role':'candidate','market':market},{'mint':B,'role':'control_pool','market':market,'future_return':-99},{'mint':C,'role':'control_pool','market':market,'future_return':999}]
  self.assertEqual(o.matches(records)[A],[min(B,C)])
  records[0]['market']={**market,'liquidity_usd':None};self.assertEqual(o.matches(records)[A],[])
  self.assertEqual(o.band(100000,o.BANDS['fdv_usd']),1)
 def test_baseline_idempotent_immutable(self):
  with tempfile.TemporaryDirectory() as d:
   inp=[{'chain':'solana','mint':A,'role':'candidate'}]
   p,w=o.baseline(d,'test',inp,fetch);original=p.read_text();self.assertTrue(w)
   _,w=o.baseline(d,'test',inp,lambda *a:self.fail('repeated baseline fetched'));self.assertFalse(w);self.assertEqual(original,p.read_text())
 def test_existing_batch_cannot_change_cohort(self):
  with tempfile.TemporaryDirectory() as d:
   o.baseline(d,'test',[{'chain':'solana','mint':A,'role':'candidate'}],fetch)
   with self.assertRaises(ValueError):o.baseline(d,'test',[{'chain':'solana','mint':B,'role':'candidate'}],fetch)
 def test_future_followup_and_missing_pool(self):
  with tempfile.TemporaryDirectory() as d:
   p,_=o.baseline(d,'test',[{'chain':'solana','mint':A,'role':'candidate'}],fetch)
   with self.assertRaises(ValueError):o.followup(d,'test',24,fetch)
   self.assertIsNone(o.compare({'pool':'p','mint':A,'price_usd':1},{'pool':'different','mint':A,'price_usd':2,'state':'observed'},o.utc(),o.utc())['price_change_pct'])
 def test_followup_idempotent_all_candidates_and_controls(self):
  with tempfile.TemporaryDirectory() as d:
   inp=[{'chain':'solana','mint':A,'role':'candidate'},{'chain':'solana','mint':B,'role':'control_pool'}]
   with patch('observe.utc',return_value='2026-11-01T00:00:00+00:00'):o.baseline(d,'test',inp,fetch)
   with patch('observe.utc',return_value='2026-11-02T01:00:00+00:00'):
    p,w=o.followup(d,'test',24,fetch);self.assertTrue(w);v=json.loads(p.read_text());self.assertEqual(len(v['measurements']),2)
    self.assertEqual(v['measurements'][0]['observation_latency_seconds'],3600);self.assertIsNone(v['measurements'][0]['max_drawdown'])
    _,w=o.followup(d,'test',24,lambda *a:self.fail('duplicate fetch'));self.assertFalse(w)
 def test_quote_never_taker_transaction_or_post(self):
  def f(url,params):
   self.assertNotIn('taker',params);self.assertEqual(params['amount'],'1000');return {'data':{'outAmount':'10','transaction':None,'inputMint':A,'outputMint':o.USDC,'inAmount':'1000'}}
  self.assertEqual(o.quote(A,'1000',f)['quote_status'],'quoted')
  with self.assertRaises(ValueError):o.quote(A,'1000',lambda *a:{'data':{'transaction':'unsigned'}})
 def test_no_bot_import_or_write_network_method(self):
  s=Path(o.__file__).read_text();self.assertNotIn('import bot',s);self.assertNotIn('requests.post',s);self.assertNotIn('add_exempt',s)

if __name__=='__main__':unittest.main()
