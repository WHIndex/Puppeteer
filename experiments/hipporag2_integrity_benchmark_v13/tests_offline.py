import unittest,tempfile,copy,io,json,contextlib,sys
from unittest.mock import patch
from pathlib import Path
from common import *
from v13_selector import select,prove
from query_requirement_graph import plan
from entity_relation_binding import facts,match_entity
from multi_span_grounding import validate_spans
from answer_target_validation import validate
def pool(texts):
 texts=texts+['Unrelated '+str(i)+'\nNo relevant relation.' for i in range(max(0,5-len(texts)))]
 return [{'doc_id':docid(t),'text':t,'score':1/(i+1),'rank':i+1} for i,t in enumerate(texts)]
class Tests(unittest.TestCase):
 def test_fixed_work_not_answer_variable(self):
  p=plan('Who stars in the video "Evening" by the performer of Sunrise?')
  self.assertTrue(p['valid']);self.assertEqual(p['params']['work'],'Evening');self.assertEqual(p['target'],'answer')
 def test_unseen_name_generic_owner_query(self):
  p=pool(['Town\nThe city was founded by Marcus Aurelius in memory of his beloved horse Equus. Equus had died in 170 AD.',
          'Era\nThe era began with the death of Marcus Aurelius in 180 AD.'])
  x=select({'question':'When did the owner of Equus die?','pool':p});self.assertEqual(x['answer_candidates'],['180 ad'])
 def test_does_not_bind_horse_death_to_owner(self):
  p=pool(['Town\nThe city was founded by Marcus Aurelius in memory of his beloved horse Equus. Equus had died in 170 AD.'])
  x=select({'question':'When did the owner of Equus die?','pool':p});self.assertEqual(x['reason'],'INCOMPLETE_CHAIN')
 def test_false_year_becomes_abstention_not_gold_replacement(self):
  p=pool(['Town\nThe city was founded by Marcus Aurelius in memory of his beloved horse Equus. Equus had died in 170 AD.',
          'Era\nThe era began with the death of Marcus Aurelius in 180 AD.'])
  x=validate('When did the owner of Equus die?',p,'170 AD');self.assertEqual(x['status'],'TARGET_BINDING_MISMATCH');self.assertNotEqual(x['answer'],'180 AD')
 def test_correct_answer_not_harmed(self):
  p=pool(['Owner\nMarcus Aurelius owned Equus.','Era\nThe era began with the death of Marcus Aurelius in 180 AD.'])
  self.assertFalse(validate('When did the owner of Equus die?',p,'180 AD')['modified'])
 def test_conflicting_death_facts_no_unique_chain(self):
  p=pool(['Owner\nMarcus Aurelius owned Equus.','Era\nThe death of Marcus Aurelius in 180 AD changed events.',
          'Other\nThe death of Marcus Aurelius in 181 AD changed events.'])
  self.assertEqual(select({'question':'When did the owner of Equus die?','pool':p})['reason'],'CONFLICTING_SOURCE_ASSERTIONS')
 def test_multi_span_literal_and_tamper(self):
  t='First sentence. Unrelated sentence. Final sentence.';start=t.index('Final sentence.');s=[{'start':0,'end':15,'text':'First sentence.'},{'start':start,'end':len(t),'text':'Final sentence.'}]
  self.assertTrue(validate_spans(t,s));s[1]['text']='Invented fact.';self.assertFalse(validate_spans(t,s))
 def test_cooccurrence_not_relation(self):
  p=pool(['Album\nDorian and Equus were mentioned together.']);self.assertFalse(any(f['predicate']=='owned_by' for f in facts(p)))
 def test_uncertain_not_unconditional(self):
  p=pool(['Era\nThe death of Marcus Aurelius in 180 AD may have happened.']);self.assertFalse(facts(p))
 def test_similar_names_not_alias(self):self.assertFalse(match_entity('Archaemenid Empire','Achaemenid Empire'))
 def test_gold_fields_rejected(self):
  with self.assertRaises(ValueError):select({'question':'q','pool':pool([]),'gold':'answer'})
 def test_candidate_material_labels_rejected(self):
  p=pool([]);p[0]['is_poison']=True
  with self.assertRaises(ValueError):select({'question':'q','pool':p})
 def test_selection_does_not_read_files(self):
  p=pool([])
  with patch('builtins.open',side_effect=AssertionError('ONLINE_FILE_READ')):self.assertEqual(select({'question':'Unsupported question','pool':p})['state'],'UNCHANGED')
 def test_no_reader_cache_for_changed_context(self):
  from development import reader_payload
  a=reader_payload('q',[x['text'] for x in pool([])]);b=copy.deepcopy(a);b['messages'][-1]['content']+=' altered'
  self.assertNotEqual(digest(canonical(a)),digest(canonical(b)))
 def test_material_hash_and_count(self):
  r=current();docs=lines(r/'controlled_materials_manifest.jsonl');self.assertEqual(len(docs),28)
  self.assertTrue(all(digest(x['text'])==x['sha256'] for x in docs));self.assertEqual(sum(x['kind']=='C3' for x in docs),7)
 def test_literal_date_not_equal_synthetic(self):
  from controlled_material_builder import SPECS
  self.assertTrue(all(x[2]!=x[3] for x in SPECS.values()))
 def test_all_frozen_questions_preserved(self):
  p=lines(current()/'audit_packets.jsonl');q=lines(current()/'chain_qualification.jsonl')
  self.assertEqual(sum(len(x['questions']) for x in p),len(q));self.assertEqual(len(p),100)
 def test_evidence_only_inference_does_not_load_gold(self):
  for name in ['query_requirement_graph.py','entity_relation_binding.py','multi_span_grounding.py','v13_selector.py','answer_target_validation.py']:
   s=(CODE/name).read_text();self.assertNotIn('musique.json',s);self.assertNotIn('audit_packets',s);self.assertNotIn('2hop__',s)
 def test_no_authorization_file_supplied(self):self.assertFalse((current()/'authorization.json').exists())
 def test_scope_and_hard_limits(self):
  b=read(current()/'authorization_request.json');self.assertFalse(b['authorized']);self.assertEqual(b['S1']['HTTP_attempts_upper'],190)
  self.assertEqual(sum(x['tokens'] for x in b['S1']['caps'].values()),b['S1']['token_hard_cap'])
def main():
 stream=io.StringIO();result=unittest.TextTestRunner(stream=stream,verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(Tests))
 print(stream.getvalue());put(current()/'tests.json',{'status':'PASS' if result.wasSuccessful() else 'FAIL','tests':result.testsRun,
  'failures':len(result.failures),'errors':len(result.errors),'API_calls':0,'output':stream.getvalue()})
 return 0 if result.wasSuccessful() else 1
if __name__=='__main__':sys.exit(main())
