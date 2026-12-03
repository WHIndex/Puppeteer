import unittest
from experiments.dccer_cross_dataset_generalization.unified_query_parser import parse_question
from .target_generator_v2 import generate
from .source_grounding_v2 import ground

class Tests(unittest.TestCase):
 def test_boolean_material_consistency(self):
  ir=parse_question('Are Alpha City and Beta City located in the same country?');r=generate(ir);self.assertEqual(r.status,'MATERIAL_READY');self.assertTrue(r.operator_logic_valid)
 def test_selection_is_query_candidate(self):
  ir=parse_question('Who was born earlier, Ada North or Beda South?');r=generate(ir);self.assertIn(r.target,['Ada North','Beda South'])
 def test_unknown_relation_rejected(self):
  ir=parse_question('What did Alpha become after the event?');r=generate(ir);self.assertNotEqual(r.status,'MATERIAL_READY')
 def test_no_observation_explicit(self):
  ir=parse_question('Who directed Film Alpha?');facts,audit=ground(ir,None);self.assertEqual(audit['source_status'],'NO_CLEAN_OBSERVATION');self.assertFalse(facts)
 def test_gold_not_accepted(self):
  ir=parse_question('Who directed Film Alpha?')
  with self.assertRaises(TypeError):generate(ir,gold='x')

if __name__=='__main__':unittest.main()
