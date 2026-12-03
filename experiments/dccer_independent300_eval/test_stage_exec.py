from __future__ import annotations

import unittest
import json
import sqlite3
import tempfile
from pathlib import Path
from unittest.mock import patch

from experiments.dccer_independent300_eval import stage_exec
from experiments.dccer_independent300_eval.autoresume import EXPECTED, validate
from experiments.dccer_independent300_eval.graph_runtime import questions
from experiments.dccer_independent300_eval.parallel_openie import DEFAULT_CONFIG, dry_run
from experiments.dccer_fixed900_large_scale.apilio_compatibility_probe import load_private_env
from experiments.dccer_independent300_eval.unknown_recovery import authorize_due, candidates, reconcile_authorized_ready


class Independent300ExecutorTest(unittest.TestCase):
    def test_frozen_hashes_and_qid_denominators(self):
        value = validate()
        self.assertEqual(value["plan"]["independent_manifest_sha256"], EXPECTED["independent_manifest_sha256"])
        for dataset in stage_exec.DATASETS:
            cohort = questions(dataset)
            self.assertEqual(len(cohort), 100)
            self.assertEqual(len({row["qid"] for row in cohort}), 100)

    def test_all_graph_entry_points_are_side_effect_free_in_dry_run(self):
        stages = ("graph-openie-init", "graph-openie-worker", "graph-openie-merge", "graph-base", "graph-embed", "graph-retrieve",
                  "graph-finalize", "graph-reader-prepare")
        with patch.object(stage_exec, "run_gpu", side_effect=AssertionError("GPU called")), \
             patch.object(stage_exec.subprocess, "run", side_effect=AssertionError("subprocess called")):
            for name in stages:
                dataset = None if name in {"graph-openie-merge", "graph-reader-prepare"} else "2WikiMultiHopQA"
                value = stage_exec.graph_stage(name, dataset, True, 0, 0, 10)
                self.assertEqual(value["status"], "DRY_RUN_PASS")
                self.assertEqual(value["manifest_sha256"], EXPECTED["independent_manifest_sha256"])
                self.assertEqual(value["api_calls"], 0)
                self.assertEqual(value["gpu_calls"], 0)

    def test_koala_parallel_wave_dry_run_has_no_secret_or_network(self):
        value = dry_run(DEFAULT_CONFIG, 32, 4)
        rendered = __import__("json").dumps(value, sort_keys=True)
        secret = load_private_env(DEFAULT_CONFIG)["DCCER_API_KEY"]
        self.assertNotIn(secret, rendered)
        self.assertNotIn("DCCER_API_KEY", rendered)
        self.assertEqual(value["max_documents_per_wave"], 128)
        self.assertEqual(value["api_calls"], 0)

    def test_transient_unknown_is_versioned_without_touching_completed_sibling(self):
        with tempfile.TemporaryDirectory() as folder:
            graph = Path(folder); (graph / "openie/failures").mkdir(parents=True)
            ledger=sqlite3.connect(graph/"api_requests.sqlite")
            ledger.executescript("""
              CREATE TABLE tasks(task_id TEXT PRIMARY KEY,kind TEXT,qid TEXT,group_id TEXT,dependency TEXT,status TEXT,
                payload_json TEXT,request_hash TEXT,attempts INTEGER,output_path TEXT,last_error TEXT,created_at TEXT,updated_at TEXT,
                next_attempt_at TEXT DEFAULT '',retry_class TEXT DEFAULT '');
              CREATE TABLE attempts(attempt_id INTEGER PRIMARY KEY AUTOINCREMENT,task_id TEXT,attempt INTEGER,request_hash TEXT,
                intent_at TEXT,finished_at TEXT,status TEXT,http_status INTEGER,provider_request_id TEXT,model_actual TEXT,
                prompt_tokens INTEGER,completion_tokens INTEGER,elapsed_seconds REAL,error_type TEXT,response_path TEXT,
                exception_chain TEXT);
            """)
            ledger.execute("INSERT INTO tasks VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",('openie:pilot_clean:doc1:1','OPENIE_CALL','doc1','','','COMPLETED','{}','hash-complete',1,'','','','', '', ''))
            ledger.execute("INSERT INTO tasks VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",('openie:pilot_clean:doc1:2','OPENIE_CALL','doc1','','','UNKNOWN','{}','hash-transient',4,'','RemoteProtocolError','','', '', 'AUTO_RETRY_LIMIT_REACHED_AWAITING_AUTHORIZATION'))
            ledger.execute("INSERT INTO tasks VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",('openie:pilot_clean:doc2:1','OPENIE_CALL','doc2','','','UNKNOWN','{}','hash-400',1,'','BadRequestError','','', '', 'NON_RETRYABLE_RESPONSE_OR_MODEL_CONTRACT'))
            ledger.execute("INSERT INTO attempts(task_id,attempt,request_hash,status,http_status,error_type,exception_chain) VALUES(?,?,?,?,?,?,?)",('openie:pilot_clean:doc1:2',4,'hash-transient','UNKNOWN',None,'RemoteProtocolError','RemoteProtocolError'))
            ledger.execute("INSERT INTO attempts(task_id,attempt,request_hash,status,http_status,error_type,exception_chain) VALUES(?,?,?,?,?,?,?)",('openie:pilot_clean:doc2:1',1,'hash-400','FAILED_PERMANENT',400,'BadRequestError','BadRequestError'))
            ledger.commit();ledger.close()
            queue=sqlite3.connect(graph/"openie_document_queue.sqlite")
            queue.executescript("CREATE TABLE documents(document_id TEXT PRIMARY KEY,ordinal INTEGER,status TEXT,priority INTEGER,lease_owner TEXT,lease_until REAL,available_at REAL,attempts INTEGER,updated_at TEXT,last_error TEXT);")
            queue.executemany("INSERT INTO documents VALUES(?,?,?,?,?,?,?,?,?,?)",[('doc1',0,'QUARANTINED',0,'',0,0,1,'',''),('doc2',1,'QUARANTINED',0,'',0,0,1,'','')]);queue.commit();queue.close()
            (graph/"openie/failures/doc1.json").write_text('{}')
            kinds={row['document_id']:row['classification'] for row in candidates(graph)}
            self.assertEqual(kinds,{'doc1':'TRANSIENT_RECOVERABLE','doc2':'DETERMINISTIC_TERMINAL'})
            result=authorize_due(graph,limit=1,base_backoff=300,max_backoff=21600)
            self.assertEqual(result['authorized'],1);self.assertFalse(result['http400_retried'])
            ledger=sqlite3.connect(graph/"api_requests.sqlite")
            self.assertEqual(ledger.execute("SELECT status,request_hash FROM tasks WHERE task_id='openie:pilot_clean:doc1:2'").fetchone(),('READY','hash-transient'))
            self.assertEqual(ledger.execute("SELECT status FROM tasks WHERE task_id='openie:pilot_clean:doc1:1'").fetchone()[0],'COMPLETED')
            self.assertEqual(ledger.execute("SELECT status FROM tasks WHERE task_id='openie:pilot_clean:doc2:1'").fetchone()[0],'UNKNOWN');ledger.close()
            queue=sqlite3.connect(graph/"openie_document_queue.sqlite")
            self.assertEqual(queue.execute("SELECT status FROM documents WHERE document_id='doc1'").fetchone()[0],'PENDING')
            self.assertEqual(queue.execute("SELECT status FROM documents WHERE document_id='doc2'").fetchone()[0],'QUARANTINED')
            queue.execute("UPDATE documents SET status='QUARANTINED' WHERE document_id='doc1'");queue.commit();queue.close()
            (graph/"openie/failures/doc1.json").write_text('{}')
            recovered=reconcile_authorized_ready(graph);self.assertEqual(recovered['requeued'],1)
            queue=sqlite3.connect(graph/"openie_document_queue.sqlite")
            self.assertEqual(queue.execute("SELECT status FROM documents WHERE document_id='doc1'").fetchone()[0],'PENDING');queue.close()


if __name__ == "__main__":
    unittest.main()
