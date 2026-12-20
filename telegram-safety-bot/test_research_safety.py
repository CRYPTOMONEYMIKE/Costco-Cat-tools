"""Offline AST-isolated tests: never import the live bot or contact Telegram."""
import ast
import copy
import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
import research

HERE = Path(__file__).resolve().parent

def extract(file, names, env):
    tree = ast.parse((HERE / file).read_text())
    selected = [n for n in tree.body if isinstance(n, (ast.FunctionDef, ast.Assign)) and
                (n.name in names if isinstance(n, ast.FunctionDef) else any(isinstance(t, ast.Name) and t.id in names for t in n.targets))]
    exec(compile(ast.Module(body=selected, type_ignores=[]), file, 'exec'), env)
    return env

class Safety(unittest.TestCase):
    def routing(self, ids):
        return extract('bot.py', {'TOPIC_ROLES','ROUTES','SEND_METHODS','route_role','apply_thread'},
                       {'CHAT_ID': -1001, 'CTX': SimpleNamespace(active=True, thread=2173), 'topic_id': ids.get})
    def test_missing_topic_blocks(self):
        e = self.routing({'content':2173})
        for why in ('content:redflag', 'content:redflag:part2', 'content:possible_mooner'):
            with self.assertRaises(ValueError):e['apply_thread']('sendMessage',why,{'chat_id':-1001})
    def test_correct_topic_ignores_context(self):
        e=self.routing({'content':2173,'red_flags':3001,'possible_mooner':3002})
        for why,target in [('content:redflag',3001),('content:possible_mooner',3002)]:
            self.assertEqual(e['apply_thread']('sendMessage',why,{'chat_id':-1001})['message_thread_id'],target)
            with self.assertRaises(ValueError): e['apply_thread']('sendMessage',why,{'chat_id':-1001,'message_thread_id':2173})
        self.assertEqual(e['route_role']('content:meme'),'content')
        self.assertEqual(e['route_role']('content:scamwatch'),'scam_watch')
    def test_duplicate_destination_blocks(self):
        e=self.routing({'red_flags':2173,'content':2173})
        with self.assertRaises(ValueError):e['apply_thread']('sendMessage','content:redflag',{'chat_id':-1001})
    def test_independent_dimensions_default_unknown(self):
        e=research.evaluation_schema('solana','mint','2026-11-06T22:08:00-07:00')
        self.assertEqual(set(research.dimension_status(e).values()),{'insufficient evidence'})
        e['dimensions']['observed_extraction_risk']['attributable_selling']['state']='observed'
        self.assertEqual(research.dimension_status(e)['durable_demand_evidence'],'insufficient evidence')
    def test_results_require_identity_and_time(self):
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaises(ValueError):research.append_result(d,{'mint':'x'})
    def test_ticker_collision(self):
        with self.assertRaises(ValueError): research.resolve_mint('ABC',[{'chain':'solana','symbol':'ABC','mint':m} for m in ('a','b')])
    def test_missing_data_never_qualifies(self):
        self.assertFalse(research.qualification({})['eligible_for_research'])
        e=extract('redflags.py',{'passed_ok'}, {})
        t={'flags':[],'data':{'rugcheck':True,'dexscreener':True},'metrics':{},'notes':[]}
        self.assertFalse(e['passed_ok'](t))
    def test_repeated_snapshots_preserved(self):
        with tempfile.TemporaryDirectory() as d:
            a=research.save_snapshot(d,{'n':1},'first'); b=research.save_snapshot(d,{'n':2},'second')
            self.assertNotEqual(a,b)
            self.assertEqual(json.loads(Path(a[0]).read_text()),{'n':1})
            self.assertEqual(Path(b[1]).read_text(),'second\n')
    def test_after_post_no_moderation_mutation(self):
        calls=[]
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'evidence.json';p.write_text(json.dumps({'passed_mints':[{'mint':'x'}]}))
            features=SimpleNamespace(add_exempt=lambda *a: self.fail('moderation exemptions mutated'),watch_add=lambda *a:calls.append(a))
            e=extract('tg.py',{'after_post'}, {'meta_path':lambda *a:str(p),'os':__import__('os'),'json':json,'features':features})
            e['after_post']('redflag','unused')
            self.assertEqual(len(calls),1)

if __name__=='__main__':unittest.main()
