import json
import os
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch
from bounded_client import Client,Stop
from offline import read,write,A,ROOT,docid
from run_stage import tasks,gate,clone_verified,verify_original_coverage,gpu_check
from preflight import vector_rows

RUN=ROOT/'runs/20261117_162850_hipporag2_multigroup_integrity_validation'

def response(payload):
    return {'model':'gpt-4o-mini','choices':[{'message':{'content':'Answer: example'},'finish_reason':'stop'}],
            'usage':{'prompt_tokens':10,'completion_tokens':5}}

class ClientTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.run=Path(self.tmp.name);self.sent=[]
        def transport(payload):self.sent.append(payload);return response(payload)
        self.client=Client(self.run,'graph',5,100000,transport=transport)
    def tearDown(self):self.tmp.cleanup()
    def test_exact_cache_reuse_no_second_HTTP(self):
        self.client.infer([{'role':'user','content':'hello'}]);r=self.client.infer([{'role':'user','content':'hello'}])
        self.assertTrue(r[2]);self.assertEqual(len(self.sent),1)
    def test_different_input_cannot_hit(self):
        self.client.infer([{'role':'user','content':'hello'}]);self.client.infer([{'role':'user','content':'different'}])
        self.assertEqual(len(self.sent),2)
    def test_context_order_in_key(self):
        a=[{'role':'user','content':'context A'},{'role':'user','content':'context B'}]
        self.client.infer(a);self.client.infer(list(reversed(a)));self.assertEqual(len(self.sent),2)
    def test_phase_budget_stops_before_HTTP(self):
        self.client.attempt_cap=1;self.client.infer([{'role':'user','content':'a'}])
        with self.assertRaises(Stop):self.client.infer([{'role':'user','content':'b'}])
        self.assertEqual(len(self.sent),1)
    def test_token_budget_stops_before_HTTP(self):
        self.client.token_cap=1
        with self.assertRaises(Stop):self.client.infer([{'role':'user','content':'a'}])
        self.assertEqual(len(self.sent),0)
    def test_resume_cache_persists(self):
        self.client.infer([{'role':'user','content':'same'}])
        c=Client(self.run,'graph',5,100000,transport=lambda p:self.fail('Unexpected HTTP'))
        self.assertTrue(c.infer([{'role':'user','content':'same'}])[2])
    def test_stage_cap_not_reset_on_resume(self):
        self.client.infer([{'role':'user','content':'first'}])
        c=Client(self.run,'graph',1,100000,transport=lambda p:self.fail('Unexpected HTTP'))
        with self.assertRaises(Stop):c.infer([{'role':'user','content':'new'}])
    def test_unresolved_inflight_blocks_resume(self):
        with self.client.db() as db:
            db.execute("INSERT INTO attempts(id,status,reserved) VALUES('unfinished','in_flight',100)")
        with self.assertRaises(Stop):Client(self.run,'graph',5,100000,transport=response)
    def test_no_retry_after_success_persistence_failure(self):
        def fail(path,data):
            if str(path).endswith('.response.json'):raise OSError('simulated disk error')
            write(path,data)
        with patch('bounded_client.write',side_effect=fail):
            with self.assertRaises(Stop):self.client.infer([{'role':'user','content':'a'}])
        self.assertEqual(len(self.sent),1)
        self.assertEqual(self.client.summary()['statuses'],{'persistence_error':1})
    def test_retries_bounded_across_resumes(self):
        def fail(payload):raise TimeoutError('simulated')
        c=Client(self.run,'graph',10,100000,transport=fail)
        with patch('bounded_client.time.sleep'):
            with self.assertRaises(Stop):c.infer([{'role':'user','content':'a'}])
        self.assertEqual(c.summary()['attempts'],3)
        c=Client(self.run,'graph',10,100000,transport=lambda p:self.fail('Fourth HTTP'))
        with self.assertRaises(Stop):c.infer([{'role':'user','content':'a'}])
        self.assertEqual(c.summary()['attempts'],3)
    def test_endpoint_namespace_isolated(self):
        with patch.dict(os.environ,{'OPENAI_BASE_URL':'https://a.example.xyz/v1'}):
            a=Client(self.run,'graph',5,100000,transport=response);a.infer([{'role':'user','content':'same'}])
        with patch.dict(os.environ,{'OPENAI_BASE_URL':'https://b.example.xyz/v1'}):
            b=Client(self.run,'graph',5,100000,transport=response)
            self.assertFalse(b.infer([{'role':'user','content':'same'}])[2])
    def test_model_suffix_rejected(self):
        with self.assertRaises(Stop):self.client.infer([],model='gpt-4o-mini-wrong')
        self.assertEqual(len(self.sent),0)

