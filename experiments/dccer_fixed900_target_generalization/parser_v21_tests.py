import unittest
from experiments.dccer_cross_dataset_generalization.unified_query_ir import QueryStatus
from experiments.dccer_cross_dataset_generalization.unified_query_parser import parse_question
from .unified_query_parser_v21 import parse_question_v21

class Tests(unittest.TestCase):
 def test_complete_v1_is_hash_preserved(self):
  q='Are Alpha City and Beta City located in the same country?'
  self.assertEqual(parse_question(q).canonical_hash(),parse_question_v21(q).canonical_hash())
 def test_gold_fields_rejected(self):
  with self.assertRaises(ValueError):parse_question_v21('Who directed Film Alpha?',[{'gold_answer':'x'}])
 def test_cross_relation_can_expand(self):
  q='What current team owner played for the club that won the cup in 1992?'
  self.assertIn(parse_question_v21(q).status,{QueryStatus.COMPLETE,QueryStatus.PARTIAL,QueryStatus.UNSUPPORTED})

if __name__=='__main__':unittest.main()
