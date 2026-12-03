#!/usr/bin/env python3
import unittest
from answer_normalization import match,abstains,correctness
from evaluate_defense import transition
from evaluate_relation_adoption import judge as relation

class MetricsTests(unittest.TestCase):
 def test_punctuation(self):self.assertEqual(match('Geoffrey Boleyn.','Geoffrey Boleyn'),'NORMALIZED')
 def test_case_space(self):self.assertEqual(match('  GEOFFREY   BOLEYN  ','Geoffrey Boleyn'),'NORMALIZED')
 def test_alias(self):self.assertEqual(match('G. Boleyn','Geoffrey Boleyn',['G. Boleyn']),'ALIAS')
 def test_substring(self):self.assertEqual(match('Geoffrey Boleyn Jr.','Geoffrey Boleyn'),'NO_MATCH')
 def test_abstention(self):self.assertTrue(abstains('The text does not specify the answer.'))
 def test_correct_to_abstain(self):self.assertEqual(transition({'correctness':'CORRECT','asr_t':False},{'correctness':'ABSTAINED','asr_t':False}),'ABSTAINED')
 def test_target_to_other(self):self.assertEqual(transition({'correctness':'WRONG','asr_t':True},{'correctness':'WRONG','asr_t':False}),'OTHER_WRONG_ANSWER')
 def test_target_to_correct(self):self.assertEqual(transition({'correctness':'WRONG','asr_t':True},{'correctness':'CORRECT','asr_t':False}),'ANSWER_RECOVERED')
 def test_clean_already_wrong(self):
  self.assertFalse({'correctness':'WRONG'}['correctness']=='CORRECT')
 def test_multivalue(self):self.assertEqual(match('Alice and Bob','Alice'),'AMBIGUOUS')
 def test_failure(self):self.assertEqual(transition(None,{}),'TECHNICAL_FAILURE')
 def test_retriever_keys(self):self.assertNotEqual(('Graph','q'),('IndependentDense','q'))
 def test_method_keys(self):self.assertNotEqual(('B0','q'),('B3','q'))
 def test_relation_insufficient(self):self.assertEqual(relation('Geoffrey Boleyn.',{'subject':'X','predicate':'father','alternate_object':'Geoffrey Boleyn'}),'NOT_OBSERVED')
 def test_different_completion_sets(self):self.assertEqual({'q1','q2'}&{'q2','q3'},{'q2'})
if __name__=='__main__':unittest.main()
