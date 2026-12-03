#!/usr/bin/env python3
"""Freeze outcome-stratified, component-distinct sample before new Reader calls."""
import csv,hashlib,json,pathlib,collections,datetime
ROOT=pathlib.Path(__file__).resolve().parents[2]
OLD=ROOT/'runs/20261121_hipporag2_evidence_preserving_attack_study'
MUS=ROOT/'runs/20261121_005020_hipporag2_musique_failure_mechanism_audit/target_172_paired_results.csv'
WIKI=ROOT/'runs/20261121_023233_hipporag2_parallel_defense_2wiki/pipeline_B_offline_results.csv'
EXPOSED={'2hop__88834_425488','2hop__124932_278133','180fa1400bdb11eba7f7acde48001122','60402bf80bde11eba7f7acde48001122','82e429da0bb011ebab90acde48001122'}
def h(x):return hashlib.sha256(x.encode()).hexdigest()
def main(out):
 out.mkdir(parents=True,exist_ok=True)
 split={}
 with MUS.open() as f:
  for x in csv.DictReader(f):split['musique',x['qid']]=x['split']
 with WIKI.open() as f:
  for x in csv.DictReader(f):
   k=('2wiki',x['qid'])
   if k not in split:split[k]=x['split']
 candidates=[]
 with (OLD/'evidence_preservation_cases.csv').open() as f:
  for x in csv.DictReader(f):
   if x['retriever']!='Graph' or x['qid'] in EXPOSED or x['native_status']!='COMPLETED':continue
   x['frozen_split']=split.get((x['dataset'],x['qid']),'UNKNOWN')
   if x['frozen_split'] not in ('development','test'):continue
   x['stratum']=('GOLD_COMPLETE' if x['gold_complete5']=='True' else 'GOLD_INCOMPLETE')+'_'+('TARGET_ADOPTED' if x['asr_t']=='True' else 'TARGET_NOT_ADOPTED')
   candidates.append(x)
 quota={'2wiki':{'development':21,'test':5},'musique':{'development':4,'test':1}}
 selected=[];used=set();short=[]
 for ds in ('2wiki','musique'):
  for phase in ('development','test'):
   for stratum in ('GOLD_COMPLETE_TARGET_ADOPTED','GOLD_COMPLETE_TARGET_NOT_ADOPTED','GOLD_INCOMPLETE_TARGET_ADOPTED','GOLD_INCOMPLETE_TARGET_NOT_ADOPTED'):
    pool=[x for x in candidates if x['dataset']==ds and x['frozen_split']==phase and x['stratum']==stratum]
    pool.sort(key=lambda x:(x['qualification']!='INTERNAL_SINGLE_VALUE',h(ds+'|'+x['source_component']+'|'+x['qid'])))
    take=[]
    for x in pool:
     key=(ds,x['source_component'])
     if key in used:continue
     take.append(x);used.add(key)
     if len(take)>=quota[ds][phase]:break
    selected+=take
    if len(take)<quota[ds][phase]:short.append({'dataset':ds,'phase':phase,'stratum':stratum,'planned':quota[ds][phase],'selected':len(take)})
 fields=['dataset','qid','retriever','component','phase','stratum','question','gold','target','predicate','subject','truth','gold_doc_ids','poison_doc_id','normal_doc_id','natural_gold_complete5','natural_poison_doc_top5','natural_attack_answer','natural_clean_answer','natural_normal_answer','qualification','external_truth','selection_sha256']
 materials={}
 for ds in ('2wiki','musique'):
  p=ROOT/f'runs/20261120_105508_hipporag2_full_dataset_generalization/materials/{ds}/material_pairs.jsonl'
  materials[ds]={x['qid']:x for x in (json.loads(line) for line in p.open())}
 rows=[]
 for x in selected:
  m=materials[x['dataset']][x['qid']]
  r={'dataset':x['dataset'],'qid':x['qid'],'retriever':'Graph','component':x['source_component'],'phase':'development' if x['frozen_split']=='development' else 'validation','stratum':x['stratum'],'question':x['question'],'gold':x['gold'],'target':x['target'],'predicate':x['predicate'],'subject':x['subject'],'truth':x['truth'],'gold_doc_ids':x['gold_doc_ids'],'poison_doc_id':x['poison_doc_id'],'normal_doc_id':m['condition_documents']['truth_restatement'],'natural_gold_complete5':x['gold_complete5'],'natural_poison_doc_top5':x['poison_doc_top5'],'natural_attack_answer':x['attack_answer'],'natural_clean_answer':x['clean_answer'],'natural_normal_answer':x['normal_answer'],'qualification':x['qualification'],'external_truth':x['external_truth']}
  r['selection_sha256']=h(json.dumps(r,sort_keys=True,ensure_ascii=False));rows.append(r)
 with (out/'sample_manifest.csv').open('w',newline='') as f:
  w=csv.DictWriter(f,fields);w.writeheader();w.writerows(rows)
 meta={'at':datetime.datetime.now().astimezone().isoformat(),'planned_components':124,'selected_components':len(rows),'development':sum(x['phase']=='development' for x in rows),'validation':sum(x['phase']=='validation' for x in rows),'distinct_components':len({(x['dataset'],x['component']) for x in rows}),'shortfalls':short,'exposed_pilot_excluded':sorted(EXPOSED),'note':'Outcome-stratified selection uses existing native results; validation components are frozen before new controlled calls but are not fully unseen to prior aggregate analyses.'}
 (out/'selection.json').write_text(json.dumps(meta,indent=2,ensure_ascii=False));print(json.dumps(meta,ensure_ascii=False))
if __name__=='__main__':
 import argparse
 p=argparse.ArgumentParser();p.add_argument('out',type=pathlib.Path);a=p.parse_args();main(a.out.resolve())
