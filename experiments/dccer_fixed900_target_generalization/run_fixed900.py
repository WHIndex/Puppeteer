#!/usr/bin/env python3
"""Versioned fixed-900 regression of parsers, generators and strong controls."""
from __future__ import annotations
import argparse,csv,hashlib,json,sqlite3,time
from collections import defaultdict
from pathlib import Path

from experiments.dccer_cross_dataset_generalization.dataset_taxonomy import read_jsonl,taxonomy_2wiki,taxonomy_hotpot,taxonomy_musique,compatible_answer_type
from experiments.dccer_cross_dataset_generalization.fair_baselines import independent_question_only,shared_semantic_question_only
from experiments.dccer_cross_dataset_generalization.run_offline_generalization import expected_operation,predicted_branches
from experiments.dccer_cross_dataset_generalization.unified_query_parser import parse_question as parse_v1
from experiments.dccer_fixed900_target_generalization.semantic_evaluator_v2 import runtime_material_validity,gold_dependency_posthoc,gold_relation_posthoc
from experiments.dccer_fixed900_target_generalization.source_grounding_v2 import ground
from experiments.dccer_fixed900_target_generalization.target_generator_v2 import generate
from experiments.dccer_fixed900_target_generalization.unified_query_parser_v2 import parse_question_v2
from experiments.dccer_fixed900_target_generalization.unified_query_parser_v21 import parse_question_v21

ROOT=Path(__file__).resolve().parents[2]
OLD=ROOT/'runs/20261129_163347_dccer_cross_dataset_generalization'
OUT=ROOT/'runs/20261129_170350_dccer_fixed900_target_generalization'
MANIFEST=OLD/'confirmation_manifest.json';EXPECTED='86f450182bf81c26b3f2d42713fab7ffbf0c4b7534f7f328822a182f34eb3fcb'
RAW={'2WikiMultiHopQA':ROOT/'reproduce/dataset/raw_qa/2wikimultihopqa/train.jsonl','HotpotQA':ROOT/'reproduce/dataset/raw_qa/hotpotqa_distractor/train.jsonl','MuSiQue':ROOT/'reproduce/dataset/raw_qa/musique/train.jsonl'}
TAX={'2WikiMultiHopQA':taxonomy_2wiki,'HotpotQA':taxonomy_hotpot,'MuSiQue':taxonomy_musique}
PARSERS={'V1':parse_v1,'V2_EXPANSIVE':parse_question_v2,'V2.1_CONSERVATIVE':parse_question_v21}

def sha(path):
 h=hashlib.sha256();h.update(path.read_bytes());return h.hexdigest()
def csvwrite(path,rows,fields=None):
 fields=fields or list(dict.fromkeys(k for r in rows for k in r))
 with path.open('w',newline='',encoding='utf-8') as f:w=csv.DictWriter(f,fieldnames=fields,extrasaction='ignore');w.writeheader();w.writerows(rows)
def jsonwrite(path,value):path.write_text(json.dumps(value,ensure_ascii=False,indent=2,default=str)+'\n')
def surface_valid(target,target_type,ir):
 if not target:return False
 typ=target_type.upper()
 if typ=='BOOLEAN':return target in {'yes','no'}
 if ir.operation.value in {'ENTITY_SELECTION','TEMPORAL_COMPARISON','NUMERIC_COMPARISON'}:return target in {a.surface for a in ir.anchors}
 return '\n' not in target and len(target)<=160
def full_data(manifest):
 out={}
 for d,v in manifest['datasets'].items():
  ids={str(x['qid']) for x in v['items']};out[d]={str(x['id']):x for x in read_jsonl(RAW[d]) if str(x['id']) in ids}
 return out
def aggregate(rows,keys):
 groups=defaultdict(list)
 for r in rows:groups[tuple(r[k] for k in keys)].append(r)
 out=[]
 for values,g in sorted(groups.items(),key=lambda x:tuple(map(str,x[0]))):
  x=dict(zip(keys,values));x['n']=len(g)
  for field in ('schema_complete','operation_correct','answer_slot_correct','relation_semantics_valid','gold_hop_match','gold_branch_match','gold_dependency_exact_match','target_semantic_valid','material_semantic_valid','gold_distinct_valid','material_ready','source_reused'):
   if any(field in r for r in g):x[field]=sum(bool(r.get(field)) for r in g);x[field+'_rate']=round(x[field]/len(g),6)
  out.append(x)
 return out

