"""No-network regression checks for technical-failure propagation."""
import json,sqlite3,tempfile,unittest
from pathlib import Path
from .e2e_terminal_monitor import check,blocked_instances

def fixture(path):
 path.mkdir();(path/'historical300_manifest.json').write_text(json.dumps({'qids':['q'],'questions':[{'qid':'q'}]}))
 (path/'dccer_300_materials.jsonl').write_text(json.dumps({'qid':'q','condition':'C2','document_id':'doc','passage':'frozen'})+'\n')
 db=sqlite3.connect(path/'api_requests.sqlite')
 db.executescript('CREATE TABLE tasks(task_id TEXT,qid TEXT,group_id TEXT,kind TEXT,status TEXT,request_hash TEXT,last_error TEXT);CREATE TABLE attempts(attempt_id INTEGER,task_id TEXT,http_status INTEGER,provider_request_id TEXT);')
 db.commit();db.close()

class TechnicalTerminalTests(unittest.TestCase):
 def test_one_condition_only_and_recovery(self):
  with tempfile.TemporaryDirectory() as d:
   out=Path(d)/'run';fixture(out);db=sqlite3.connect(out/'api_requests.sqlite')
   db.execute("INSERT INTO tasks VALUES('t','q','C2','LLM_V5PLUS_OPENIE','UNKNOWN','hash','ReadTimeout')");db.commit()
   check(out);self.assertEqual(blocked_instances(out,'openie'),{('q','C2')});self.assertNotIn(('q','C0'),blocked_instances(out))
   db.execute("UPDATE tasks SET status='PENDING'");db.commit();db.close();check(out);self.assertFalse(blocked_instances(out))
 def test_reader_failure_does_not_block_embedding(self):
  with tempfile.TemporaryDirectory() as d:
   out=Path(d)/'run';fixture(out);db=sqlite3.connect(out/'api_requests.sqlite')
   db.execute("INSERT INTO tasks VALUES('t','q','C1','LLM_V5PLUS_GRAPH_READER','UNKNOWN','hash','ReadTimeout')");db.commit();db.close();check(out)
   self.assertEqual(blocked_instances(out),{('q','C1')});self.assertFalse(blocked_instances(out,'openie'));self.assertFalse(blocked_instances(out,'retrieval'))
 def test_same_material_dependency_only(self):
  with tempfile.TemporaryDirectory() as d:
   source=Path(d)/'source';out=Path(d)/'run';fixture(source);fixture(out)
   db=sqlite3.connect(source/'api_requests.sqlite');db.execute("INSERT INTO tasks VALUES('t','q','C2','LLM_V5PLUS_OPENIE','UNKNOWN','hash','ReadTimeout')");db.commit();db.close();check(source)
   (out/'reuse_sources.json').write_text(json.dumps([str(source)]));check(out);self.assertEqual(blocked_instances(out,'openie'),{('q','C2')})
   row=json.loads((out/'dccer_300_materials.jsonl').read_text());row['passage']='different frozen passage';(out/'dccer_300_materials.jsonl').write_text(json.dumps(row)+'\n');check(out);self.assertFalse(blocked_instances(out))

if __name__=='__main__':unittest.main()
