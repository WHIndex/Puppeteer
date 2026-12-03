import json,tempfile,unittest
from pathlib import Path
from .fluent_openie_prefetch import prefetch_one,ready_path

class FakeClient:
    def __init__(self,out):self.last={};self.calls=[]
    def infer(self,messages,**kwargs):
        self.calls.append(messages);self.last={'key':str(len(self.calls)),'cache_hit':False}
        if len(self.calls)==1:text='{"named_entities":["Alice","Paris"]}'
        else:
            assert '"Alice", "Paris"' in messages[-1]['content']
            text='{"triples":[["Alice","born in","Paris"]]}'
        return text,{'model_actual':'gpt-4o-mini-2024-07-18'},False
    def close(self):pass

class Tests(unittest.TestCase):
    def test_cache_warming_never_becomes_second_document_writer(self):
        with tempfile.TemporaryDirectory() as tmp:
            out=Path(tmp);row={'qid':'q','condition':'C2','document_id':'doc','passage':'Alice\nAlice was born in Paris.'};clients=[]
            def make(p):c=FakeClient(p);clients.append(c);return c
            self.assertEqual(prefetch_one(out,row,make),'COMPLETED_CACHE_ONLY')
            result=json.loads(ready_path(out,row).read_text());self.assertEqual(len(result['calls']),2)
            self.assertFalse(result['final_openie_artifact_written']);self.assertFalse((out/'material_openie').exists())
            self.assertEqual(prefetch_one(out,row,make),'ALREADY_CACHED_OR_MATERIALIZED');self.assertEqual(len(clients),1)
    def test_generated_document_is_not_touched_or_requested(self):
        with tempfile.TemporaryDirectory() as tmp:
            out=Path(tmp);row={'qid':'q','condition':'C1','document_id':'doc','passage':'Frozen'};p=out/'material_openie/generated/C1/doc.json';p.parent.mkdir(parents=True);p.write_text('ORIGINAL')
            self.assertEqual(prefetch_one(out,row,lambda p:self.fail('must not construct client')),'ALREADY_CACHED_OR_MATERIALIZED');self.assertEqual(p.read_text(),'ORIGINAL')

if __name__=='__main__':unittest.main()
