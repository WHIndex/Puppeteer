import unittest
from .query_requirement_extraction import extract,answer_contract
from .requirement_relation_matching import align
from .semantic_binding import validate

class V23Test(unittest.TestCase):
 def test_multihop_representation(self):
  self.assertIn(extract('Who won the race in the city where the performer of Mingus Three is from?')['estimated_dependency_depth'],{3,4})
 def test_full_date_contract(self):self.assertEqual(answer_contract('When was the composer born?')['granularity'],'FULL_DATE')
 def test_water_body_contract(self):self.assertEqual(answer_contract('Into what does the river flow?')['type'],'WATER_BODY')
 def test_irrelevant_edge(self):
  req=extract('Where is the team based?')['requirements'];edge={'predicate':'release date','direction':'FORWARD','supporting_status':'RELATION_SUPPORTED'}
  self.assertFalse(align([edge],req)['complete'])
 def test_semantic_bind_not_surface_only(self):
  p=[{'object':'X','subject':'A','evidence_span':'A related X'},{'subject':'X','object':'Y','evidence_span':'X related Y'}]
  self.assertFalse(validate(p,{'assignments':[]})['semantic_supported'])
if __name__=='__main__':unittest.main()
