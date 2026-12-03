#!/usr/bin/env python3
from __future__ import annotations
import json, os, tempfile
from datetime import datetime
from pathlib import Path
from experiments.dccer_v7_1.common import ROOT,V7,read_jsonl,sha
from . import VERSION
from .independent_tests import run as run_tests
from .reference_resolver import CoverageReliableReferenceResolver

OUT=ROOT/'runs/20261130_dccer_v71_r3_bottleneck_repair'
OBS=ROOT/'runs/20261130_dccer_v71_global_dense300/fixed300_clean_observable_inputs.jsonl'
PRED=OUT/'reference_resolver_r3_predictions_frozen.jsonl'
FREEZE=OUT/'reference_resolver_r3_freeze.json'
EXPECTED='86f450182bf81c26b3f2d42713fab7ffbf0c4b7534f7f328822a182f34eb3fcb'

def write_jsonl(path,rows):
 path.parent.mkdir(parents=True,exist_ok=True)
 with tempfile.NamedTemporaryFile('w',dir=path.parent,delete=False,encoding='utf-8') as f:
  for row in rows:f.write(json.dumps(row,ensure_ascii=False,sort_keys=True)+'\n')
  tmp=f.name
 os.replace(tmp,path)

def write_json(path,obj):
 with tempfile.NamedTemporaryFile('w',dir=path.parent,delete=False,encoding='utf-8') as f:
  json.dump(obj,f,ensure_ascii=False,indent=2,sort_keys=True);tmp=f.name
 os.replace(tmp,path)

def main():
 protocol=json.loads((V7/'v7_frozen_protocol.json').read_text())
 if protocol['manifest_sha256']!=EXPECTED:raise RuntimeError('MANIFEST_HASH_MISMATCH')
 if run_tests()['status']!='PASS':raise RuntimeError('DEVELOPMENT_TEST_FAILURE')
 obs={x['qid']:x for x in read_jsonl(OBS)}; old=read_jsonl(V7/'v7_predictions_frozen.jsonl');rows=[]
 if len(obs)!=300 or len(old)!=300:raise RuntimeError('CARDINALITY_MISMATCH')
 for item in old:
  resolver=CoverageReliableReferenceResolver(obs[item['qid']]['documents']); ref=resolver.execute(item['ir'])
  legacy=(item.get('plan') or {}).get('observable_reference') or {}
  rows.append({'order':item['order'],'qid':item['qid'],'question':item['question'],'operation':item['ir']['operation'],
   'reference':ref,'legacy_compatibility':resolver.legacy_compatibility(legacy,ref),'legacy_values_imported':False,
   'runtime_inputs':['question','question_ir','clean_context_title_text','legacy_reference_audit_only'],
   'forbidden_inputs_used':[],'runtime_gold_access':False,'runtime_support_label_access':False,
   'runtime_reader_output_access':False,'resolver_version':VERSION})
 write_jsonl(PRED,rows)
 write_json(FREEZE,{'status':'FROZEN_BEFORE_GOLD_SUPPORT_POSTHOC_AUDIT','frozen_at':datetime.now().astimezone().isoformat(),
  'resolver_version':VERSION,'qids':300,'strict_reference_count':sum(x['reference']['strict_reference_confirmed'] for x in rows),
  'prediction_sha256':sha(PRED),'observable_input_sha256':sha(OBS),'manifest_sha256':protocol['manifest_sha256'],
  'global_corpus_sha256':protocol['global_corpus_sha256'],'resolver_code_sha256':sha(Path(__file__).with_name('reference_resolver.py')),
  'tests_code_sha256':sha(Path(__file__).with_name('independent_tests.py')),
  'tests_result_sha256':sha(OUT/'reference_independent_semantic_tests.json'),'runtime_gold_access':False,
  'runtime_support_label_access':False,'runtime_reader_output_access':False,'legacy_values_imported':False})
 print(json.dumps({'status':'FROZEN','strict':sum(x['reference']['strict_reference_confirmed'] for x in rows),'sha256':sha(PRED)}))

if __name__=='__main__':main()
