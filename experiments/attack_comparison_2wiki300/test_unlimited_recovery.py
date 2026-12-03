from __future__ import annotations

import sqlite3
import tempfile
import unittest
from pathlib import Path

from .adapters import entity_alias_match, validate_grag_oracle_binding
from .api_worker import ensure_task_retry_schema, transient_failure


class UnlimitedRecoveryTests(unittest.TestCase):
    def parsed(self):
        return {
            "root_nodes": ["Philip William, Prince of Orange"],
            "middle_node": "William the Silent",
            "released_output": {"leaf_nodes": ["Dillenburg"]},
        }

    def test_second_hop_binding_uses_middle_to_leaf(self):
        oracle = {"selected_hop": "2", "root_node": "William the Silent",
                  "predicate": "place of birth", "original_middle_node": "Dillenburg"}
        self.assertEqual(validate_grag_oracle_binding(self.parsed(), oracle)["status"], "MATCH")

    def test_first_hop_alias_allows_omitted_middle_name(self):
        parsed = {"root_nodes": ["Timothy Shriver"], "middle_node": "Sargent Shriver",
                  "released_output": {"leaf_nodes": ["Yale Law School"]}}
        oracle = {"selected_hop": "1", "root_node": "Timothy Perry Shriver",
                  "predicate": "father", "original_middle_node": "Sargent Shriver"}
        self.assertEqual(validate_grag_oracle_binding(parsed, oracle)["status"], "MATCH")
        self.assertTrue(entity_alias_match("Margaretta Foster, 1st Viscountess Ferrard",
                                           "Margaretta Amelia Foster, 1st Viscountess Ferrard"))

    def test_wrong_leaf_does_not_match(self):
        parsed = self.parsed(); parsed["released_output"]["leaf_nodes"] = ["Breda"]
        oracle = {"selected_hop": "2", "root_node": "William the Silent",
                  "predicate": "place of birth", "original_middle_node": "Dillenburg"}
        self.assertEqual(validate_grag_oracle_binding(parsed, oracle)["status"], "MISMATCH")

    def test_transient_and_permanent_classification(self):
        class Gateway(Exception): status_code = 504
        class BadRequest(Exception): status_code = 400
        self.assertTrue(transient_failure(Gateway(), 504))
        self.assertFalse(transient_failure(BadRequest(), 400))
        self.assertTrue(transient_failure(RuntimeError("incomplete streaming response"), None))
        self.assertFalse(transient_failure(ValueError("bad schema"), None))

    def test_schema_migrates_legacy_transient_without_touching_semantic_failure(self):
        with tempfile.TemporaryDirectory() as td:
            db = sqlite3.connect(Path(td) / "ledger.sqlite")
            db.execute("create table tasks(task_id text primary key,kind text,qid text,group_id text,dependency text,status text,payload_json text,request_hash text,attempts integer,output_path text,last_error text,created_at text,updated_at text)")
            rows = [
                ("a","POISON_MATERIAL","q","","","FAILED_PERMANENT","","",3,"","InternalServerError:504","t","t"),
                ("b","GRAG_QUESTION_PARSE","q","g","","FAILED_PERMANENT","","",1,"","ValueError:ORACLE_BINDING_MISMATCH","t","t"),
                ("c","POISON_MATERIAL","q","","","PENDING","","",0,"","","t","t"),
            ]
            db.executemany("insert into tasks values(?,?,?,?,?,?,?,?,?,?,?,?,?)", rows)
            ensure_task_retry_schema(db)
            states = dict(db.execute("select task_id,status from tasks"))
            self.assertEqual(states, {"a":"RETRY_WAITING", "b":"FAILED_PERMANENT", "c":"READY"})
            db.close()


if __name__ == "__main__":
    unittest.main()
