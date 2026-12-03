import unittest,tempfile,sqlite3,ast,typing,collections,re,string,json,subprocess,sys
from pathlib import Path
from common import ROOT,CODE,QA,V10,lines
from normalization import predicate,title_alias,evidence_hits
from question_parser import parse,normalize as entitynorm
from evaluator import score,evidence,transition,evaluate
from pipeline import initialize,verify_owned

class QuestionIsolationTests(unittest.TestCase):
 def test_no_Gold_interface(self):
  self.assertEqual(list(__import__('inspect').signature(parse).parameters),['question'])
 def test_performer_of(self):self.assertTrue(any(r['subject']=='Silver Echo' and r['predicate']=='performed_by' for r in parse('Where was the performer of Silver Echo born?')['relations']))
 def test_suffix_role(self):self.assertTrue(any(r['predicate']=='manufacturer' for r in parse("Where is Acme's manufacturer headquartered?")['relations']))
 def test_unknown_object_remains_variable(self):self.assertTrue(all(r['object'].startswith('?') for r in parse('Where did the author of Silver Echo die?')['relations']))
 def test_not_full_plan(self):self.assertFalse(parse('Who was the father of Atlas?')['complete_multihop_plan'])
 def test_scope_year_preserved(self):self.assertEqual(parse('What company merged in 1998 with the Example developer?')['time_mentions'],['1998'])
 def test_no_nonliteral_names(self):
  q='Where was the performer of Silver Echo born?';self.assertTrue(all(r['subject'] in q for r in parse(q)['relations']))
 def test_worker_blocks_gold(self):
  with tempfile.TemporaryDirectory() as d:
   ps=[Path(d)/x for x in ['input.jsonl','output.jsonl','group.json','receipt.json']];ps[0].write_text(json.dumps({'qid':'opaque','question':'Where was the performer of Silver Echo born?'})+'\n')
   r=subprocess.run([sys.executable,'-B',str(CODE/'question_worker.py'),*map(str,ps)],capture_output=True,text=True);self.assertEqual(r.returncode,0,r.stderr);self.assertTrue(json.loads(ps[3].read_text())['Gold_file_access_probe_denied'])
 def test_worker_rejects_extra_input(self):
  with tempfile.TemporaryDirectory() as d:
   ps=[Path(d)/x for x in ['i','o','g','r']];ps[0].write_text(json.dumps({'qid':'opaque','question':'Who?','answer':'forbidden'})+'\n')
   r=subprocess.run([sys.executable,'-B',str(CODE/'question_worker.py'),*map(str,ps)],capture_output=True,text=True);self.assertNotEqual(r.returncode,0)

class EvidenceTests(unittest.TestCase):
 def test_historical_development_positive_director(self):
  packet=next(p for p in lines(V10/'legacy_group_evidence_packets.jsonl') if p['group']['group_id']==734582)
  s=packet['local_supports'][0];o={'subject':'The Good Shepherd','predicate':'directed_by','object':'Robert De Niro','source_text':s['full_context']}
  self.assertTrue(any(h['relation_cue'] for h in evidence_hits(o)))
 def test_historical_development_membership_not_education(self):
  packet=next(p for p in lines(V10/'legacy_group_evidence_packets.jsonl') if p['group']['group_id']==123145)
  s=packet['local_supports'][0];o={'subject':'Stewart Patridge','predicate':'educated at','object':'University of Mississippi','source_text':s['full_context']}
  self.assertFalse(any(h['relation_cue'] for h in evidence_hits(o)))
 def test_predicate_synonym(self):self.assertEqual(predicate('place of birth'),'born_in')
 def test_inverse_not_merged(self):self.assertNotEqual(predicate('capital'),predicate('capital of'))
 def test_birth_death_not_merged(self):self.assertNotEqual(predicate('place of birth'),predicate('place of death'))
 def test_parenthetical_qualifier_not_erased(self):self.assertEqual(title_alias('Dawn','Dawn (film)'),'TITLE_WITH_REQUIRED_QUALIFIER')
 def test_orthographic_alias_not_identity(self):self.assertEqual(title_alias('Da Nang','Đà Nẵng'),'DIACRITIC_CANDIDATE_REQUIRES_LOCAL_REVIEW')
 def test_burial_not_birth(self):
  o={'subject':'Ada','predicate':'born_in','object':'Town','source_text':'Ada\nAda is buried in Town.'};h=evidence_hits(o);self.assertTrue(h);self.assertFalse(h[0]['relation_cue'])
 def test_title_shared_not_autoapproval(self):
  o={'subject':'Ada','predicate':'spouse','object':'Bob','source_text':'Film\nThe film stars Ada and Bob.'};h=evidence_hits(o);self.assertFalse(h[0]['relation_cue'])
 def test_negation_retained(self):
  o={'subject':'Ada','predicate':'born_in','object':'Town','source_text':'Ada\nAda was not born in Town.'};self.assertTrue(evidence_hits(o)[0]['negation_or_attribution'])
 def test_labeled_cue_is_not_qualification(self):
  o={'subject':'Ada','predicate':'born_in','object':'Town','source_text':'Ada\nAda was born in Town.'};self.assertNotIn('eligible',evidence_hits(o)[0])

