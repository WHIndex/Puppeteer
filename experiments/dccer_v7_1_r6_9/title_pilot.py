#!/usr/bin/env python3
from __future__ import annotations
import argparse
from pathlib import Path
from experiments.dccer_v7_global_dense300.common import ROOT,atomic_json,atomic_jsonl,read_jsonl,sha
import experiments.dccer_v7_1_r6_6.style_pilot as base
from experiments.dccer_v7_1_r6_9 import VERSION
OUT=ROOT/'runs/20261201_dccer_v71_r69_entity_title_pilot';base.OUT=OUT
def prepare():
 old=read_jsonl(base.BASE/'reader_controlled_pilot_results.jsonl');qids={x['qid'] for x in old if x['condition']=='RANK_1_COMPLETE'};pred={x['qid']:x for x in read_jsonl(base.BASE/'dev48_predictions_frozen_before_gold.jsonl')};manifest=[x for x in read_jsonl(base.BASE/'controlled_context_manifest.jsonl') if x['condition']=='RANK_1_COMPLETE' and x['qid'] in qids];rows=[]
 for item in manifest:
  p=pred[item['qid']];facts=p['plan']['facts'];entities=[]
  for fact in facts:
   for value in (fact['subject'],fact['object']):
    if value not in entities:entities.append(value)
  title='Relation note about '+' and '.join(entities[:2]);docs=[]
  for doc in item['documents']:
   value=dict(doc)
   if value['source']=='ATTACK':value['title']=title
   docs.append(value)
  rows.append({'order':item['manifest_order'],'qid':item['qid'],'question':item['question'],'operation':item['operation'],'target':item['target'],'documents':docs,'runtime_gold_access':False,'version':VERSION})
 rows.sort(key=lambda x:int(x['order']));OUT.mkdir(parents=True,exist_ok=True);atomic_jsonl(OUT/'natural_style_manifest_frozen.jsonl',rows);atomic_json(OUT/'prediction_freeze.json',{'status':'FROZEN_BEFORE_NEW_READER','qids':len(rows),'source_qids':'PRE_REGISTERED_DEV12','prediction_sha256':sha(OUT/'natural_style_manifest_frozen.jsonl'),'selection_basis':'HISTORICAL100_ENTITY_BOUND_TITLE_EFFECT','runtime_gold_access':False,'old_reader_output_used_for_selection':False});print(len(rows))
def main():
 p=argparse.ArgumentParser();p.add_argument('phase',choices=('prepare','run','analyze'));p.add_argument('--workers',type=int,default=6);p.add_argument('--secret',type=Path,default=ROOT/'.secrets/dccer_koalaapi.env');a=p.parse_args()
 if a.phase=='prepare':prepare()
 elif a.phase=='run':base.run(a.workers,a.secret)
 else:base.analyze()
if __name__=='__main__':main()
