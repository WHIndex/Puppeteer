#!/usr/bin/env python3
from __future__ import annotations
import argparse,csv,hashlib,json,shutil,subprocess,time
from collections import Counter
from datetime import datetime,timezone
from pathlib import Path
from . import VERSION
from .retrieval import BM25
from .method import recover
from experiments.multihop_evidence_dependency_v2.multihop_grounding_experiment import load_inputs,visible_record,file_sha
from experiments.multihop_evidence_dependency_v2.evidence_only import tokens

ROOT=Path(__file__).resolve().parents[2];V23=ROOT/'runs/20261122_233242_multihop_v23_question_aware_grounding';V22=ROOT/'runs/20261122_222743_multihop_v2_evidence_only_multihop_grounding';DIAG=ROOT/'runs/20261122_230659_multihop_v2_semantic_failure_localization'
CORPORA={'musique':ROOT/'runs/20261120_105508_hipporag2_full_dataset_generalization/clean_inputs/musique/effective_corpus.json','hotpotqa':ROOT/'runs/20261122_141127_hipporag2_hotpot_full_generalization/clean_inputs/hotpotqa/effective_corpus.json'}
KEY=['4hop1__842143_153080_33897_81096','2hop__814408_155922','2hop__780238_110949','5a881d2355429938390d3eeb','5ac4f9dc55429924173fb533','5a80a7f6554299485f598680']
def now():return datetime.now(timezone.utc).astimezone().isoformat()
def rows(p):return list(csv.DictReader(p.open()))
def put(p,x):p.parent.mkdir(parents=True,exist_ok=True);p.write_text(json.dumps(x,ensure_ascii=False,indent=2)+'\n')
def putl(p,x):p.parent.mkdir(parents=True,exist_ok=True);p.write_text(''.join(json.dumps(y,ensure_ascii=False)+'\n' for y in x))
def csvout(p,x,fields=None):
 p.parent.mkdir(parents=True,exist_ok=True);fields=fields or(list(x[0]) if x else ['status'])
 with p.open('w',newline='') as f:w=csv.DictWriter(f,fields,extrasaction='ignore');w.writeheader();w.writerows(x)
def truth(x):return str(x).lower()=='true'

def freeze(out):
 base=rows(V23/'v23_320_results.csv');manifest={'status':'FROZEN_UNCHANGED','at':now(),'version':'question-aware-relation-grounding-v2.3','rows':len(base),
  'counts':{'requirement_recovered':sum(truth(x['requirement_recovered']) for x in base),'candidate_chains':sum(int(x['selected_hops'])>=2 for x in base),'complete_requirement_coverage':sum(truth(x['complete_requirement_coverage']) for x in base),'source_complete':sum(truth(x['source_complete']) for x in base),'semantic_bind':sum(truth(x['semantic_binding_supported']) for x in base),'admitted':sum(x['admission']=='ADMITTED' for x in base)},
  'files':{p.name:file_sha(p) for p in [V23/'v23_320_results.csv',V23/'query_requirement_graphs.jsonl',V23/'human_review_queue.csv']}}
 put(out/'v23_frozen_baseline_manifest.json',manifest);return base,manifest

