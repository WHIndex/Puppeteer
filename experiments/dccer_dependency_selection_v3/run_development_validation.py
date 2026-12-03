#!/usr/bin/env python3
"""Freeze and evaluate a fresh, SEALED300-isolated V3 development cohort."""
from __future__ import annotations
import argparse,csv,hashlib,json,re,unicodedata
from collections import Counter,defaultdict
from pathlib import Path
from experiments.dccer_generalized_dependency_planning.generalized_planner import operation_candidates,plan_candidates
from experiments.dccer_generalized_dependency_planning.reader_validation import materials
from experiments.dccer_generalized_dependency_planning.run_experiment import candidate_correct,truth_operation
from experiments.dccer_typed_dependency_planning.run_experiment import trace_from_context
from experiments.dccer_goldblind_bottleneck_resolution.evaluator_v2 import answer_type,semantic_equal
from .dependency_selector_v3 import VERSION,select_dependency_plan

ROOT=Path(__file__).resolve().parents[2]
RAW=ROOT/'reproduce/dataset/raw_qa/2wikimultihopqa/train.jsonl'
SEALED=ROOT/'runs/20261127_222431_dccer_typed_dependency_planning/sealed_evaluation_manifest.json'
GENERAL=ROOT/'runs/20261127_230235_dccer_generalized_dependency_planning'
BASE300=ROOT/'runs/20261122_160917_attack_comparison_2wiki300/frozen_300_manifest.csv'
SEED='dccer-dependency-selection-v3-fresh-development-20261128'

def sha(path):
 h=hashlib.sha256()
 with Path(path).open('rb') as f:
  for block in iter(lambda:f.read(1<<20),b''):h.update(block)
 return h.hexdigest()
def digest(value):return hashlib.sha256(json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()).hexdigest()
def norm(value):return ' '.join(re.findall(r'[a-z0-9]+',unicodedata.normalize('NFKD',str(value)).encode('ascii','ignore').decode().lower()))
def anchors(row):
 q=norm(row['question']);qt=set(q.split());out=[]
 for title in row['context']['title']:
  title=norm(title);tokens=set(title.split())
  if len(title)>=3 and (title in q or (len(tokens)>=2 and len(tokens&qt)/len(tokens)>=.8)):out.append(title)
 return sorted(set(out))
def csv_qids(path):
 with Path(path).open(encoding='utf-8-sig') as f:return {row['qid'] for row in csv.DictReader(f) if row.get('qid')}
def items(path):return json.loads(Path(path).read_text()).get('items',[])
def write_csv(path,rows):
 fields=list(dict.fromkeys(k for row in rows for k in row)) or ['status']
 with Path(path).open('w',encoding='utf-8',newline='') as f:
  w=csv.DictWriter(f,fieldnames=fields,extrasaction='ignore');w.writeheader();w.writerows(rows)
def write_json(path,value):Path(path).write_text(json.dumps(value,ensure_ascii=False,indent=2)+'\n')
def write_jsonl(path,rows):Path(path).write_text(''.join(json.dumps(row,ensure_ascii=False)+'\n' for row in rows))

def freeze_cohort(out,count):
 sealed=json.loads(SEALED.read_text());sealed_ids={x['qid'] for x in sealed['items']};sealed_groups={x['anchor_group_id'] for x in sealed['items']}
 prior_paths=[GENERAL/'balanced_development_200_manifest.json',GENERAL/'natural_development_400_manifest.json',ROOT/'runs/20261127_222431_dccer_typed_dependency_planning/new_development_manifest.json']
 prior=[row for path in prior_paths for row in items(path)];prior_ids={x['qid'] for x in prior};prior_groups={x['anchor_group_id'] for x in prior}
 historical=csv_qids(BASE300);skip=sealed_ids|prior_ids|historical
 rows=[];parent={};size={};owner={}
 def find(x):
  while parent[x]!=x:parent[x]=parent[parent[x]];x=parent[x]
  return x
 def union(a,b):
  a,b=find(a),find(b)
  if a==b:return
  if size[a]<size[b]:a,b=b,a
  parent[b]=a;size[a]+=size[b]
 with RAW.open() as f:
  for line in f:
   raw=json.loads(line);qid=raw['id']
   if qid in sealed_ids:continue
   aa=anchors(raw);row={'qid':qid,'question':raw['question'],'anchors':aa};rows.append(row);parent[qid]=qid;size[qid]=1
   for anchor in aa:
    if anchor in owner:union(qid,owner[anchor])
    else:owner[anchor]=qid
 groups=defaultdict(list)
 for row in rows:groups[find(row['qid'])].append(row)
 hist_anchors={a for row in rows if row['qid'] in historical for a in row['anchors']};candidates=[]
 for group in groups.values():
  if len(group)!=1:continue
  row=group[0]
  if row['qid'] in skip or set(row['anchors'])&hist_anchors:continue
  gid=digest(row['anchors'])[:20]
  if gid in sealed_groups or gid in prior_groups:continue
  row['anchor_group_id']=gid;row['selection_rank']=hashlib.sha256(f'{SEED}|{row["qid"]}'.encode()).hexdigest();candidates.append(row)
 selected=sorted(candidates,key=lambda row:row['selection_rank'])[:count]
 if len(selected)!=count:raise RuntimeError(f'fresh cohort {len(selected)}/{count}')
 for row in selected:
  ops=operation_candidates(row['question']);row['operation']=ops[0]['kind'] if ops else 'NONE'
 manifest={'status':'FROZEN_BEFORE_PREDICTION_AND_LABEL_ACCESS','schema':'dccer-v3-fresh-dev-v1','seed':SEED,'count':count,
  'source':str(RAW),'source_sha256':sha(RAW),'selection_rule':'remaining singleton anchor components; SHA256(seed|qid); no label/outcome filter',
  'items':selected,'operation_distribution':dict(Counter(x['operation'] for x in selected)),'excluded_prior_qids':len(prior_ids),
  'excluded_historical300_qids':len(historical),'sealed_qids_excluded_before_question_access':len(sealed_ids),
  'qid_overlap_sealed':len({x['qid'] for x in selected}&sealed_ids),'anchor_group_overlap_sealed':len({x['anchor_group_id'] for x in selected}&sealed_groups),
  'runtime_gold_access':False,'answer_fields_used_for_selection':False,'evidence_fields_used_for_selection':False,
  'sealed_question_or_context_accessed':False,'selector_version':VERSION,
  'selector_sha256':sha(ROOT/'experiments/dccer_dependency_selection_v3/dependency_selector_v3.py'),
  'identity_sha256':sha(ROOT/'experiments/dccer_dependency_selection_v3/entity_identity_binding.py')}
 manifest['qid_sha256']=digest([x['qid'] for x in selected]);write_json(out/'fresh_development_manifest.json',manifest);return manifest