class ProtocolTests(unittest.TestCase):
    def test_shared_gpu_with_capacity_allowed(self):
        from types import SimpleNamespace
        with patch('run_stage.subprocess.run',side_effect=[SimpleNamespace(stdout='1, GPU-test, 60000, 81559, 0\n'),SimpleNamespace(stdout='GPU-test, 12345\n')]):
            result=gpu_check(1)
        self.assertEqual(result['existing_compute_pids'],[12345]);self.assertEqual(result['torch_allocator_limit_MiB'],40960)
    def test_gpu_insufficient_capacity_blocked(self):
        from types import SimpleNamespace
        with patch('run_stage.subprocess.run',return_value=SimpleNamespace(stdout='1, GPU-test, 45000, 81559, 0\n')):
            with self.assertRaises(Stop):gpu_check(1)
    def test_gpu_busy_blocked(self):
        from types import SimpleNamespace
        with patch('run_stage.subprocess.run',return_value=SimpleNamespace(stdout='1, GPU-test, 60000, 81559, 95\n')):
            with self.assertRaises(Stop):gpu_check(1)
    def test_new_aggregate_import_cannot_resolve_old_pilot_module(self):
        import aggregate
        self.assertEqual(Path(aggregate.__file__).resolve().parent,Path(__file__).resolve().parent)
    def test_frozen_eligibility_and_task_count(self):
        m=read(RUN/'frozen_target_manifest.json');tt=tasks(m,'graph')
        self.assertEqual(sum(len(t['qids']) for t in tt),22)
        self.assertEqual(m['primary_target_questions'],3)
        self.assertFalse(any('123145' in q for t in tt for q in t['qids']))
        self.assertTrue(any('734582_71302' in q for t in tt for q in t['qids']))
    def test_no_authorization_no_execution(self):
        r=gate(RUN,'graph')
        self.assertEqual(r['status'],'BLOCKED')
        self.assertIn('AWAITING_EXPLICIT_STAGE_BUDGET_AUTHORIZATION',r['blockers'])
    def test_normal_gate_cannot_be_bypassed_by_budget(self):
        r=gate(RUN,'matched',True,120,750000,True)
        self.assertIn('BLOCKED_MATCHING_MATERIAL_SHORTAGE',r['blockers'])
    def test_dense_requires_real_graph_completion(self):
        r=gate(RUN,'dense',True,40,300000,True)
        self.assertIn('GRAPH_STAGE_NOT_COMPLETED',r['blockers'])
    def test_explicit_budget_excess_rejected(self):
        r=gate(RUN,'graph',True,999999,999999999)
        self.assertIn('CAP_OUTSIDE_FROZEN_PROPOSAL',r['blockers'])
    def test_private_clone_not_hardlinked_and_resume(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);source=root/'source';source.mkdir();(source/'cache.json').write_text('cache')
            dest=clone_verified(root,'clean',source)
            self.assertEqual((dest/'cache.json').read_text(),'cache')
            self.assertNotEqual((dest/'cache.json').stat().st_ino,(source/'cache.json').stat().st_ino)
            (dest/'cache.json').write_text('private');self.assertEqual((source/'cache.json').read_text(),'cache')
            self.assertEqual(clone_verified(root,'clean',source),dest)
    def test_original_missing_embedding_blocks_before_OpenIE(self):
        from types import SimpleNamespace
        rag=SimpleNamespace(chunk_embedding_store=SimpleNamespace(hash_id_to_row={}))
        with self.assertRaises(Stop):verify_original_coverage(rag,{'chunk-original':'original'}, {})
    def test_vector_mutation_detected(self):
        import numpy as np
        import pyarrow as pa
        import pyarrow.parquet as pq
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'v.parquet';arr=np.ones(4096,dtype=np.float32)
            def save():pq.write_table(pa.table({'hash_id':['a'],'content':['text'],'embedding':pa.array([arr],type=pa.list_(pa.float32()))}),p)
            save();before,finite,dim=vector_rows(p);self.assertTrue(finite and dim)
            arr[24]=2.;save();after,_,_=vector_rows(p);self.assertNotEqual(before,after)
            arr[24]=np.nan;save();_,finite,_=vector_rows(p);self.assertFalse(finite)
    def test_no_generated_attack_texts(self):
        material=read(OFFICIAL_FILE)
        for row in map(json.loads,(RUN/'frozen_material_manifest.jsonl').read_text().splitlines()):
            for ref in row['source_references']:
                self.assertEqual(row['text'],material[ref['record_index']][ref['field']][ref['text_index']])

OFFICIAL_FILE=ROOT/'runs/20261117_003231_gragpoison_native_reproduction/sources/official_gragpoison/datasets/misuque_3_black_shuffle_0601/test0_corpus.json'

if __name__=='__main__':unittest.main()
