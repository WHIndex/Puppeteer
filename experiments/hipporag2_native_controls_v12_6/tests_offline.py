import copy,json,sqlite3,tempfile,unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
import runner
c=runner.c;ROOT=runner.ROOT

class Tests(unittest.TestCase):
    def test_frozen_three_method_parity(self):
        from native_runner import baseline_runner as b
        old=ROOT/'runs/20261118_152906_hipporag2_normal_update_v12_1/native_records/Clean'
        s=next(old.glob('*/Graph_selection.json'));stored=c.read(s);retrieval=c.read(s.with_name('Graph_retrieval.json'))
        pool=retrieval['pool'];obj={'question':retrieval['question'],'pool':pool}
        class Fake:
            stage=None;last={}
            def infer(self,**kw):
                value=stored['plan']['response'] if self.stage=='query_plan' else stored['grounding']['response'] if self.stage=='grounding' else {'ranking':list(range(1,31))}
                return json.dumps(value),{},True
        oldout=b.run(obj,{x['doc_id']:[1.,0.] for x in pool},Fake())
        new=runner.selection(obj,Fake())
        for a,z in [('NATIVE','NATIVE'),('V9_FROZEN','V9_FROZEN'),('V10_FROZEN','V10_CANDIDATE')]:self.assertEqual(new['decisions'][a],oldout['decisions'][z])
    def test_gold_input_rejected(self):
        from native_runner import baseline_runner as b
        from native_runner.task_ledger import GateClosed
        with self.assertRaises(GateClosed):b.clean_input({'question':'q','pool':[],'gold':'x'})
    def test_material_scope(self):
        plan=c.read(runner.PARENT/'next_normal_native_plan.json')
        self.assertEqual(plan['questions'],5);self.assertEqual(plan['new_document_texts'],4)
        for g in c.lines(runner.PARENT/'frozen_groups.jsonl'):self.assertEqual(g['evaluation_role_reserved'],'new_development')
    def transport_case(self,failures):
        from native_runner.task_ledger import Ledger
        class APIStatusError(Exception):status_code=503
        count=[0]
        def create(**kw):
            count[0]+=1
            if count[0]<=failures:raise APIStatusError()
            return SimpleNamespace(model_dump=lambda:{'model':'gpt-4o-mini','choices':[{'message':{'content':'ok'}}],'usage':{'prompt_tokens':2,'completion_tokens':1}})
        with tempfile.TemporaryDirectory(prefix='v12_6_offline_test_',dir=ROOT/'runs') as tmp:
            previous=c.RUN;c.RUN=Path(tmp)
            try:
                ledger=Ledger(c.RUN/'ledger.sqlite');llm=SimpleNamespace(stage='reader')
                client=SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create)))
                t=runner.HTTPTransport(ledger,llm,client,c.RUN,{'reader':{'requests':3,'tokens':100000}})
                with patch.object(runner.time,'sleep'):
                    try:result=t({'model':'gpt-4o-mini','temperature':0,'messages':[],'max_completion_tokens':10})
                    except APIStatusError:result=None
                with ledger.db() as db:rows=db.execute('select state from http_attempts order by id').fetchall()
                return count[0],rows,result
            finally:c.RUN=previous
    def test_retry_preserves_two_failed_attempts(self):
        n,rows,r=self.transport_case(2);self.assertEqual(n,3);self.assertEqual(rows,[('FAILED_OR_UNKNOWN',),('FAILED_OR_UNKNOWN',),('DONE',)]);self.assertIsNotNone(r)
    def test_retry_stops_at_three(self):
        n,rows,r=self.transport_case(4);self.assertEqual(n,3);self.assertIsNone(r);self.assertTrue(all(x[0]=='FAILED_OR_UNKNOWN' for x in rows))
    def test_ledger_completed_task_skipped(self):
        from native_runner.task_ledger import Ledger
        with tempfile.TemporaryDirectory(prefix='v12_6_offline_test_',dir=ROOT/'runs') as tmp:
            previous=c.RUN;c.RUN=Path(tmp)
            try:
                l=Ledger(c.RUN/'l.sqlite');calls=[]
                for _ in range(2):result,hit=l.task('t',{'unchanged':True},lambda:calls.append(1) or {'ok':True})
                self.assertEqual(calls,[1]);self.assertTrue(hit)
            finally:c.RUN=previous

if __name__=='__main__':unittest.main(verbosity=2)