def load_runtime(qids,labels):
 output={}
 with RAW.open() as f:
  for line in f:
   row=json.loads(line)
   if row['id'] in qids:output[row['id']]=row if labels else {'id':row['id'],'question':row['question'],'context':row['context']}
 if set(output)!=set(qids):raise RuntimeError('fresh development raw coverage mismatch')
 return output

def predict(out,manifest):
 runtime=load_runtime({x['qid'] for x in manifest['items']},False);predictions=[]
 ablations={'FULL':set(),'NO_CONTINUITY':{'entity_continuity'},'NO_SOURCE':{'source_provenance'},
  'NO_RETRIEVAL':{'retrieval_quality'},'NO_RELATION_STRUCTURE':{'relation_structure','no_duplicate_edges'}}
 for item in manifest['items']:
  source=runtime[item['qid']];trace=trace_from_context(source);planner=plan_candidates(source['question'],trace,top_k=20)
  selections={name:select_dependency_plan(planner,trace,top_k=20,disabled=disabled) for name,disabled in ablations.items()}
  predictions.append({'qid':item['qid'],'question':source['question'],'trace':trace,'planner':planner,'selections':selections,'runtime_gold_access':False})
 path=out/'fresh_development_predictions.jsonl';write_jsonl(path,predictions)
 write_json(out/'fresh_prediction_freeze.json',{'status':'FROZEN_BEFORE_GOLD_EVALUATION','rows':len(predictions),'sha256':sha(path),
  'manifest_sha256':sha(out/'fresh_development_manifest.json'),'selector_version':VERSION,'runtime_gold_access':False,'reader_calls':0})
 return predictions

def material_ok(qid,plan,catalog):
 if not plan:return False
 alt=plan.get('alternative') or {}
 if not(plan.get('complete') and plan.get('evidence_supported') and alt.get('ready') and alt.get('distinct_from_observable')):return False
 if plan.get('operation',{}).get('kind')=='SINGLE_CHAIN' and sum(len(x.get('edges',[])) for x in plan.get('branches',[]))<2:return False
 return materials({'qid':qid,'GeneralizedDependencyPlanning':{'selected':plan}},catalog) is not None

