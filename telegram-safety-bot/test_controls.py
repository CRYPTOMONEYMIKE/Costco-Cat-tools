import json, tempfile, unittest, hashlib
from pathlib import Path
import controls, observe

def mk(i): # deterministic valid-looking base58 mint
    a='123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz'
    return ''.join(a[(i*7+j*3)%58] for j in range(43))+'p'

def fake(liq=60000, fdv=500000, created_h=10, rug=None):
    def f(url, params=None):
        now = '2026-11-07T21:20:00+00:00'
        if 'rugcheck' in url:
            m = url.split('/')[-2]
            return {'url':url,'requested_at':now,'retrieved_at':now,'data':{'mint':m,'mintAuthority':None,'freezeAuthority':None,
                    'risks':[{'name':'rug pull','level':'danger'}] if rug and m in rug else [],'totalHolders':600}}
        m = url.split('/')[-1]
        ms = observe.dt(now).timestamp()*1000 - created_h*3600e3
        return {'url':url,'requested_at':now,'retrieved_at':now,'data':[{'chainId':'solana','baseToken':{'address':m,'symbol':'T'},
                'pairAddress':'P'+m[1:],'priceUsd':'1','fdv':fdv,'liquidity':{'usd':liq},'pairCreatedAt':ms,'txns':{'h1':{'buys':40,'sells':40}}}]}
    return f

class T(unittest.TestCase):
    def setUp(self):
        self.d = Path(tempfile.mkdtemp(prefix='TEST_controls_dryrun_'))
        self.pick = mk(0)
        observe.baseline(self.d, 'TESTB', [{'chain':'solana','mint':self.pick,'role':'candidate'}], fake())
        self.basebytes = (self.d/'TESTB'/'baseline.json').read_bytes()
        self.uni = [mk(i) for i in range(1, 12)] + [self.pick]
    def run_all(self, rug=None):
        controls.capture('TESTB', self.d, fake(rug=rug), mints=self.uni, sleep=0)
        return json.loads(controls.sample('TESTB', self.d)[0].read_text())
    def test_deterministic_excludes_and_immutable(self):
        a = self.run_all()
        self.assertTrue(a['primary_matched_safety_floor'][self.pick]['state'] in ('matched',))
        self.assertNotIn(self.pick, a['primary_matched_safety_floor'][self.pick]['controls'])
        self.assertEqual(a['seed_sha256_batch'], hashlib.sha256(b'TESTB').hexdigest())
        b = json.loads(controls.sample('TESTB', self.d)[0].read_text()); self.assertEqual(a, b)  # no overwrite
        self.assertFalse(controls.sample('TESTB', self.d)[1])
        self.assertEqual((self.d/'TESTB'/'baseline.json').read_bytes(), self.basebytes)
        # reproduce in fresh dir
        d2 = Path(tempfile.mkdtemp(prefix='TEST_controls_dryrun_'))
        observe.baseline(d2, 'TESTB', [{'chain':'solana','mint':self.pick,'role':'candidate'}], fake())
        controls.capture('TESTB', d2, fake(), mints=list(reversed(self.uni)), sleep=0)
        c = json.loads(controls.sample('TESTB', d2)[0].read_text())
        self.assertEqual(sorted(a['primary_matched_safety_floor'][self.pick]['controls']), sorted(c['primary_matched_safety_floor'][self.pick]['controls']))
    def test_safety_floor_and_raw(self):
        bad = set(self.uni[:-1])
        a = self.run_all(rug=bad)
        self.assertEqual(a['primary_matched_safety_floor'][self.pick]['state'], 'no_match')
        self.assertTrue(len(a['raw_unfiltered_baseline']['mints']) == 3)
    def test_no_future(self):
        self.run_all()
        with self.assertRaises(ValueError): controls.followup('TESTB', 24, self.d, fake(), now='2026-11-07T22:00:00+00:00')
        self.assertFalse(json.loads((self.d/'controls'/'TESTB'/'selection.json').read_text())['uses_outcomes'])
unittest.main()
