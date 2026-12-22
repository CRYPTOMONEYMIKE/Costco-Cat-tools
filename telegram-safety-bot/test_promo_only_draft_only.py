"""Nov 15 2026: promotion-only gate (Second Look evaluator) and Red Flags draft-only window. Offline; no network/posts."""
import json, tempfile, unittest
from datetime import datetime
from pathlib import Path
from unittest import mock

import research
import research_publish as RP
import second_look_eval as E
from test_watchlist import candidate
from test_research_publish import RF

SL_ORGANIC = {'why_interesting': 'two-sided volume, 600 holders', 'specific_concern': 'unverified promo cluster',
              'missing_evidence': 'creator selling', 'next_checks': 'trace creator wallet'}
SL_PROMO = dict(SL_ORGANIC, why_interesting='7 X accounts posted the same 45x on my call claim; trending in TG calls')

def promo_only_record():
    r = candidate()
    r['market']['txns'] = {'h1': {'buys': 0, 'sells': 0}}   # no two-sided trading
    r['sources']['security']['data']['totalHolders'] = 0    # no holder breadth
    return r

class PromoOnlyGate(unittest.TestCase):
    def test_promo_only_keeps_score_but_not_floor(self):
        a = research.watchlist_score(promo_only_record())
        self.assertTrue(a['promotion_only_evidence'])
        self.assertGreaterEqual(a['score'], research.QUALITY_FLOOR)  # liquidity+history+controls alone
        self.assertFalse(a['meets_floor'])
        self.assertIn(research.PROMO_ONLY_FLAG, a['flags'])
        self.assertEqual(research.ranked_watchlist([promo_only_record()])['ranked'], [])

    def test_organic_candidate_unchanged(self):
        a = research.watchlist_score(candidate())
        self.assertFalse(a['promotion_only_evidence'])
        self.assertTrue(a['meets_floor'])

    def test_promo_only_never_second_look_or_mooner(self):
        a = research.ranked_watchlist([promo_only_record()])['assessments'][0]
        d = research.classify(a, {'serious_unresolved': False, 'second_look': SL_ORGANIC})
        self.assertEqual(d['section'], 'not_listed'); self.assertTrue(d['promotion_only_evidence'])
        d = research.classify(a, {'serious_unresolved': False, 'cleared_for_mooner': True})
        self.assertEqual(d['section'], 'not_listed')

    def test_promo_only_text_excluded_even_with_market_points(self):
        a = research.ranked_watchlist([candidate()])['assessments'][0]
        self.assertEqual(research.classify(a, {'serious_unresolved': False, 'second_look': SL_PROMO})['section'], 'not_listed')
        self.assertEqual(research.classify(a, {'serious_unresolved': False, 'second_look': SL_ORGANIC})['section'], 'second_look')
        sl_basis = dict(SL_ORGANIC, evidence_basis=['promotion', 'calls'])
        self.assertEqual(research.classify(a, {'serious_unresolved': False, 'second_look': sl_basis})['section'], 'not_listed')

    def test_hard_block_still_red(self):
        r = promo_only_record(); r['honeypot'] = True
        a = research.ranked_watchlist([r])['assessments'][0]
        self.assertEqual(research.classify(a, {'serious_unresolved': False, 'second_look': SL_ORGANIC})['section'], 'red_flags')

class EvaluatorIgnoresPromoOnly(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix='TEST_promo_only_')
        root = Path(self.tmp.name); (root / 'obs').mkdir()
        self.cls = root / 'c.jsonl'
        base = {'version': 'three-section-v1', 'chain': 'solana', 'section': 'second_look', 'decided_at': '2026-11-15T20:30:00-07:00'}
        rows = [dict(base, mint='Org1111111111111111111111111111111111111111', symbol='ORG', entry=SL_ORGANIC),
                dict(base, mint='Pro1111111111111111111111111111111111111111', symbol='PRO', entry=SL_PROMO),
                dict(base, mint='Flg1111111111111111111111111111111111111111', symbol='FLG', entry=SL_ORGANIC, promotion_only_evidence=True)]
        self.cls.write_text('\n'.join(json.dumps(r) for r in rows) + '\n')
        self.old = E.set_paths(root=root / 'ledgers', classifications=self.cls, pools_db=root / 'none.db', obs_root=root / 'obs')
    def tearDown(self):
        E.set_paths(**self.old); self.tmp.cleanup()
    def test_only_organic_pick_ingested(self):
        added = E.ingest_picks()
        self.assertEqual([r['data']['symbol'] for r in added], ['ORG'])

class DraftOnlyWindow(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.root = Path(self.tmp.name)
        (self.root / 'research_work').mkdir()
        (self.root / 'config.json').write_text(json.dumps({'research_publish': {
            'red_flags_auto': True, 'quiet_hours_pt': [0, 6], 'dedupe_hours': 24, 'max_posts_per_day': 6,
            'draft_only_until': '2026-11-16T22:00:00-07:00'}}))
        self.p = mock.patch.object(RP, 'HERE', self.root); self.p.start()
    def tearDown(self):
        self.p.stop(); self.tmp.cleanup()
    def test_inside_window_never_sends_or_queues(self):
        sent = []
        now = datetime(2026, 11, 16, 9, 0, tzinfo=RP.PT)
        plan = RP.process([RF], now=now, send=lambda t: sent.append(t) or {'ok': True, 'result': {'message_id': 1}})
        self.assertEqual(plan['action'], 'draft_only_held'); self.assertEqual(sent, [])
        self.assertEqual(RP.read_queue(), [])
        log = (self.root / 'research_work' / 'redflags_draft_only.jsonl').read_text().splitlines()
        self.assertEqual(len(log), 1); self.assertIn(RF['mint'], json.loads(log[0])['mints'])
    def test_quiet_hours_inside_window_not_queued(self):
        plan = RP.process([RF], now=datetime(2026, 11, 16, 2, 0, tzinfo=RP.PT), send=lambda t: {'ok': True})
        self.assertEqual(plan['action'], 'draft_only_held'); self.assertEqual(RP.read_queue(), [])
    def test_flush_held(self):
        self.assertEqual(RP.flush_queue(now=datetime(2026, 11, 16, 6, 5, tzinfo=RP.PT))['action'], 'draft_only_queue_held')
    def test_after_window_posts_again(self):
        sent = []
        plan = RP.process([RF], now=datetime(2026, 11, 16, 22, 1, tzinfo=RP.PT),
                          send=lambda t: sent.append(t) or {'ok': True, 'result': {'message_id': 7}})
        self.assertEqual(plan['action'], 'posted'); self.assertEqual(len(sent), 1)
    def test_bad_value_fails_safe(self):
        self.assertTrue(RP.draft_only_active(datetime(2030, 1, 1, tzinfo=RP.PT), {'draft_only_until': 'not-a-date'}))

if __name__ == '__main__':
    unittest.main()