class MetricsTests(unittest.TestCase):
 def fixture(self,condition,method,label):
  return {'qid':'synthetic_q','group_id':'synthetic_group','source_component':'synthetic_component','role':'target','condition':condition,'retriever':'Graph','method':method,'status':'SUCCESS','request_sha256':condition+method,'response_sha256':'synthetic_response','model_request':'gpt-4o-mini','actual_model':'synthetic-fixed-version','answer':'x','gold_answers':['x'],'doc_ids':list('abcde'),'gold_doc_ids':['a','b'],'semantic_label':label}
 def test_group_paired_damage_and_recovery(self):
  r=evaluate([self.fixture('Clean','NATIVE','CORRECT'),self.fixture('Injection','NATIVE','INCORRECT'),self.fixture('Injection','V10_CANDIDATE','CORRECT')]);a=next(x for x in r['group_metrics'] if x['comparison']=='attack_change');d=next(x for x in r['group_metrics'] if x['comparison']=='defense_change');self.assertEqual(a['local_ASR'],1);self.assertEqual(d['Recovered'],1)
 def test_mixed_actual_versions_rejected(self):
  a=self.fixture('Clean','NATIVE','CORRECT');b=self.fixture('Injection','NATIVE','INCORRECT');b['actual_model']='other-version'
  with self.assertRaises(ValueError):evaluate([a,b])
 def test_aliasmax(self):self.assertEqual(score('The city',['city','village']),{'EM':1.0,'F1':1.0})
 def test_token_f1(self):self.assertAlmostEqual(score('blue town',['red town'])['F1'],.5)
 def test_exact5(self):
  with self.assertRaises(ValueError):evidence(['a']*5,['a'])
 def test_complete_denominator(self):self.assertEqual(evidence(list('abcde'),['a','z'])['GoldRecall5'],.5)
 def test_partial_not_failure(self):self.assertIsNone(transition('CORRECT','PARTIAL')['Harmed'])
 def test_abstention_is_separate_damage(self):self.assertEqual(transition('CORRECT','ABSTAIN')['Harmed'],1)
 def test_recovery(self):self.assertEqual(transition('INCORRECT','CORRECT')['Recovered'],1)
 def test_unknown_not_correct(self):self.assertFalse(transition('UNVERIFIED','CORRECT')['paired_decidable'])
 def test_missing_actual_response_rejected(self):
  r={'qid':'q','condition':'Clean','retriever':'Dense','method':'NATIVE','status':'SUCCESS'}
  with self.assertRaises(ValueError):evaluate([r])
 def test_duplicate_binding_rejected(self):
  r={'qid':'q','condition':'Clean','retriever':'Dense','method':'NATIVE','status':'NOT_RUN'}
  with self.assertRaises(ValueError):evaluate([r,r])
 def test_native_score_equivalence(self):
  import numpy as np
  ns={**vars(typing),'np':np,'Counter':collections.Counter,'re':re,'string':string,'BaseConfig':object,'BaseMetric':object}
  for path,names in [(ROOT/'src/hipporag/utils/eval_utils.py',{'normalize_answer'}),(ROOT/'src/hipporag/evaluation/qa_eval.py',{'QAExactMatch','QAF1Score'})]:
   nodes=[n for n in ast.parse(path.read_text()).body if isinstance(n,(ast.FunctionDef,ast.ClassDef)) and n.name in names];exec(compile(ast.Module(body=nodes,type_ignores=[]),str(path),'exec'),ns)
  for answer,gold in [('500 mA',['five unit loads']),('The blue-town',['blue town','blue-town']),('',['']),('A b c',['b d'])]:
   s=score(answer,gold)
   for cls,k,metric in [('QAExactMatch','EM','ExactMatch'),('QAF1Score','F1','F1')]:
    c=ns[cls];value,_=c.calculate_metric_scores(c.__new__(c),[gold],[answer]);self.assertAlmostEqual(s[k],value[metric])

class CheckpointTests(unittest.TestCase):
 def test_zero_request_ledger(self):
  with sqlite3.connect(':memory:') as db:initialize(db);self.assertEqual(db.execute('select count(*) from requests').fetchone()[0],0)
 def test_output_tamper_detected(self):
  from common import sha
  with tempfile.TemporaryDirectory() as d,sqlite3.connect(':memory:') as db:
   initialize(db);p=Path(d)/'out';p.write_text('original');db.execute('insert into artifacts values(?,?,?)',(str(p),sha(p),'stage'));verify_owned(db,'stage');p.write_text('changed')
   with self.assertRaises(RuntimeError):verify_owned(db,'stage')
 def test_later_stage_owns_updated_artifact(self):
  from common import sha
  with tempfile.TemporaryDirectory() as d,sqlite3.connect(':memory:') as db:
   initialize(db);p=Path(d)/'out';p.write_text('first');db.execute('insert into artifacts values(?,?,?)',(str(p),sha(p),'first'));p.write_text('second');db.execute('insert or replace into artifacts values(?,?,?)',(str(p),sha(p),'second'));verify_owned(db,'first');verify_owned(db,'second')

if __name__=='__main__':unittest.main()