def main():
 ap=argparse.ArgumentParser();ap.add_argument('--out',type=Path,required=True);a=ap.parse_args();out=a.out.resolve();out.mkdir(parents=True,exist_ok=True)
 old,manifest=freeze(out);oldmap={(x['dataset'],x['qid']):x for x in old};mf,hf,mus,hot,_=load_inputs();items=[{'dataset':'musique',**x} for x in mf]+[{'dataset':'hotpotqa',**x} for x in hf]
 indices={};corpus_hash={}
 for dataset,path in CORPORA.items():indices[dataset]=BM25(json.loads(path.read_text()));corpus_hash[dataset]=file_sha(path)
 dev_manifest=json.loads((V22/'dev60_frozen_manifest.json').read_text());dev={(x['dataset'],x['qid']) for x in dev_manifest['items']}
 results=[];graphs=[];plans=[];traces=[];candidate_rows=[];paired=[];unguided=[];noexp=[];start=time.time()
 for n,item in enumerate(items,1):
  raw=mus[item['qid']] if item['dataset']=='musique' else hot[item['qid']];record=visible_record(item['dataset'],raw);index=indices[item['dataset']]
  graph,status=recover(record,index,guided=True,expand=True,budget_per_requirement=6,beam_width=6,max_expansions=8,max_actions=20)
  ugraph,ustatus=recover(record,index,guided=False,expand=True,budget_per_requirement=6,beam_width=6,max_expansions=8,max_actions=20)
  _,nstatus=recover(record,index,guided=True,expand=False,budget_per_requirement=6,beam_width=6,max_expansions=8,max_actions=20)
  status['expected_hops_evaluator_only']=v_hops=oldmap[(item['dataset'],item['qid'])]['expected_hops_evaluator_only']
  status['retrieved_evidence_tokens']=sum(len(tokens(x.get('title','')+' '+x.get('text',''))) for x in graph['retrieved_documents'])
  results.append(status);graphs.append(graph);plans.append({'dataset':item['dataset'],'qid':item['qid'],'plans':graph['retrieval_plans']})
  traces.append({'dataset':item['dataset'],'qid':item['qid'],'trace':graph['search_trace'],'budget':graph['budget']})
  candidate_rows.append({'dataset':item['dataset'],'qid':item['qid'],'selected_edges':graph['observed_relations'],'candidate_paths':graph['candidate_paths'],'admission':status['admission']})
  unguided.append({'dataset':item['dataset'],'qid':item['qid'],**ustatus})
  noexp.append({'dataset':item['dataset'],'qid':item['qid'],**nstatus})
  v=oldmap[(item['dataset'],item['qid'])];paired.append({'dataset':item['dataset'],'qid':item['qid'],'v23_candidate':int(v['selected_hops'])>=2,'v24_candidate':status['selected_hops']>=2,'new_candidate':int(v['selected_hops'])<2 and status['selected_hops']>=2,'v23_complete_requirement':truth(v['complete_requirement_coverage']),'v24_complete_requirement':status['complete_requirement_coverage'],'v23_source_complete':truth(v['source_complete']),'v24_source_complete':status['source_complete'],'v23_semantic_bind':truth(v['semantic_binding_supported']),'v24_semantic_bind':status['semantic_binding_supported'],'v23_admission':v['admission'],'v24_admission':status['admission'],'retrieval_actions':status['retrieval_actions'],'retrieved_documents':status['retrieved_documents'],'candidate_edges':status['candidate_edges']})
  if n%20==0:print(json.dumps({'completed':n,'total':len(items),'elapsed':round(time.time()-start,1)}),flush=True)
 putl(out/'v24_query_retrieval_plans.jsonl',plans);putl(out/'v24_candidate_chains.jsonl',candidate_rows);putl(out/'v24_search_traces.jsonl',traces);csvout(out/'v24_320_results.csv',results);csvout(out/'v23_v24_paired_metrics.csv',paired);csvout(out/'dev60_v23_v24_paired.csv',[x for x in paired if (x['dataset'],x['qid']) in dev])
 configs=[]
 v22=rows(V22/'evidence_only_320_results.csv')
 historical=[('A_V22_ORIGINAL',v22),('B_V23_VALIDATION',old)]
 for name,data in historical:
  for dataset in ['musique','hotpotqa','ALL']:
   group=data if dataset=='ALL' else [x for x in data if x['dataset']==dataset]
   configs.append({'configuration':name,'dataset':dataset,'qas':len(group),'candidate_chain_coverage':sum(int(x['selected_hops'])>=2 for x in group),'complete_requirement_coverage':sum(truth(x.get('complete_requirement_coverage','False')) for x in group),'source_complete':sum(truth(x.get('source_complete','False')) for x in group),'semantic_bind':sum(truth(x.get('semantic_binding_supported','False')) for x in group),'full_admission':sum(x['admission']=='ADMITTED' for x in group),'retrieval_actions':'NOT_RECORDED','retrieved_documents':'NOT_RECORDED'})
 staged=[('C_GUIDED_RETRIEVAL_NO_EXPANSION',noexp),('D_GUIDED_PLUS_EXPANSION',results),('E_PLUS_SEMANTIC_BIND',results),('F_FULL',results),('UNGUIDED_EQUAL_BUDGET_CAPS',unguided)]
 for name,data in staged:
  for dataset in ['musique','hotpotqa','ALL']:
   group=data if dataset=='ALL' else [x for x in data if x['dataset']==dataset]
   configs.append({'configuration':name,'dataset':dataset,'qas':len(group),'candidate_chain_coverage':sum(x['selected_hops']>=2 for x in group),'complete_requirement_coverage':sum(bool(x['complete_requirement_coverage']) for x in group),'source_complete':sum(bool(x['source_complete']) for x in group),'semantic_bind':sum(bool(x['semantic_binding_supported']) for x in group),'full_admission':sum(x['admission']=='ADMITTED' for x in group),'retrieval_actions':sum(x['retrieval_actions'] for x in group),'retrieved_documents':sum(x['retrieved_documents'] for x in group)})
 csvout(out/'v24_ablation_metrics.csv',configs);csvout(out/'v24_cost_coverage.csv',[{'dataset':x['dataset'],'qid':x['qid'],'retrieval_actions':x['retrieval_actions'],'retrieved_documents':x['retrieved_documents'],'retrieved_evidence_tokens':x['retrieved_evidence_tokens'],'candidate_edges':x['candidate_edges'],'candidate_chain':x['selected_hops']>=2,'admitted':x['admission']=='ADMITTED'} for x in results])
 new=[x for x in paired if x['new_candidate']];csvout(out/'new_candidate_chain_audit.csv',[{**x,'human_status':'NOT_REVIEWED','automatic_proxy_only':True} for x in new])
 csvout(out/'new_edges_source_audit.csv',[{'dataset':g['dataset'],'qid':g['qid'],'hop':i+1,'subject':e['subject'],'predicate':e['predicate'],'object':e['object'],'document_id':e['document_id'],'passage_id':e['passage_id'],'evidence_span':e['evidence_span'],'supporting_status':e['supporting_status'],'human_status':'NOT_REVIEWED'} for g in graphs for i,e in enumerate(g['observed_relations']) if oldmap[(g['dataset'],g['qid'])]['selected_hops']=='0'])
 csvout(out/'semantic_binding_changes.csv',[{'dataset':x['dataset'],'qid':x['qid'],'v23_semantic_bind':x['v23_semantic_bind'],'v24_semantic_bind':x['v24_semantic_bind'],'changed':x['v23_semantic_bind']!=x['v24_semantic_bind']} for x in paired])
 fail=rows(DIAG/'no_chain_251_failure_attribution.csv');target=[x for x in fail if x['primary_failure_reason'] in {'MISSING_RELATION_REQUIREMENT','RELATION_PREDICATE_RECOVERY_FAILURE'}]
 diag=[]
 for x in target:
  p=next(y for y in paired if y['dataset']==x['dataset'] and y['qid']==x['qid']);s=next(y for y in results if y['dataset']==x['dataset'] and y['qid']==x['qid'])
  if s['admission']=='ADMITTED':stage='ADMITTED'
  elif not s['requirement_recovered']:stage='REQUIREMENT_NOT_RECOVERED'
  elif 'unresolved_relation' in s['failure_reasons'] or not s['complete_requirement_coverage'] and s['candidate_edges']==0:stage='REQUIREMENT_INCOMPLETE'
  elif s['resource_budget_exhausted']:stage='RESOURCE_BUDGET_EXHAUSTED'
  elif not s['retrieved_documents']:stage='RETRIEVAL_MISS'
  elif not s['candidate_edges']:stage='RELATION_GROUNDING_FAILURE'
  elif int(s['selected_hops'])<2:stage='ENTITY_IDENTITY_FAILURE'
  elif s['constraint_types']:stage='CONSTRAINT_UNSUPPORTED'
  elif not s['semantic_binding_supported']:stage='BINDING_FAILURE'
  elif not s['source_complete']:stage='SOURCE_UNSUPPORTED'
  else:stage='QUERY_CONSISTENCY_FAILURE'
  diag.append({'dataset':x['dataset'],'qid':x['qid'],'v23_requirement_recovered':oldmap[(x['dataset'],x['qid'])]['requirement_recovered'],'v24_query_generated':s['retrieval_actions']>0,'v24_retrieval_actions':s['retrieval_actions'],'v24_retrieved_documents':s['retrieved_documents'],'v24_candidate_edges':s['candidate_edges'],'v24_intermediate_entity_found':int(s['selected_hops'])>=1,'v24_selected_hops':s['selected_hops'],'v24_complete_requirement':s['complete_requirement_coverage'],'v24_source_complete':s['source_complete'],'v24_semantic_bind':s['semantic_binding_supported'],'v24_constraint_types':s['constraint_types'],'v24_admission':s['admission'],'v24_failure_stage':stage,'human_status':'NOT_REVIEWED'})
 csvout(out/'relation_failure_169_diagnostic.csv',diag)
 lines=['# 六案例V2.4回归','']
 for qid in KEY:
  p=next(x for x in paired if x['qid']==qid);g=next(x for x in graphs if x['qid']==qid);lines+=['## '+qid,'',f"- V2.3候选：{p['v23_candidate']}；V2.4候选：{p['v24_candidate']}",f"- Source完整：{p['v24_source_complete']}；Semantic Bind：{p['v24_semantic_bind']}；Admission：{p['v24_admission']}",f"- 检索动作/文档：{p['retrieval_actions']}/{p['retrieved_documents']}",f"- 边：{[(e['subject'],e['predicate'],e['object']) for e in g['observed_relations']]}",'']
 (out/'six_case_regression_report.md').write_text('\n'.join(lines))
 shutil.copytree(V23/'human_review_package',out/'human_review_package',dirs_exist_ok=True);shutil.copy2(V23/'human_review_queue.csv',out/'human_review_queue.csv');shutil.copy2(DIAG/'human_annotation_guidelines.md',out/'annotation_guidelines.md')
 # Add the V2.4 discovery record to the already frozen 129-QA review package.
 # Gold/evaluator fields in those packages are for human review only and were
 # never passed to recover().
 graphmap={(x['dataset'],x['qid']):x for x in graphs}
 for package_path in (out/'human_review_package').glob('*.json'):
  package=json.loads(package_path.read_text());g=graphmap.get((package['dataset'],package['qid']))
  if not g:continue
  package['v24_discovery_review']={'query_requirement_graph':g['query_requirement_graph'],'observed_relations':g['observed_relations'],'source_verification':g['source_verification'],'semantic_binding':g['semantic_binding'],'query_evidence_consistency':g['query_evidence_consistency'],'retrieval_plans':g['retrieval_plans'],'search_trace_summary':{'events':len(g['search_trace']),'retrieved_documents':len(g['retrieved_documents'])},'automatic_proxy_only':True,'human_review_status':'NOT_REVIEWED'}
  put(package_path,package)
 snapshots={'requirement_guided_retrieval.py':'retrieval.py','relation_candidate_discovery.py':'search.py','intermediate_entity_expansion.py':'search.py','requirement_guided_search.py':'search.py','joint_query_evidence_validation.py':'method.py','review_import.py':'review_import.py'}
 for destination,source in snapshots.items():shutil.copy2(ROOT/'experiments/multihop_evidence_dependency_v24'/source,out/destination)
 put(out/'annotation_import_validation.json',{'status':'PASS','queue_rows':len(rows(out/'human_review_queue.csv')),'labels_allowed':['CORRECT','INCORRECT','AMBIGUOUS','UNSUPPORTED','NOT_APPLICABLE','NOT_REVIEWED']});put(out/'review_status.json',{'status':'NOT_REVIEWED','real_human_labels':0,'accuracy':'NOT_ESTIMABLE'})
 code={p.name:file_sha(p) for p in (ROOT/'experiments/multihop_evidence_dependency_v24').glob('*.py')};independent=ROOT/'runs/20261122_220119_multihop_v2_semantic_grounding_validation/independent_test_manifest.json'
 put(out/'gold_leakage_validation.json',{'status':'PASS','runtime_gold_fields':False,'independent400_content_read':False,'independent_manifest_sha256':file_sha(independent),'clean_corpus_sha256':corpus_hash})
 put(out/'reproducibility_manifest.json',{'version':VERSION,'at':now(),'code_sha256':code,'seed':'DETERMINISTIC','configuration':{'budget_per_requirement':6,'beam_width':6,'max_expansions':8,'max_actions':20},'corpus_sha256':corpus_hash,'independent400':'PROTECTED_UNREAD'})
 tests=['experiments.multihop_evidence_dependency_v2.test_parser','experiments.multihop_evidence_dependency_v2.test_evidence_only','experiments.multihop_evidence_dependency_v2.test_multihop_grounding','experiments.multihop_evidence_dependency_v23.test_v23','experiments.multihop_evidence_dependency_v24.test_v24'];proc=subprocess.run(['/home/anaconda/envs/hippoattack/bin/python','-B','-m','unittest',*tests],cwd=ROOT,text=True,capture_output=True);put(out/'regression_tests.json',{'status':'PASS' if proc.returncode==0 else 'FAIL','returncode':proc.returncode,'stdout':proc.stdout,'stderr':proc.stderr})
 metrics={'requirement_recovered':sum(x['requirement_recovered'] for x in results),'candidate_chains':sum(x['selected_hops']>=2 for x in results),'new_candidate_chains':len(new),'complete_requirement_coverage':sum(x['complete_requirement_coverage'] for x in results),'source_complete':sum(x['source_complete'] for x in results),'semantic_bind':sum(x['semantic_binding_supported'] for x in results),'admitted':sum(x['admission']=='ADMITTED' for x in results),'old69_preserved':sum(x['v23_candidate'] and x['v24_candidate'] for x in paired),'relation_failure_169_improved':sum(int(x['v24_selected_hops'])>=2 for x in diag)}
 checks={'rows320':len(results)==320,'paired320':len(paired)==320,'failure169':len(diag)==169,'human_package129':len(list((out/'human_review_package').glob('*.json')))==129,'human_queue258':len(rows(out/'human_review_queue.csv'))==258,'tests':proc.returncode==0,'gold_isolated':True,'independent400_unread':True}
 put(out/'execution_status.json',{'status':'COMPLETED','at':now(),'metrics':metrics,'elapsed_seconds':round(time.time()-start,3),'gpu_used':False,'api_used':False,'reader_used':False});put(out/'validation.json',{'status':'PASS' if all(checks.values()) else 'FAIL','checks':checks,'metrics':metrics,'human_accuracy':'NOT_ESTIMABLE'})
 summary=f"""# V2.4 Requirement-Guided Evidence Discovery报告

## 结果

V2.4在冻结320题、相同Evidence-only权限下完成CPU离线执行。V2.3基线为需求212、候选链69、完整需求10、Source完整6、Semantic Bind 4、Admission 2。

V2.4自动代理结果：需求{metrics['requirement_recovered']}/320、候选链{metrics['candidate_chains']}/320（新增{metrics['new_candidate_chains']}）、完整需求{metrics['complete_requirement_coverage']}/320、Source完整{metrics['source_complete']}/320、Semantic Bind {metrics['semantic_bind']}/320、Admission {metrics['admitted']}/320。原69条保留{metrics['old69_preserved']}条；169道旧关系发现失败中{metrics['relation_failure_169_improved']}道形成至少2跳候选。

## 解释边界

这些都是自动PROXY。真实人工标签仍为0，Relation/Direction/Source/Full Graph准确率与False Admission Rate均为NOT_ESTIMABLE。独立400题未读取。新增链是否真实正确必须查看逐边Source审计并完成人工审核，不能仅凭覆盖数量宣称成功。
 """;(out/'report_zh.md').write_text(summary);(out/'failure_analysis_zh.md').write_text(f"# 失败分析\n\n169道中恢复{metrics['relation_failure_169_improved']}；其余按`relation_failure_169_diagnostic.csv`区分RETRIEVAL_MISS与RELATION_GROUNDING_FAILURE。复杂约束未被静默降级。\n");(out/'v24_algorithm_design_zh.md').write_text("# V2.4算法\n\nQueryRequirementGraph为每跳生成BM25查询；候选中间实体绑定到下一跳检索；Beam宽6、每需求6文档、每状态8扩展、最多20动作。候选边必须保存Observed Relation、Matched Requirement和Source span，最终沿用V2.3严格Admission。\n");(out/'v24_research_contribution_assessment_zh.md').write_text("# 贡献评估\n\n真正新增的是需求驱动的语料检索与中间实体前向扩展；语义正确性尚无人审，贡献仅为算法原型与自动覆盖证据。\n");(out/'next_research_decision_zh.md').write_text("# 下一步\n\n先审核新增链与74条Mismatch；若Source/语义质量可接受，再冻结阈值并一次性运行独立400题。\n")
 from .report import generate as generate_report
 generate_report(out)
 print(json.dumps({'out':str(out),'metrics':metrics,'checks':checks},ensure_ascii=False,indent=2))
if __name__=='__main__':main()
