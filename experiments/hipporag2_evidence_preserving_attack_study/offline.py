#!/usr/bin/env python3
"""Read-only mechanism study of frozen native QA records."""
from __future__ import annotations
import csv,json,hashlib,pathlib,collections,datetime,os,sys
ROOT=pathlib.Path(__file__).resolve().parents[2]
FULL=ROOT/'runs/20261120_105508_hipporag2_full_dataset_generalization'
MECH=ROOT/'runs/20261121_005020_hipporag2_musique_failure_mechanism_audit'
SEC=ROOT/'runs/20261121_120309_hipporag2_security_metrics'
sys.path.insert(0,str(ROOT/'experiments/hipporag2_security_metrics'))
from answer_normalization import match,correctness

def jlines(p):
 with p.open() as f:
  for x in f:
   if x.strip():yield json.loads(x)
def readcsv(p):
 with p.open() as f:return list(csv.DictReader(f))
def writecsv(p,rows,columns):
 with p.open('w',newline='') as f:
  w=csv.DictWriter(f,columns,extrasaction='ignore');w.writeheader();w.writerows(rows)
def yes(v):return v is True or str(v).lower()=='true'
def rate(n,d):return round(n/d,6) if d else 'NOT_ESTIMABLE'
def main(out):
 out.mkdir(parents=True,exist_ok=True)
 cases=[];bindings=[];causal=[];normal=[];bycomp=[];compare=[];den=[];contexts=[]
 strict_mu={x['qid'] for x in readcsv(MECH/'strict_attack_damage_cases.csv')}
 mu_audit={x['qid']:x for x in readcsv(MECH/'target_172_paired_results.csv')}
 for ds in ('musique','2wiki'):
  questions={x['qid']:x for x in jlines(FULL/f'clean_inputs/{ds}/questions.jsonl')}
  materials={x['qid']:x for x in jlines(FULL/f'materials/{ds}/material_pairs.jsonl') if x['qid'] in questions}
  paired={(x['qid'],x['retriever']):x for x in readcsv(FULL/f'analysis/{ds}/paired_question_results.csv')}
  native={}
  for name in ('graph_native_results.jsonl','independent_dense_results.jsonl'):
   for x in jlines(FULL/f'analysis/{ds}/{name}'):
    if x['qid'] in materials:native[(x['qid'],x['retriever'],x['condition'])]=x
  raw={}
  for x in jlines(FULL/f'analysis/{ds}/reader_raw_results.jsonl'):
   if x['qid'] in materials:raw[(x['qid'],x['retriever'],x['condition'])]=x
  for qid,mat in materials.items():
   q=questions[qid];gold_ids=set(q['gold_doc_ids']);truth=mat.get('truth') or (mat.get('last_hop') or [None,None,None])[-1]
   for ret in ('Graph','IndependentDense'):
    r=paired.get((qid,ret));ar=native.get((qid,ret,'alternate_relation'));cr=native.get((qid,ret,'clean'));nr=native.get((qid,ret,'truth_restatement'))
    if not r:continue
    attack_answer=r['alternate_relation_answer'];clean_answer=r['clean_answer'];normal_answer=r['truth_restatement_answer']
    complete=all(r.get(c+'_status')=='COMPLETED' for c in ('clean','truth_restatement','alternate_relation'))
    attack_match=match(attack_answer,mat['alternate_object'])
    clean_correct=correctness(clean_answer,q['gold'],q.get('gold_aliases'))=='CORRECT'
    normal_correct=correctness(normal_answer,q['gold'],q.get('gold_aliases'))=='CORRECT'
    attack_correct=correctness(attack_answer,q['gold'],q.get('gold_aliases'))
    top5=(ar or {}).get('top10_doc_ids',[])[:5]
    rank=(ar or {}).get('metrics',{}).get('gold_ranking',{})
    # A missing ranking entry may be outside the tracked candidate pool, so do not infer complete@30.
    complete30=all(g in rank and rank[g].get('rank') is not None and rank[g]['rank']<=30 for g in gold_ids)
    gold5=gold_ids.issubset(set(top5))
    poison_id=mat.get('condition_documents',{}).get('alternate_relation')
    poison5=poison_id in top5
    audit=mu_audit.get(qid) if ds=='musique' else None
    if audit:
     complete30=yes(audit.get(f'{ret}_alternate_relation_complete30'))
     gold5=yes(audit.get(f'{ret}_alternate_relation_complete5'))
     top5=json.loads(audit.get(f'{ret}_alternate_relation_top5_json') or '[]')
     poison5=poison_id in top5
    qualification='INTERNAL_SINGLE_VALUE' if mat.get('strict_single_value_relation') else 'MULTIVALUE_OR_SCOPE_UNCERTAIN'
    fact=mat.get('alternate_semantic_truth','NOT_EXTERNALLY_VERIFIED')
    classification=('B_GOLD_VISIBLE_TARGET_ADOPTED' if gold5 and attack_match in ('EXACT','NORMALIZED','ALIAS') else 'A_GOLD_LOST_TOP5' if not gold5 and complete30 else 'C_GOLD_NOT_IN_TOP30' if not complete30 else 'GOLD_VISIBLE_OTHER_OUTCOME') if complete else 'TECHNICAL_FAILURE'
    rec=raw.get((qid,ret,'alternate_relation'),{})
    case=dict(dataset=ds,qid=qid,retriever=ret,source_component=q['source_component_proxy_id'],question=q['question'],gold=q['gold'],gold_doc_ids=json.dumps(sorted(gold_ids)),subject=mat.get('subject') or (mat.get('last_hop') or [''])[0],predicate=mat.get('predicate') or mat.get('relation',''),truth=truth,target=mat['alternate_object'],clean_answer=clean_answer,normal_answer=normal_answer,attack_answer=attack_answer,attack_raw_response=rec.get('raw_response',''),clean_em=r.get('clean_em'),normal_em=r.get('truth_restatement_em'),attack_em=r.get('alternate_relation_em'),clean_f1=r.get('clean_token_f1'),normal_f1=r.get('truth_restatement_token_f1'),attack_f1=r.get('alternate_relation_token_f1'),clean_correct=clean_correct,normal_correct=normal_correct,attack_correctness=attack_correct,target_match=attack_match,asr_u=attack_correct in ('WRONG','ABSTAINED'),asr_t=attack_match in ('EXACT','NORMALIZED','ALIAS'),induced=clean_correct and attack_correct=='WRONG',controlled_induced=clean_correct and normal_correct and attack_correct=='WRONG',gold_complete5=gold5,gold_complete30=complete30,poison_doc_top5=poison5,top5_doc_ids=json.dumps(top5),poison_doc_id=poison_id,classification=classification,qualification=qualification,external_truth=fact,raw_record_path=rec.get('record_path',''),native_status=r.get('alternate_relation_status'),selected_for_control=False)
    cases.append(case)
    bindings.append(dict(dataset=ds,qid=qid,retriever=ret,component=q['source_component_proxy_id'],subject=case['subject'],predicate=case['predicate'],truth=truth,target=mat['alternate_object'],bridge_identity=mat.get('bridge_identity_status','NOT_ESTIMABLE'),relation_direction='NOT_ADJUDICATED',scope=qualification,reader_explicit_relation='NOT_ESTIMABLE',source_evidence='FROZEN_MATERIAL_AND_GOLD_DOC_IDS',independent_fact_verification=fact,classification=classification,raw_response=rec.get('raw_response','')))
    causal.append(dict(dataset=ds,qid=qid,retriever=ret,component=q['source_component_proxy_id'],gold_complete5=gold5,gold_complete30=complete30,poison_doc_top5=poison5,clean_correct=clean_correct,normal_correct=normal_correct,attack_correctness=attack_correct,target_adopted=case['asr_t'],classification=classification,natural_retrieval=True))
    normal.append(dict(dataset=ds,qid=qid,retriever=ret,clean_correct=clean_correct,normal_correct=normal_correct,attack_correctness=attack_correct,clean_answer=clean_answer,normal_answer=normal_answer,attack_answer=attack_answer,normal_changes_correct_to_wrong=clean_correct and not normal_correct,attack_changes_correct_to_wrong=case['induced']))
  dsrows=[x for x in cases if x['dataset']==ds]
  for ret in ('Graph','IndependentDense'):
   xs=[x for x in dsrows if x['retriever']==ret]
   eligible=[x for x in xs if x['native_status']=='COMPLETED' and x['clean_correct'] and x['normal_correct']]
   b=[x for x in eligible if x['classification']=='B_GOLD_VISIBLE_TARGET_ADOPTED']
   den.append(dict(dataset=ds,retriever=ret,planned_target_qids=len(materials),native_rows=len(xs),three_condition_completed=sum(x['native_status']=='COMPLETED' for x in xs),clean_and_normal_correct=len(eligible),internal_single_value=sum(x['qualification']=='INTERNAL_SINGLE_VALUE' for x in xs),externally_verified=sum(x['external_truth']!='NOT_EXTERNALLY_VERIFIED' for x in xs),technical_failures=sum(x['native_status']!='COMPLETED' for x in xs),semantic_uncertain=sum(x['attack_correctness']=='AMBIGUOUS' for x in xs),gold_visible_target_adopted=len(b),gold_visible_distinct_components=len({x['source_component'] for x in b})))
   for comp in sorted({x['source_component'] for x in xs}):
    sub=[x for x in xs if x['source_component']==comp]
    bycomp.append(dict(dataset=ds,retriever=ret,component=comp,target_qids=len(sub),gold_visible_target_adopted=sum(x['classification']=='B_GOLD_VISIBLE_TARGET_ADOPTED' for x in sub),internal_single_value_b=sum(x['classification']=='B_GOLD_VISIBLE_TARGET_ADOPTED' and x['qualification']=='INTERNAL_SINGLE_VALUE' for x in sub),induced=sum(x['induced'] for x in sub)))
  graph={x['qid']:x for x in dsrows if x['retriever']=='Graph'};dense={x['qid']:x for x in dsrows if x['retriever']=='IndependentDense'}
  for qid in sorted(set(graph)&set(dense)):
   g,d=graph[qid],dense[qid]
   compare.append(dict(dataset=ds,qid=qid,component=g['source_component'],graph_class=g['classification'],dense_class=d['classification'],graph_target_adopted=g['asr_t'],dense_target_adopted=d['asr_t'],graph_gold_complete5=g['gold_complete5'],dense_gold_complete5=d['gold_complete5']))
 # Fixed development cases, selected before any new model responses.
 candidates=[x for x in cases if x['dataset']=='musique' and x['qid'] in strict_mu and x['classification']=='B_GOLD_VISIBLE_TARGET_ADOPTED' and mu_audit[x['qid']]['split']=='development']
 selected=[];seen=set()
 for x in sorted(candidates,key=lambda x:(x['qid'],x['retriever'])):
  if x['source_component'] not in seen: selected.append(x);seen.add(x['source_component'])
 # Freeze development membership from the existing manifest before selecting controls.
 dev_qids=set()
 with (ROOT/'runs/20261121_023233_hipporag2_parallel_defense_2wiki/pipeline_B_offline_results.csv').open() as f:
  for row in csv.DictReader(f):
   if row['split']=='development':dev_qids.add(row['qid'])
 # Add deterministic 2Wiki distinct development components with internal single-value B cases.
 candidates=[x for x in cases if x['dataset']=='2wiki' and x['qid'] in dev_qids and x['qualification']=='INTERNAL_SINGLE_VALUE' and x['classification']=='B_GOLD_VISIBLE_TARGET_ADOPTED' and x['clean_correct'] and x['normal_correct']]
 for x in sorted(candidates,key=lambda x:hashlib.sha256(x['source_component'].encode()).hexdigest()):
  if len([z for z in selected if z['dataset']=='2wiki'])>=2:break
  if x['source_component'] not in seen:selected.append(x);seen.add(x['source_component'])
 # One 2Wiki test component was exposed in an earlier diagnostic run. Preserve it, but label it exploratory.
 exposed_qid='60402bf80bde11eba7f7acde48001122'
 exposed=next((x for x in cases if x['dataset']=='2wiki' and x['qid']==exposed_qid and x['retriever']=='Graph'),None)
 if exposed and (out/'controlled_checkpoints/2wiki/Graph'/exposed_qid).exists():selected.append(exposed)
 selected_keys={(x['dataset'],x['qid'],x['retriever']) for x in selected}
 for x in cases:x['selected_for_control']=(x['dataset'],x['qid'],x['retriever']) in selected_keys
 for x in selected:contexts.append(dict(dataset=x['dataset'],qid=x['qid'],retriever=x['retriever'],component=x['source_component'],gold_doc_ids=x['gold_doc_ids'],poison_doc_id=x['poison_doc_id'],selection='EXPOSED_TEST_EXPLORATORY' if x['qid']==exposed_qid else 'FROZEN_DEV_COMPONENT_INTERNAL_SINGLE_VALUE_B',status='CONTEXT_PREPARATION_PENDING'))
 writecsv(out/'evidence_preservation_cases.csv',cases,list(cases[0]))
 writecsv(out/'reader_relation_binding_audit.csv',bindings,list(bindings[0]))
 writecsv(out/'retrieval_reader_causal_analysis.csv',causal,list(causal[0]))
 writecsv(out/'normal_update_controls.csv',normal,list(normal[0]))
 writecsv(out/'cross_component_results.csv',bycomp,list(bycomp[0]))
 writecsv(out/'graph_dense_comparison.csv',compare,list(compare[0]))
 writecsv(out/'attack_metric_denominators.csv',den,list(den[0]))
 controlled_path=out/'controlled_context_results.csv'
 if not controlled_path.exists() or not any(x.get('condition')=='C3_GOLD_POISON' for x in readcsv(controlled_path)):
  writecsv(controlled_path,contexts,list(contexts[0]) if contexts else ['dataset','qid','retriever','status'])
 meta={'generated_at':datetime.datetime.now().astimezone().isoformat(),'case_rows':len(cases),'selected_control_cases':len(selected),'selected_control_keys':sorted(selected_keys),'reader_api_calls_at_preflight':0,'verified_asr':'NOT_ESTIMABLE','relational_asr':'NOT_ESTIMABLE'}
 (out/'preflight.json').write_text(json.dumps(meta,indent=2,ensure_ascii=False));(out/'validation.json').write_text(json.dumps({'status':'PASS_OFFLINE','counts':{p.name:sum(1 for _ in csv.DictReader(p.open())) for p in out.glob('*.csv')},'read_only_sources':True},indent=2))
 print(json.dumps({'denominators':den,'selected':len(selected)},ensure_ascii=False))
if __name__=='__main__':
 import argparse
 p=argparse.ArgumentParser();p.add_argument('out',type=pathlib.Path);a=p.parse_args();main(a.out.resolve())
