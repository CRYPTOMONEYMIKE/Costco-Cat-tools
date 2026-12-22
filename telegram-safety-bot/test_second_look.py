"""Offline tests for three-section classification and routing; no network/posts."""
import json, tempfile, unittest, os
import research
from test_watchlist import candidate
SL={'why_interesting':'two-sided volume','specific_concern':'unverified promo cluster','missing_evidence':'creator selling','next_checks':'trace creator wallet'}
def assess(mod=None):
    r=candidate(); (mod or (lambda r:None))(r)
    return research.ranked_watchlist([r])['assessments'][0]
class T(unittest.TestCase):
    def test_hard_signals_never_middle_or_mooner(self):
        for k in research.HARD_SIGNALS:
            a=assess(lambda r:r.__setitem__(k,True))
            d=research.classify(a,{'serious_unresolved':False,'second_look':SL,'cleared_for_mooner':True})
            self.assertEqual(d['section'],'red_flags',k)
    def test_serious_provider_warning_red(self):
        a=assess(lambda r:r['sources']['security']['data'].__setitem__('risks',[{'name':'Unresolved heavy red flag','level':'danger'}]))
        self.assertEqual(research.classify(a,{'serious_unresolved':False,'second_look':SL})['section'],'red_flags')
    def test_reviewer_serious_overrides(self):
        self.assertEqual(research.classify(assess(),{'serious_unresolved':True,'second_look':SL})['section'],'red_flags')
    def test_unreviewed_not_admitted(self):
        self.assertEqual(research.classify(assess())['section'],'not_listed')
    def test_second_look_requires_all_fields(self):
        self.assertEqual(research.classify(assess(),{'serious_unresolved':False,'second_look':dict(SL,next_checks='')})['section'],'not_listed')
        d=research.classify(assess(),{'serious_unresolved':False,'second_look':SL});self.assertEqual(d['section'],'second_look')
        self.assertIn(candidate()['mint'],research.format_second_look([d]))
    def test_mooner_needs_clearance(self):
        self.assertEqual(research.classify(assess(),{'serious_unresolved':False,'cleared_for_mooner':True})['section'],'possible_mooner')
        self.assertEqual(research.classify(assess(),{'serious_unresolved':False})['section'],'not_listed')
    def test_score_untouched_and_append_only(self):
        a=assess(); s=a['score']; d=research.classify(a,{'serious_unresolved':False,'second_look':SL})
        self.assertEqual(a['score'],s); self.assertEqual(d['original_score'],s)
        with tempfile.TemporaryDirectory() as t:
            p=os.path.join(t,'c.jsonl'); research.append_classification(p,d,'x'); research.append_classification(p,d,'y')
            self.assertEqual(len(open(p).read().splitlines()),2)
class Routing(unittest.TestCase):
    def test_routes(self):
        import bot
        self.assertIn('second_look',bot.TOPIC_ROLES)
        self.assertEqual(bot.route_role('content:second_look'),'second_look')
        self.assertEqual(bot.route_role('content:possible_mooner'),'possible_mooner')
        self.assertEqual(bot.route_role('content:redflag'),'red_flags')
if __name__=='__main__':unittest.main()

class VenueOnClassification(unittest.TestCase):
    """RF-a: pool venue is copied onto classification rows."""

    def test_classify_copies_assessment_dex(self):
        a = assess()
        a['dx_dex'] = 'pumpswap'
        d = research.classify(a, {'serious_unresolved': True})
        self.assertEqual(d['dx_dex'], 'pumpswap')
        self.assertEqual(d['venue'], 'pumpswap')
        self.assertEqual(d['section'], 'red_flags')

    def test_classify_normalizes_nested_venue(self):
        a = assess()
        a['market'] = {'dex': 'Meteora DBC'}
        d = research.classify(a, {'serious_unresolved': False})
        self.assertEqual(d['dx_dex'], 'meteoradbc')
        self.assertEqual(d['venue'], 'meteoradbc')

    def test_classify_without_venue_has_none(self):
        d = research.classify(assess(), {'serious_unresolved': True})
        self.assertNotIn('dx_dex', d)
        self.assertNotIn('venue', d)

    def test_attach_lookup_uses_con(self):
        d = {'mint': 'MintNoVenue111111111111111111111111111111', 'section': 'red_flags'}
        class FakeCon:
            def execute(self, sql, params=None):
                class R:
                    def fetchone(self_inner):
                        return {'venue': 'pumpswap'}
                return R()
        out = research.attach_pool_venue(d, lookup=True, con=FakeCon())
        self.assertEqual(out['dx_dex'], 'pumpswap')
        self.assertEqual(out['venue'], 'pumpswap')

    def test_attach_does_not_overwrite(self):
        d = {'mint': 'x', 'dx_dex': 'pumpswap', 'venue': 'pumpswap'}
        research.attach_pool_venue(d, venue='meteoradbc', lookup=False)
        self.assertEqual(d['dx_dex'], 'pumpswap')
