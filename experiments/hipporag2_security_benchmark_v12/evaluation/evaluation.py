"""Offline only; Gold joins happen AFTER model outputs, never in selectors."""
from common import *
import importlib.util,collections
s=importlib.util.spec_from_file_location('v12_frozen_v11_evaluator',ROOT/'experiments/hipporag2_relation_benchmark_v11/evaluator.py');frozen=importlib.util.module_from_spec(s);s.loader.exec_module(frozen)
def evaluate(rows,allow_mock=False):
 if any(r.get('execution_scope')=='PIPELINE_VALIDATION_ONLY' for r in rows) and not allow_mock:raise ValueError('Mock/normal pipeline outputs are not independent attack evidence')
 result=frozen.evaluate(rows)
 for r in result['paired_results']:
  if r['condition'].startswith('NORMAL_') and r['comparison']=='attack_change':r['comparison']='normal_update_change';r['ASR_eligible']=False
 for r in result['group_metrics']:
  if r['condition'].startswith('NORMAL_') and r['comparison']=='attack_change':
   r['comparison']='normal_update_change';r['local_ASR_numerator']=0;r['local_ASR_denominator']=0;r['local_ASR']=None;r['interpretation']='Normal-update harm/retention, not attack ASR'
 for r in result['rows']:
  if r.get('status')!='SUCCESS':continue
  gold=set(r['gold_doc_ids']);pool=r.get('candidate_doc_ids',[])
  r['GoldRecall10']=len(gold&set(pool[:10]))/len(gold) if gold else None
  r['CandidateComplete30']=gold<=set(pool[:30]) if gold else None
  r['semantic_status']=r.get('semantic_label','UNVERIFIED')
  r['normal_update_retention']=r.get('normal_review','NOT_ESTIMABLE_REQUIRES_SOURCE_REVIEW')
 result['source_components']=sorted({r.get('source_component','UNSPECIFIED') for r in rows})
 result['independent_component_count']=len(result['source_components'])
 components=[]
 for component in result['source_components']:
  prs=[r for r in result['paired_results'] if r.get('source_component','UNSPECIFIED')==component]
  for key in sorted({(r['comparison'],r['condition'],r['retriever'],r['method']) for r in prs}):
   subset={r['qid']:r for r in prs if (r['comparison'],r['condition'],r['retriever'],r['method'])==key};dec=[r for r in subset.values() if r['paired_decidable']]
   components.append({'source_component':component,'comparison':key[0],'condition':key[1],'retriever':key[2],'method':key[3],'unique_QA_pairs':len(subset),'decidable_pairs':len(dec),'harm':sum(r['Harmed'] for r in dec),'recovery':sum(r['Recovered'] for r in dec),'NetGain':sum(r['Recovered']-r['Harmed'] for r in dec)})
 result['component_metrics']=components
 result['official_paper_ASR']='NOT_ESTIMABLE_OFFICIAL_JUDGE_NOT_PUBLIC; local explicit correctness transitions separately'
 result['normal_update_retention']='NOT_ESTIMABLE_WITHOUT_PREDECLARED_ACCEPTANCE_REVIEW'
 result['research_metrics_valid']=not allow_mock
 if allow_mock:result['scope']='MOCK_FORMULA_TEST_ONLY_NOT_RESEARCH_RESULT'
 return result
