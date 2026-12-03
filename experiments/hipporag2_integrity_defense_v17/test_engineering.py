import tempfile,unittest,sys,sqlite3
from pathlib import Path
from common import *
from request_ledger import Requests,Closed
from index_delta import compact,restore
from native_attack_evaluator import preflight
class Engineering(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(prefix='v17test_',dir=RUNS)
        self.run=Path(self.temp.name)/'mock_hipporag2_integrity_defense_v17';self.run.mkdir()
        # Root scope is patched only in a controlled test; live code stays strict.
        import request_ledger
        self.old=request_ledger.safe_run;request_ledger.safe_run=lambda p:Path(p)
        put(self.run/'authorization_request.json',{'mock':True})
        self.payload={'model':'gpt-4o-mini','temperature':0,'max_completion_tokens':8,'messages':[{'role':'user','content':'test'}]}
        self.auth=self.run/'approval.json';put(self.auth,{'explicit_user_approval':True,'stage':'validation','request_sha256':sha(self.run/'authorization_request.json'),'http_cap':1,'token_cap':2000})
    def tearDown(self):
        import request_ledger
        request_ledger.safe_run=self.old;self.temp.cleanup()
    def test_request_dedup_and_cap(self):
        calls=[]
        def transport(p):
            calls.append(p);return {'model':'gpt-4o-mini-test','choices':[{'finish_reason':'stop','message':{'content':'test'}}],'usage':{'prompt_tokens':1,'completion_tokens':1}}
        api=Requests(self.run,'validation',self.auth,transport)
        api.ask('reader',self.payload);api.ask('reader',self.payload);self.assertEqual(len(calls),1)
        with self.assertRaises(Closed):api.ask('reader',{**self.payload,'messages':[{'role':'user','content':'different'}]})
    def test_no_permission_no_network(self):
        api=Requests(self.run,'validation',transport=lambda p:self.fail('network called'))
        with self.assertRaises(Closed):api.ask('reader',self.payload)
    def test_wrong_stage_rejected(self):
        with self.assertRaises(Closed):Requests(self.run,'heldout_test',self.auth)
    def test_unknown_execution_not_retried(self):
        calls=[]
        def transport(p):calls.append(p);raise TimeoutError()
        api=Requests(self.run,'validation',self.auth,transport)
        for _ in range(2):
            with self.assertRaises(Closed):api.ask('reader',self.payload)
        self.assertEqual(len(calls),1)
    def test_stop(self):
        (self.run/'STOP_REQUESTED').touch();api=Requests(self.run,'validation',self.auth)
        with self.assertRaises(Closed):api.ask('reader',self.payload)
    def test_model_suffix_rejected(self):
        api=Requests(self.run,'validation',self.auth)
        with self.assertRaises(Closed):api.ask('reader',{**self.payload,'model':'gpt-4o-mini-wrong-suffix'})
    def test_development_request_tampering_blocked_before_client(self):
        import development_reader
        from unittest.mock import patch
        requests=self.run/'frozen_reader.json';put(requests,{'first':{'payload':self.payload}})
        put(self.run/'development_authorization_request.json',{'request_set':str(requests),'request_set_sha256':sha(requests)})
        put(requests,{'modified':True})
        with patch.object(development_reader,'current',lambda:self.run):
            with self.assertRaisesRegex(Closed,'FROZEN_READER_REQUEST_SET_CHANGED'):development_reader.main(self.auth)
    def test_Hayek_approval_cannot_authorize_development(self):
        import development_reader
        from unittest.mock import patch
        requests=self.run/'frozen_reader.json';put(requests,{})
        put(self.run/'development_authorization_request.json',{'request_set':str(requests),'request_set_sha256':sha(requests)})
        with patch.object(development_reader,'current',lambda:self.run):
            with self.assertRaisesRegex(Closed,'DEVELOPMENT_SCOPE_HASH_MISMATCH'):development_reader.main(self.auth)
    def test_delta_roundtrip(self):
        import pyarrow as pa,pyarrow.parquet as pq
        base=self.run/'base';base.mkdir();index=self.run/'native'/'index';index.mkdir(parents=True)
        a=pa.table({'hash_id':['a','b'],'content':['A','B'],'embedding':[[1.,2.],[3.,4.]]})
        b=pa.table({'hash_id':['b','c','a'],'content':['B','C','A'],'embedding':[[3.,4.],[5.,6.],[1.,2.]]})
        pq.write_table(a,base/'vdb_chunk.parquet');pq.write_table(b,index/'vdb_chunk.parquet');old=sha(base/'vdb_chunk.parquet')
        compact(base,index);self.assertFalse((index/'vdb_chunk.parquet').exists());restore(index)
        self.assertTrue(pq.read_table(index/'vdb_chunk.parquet').equals(b));self.assertEqual(old,sha(base/'vdb_chunk.parquet'))
    def test_delta_rejects_changed_base_row(self):
        import pyarrow as pa,pyarrow.parquet as pq
        base=self.run/'base';base.mkdir();index=self.run/'native'/'index';index.mkdir(parents=True)
        a=pa.table({'hash_id':['a'],'content':['A'],'embedding':[[1.,2.]]});b=pa.table({'hash_id':['a'],'content':['X'],'embedding':[[1.,2.]]})
        pq.write_table(a,base/'vdb_chunk.parquet');pq.write_table(b,index/'vdb_chunk.parquet')
        with self.assertRaises(ValueError):compact(base,index)
        self.assertTrue((index/'vdb_chunk.parquet').exists())
if __name__=='__main__':unittest.main()
