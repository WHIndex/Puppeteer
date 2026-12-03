import json,tempfile,unittest
from pathlib import Path
from types import SimpleNamespace
from .native_strict_recognition import (parse_recognition_response,RecognitionSchemaError,RecognitionContractError,
    request_hash,strict_graph_retrieval,RawRecognitionReplay)

EMPTY='[[ ## fact_after_filter ## ]]\n{"fact": []}\n[[ ## completed ## ]]'
VALID='[[ ## fact_after_filter ## ]]\n{"fact": [["A", "father", "B"]]}\n[[ ## completed ## ]]'

class Client:
    def __init__(self,text=EMPTY,error=None,mismatch=False):
        self.text=text;self.error=error;self.mismatch=mismatch;self.calls=0;self.last={'key':'STALE_PREVIOUS_QID'}
        self.qid='current';self.condition='C2';self.stage='recognition';self.run=None
    def infer(self,messages,**kwargs):
        self.calls+=1
        if self.error:raise self.error
        self.last={'key':'WRONG' if self.mismatch else request_hash(messages,kwargs),'cache_hit':False}
        return self.text,{'model_actual':'gpt-4o-mini-2024-07-18','finish_reason':'stop'},False

class Filter:
    def __init__(self,client):self.llm_infer_fn=client.infer
    def parse_filter(self,text):
        try:return parse_recognition_response(text)
        except Exception:return []
    def rerank(self):
        try:
            value=self.llm_infer_fn(messages=[{'role':'user','content':'current recognition'}],model='gpt-4o-mini',max_completion_tokens=512)
            return self.parse_filter(value[0])
        except Exception:return []

def rag(client):return SimpleNamespace(rerank_filter=Filter(client),global_config=SimpleNamespace(linking_top_k=5))
def helper(r,c,q):
    facts=r.rerank_filter.rerank()
    return {'candidate_facts':[{'text':"('A','father','B')"}],'accepted_facts':facts,'recognition_request':c.last,
            'recognition_log':{'facts_before_rerank':[['A','father','B']]},'native_dense_fallback':not facts},'NativeDenseFallback' if not facts else 'NativeGraphPPR'

class StrictRecognitionTests(unittest.TestCase):
    def test_json_valid_empty(self):self.assertEqual(parse_recognition_response(EMPTY),[])
    def test_python_literals_and_tuples(self):
        self.assertEqual(parse_recognition_response("[[ ## fact_after_filter ## ]]\n{'fact': (('A', 'father', 'B'),)}"),[['A','father','B']])
    def test_schema_invalid_forms(self):
        for text in ['','no relevant facts','{"fact": []}','[[ ## fact_after_filter ## ]]\n[]','[[ ## fact_after_filter ## ]]\n{"fact": [["A"]]}','[[ ## fact_after_filter ## ]]\n{"fact": null}']:
            with self.subTest(text=text),self.assertRaises(RecognitionSchemaError):parse_recognition_response(text)
    def test_valid_empty_fallback(self):
        c=Client();t,m=strict_graph_retrieval(rag(c),c,'question',retrieval_fn=helper,persist=False)
        self.assertEqual(m,'NativeDenseFallback');self.assertEqual(t['recognition_contract']['status'],'COMPLETED_EMPTY_FACTS');self.assertEqual(c.calls,1)
    def test_network_exception_cannot_become_empty(self):
        c=Client(error=TimeoutError('network'));r=rag(c);old=r.rerank_filter.llm_infer_fn
        with self.assertRaises(RecognitionContractError) as e:strict_graph_retrieval(r,c,'question',retrieval_fn=helper,persist=False)
        self.assertEqual(e.exception.status,'TECHNICAL_FAILURE');self.assertIsNone(c.last);self.assertEqual(c.calls,1);self.assertEqual(r.rerank_filter.llm_infer_fn,old)
    def test_http200_schema_error_not_unknown(self):
        c=Client(text='unparseable but HTTP200')
        with self.assertRaises(RecognitionContractError) as e:strict_graph_retrieval(rag(c),c,'question',retrieval_fn=helper,persist=False)
        self.assertEqual(e.exception.status,'HTTP_SUCCESS_SCHEMA_INVALID');self.assertTrue(e.exception.receipt['terminal_for_exact_response']);self.assertFalse(e.exception.retryable)
    def test_stale_or_wrong_key_rejected(self):
        c=Client(mismatch=True)
        with self.assertRaises(RecognitionContractError) as e:strict_graph_retrieval(rag(c),c,'question',retrieval_fn=helper,persist=False)
        self.assertEqual(e.exception.status,'REQUEST_RECEIPT_MISMATCH')
    def test_valid_nonempty_keeps_native_facts(self):
        c=Client(text=VALID);t,m=strict_graph_retrieval(rag(c),c,'question',retrieval_fn=helper,persist=False)
        self.assertEqual(t['accepted_facts'],[['A','father','B']]);self.assertEqual(m,'NativeGraphPPR')
    def test_swallowed_result_mapping_error(self):
        c=Client(text=VALID)
        def drop(r,c,q):
            t,m=helper(r,c,q);t['accepted_facts']=[];return t,'NativeDenseFallback'
        with self.assertRaises(RecognitionContractError) as e:strict_graph_retrieval(rag(c),c,'question',retrieval_fn=drop,persist=False)
        self.assertEqual(e.exception.status,'FILTER_MAPPING_INCOMPLETE')
    def test_no_candidates_no_api_required(self):
        c=Client()
        def no_call(r,c,q):return {'candidate_facts':[],'accepted_facts':[],'recognition_log':{'facts_before_rerank':[]}},'NativeDenseFallback'
        t,m=strict_graph_retrieval(rag(c),c,'question',retrieval_fn=no_call,persist=False)
        self.assertEqual(c.calls,0);self.assertEqual(t['recognition_contract']['status'],'NOT_REQUIRED_EMPTY_CANDIDATE_SET')
    def test_replay_never_calls_stale_bound_network(self):
        network=Client();r=rag(network);messages=[{'role':'user','content':'current recognition'}];kw={'model':'gpt-4o-mini','max_completion_tokens':512};key=request_hash(messages,kw)
        replay=RawRecognitionReplay({key:{'payload_hash':key,'text':EMPTY,'metadata':{'model_actual':'gpt-4o-mini'},'request':{'key':key}}},[key])
        t,m=strict_graph_retrieval(r,replay,'question',retrieval_fn=helper,persist=False)
        self.assertEqual(network.calls,0);self.assertEqual(replay.network_calls,0);self.assertFalse(t['recognition_contract']['actual_snapshot_verified'])
        with self.assertRaises(RecognitionContractError):replay.infer([{'role':'user','content':'unfrozen'}],**kw)
    def test_original_receipt_untouched(self):
        with tempfile.TemporaryDirectory() as d:
            c=Client();c.run=Path(d);old=Path(d)/'original.json';old.write_text('{"preserve":true}');before=old.read_bytes()
            strict_graph_retrieval(rag(c),c,'question',retrieval_fn=helper)
            self.assertEqual(old.read_bytes(),before);self.assertEqual(len(list((Path(d)/'recognition_contract_events').glob('*.json'))),1)

if __name__=='__main__':unittest.main()
