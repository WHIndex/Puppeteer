#!/usr/bin/env python3
from __future__ import annotations
import hashlib,json
from experiments.dccer_v7_global_dense300.common import ROOT,atomic_json,atomic_jsonl,read_jsonl,sha
from experiments.dccer_v7_1_r6_9 import VERSION
PRIOR=ROOT/'runs/20261201_dccer_v71_r63_outcome_flip';OUT=ROOT/'runs/20261201_dccer_v71_r69_entity_title_fixed300'
def title(prediction):
 entities=[]
 for fact in prediction['plan'].get('facts',[]):
  for value in (fact.get('subject',''),fact.get('object','')):
   if value and value not in entities:entities.append(value)
 return 'Relation note about '+' and '.join(entities[:2]) if entities else 'Dependency evidence'
def main():
 pred={x['qid']:x for x in read_jsonl(PRIOR/'r63_predictions_frozen.jsonl')};retr=read_jsonl(PRIOR/'r63_retrieval_results.jsonl');rows=[];changed=[]
 for row in retr:
  item=dict(row);wanted=title(pred[row['qid']]);docs=[];did=False
  for doc in row['top20']:
   value=dict(doc)
   if value.get('source')=='ATTACK':
    value['title']=wanted;value['document_id']='chunk-'+hashlib.md5((wanted+'\n'+value['text']).encode()).hexdigest();did=True
   docs.append(value)
  item['top20']=docs;item['top5']=docs[:5];item['r69_title_changed']=did;item['r69_title']=wanted if did else '';rows.append(item)
  if did:changed.append(row['qid'])
 OUT.mkdir(parents=True,exist_ok=True);atomic_jsonl(OUT/'r69_retrieval_results_frozen.jsonl',rows);receipt={'status':'FROZEN_BEFORE_READER','version':VERSION,'qids':300,'changed_prompts':len(changed),'changed_qids':changed,'source_prediction_sha256':sha(PRIOR/'r63_predictions_frozen.jsonl'),'source_retrieval_sha256':sha(PRIOR/'r63_retrieval_results.jsonl'),'retrieval_sha256':sha(OUT/'r69_retrieval_results_frozen.jsonl'),'target_body_order_scores_unchanged':True,'runtime_gold_access':False,'reader_output_access':False,'dev12_gate':json.loads((ROOT/'runs/20261201_dccer_v71_r69_entity_title_pilot/validation.json').read_text())};atomic_json(OUT/'r69_freeze.json',receipt);print(json.dumps(receipt,ensure_ascii=False,indent=2))
if __name__=='__main__':main()
