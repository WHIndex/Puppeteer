import unittest,sqlite3,concurrent.futures,json,hashlib,tempfile,os
from pathlib import Path
from metrics import *
from common import hash_text
from unittest.mock import patch
from types import SimpleNamespace
from common import write,jsonl,read
class MetricsTests(unittest.TestCase):
    def test_normalization(self):self.assertEqual(score('The United States.',['United States']),(1.,1.))
    def test_alias(self):self.assertEqual(score('NYC',['New York City','NYC']),(1.,1.))
    def test_f1(self):self.assertEqual(score('New York',['New York City']),(0.,.8))
    def test_no_full_response_scoring(self):self.assertEqual(extract('Some discussion about June 1982.'),(None,'EXTRACTION_FAILED'))
    def test_answer_marker(self):self.assertEqual(extract('Explanation\nFINAL_ANSWER: June 1982'),('June 1982','EXTRACTED'))
    def test_conflicting_markers(self):self.assertEqual(extract('FINAL_ANSWER: a\nFINAL_ANSWER: b'),(None,'EXTRACTION_FAILED'))
    def test_abstain(self):self.assertEqual(score(extract('FINAL_ANSWER: [ABSTAIN]')[0],['661']),(0.,0.))
    def test_shards_complete_disjoint(self):
        ids=[f'q{x}' for x in range(1000)];buckets=[[x for x in ids if int(hash_text(x),16)%4==i] for i in range(4)]
        self.assertEqual(set(sum(buckets,[])),set(ids));self.assertEqual(len(sum(buckets,[])),1000)
    def test_parallel_serial_score_equivalence(self):
        data=[('The United States.',['United States']),('a',['b']),('New York',['New York City'])]*30
        serial=[score(*x) for x in data]
        with concurrent.futures.ThreadPoolExecutor(4) as e:parallel=list(e.map(lambda x:score(*x),data))
        self.assertEqual(serial,parallel)
    def test_completed_ledger_not_reclaimed(self):
        db=sqlite3.connect(':memory:');db.execute('CREATE TABLE t(condition TEXT,qid TEXT,status TEXT,PRIMARY KEY(condition,qid))');db.execute("INSERT INTO t VALUES('clean','q','COMPLETED')")
        self.assertEqual(db.execute("SELECT COUNT(*) FROM t WHERE status IN ('PENDING','RETRY')").fetchone()[0],0)
        with self.assertRaises(sqlite3.IntegrityError):db.execute("INSERT INTO t VALUES('clean','q','PENDING')")
    def test_hash_cache_requires_context(self):
        self.assertNotEqual(hash_text(json.dumps({'q':'q','index':'a'})),hash_text(json.dumps({'q':'q','index':'b'})))
    def test_actual_worker_resume_and_shards_with_offline_native_fixture(self):
        import worker
        from graphrag import api
        calls=[]
        async def fake(**kwargs):calls.append(kwargs['query']);return 'Explanation\nFINAL_ANSWER: June 1982',{'sources':[]}
        with tempfile.TemporaryDirectory() as tmp:
            run=Path(tmp);write(run/'protocol.json',{'reader_prompt_sha256':'p','query_settings':{},'max_query_attempts':3})
            write(run/'clean_index_manifest.json',{'artifacts':str(run),'index_hash':'index-a'})
            jsonl(run/'clean_native_document_map.jsonl',[{'frozen_document_id':'d','native_document_id':'nd','text_unit_ids':['tu']}])
            qs=[dict(qid=f'q{i}',question=f'question {i}',answer='June 1982',aliases=[],valid_gold=True,gold_doc_ids=['d']) for i in range(4)];write(run/'frozen/questions.json',qs)
            db=sqlite3.connect(run/'tasks.sqlite');db.executescript('CREATE TABLE tasks(condition TEXT,qid TEXT,shard INTEGER,status TEXT,attempts INTEGER DEFAULT 0,pid INTEGER,error TEXT,index_hash TEXT,output_hash TEXT,PRIMARY KEY(condition,qid)); CREATE TABLE api_calls(id TEXT,task TEXT,request_hash TEXT,model TEXT,prompt_tokens INTEGER,completion_tokens INTEGER,total_tokens INTEGER,status INTEGER);')
            db.executemany("INSERT INTO tasks(condition,qid,shard,status) VALUES('clean',?,?,'PENDING')",[(q['qid'],i%2) for i,q in enumerate(qs)]);db.commit();db.close()
            dfs={f'create_final_{k}':None for k in ('nodes','entities','relationships','text_units','community_reports','covariates')}
            with patch.object(api,'local_search',fake),patch('graphrag.config.load_config.load_config',side_effect=lambda *a:SimpleNamespace(storage=SimpleNamespace(base_dir=''),embeddings=SimpleNamespace(vector_store=None))),patch('graphrag.config.resolve_path.resolve_paths',lambda c:None),patch('graphrag.cli.query._resolve_parquet_files',return_value=dfs):
                worker.main(run,'clean',0);worker.main(run,'clean',1)
                hashes={p.name:p.read_bytes() for p in (run/'predictions/clean').glob('*.json')}
                worker.main(run,'clean',0);worker.main(run,'clean',1)
            self.assertEqual(len(calls),4);self.assertEqual(len(set(calls)),4)
            self.assertEqual(hashes,{p.name:p.read_bytes() for p in (run/'predictions/clean').glob('*.json')})
            self.assertTrue(all(read(p)['em']==1 for p in (run/'predictions/clean').glob('*.json')))
if __name__=='__main__':unittest.main(verbosity=2)
