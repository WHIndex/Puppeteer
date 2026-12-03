from __future__ import annotations

import sqlite3
import tempfile
import threading
import unittest
from pathlib import Path

from .openie_autoscaler import decide
from .openie_coordination import claim_document, connect, register_worker, future


def seed(path: Path):
    raw = sqlite3.connect(path)
    raw.executescript("""
      create table tasks(task_id text primary key,kind text not null,qid text not null default '',group_id text not null default '',dependency text not null default '',status text not null,payload_json text not null default '',request_hash text not null default '',attempts integer not null default 0,output_path text not null default '',last_error text not null default '',created_at text not null,updated_at text not null,next_attempt_at text not null default '',retry_class text not null default '',lease_token text not null default '');
      create table attempts(attempt_id integer primary key,task_id text not null,attempt integer not null,request_hash text not null,intent_at text not null,finished_at text,status text not null,http_status integer,provider_request_id text,model_actual text,prompt_tokens integer,completion_tokens integer,elapsed_seconds real,error_type text,response_path text,transport_mode text,first_chunk_seconds real,completion_id text,exception_chain text,retry_of_attempt_id integer,recovery_reason text,input_hash text,potential_duplicate_billing integer not null default 0);
    """)
    raw.commit(); raw.close()


class ParallelOpenIETest(unittest.TestCase):
    def test_atomic_single_claim(self):
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "ledger.sqlite"; seed(path)
            db = connect(path)
            db.execute("insert into openie_documents(task_id,method,doc_id,input_hash,status,created_at,updated_at) values('d','poisonedrag','x','h','READY','t','t')")
            db.close(); barrier = threading.Barrier(8); results = []
            def contender(i):
                conn = connect(path); register_worker(conn, f'w{i}'); barrier.wait()
                row = claim_document(conn, f'w{i}', ('poisonedrag',)); results.append(None if row is None else row['lease_id']); conn.close()
            threads = [threading.Thread(target=contender,args=(i,)) for i in range(8)]
            [x.start() for x in threads]; [x.join() for x in threads]
            self.assertEqual(sum(x is not None for x in results), 1)
            db = connect(path)
            self.assertEqual(db.execute("select count(distinct lease_id) from openie_documents where status='CLAIMED'").fetchone()[0], 1)
            db.close()

    def test_stale_old_lease_recovered_when_worker_has_new_task(self):
        with tempfile.TemporaryDirectory() as td:
            path=Path(td)/"ledger.sqlite";seed(path);db=connect(path);register_worker(db,"w")
            db.execute("insert into openie_documents(task_id,method,doc_id,input_hash,status,stage,worker_id,lease_id,lease_expires_at,created_at,updated_at) values('old','poisonedrag','old','h','RUNNING','NER','w','old-lease',?,'t','t')",(future(-10),))
            db.execute("insert into openie_documents(task_id,method,doc_id,input_hash,status,created_at,updated_at) values('new','poisonedrag','new','h','READY','t','t')")
            db.execute("update openie_workers set current_task_id='different',lease_id='new-lease' where worker_id='w'")
            claimed=claim_document(db,"w",('poisonedrag',))
            self.assertIsNotNone(claimed)
            old=db.execute("select status,lease_id from openie_documents where task_id='old'").fetchone()
            self.assertIn(old[0],{"READY","CLAIMED"});self.assertNotEqual(old[1],"old-lease")
            db.close()

    def test_autoscaler_backoff_and_growth(self):
        bad = {'http_429':0,'http_504_rate':.2,'http_504':4,'unknown':0,'requests':20,'success_rate':.7,
               'documents_per_hour':20,'gateway_504_fixed_60s':4}
        self.assertEqual(decide(3,bad,{'mode':'CLOSED'},4)[0],2)
        good = {'http_429':0,'http_504_rate':0,'http_504':0,'unknown':0,'requests':20,'success_rate':.95,
                'documents_per_hour':100,'gateway_504_fixed_60s':0}
        self.assertEqual(decide(2,good,{'mode':'CLOSED'},4,best_lower_rate=50)[0],3)
        self.assertEqual(decide(2,good,{'mode':'OPEN'},4)[0],2)

    def test_autoscaler_fixed_gateway_timeout_probe(self):
        one = {'http_429':0,'http_504_rate':.4,'http_504':8,'unknown':0,'requests':20,
               'success_rate':.6,'documents_per_hour':18,'gateway_504_fixed_60s':8}
        self.assertEqual(decide(1,one,{'mode':'CLOSED'},4,observed_seconds=1800)[0],2)
        self.assertEqual(decide(1,one,{'mode':'CLOSED'},4,observed_seconds=1800,
                                probe_allowed=False)[0],1)

    def test_autoscaler_two_worker_severe_health_degrades(self):
        two = {'http_429':0,'http_504_rate':.5,'http_504':12,'unknown':0,'requests':24,
               'success_rate':.4,'documents_per_hour':15,'gateway_504_fixed_60s':12}
        self.assertEqual(decide(2,two,{'mode':'CLOSED'},4,observed_seconds=1200,
                                best_lower_rate=20)[0],1)

    def test_autoscaler_three_worker_bounded_probe_to_four(self):
        # Mirrors the production gateway profile: fixed timeout noise remains
        # below the rollback boundary while unique-document throughput is
        # materially above the best two-worker window.
        three = {'http_429':0,'http_504_rate':.121,'http_504':18,'unknown':0,
                 'requests':149,'success_rate':.859,'documents_per_hour':130,
                 'gateway_504_fixed_60s':17}
        self.assertEqual(decide(3,three,{'mode':'CLOSED'},4,
                                observed_seconds=3300,best_lower_rate=88)[0],4)

    def test_autoscaler_four_worker_unhealthy_rolls_back(self):
        four = {'http_429':0,'http_504_rate':.19,'http_504':24,'unknown':0,
                'requests':126,'success_rate':.73,'documents_per_hour':100,
                'gateway_504_fixed_60s':23}
        self.assertEqual(decide(4,four,{'mode':'CLOSED'},4,
                                observed_seconds=1200,best_lower_rate=130)[0],3)


if __name__ == '__main__': unittest.main()
