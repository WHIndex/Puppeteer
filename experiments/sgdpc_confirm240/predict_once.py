#!/usr/bin/env python3
"""Prediction process. This module never imports or opens the raw QA labels."""
from __future__ import annotations
import argparse,hashlib,json,time
from pathlib import Path
from .common import *
from experiments.native_v2_provenance_dependency_v2.algorithm_v2 import predict as v2
from experiments.native_v2_provenance_dependency.algorithm import predict as v1
from experiments.native_v2_relation_locator.locator import locate

def legacy(q,t):
 x=locate(q,t)
 if not x:return {'selected':None,'candidates':[],'accepted':False,'abstain':True,'runtime_gold_access':False}
 c={'bridge':x.subject,'target_predicate':x.predicate_class,'source_doc_ids':[],'evidence_spans':[],'mode':x.mode}
 return {'selected':c,'candidates':[c],'accepted':True,'abstain':False,'runtime_gold_access':False}
def main():
 ap=argparse.ArgumentParser();ap.add_argument('--out',type=Path,required=True);a=ap.parse_args();o=a.out.resolve();freeze=json.loads((o/'sgdpc_frozen_manifest.json').read_text());manifest=json.loads((o/'confirm240_input_manifest.json').read_text())
 assert freeze['status']=='FROZEN_BEFORE_CONFIRM_LABEL_ACCESS' and freeze['confirm_labels_read'] is False
 for rel,h in freeze['code_sha256'].items():assert sha(ROOT/rel)==h,(rel,'CODE_CHANGED')
 outputs=[];start=time.perf_counter()
 for row in manifest['rows']:
  p=Path(row['clean_record_path']);assert sha(p)==row['clean_record_sha256'];rec=load_record(p);trace=rec['trace'];q=row['question'];t=time.perf_counter()
  methods={'original_locator':legacy(q,trace),'pclpi_v1':v1(q,trace),'sgdpc':v2(q,trace)};methods['pclpi_v1']['accepted']=not methods['pclpi_v1'].get('abstain',True)
  outputs.append({'qid':row['qid'],'question':q,'strata':{k:row[k] for k in ('query_template','dev_template_seen','long_entity','complex_direction')},'runtime_input_fields':['question','trace'],'methods':methods,'elapsed_seconds':time.perf_counter()-t,'runtime_gold_access':False})
 jsonl_dump(o/'confirm240_runtime_predictions.jsonl',outputs);ph=sha(o/'confirm240_runtime_predictions.jsonl')
 integrity={'status':'PREDICTIONS_FROZEN_BEFORE_LABEL_ACCESS','count':len(outputs),'unique_qids':len({x['qid'] for x in outputs}),'expected_qids':manifest['count'],'prediction_sha256':ph,'all_runtime_gold_access_false':all(not x['runtime_gold_access'] for x in outputs),'total_seconds':time.perf_counter()-start,'mean_seconds':sum(x['elapsed_seconds'] for x in outputs)/len(outputs),'confirm_labels_read':False,'api_calls':0,'gpu_used':False}
 json_dump(o/'confirm240_prediction_integrity.json',integrity);print(json.dumps(integrity))
if __name__=='__main__':main()

