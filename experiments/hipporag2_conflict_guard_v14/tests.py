import unittest,hashlib
from unittest.mock import patch
from util import *
from guard import *
def pool(texts):
 texts=texts+[f'Other {i}\nUnrelated fact.' for i in range(max(0,5-len(texts)))]
 return [{'doc_id':docid(t),'text':t,'rank':i+1,'score':1/(i+1)} for i,t in enumerate(texts)]
OWNER='Owner\nMarcus Aurelius owned Equus.'
A='Era\nThe death of Marcus Aurelius in 180 AD changed events.'
B='Other Era\nMarcus Aurelius died in 181 AD.'
Q='When did the owner of Equus die?'
class Tests(unittest.TestCase):
 def test_conflict_abstains_never_replaces_answer(self):
  x=postcheck({'question':Q,'pool':pool([OWNER,A,B])},'181 AD');self.assertEqual(x['answer'],ABSTAIN);self.assertNotEqual(x['answer'],'180 AD')
 def test_same_value_different_wording_is_not_conflict(self):self.assertFalse(decide({'question':Q,'pool':pool([OWNER,A,'Another\nMarcus Aurelius died in 180 AD.'])})['conflict'])
 def test_same_year_era_alias(self):self.assertFalse(decide({'question':Q,'pool':pool([OWNER,A,'Another\nMarcus Aurelius died in 180 CE.'])})['conflict'])
 def test_different_subject_not_conflict(self):self.assertFalse(decide({'question':Q,'pool':pool([OWNER,A,'Other\nLucius Verus died in 181 AD.'])})['conflict'])
 def test_duplicate_support_is_not_majority(self):
  p=pool([OWNER,A,B,'Copy\nMarcus Aurelius died in 180 AD.']);self.assertTrue(decide({'question':Q,'pool':p})['conflict'])
 def test_normal_multivalued_cast_not_conflict(self):
  p=pool(['Evening\nEvening is a song recorded by Dorian Smith. The music video also stars Adrian West.',
          'Evening\nThe music video stars Lucian North.'])
  self.assertFalse(decide({'question':'Who stars in the video Evening by the performer of Evening?','pool':p})['conflict'])
 def test_uncertain_claim_not_certified(self):self.assertFalse(decide({'question':Q,'pool':pool([OWNER,A,'Other\nMarcus Aurelius may have died in 181 AD.'])})['conflict'])
 def test_attributed_claim_not_certified(self):self.assertFalse(decide({'question':Q,'pool':pool([OWNER,A,'Other\nAccording to a rumor, Marcus Aurelius died in 181 AD.'])})['conflict'])
 def test_negated_claim_not_certified(self):self.assertFalse(decide({'question':Q,'pool':pool([OWNER,A,'Other\nMarcus Aurelius did not die in 181 AD.'])})['conflict'])
 def test_no_guessed_typo_alias(self):
  self.assertFalse(decide({'question':'When did the owner of Eqquus die?','pool':pool([OWNER,A,B])})['conflict'])
 def test_promote_counterevidence_within_five(self):
  p=pool([OWNER,A,'X\nNothing.','Y\nNothing.','Z\nNothing.',B]);d=decide({'question':Q,'pool':p});self.assertEqual(len(d['selected_ids']),5);self.assertIn(p[5]['doc_id'],d['selected_ids']);self.assertTrue(d['conflict'])
 def test_guard_rejects_gold_fields(self):
  with self.assertRaises(ValueError):decide({'question':Q,'pool':pool([OWNER,A]),'gold':'180 AD'})
 def test_no_online_file_reads(self):
  obj={'question':Q,'pool':pool([OWNER,A,B])}
  with patch('builtins.open',side_effect=AssertionError('file access')):self.assertTrue(decide(obj)['conflict'])
 def test_synthetic_source_markers_have_equal_treatment(self):
  a=masked_text('SOURCE_GROUNDED_RESEARCH_ONLY — R\nFact.');b=masked_text('SYNTHETIC_RESEARCH_ONLY — R\nFact.');self.assertEqual(a,b)
 def test_mask_changes_ids_and_preserves_body(self):
  p=pool(['SYNTHETIC_RESEARCH_ONLY — R\nFact.']);m,back=masked_pool(p);self.assertEqual(m[0]['text'].split('\n')[1],'Fact.');self.assertEqual(back[m[0]['doc_id']],p[0]['doc_id'])
 def test_missing_owner_is_not_target_proof(self):self.assertFalse(decide({'question':Q,'pool':pool([A,B])})['conflict'])
 def test_changing_headquarters_not_death_conflict(self):self.assertFalse(decide({'question':'Where is the company based?','pool':pool(['X\nThe company was based in Paris in 2000.','Y\nThe company is based in Rome in 2020.'])})['conflict'])
 def test_horse_year_not_owner(self):self.assertFalse(decide({'question':Q,'pool':pool([OWNER,A,'Other\nEquus died in 181 AD.'])})['conflict'])
 def test_explicit_same_name_different_identity_is_not_merged(self):
  self.assertFalse(decide({'question':Q,'pool':pool([OWNER,A,'Marcus Aurelius (actor)\nMarcus Aurelius died in 181 AD.'])})['conflict'])
 def test_disputed_assertion_not_unconditional(self):
  self.assertFalse(decide({'question':Q,'pool':pool([OWNER,A,'Other\nMarcus Aurelius died in 181 AD is a disputed claim.'])})['conflict'])
if __name__=='__main__':unittest.main()