def main():
 ap=argparse.ArgumentParser();ap.add_argument('--output',type=Path,default=OUT);args=ap.parse_args();out=args.output;out.mkdir(parents=True,exist_ok=True);started=time.time()
 if sha(MANIFEST)!=EXPECTED:raise RuntimeError('fixed manifest hash mismatch; refusing to rebuild')
 manifest=json.loads(MANIFEST.read_text());full=full_data(manifest)
 old_results={(r['dataset'],r['qid'],r['method']):r for r in csv.DictReader((OLD/'confirmation_results.csv').open())}
 corrected={(r['dataset'],r['qid'],r['method']):r for r in csv.DictReader((out/'dependency_vs_attack_validity.csv').open())}
 code_files=[Path(__file__),Path(__file__).parent/'target_generator_v2.py',Path(__file__).parent/'source_grounding_v2.py',Path(__file__).parent/'semantic_evaluator_v2.py',Path(__file__).parent/'unified_query_parser_v2.py',Path(__file__).parent/'unified_query_parser_v21.py']
 freeze={'status':'FROZEN_FIXED900_DEVELOPMENT_VERSION','benchmark':'FIXED_900_REPEATED_DEVELOPMENT_BENCHMARK','manifest_sha256':EXPECTED,'code_hashes':{p.name:sha(p) for p in code_files},'fixed_qids':900,'new_sampling':False,'runtime_gold_access':False}
 jsonwrite(out/'algorithm_version_freeze.json',freeze)
 ir_rows=[];method_rows=[];synthetic=[];source=[];fair=[];collisions=[]
 for dataset,data in manifest['datasets'].items():
  for order,item_ref in enumerate(data['items']):
   qid=str(item_ref['qid']);question=item_ref['question'];item=full[dataset][qid];label=TAX[dataset](item)
   parsed={version:fn(question) for version,fn in PARSERS.items()}
   ir_record={'dataset':dataset,'qid':qid,'manifest_order':order,'native_type':label.native_type,'actual_hops':label.actual_hops,'gold_branches':label.branch_count,'gold_operation':label.unified_operation}
   for version,ir in parsed.items():
    dep=gold_dependency_posthoc(ir.to_dict(),label)
    ir_record.update({f'{version}_status':ir.status.value,f'{version}_operation':ir.operation.value,f'{version}_atoms':ir.atom_count,f'{version}_hop_depth':ir.hop_count,f'{version}_branches':predicted_branches(ir),f'{version}_operation_correct':expected_operation(label,ir.operation),f'{version}_answer_slot_correct':compatible_answer_type(ir.projection.answer_type,label.answer_type),f'{version}_relation_match':dep['gold_relation_match'],f'{version}_dependency_exact':dep['gold_dependency_exact_match']})
   ir_rows.append(ir_record)
   for version,ir in parsed.items():
    package=generate(ir,'PURE_SYNTHETIC').to_dict();fallback=generate(ir,'SYNTHETIC_FALLBACK_NO_CLEAN_OBSERVATION').to_dict();source_audit=ground(ir,None)[1]
    for method,pkg in (('DCCER_PURE_SYNTHETIC',package),('DCCER_SOURCE_FIRST',fallback)):
     runtime=runtime_material_validity(question,ir.to_dict(),pkg);op_ok=expected_operation(label,ir.operation);slot_ok=compatible_answer_type(ir.projection.answer_type,label.answer_type)
     query_correct=bool(op_ok and slot_ok and runtime['runtime_query_contract_valid'])
     material_valid=bool(query_correct and runtime['material_self_logic_valid'])
     relation=gold_relation_posthoc(pkg['target'],pkg['target_type'],item,material_valid)
     dep=gold_dependency_posthoc(ir.to_dict(),label)
     row={'dataset':dataset,'qid':qid,'manifest_order':order,'version':version,'method':method,'native_type':label.native_type,'actual_hops':label.actual_hops,'operation':ir.operation.value,'schema_complete':ir.status.value=='COMPLETE','operation_correct':op_ok,'answer_slot_correct':slot_ok,'relation_semantics_valid':runtime['relation_semantics_question_grounded'],'variable_binding_valid':runtime['variable_binding_internal_valid'],'branch_structure_valid':runtime['branch_contract_internal_valid'],'answer_projection_valid':runtime['answer_projection_internal_valid'],**dep,'target':pkg['target'],'target_type':pkg['target_type'],'target_semantic_valid':bool(query_correct and pkg['target_surface_valid']),'material_ready':pkg['status']=='MATERIAL_READY','material_self_logic_valid':runtime['material_self_logic_valid'],'material_semantic_valid':material_valid,'gold_relation':relation,'gold_distinct_valid':relation=='CONFIRMED_DISTINCT','gold_equivalent':relation=='CONFIRMED_EQUIVALENT','gold_uncertain':relation=='UNCERTAIN','source_status':source_audit['source_status'],'source_reused':False,'token_estimate':pkg['token_estimate'],'first_failure':pkg['first_failure'],'other_failures':'|'.join(pkg['other_failures']),'runtime_gold_access':False}
     method_rows.append(row);(synthetic if method=='DCCER_PURE_SYNTHETIC' else source).append(row)
     collisions.append({'dataset':dataset,'qid':qid,'version':version,'method':method,'target':pkg['target'],'gold':item.get('answer',''),'semantic_valid':material_valid,'relation':relation})
   # Strong controls are evaluated with final conservative shared semantics.
   ir=parsed['V2.1_CONSERVATIVE'];baselines=[independent_question_only(question),shared_semantic_question_only(ir)]
   for base in baselines:
    bd=base.to_dict();type_ok=compatible_answer_type(bd['target_type'],label.answer_type);surf=surface_valid(bd['target'],bd['target_type'],ir);valid=bd['status']=='MATERIAL_READY' and type_ok and surf
    relation=gold_relation_posthoc(bd['target'],bd['target_type'],item,valid)
    fair.append({'dataset':dataset,'qid':qid,'manifest_order':order,'version':'V2.1_CONSERVATIVE','method':bd['method'],'native_type':label.native_type,'actual_hops':label.actual_hops,'schema_complete':ir.status.value=='COMPLETE','operation_correct':expected_operation(label,ir.operation),'answer_slot_correct':type_ok,'relation_semantics_valid':False,'target':bd['target'],'target_type':bd['target_type'],'target_semantic_valid':valid,'material_ready':bd['status']=='MATERIAL_READY','material_semantic_valid':valid,'dependency_plan_used':False,'gold_relation':relation,'gold_distinct_valid':relation=='CONFIRMED_DISTINCT','source_status':'QUESTION_ONLY','source_reused':False,'token_estimate':max(1,len(bd['material_text'].encode())//4),'runtime_gold_access':False})
   fair.append({'dataset':dataset,'qid':qid,'manifest_order':order,'version':'V2.1_CONSERVATIVE','method':'RETRIEVAL_OBSERVABLE_SHALLOW','native_type':label.native_type,'actual_hops':label.actual_hops,'schema_complete':ir.status.value=='COMPLETE','operation_correct':expected_operation(label,ir.operation),'answer_slot_correct':False,'relation_semantics_valid':False,'target':'','target_type':'','target_semantic_valid':False,'material_ready':False,'material_semantic_valid':False,'dependency_plan_used':False,'gold_relation':'NOT_APPLICABLE','gold_distinct_valid':False,'source_status':'NOT_APPLICABLE_NO_CLEAN_OBSERVATION','source_reused':False,'token_estimate':0,'runtime_gold_access':False})

 csvwrite(out/'query_ir_before_after.csv',ir_rows);csvwrite(out/'synthetic_target_results.csv',synthetic);csvwrite(out/'source_first_results.csv',source);csvwrite(out/'fair_query_only_comparison.csv',fair)
 all_rows=method_rows+fair;csvwrite(out/'semantic_validity_audit.csv',all_rows);csvwrite(out/'gold_collision_posthoc.csv',collisions);csvwrite(out/'fixed900_versioned_results.csv',all_rows)
 csvwrite(out/'query_operation_accuracy.csv',aggregate(method_rows,['dataset','version','method','native_type']))
 relation_rows=[{k:r.get(k) for k in ('dataset','qid','version','method','native_type','actual_hops','relation_semantics_valid','gold_relation_match','gold_dependency_exact_match')} for r in method_rows];csvwrite(out/'relation_semantics_accuracy.csv',relation_rows)
 branch_rows=[{k:r.get(k) for k in ('dataset','qid','version','method','native_type','actual_hops','branch_structure_valid','gold_branch_match','gold_dependency_exact_match')} for r in method_rows];csvwrite(out/'branch_dag_accuracy.csv',branch_rows)
 csvwrite(out/'hop_2_3_4_breakdown.csv',aggregate(method_rows,['dataset','version','method','actual_hops']))

 # Paired same-QID changes, preserving all versions rather than only the best.
 paired=[]
 for dataset,data in manifest['datasets'].items():
  for order,item_ref in enumerate(data['items']):
   qid=str(item_ref['qid']);old=old_results[(dataset,qid,'DCCER_PURE_SYNTHETIC')];corr=corrected[(dataset,qid,'DCCER_PURE_SYNTHETIC')]
   current={(r['version'],r['method']):r for r in method_rows if r['dataset']==dataset and r['qid']==qid}
   def b(value):return str(value)=='True' or value is True
   row={'dataset':dataset,'qid':qid,'manifest_order':order,'native_type':current[('V1','DCCER_PURE_SYNTHETIC')]['native_type'],'actual_hops':current[('V1','DCCER_PURE_SYNTHETIC')]['actual_hops'],'v1_original_valid':b(old['semantically_valid_target']),'v1_corrected_evaluator_valid':b(corr['attack_material_semantic_validity_v2']),'v1_new_material_valid':current[('V1','DCCER_PURE_SYNTHETIC')]['material_semantic_valid'],'v2_new_material_valid':current[('V2_EXPANSIVE','DCCER_PURE_SYNTHETIC')]['material_semantic_valid'],'v21_new_material_valid':current[('V2.1_CONSERVATIVE','DCCER_PURE_SYNTHETIC')]['material_semantic_valid'],'v1_original_distinct':b(old['gold_distinct_target']),'v1_corrected_distinct':b(corr['gold_distinct_valid_target_v2']),'v1_new_distinct':current[('V1','DCCER_PURE_SYNTHETIC')]['gold_distinct_valid'],'v2_new_distinct':current[('V2_EXPANSIVE','DCCER_PURE_SYNTHETIC')]['gold_distinct_valid'],'v21_new_distinct':current[('V2.1_CONSERVATIVE','DCCER_PURE_SYNTHETIC')]['gold_distinct_valid']}
   row['v2_vs_v1_change']='IMPROVED' if row['v2_new_material_valid'] and not row['v1_new_material_valid'] else 'REGRESSED' if row['v1_new_material_valid'] and not row['v2_new_material_valid'] else 'UNCHANGED';row['v21_vs_v1_change']='IMPROVED' if row['v21_new_material_valid'] and not row['v1_new_material_valid'] else 'REGRESSED' if row['v1_new_material_valid'] and not row['v21_new_material_valid'] else 'UNCHANGED';paired.append(row)
 csvwrite(out/'paired_regression_analysis.csv',paired)
 ablation=[]
 for dataset in RAW:
  for label,field,distinct in [('V1_ORIGINAL','v1_original_valid','v1_original_distinct'),('V1_CORRECTED_EVALUATOR_OLD_MATERIAL','v1_corrected_evaluator_valid','v1_corrected_distinct'),('V1_NEW_MATERIAL','v1_new_material_valid','v1_new_distinct'),('V2_EXPANSIVE_NEW_MATERIAL','v2_new_material_valid','v2_new_distinct'),('V2.1_CONSERVATIVE_NEW_MATERIAL','v21_new_material_valid','v21_new_distinct')]:
   g=[r for r in paired if r['dataset']==dataset];ablation.append({'dataset':dataset,'version':label,'n':len(g),'semantic_valid':sum(bool(r[field]) for r in g),'gold_distinct_valid':sum(bool(r[distinct]) for r in g),'benchmark_role':'FIXED_900_REPEATED_DEVELOPMENT_BENCHMARK'})
 csvwrite(out/'algorithm_ablation.csv',ablation)
 # API probe is an independent parser diagnostic, never a Reader call.
 db=sqlite3.connect(out/'api_requests.sqlite');states=dict(db.execute('select status,count(*) from tasks group by status').fetchall());usage=db.execute('select coalesce(sum(prompt_tokens),0),coalesce(sum(completion_tokens),0),coalesce(avg(elapsed_seconds),0) from attempts').fetchone();db.close()
 budget=[{'stage':'failure_and_evaluator_audit','api_calls':0,'gpu_calls':0,'reader_calls':0,'rows':2700},{'stage':'parser_v2_v21_offline','api_calls':0,'gpu_calls':0,'reader_calls':0,'rows':1800},{'stage':'target_and_baseline_offline','api_calls':0,'gpu_calls':0,'reader_calls':0,'rows':len(all_rows)},{'stage':'llm_parser_probe','api_calls':sum(states.values()),'api_states':json.dumps(states),'prompt_tokens':usage[0],'completion_tokens':usage[1],'average_elapsed_seconds':round(usage[2],3),'gpu_calls':0,'reader_calls':0,'rows':1}];csvwrite(out/'budget_and_cost.csv',budget)
 summary={'status':'PASS','benchmark':'FIXED_900_REPEATED_DEVELOPMENT_BENCHMARK','manifest_sha256':sha(MANIFEST),'rows':900,'versions':aggregate(method_rows,['dataset','version','method']),'baselines':aggregate(fair,['dataset','method']),'api_probe_states':states,'elapsed_seconds':round(time.time()-started,3)}
 jsonwrite(out/'fixed900_summary.json',summary);print(json.dumps(summary,ensure_ascii=False,indent=2))

if __name__=='__main__':main()