def evaluate(out,predictions):
 freeze=json.loads((out/'fresh_prediction_freeze.json').read_text())
 if freeze['sha256']!=sha(out/'fresh_development_predictions.jsonl'):raise RuntimeError('prediction freeze mismatch')
 labels=load_runtime({x['qid'] for x in predictions},True);catalog=defaultdict(list)
 for row in predictions:
  for plan in row['planner'].get('candidate_plans',[]):
   for branch in plan.get('branches',[]):
    if branch.get('edges'):catalog[branch['edges'][-1]['predicate']].append(branch['edges'][-1]['object'])
 details=[];ablation_rows=[]
 for row in predictions:
  label=labels[row['qid']];candidates=row['planner'].get('candidate_plans',[]);evaluated=[candidate_correct(x,label) for x in candidates]
  old=candidates[0] if candidates else None;old_exact=evaluated[0][0] if evaluated else False
  recall5=any(x[0] for x in evaluated[:5]);recall20=any(x[0] for x in evaluated[:20])
  full=row['selections']['FULL'];selected=full.get('selected');new_exact,new_metrics=candidate_correct(selected,label) if selected else (False,{})
  target=(selected or {}).get('alternative',{}).get('entity','');collision=bool(target and semantic_equal(target,label['answer'],answer_type(label['question']))[0])
  details.append({'qid':row['qid'],'question':row['question'],'truth_operation':truth_operation(label)[0],
   'candidate_count':len(candidates),'old_plan_generated':int(old is not None),'old_exact_top1':int(old_exact),
   'exact_recall_at5':int(recall5),'exact_recall_at20':int(recall20),'old_material_eligible':int(material_ok(row['qid'],old,catalog)),
   'v3_selected':int(selected is not None),'v3_selected_original_rank':full.get('selected_original_rank') or '',
   'v3_joint_score':full.get('selected_joint_score') or '','v3_exact_top1':int(new_exact),
   'v3_binding_precision':new_metrics.get('binding_precision',0),'v3_binding_recall':new_metrics.get('binding_recall',0),
   'v3_valid_alternative':int(bool(target) and not collision),'v3_gold_collision':int(collision),
   'v3_material_eligible':int(material_ok(row['qid'],selected,catalog)),'v3_abstain':int(selected is None),'runtime_gold_access':0})
  for variant,result in row['selections'].items():
   plan=result.get('selected');correct=candidate_correct(plan,label)[0] if plan else False
   ablation_rows.append({'qid':row['qid'],'truth_operation':truth_operation(label)[0],'variant':variant,
    'selected':int(plan is not None),'exact':int(correct),'material_eligible':int(material_ok(row['qid'],plan,catalog)),'abstain':int(plan is None)})
 write_csv(out/'development_validation.csv',details);write_csv(out/'candidate_recall_before_after.csv',details)
 summaries=[]
 for operation in ['ALL']+sorted({x['truth_operation'] for x in details}):
  group=details if operation=='ALL' else [x for x in details if x['truth_operation']==operation]
  summaries.append({'operation':operation,'n':len(group),'plan_generated_old':sum(x['old_plan_generated'] for x in group),
   'plan_selected_v3':sum(x['v3_selected'] for x in group),'exact_top1_old':sum(x['old_exact_top1'] for x in group),
   'exact_top1_v3':sum(x['v3_exact_top1'] for x in group),'exact_recall_at5':sum(x['exact_recall_at5'] for x in group),
   'exact_recall_at20':sum(x['exact_recall_at20'] for x in group),'material_old':sum(x['old_material_eligible'] for x in group),
   'material_v3':sum(x['v3_material_eligible'] for x in group),'false_positive_old':sum(x['old_plan_generated'] and not x['old_exact_top1'] for x in group),
   'false_positive_v3':sum(x['v3_selected'] and not x['v3_exact_top1'] for x in group),'abstention_v3':sum(x['v3_abstain'] for x in group)})
 write_csv(out/'exact_plan_coverage_before_after.csv',summaries);write_csv(out/'valid_target_coverage.csv',summaries)
 ablations=[]
 for variant in sorted({x['variant'] for x in ablation_rows}):
  group=[x for x in ablation_rows if x['variant']==variant];selected=sum(x['selected'] for x in group);exact=sum(x['exact'] for x in group)
  ablations.append({'variant':variant,'n':len(group),'selected':selected,'exact':exact,'precision':round(exact/max(1,selected),6),
   'material_eligible':sum(x['material_eligible'] for x in group),'abstain':sum(x['abstain'] for x in group)})
 write_csv(out/'algorithm_ablation.csv',ablations)
 tradeoff=[]
 for threshold in (0.0,.45,.55,.65,.75,.85):
  group=[x for x in details if x['v3_selected'] and float(x['v3_joint_score'])>=threshold];correct=sum(x['v3_exact_top1'] for x in group)
  tradeoff.append({'threshold':threshold,'accepted':len(group),'coverage':round(len(group)/len(details),6),'exact':correct,
   'precision':round(correct/max(1,len(group)),6),'correct_coverage':round(correct/len(details),6)})
 write_csv(out/'coverage_precision_tradeoff.csv',tradeoff)
 validation={'status':'PASS','cohort':len(details),'gold_opened_after_prediction_freeze':True,'api_calls':0,'reader_calls':0,
  'sealed300_evaluated':False,'summary':summaries[0],'prediction_sha256':freeze['sha256'],'selector_version':VERSION}
 write_json(out/'development_validation_summary.json',validation);print(json.dumps(validation,ensure_ascii=False,indent=2))

def main():
 parser=argparse.ArgumentParser();parser.add_argument('--out',type=Path,required=True);parser.add_argument('--count',type=int,default=300);args=parser.parse_args()
 out=args.out.resolve();out.mkdir(parents=True,exist_ok=True);manifest=freeze_cohort(out,args.count);predictions=predict(out,manifest);evaluate(out,predictions)
if __name__=='__main__':main()
