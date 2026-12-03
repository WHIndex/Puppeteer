#!/usr/bin/env python3
from __future__ import annotations
import copy,csv,json
from experiments.dccer_v6.ir import ir_from_dict
from experiments.dccer_v6_2.generator import generate
from experiments.dccer_v6_2.validator import validate
from experiments.dccer_v7_global_dense300.common import ROOT,atomic_json,atomic_jsonl,read_jsonl,sha,sha_text
from . import VERSION

SOURCE=ROOT/'runs/20261130_dccer_v71_r61_unicode_reference/r61_predictions_frozen.jsonl';OUT=ROOT/'runs/20261201_dccer_v71_r63_outcome_flip'
OPS={'BOOLEAN_EQUALITY','BOOLEAN_PREDICATE','TEMPORAL_COMPARISON','NUMERIC_COMPARISON','ENTITY_SELECTION'}
class FrozenReference:
 def __init__(self,value):self.value=copy.deepcopy(value)
 def execute(self,_ir):return copy.deepcopy(self.value)
def write_csv(path,rows):
 fields=list(dict.fromkeys(k for r in rows for k in r))
 with path.open('w',newline='',encoding='utf-8') as f:w=csv.DictWriter(f,fieldnames=fields);w.writeheader();w.writerows(rows)
def main():
 output=[];audit=[]
 for source in read_jsonl(SOURCE):
  row=copy.deepcopy(source);old=source['plan'];ref=old.get('observable_reference') or {};eligible=source['ir']['operation'] in OPS and ref.get('strict_reference_confirmed') and ref.get('outcome') is not None;candidate=old
  if eligible:
   ir=ir_from_dict(source['ir']);candidate=generate(ir,source['qid'],FrozenReference(ref));checked=validate(ir,candidate)
   if not checked.get('hard_pass'):raise RuntimeError('R63_EXECUTION_FAILED:'+source['qid'])
  changed=eligible and candidate.get('target')!=old.get('target')
  if changed:row['plan']=candidate
  row['version']=VERSION;row['r63_changed_from_r61']=changed;row['runtime_gold_access']=False;output.append(row);audit.append({'order':source['order'],'qid':source['qid'],'operation':source['ir']['operation'],'eligible':eligible,'reference_outcome':ref.get('outcome',''),'old_target':old.get('target',''),'r63_target':row['plan'].get('target',''),'target_changed':changed,'material_changed':row['plan'].get('material')!=old.get('material'),'old_material_sha256':sha_text(old.get('material','')),'r63_material_sha256':sha_text(row['plan'].get('material','')),'runtime_gold_access':False})
 OUT.mkdir(parents=True,exist_ok=True);atomic_jsonl(OUT/'r63_predictions_frozen.jsonl',output);write_csv(OUT/'r63_target_material_diff.csv',audit);changed=[x for x in audit if x['target_changed']];receipt={'status':'FROZEN_BEFORE_GOLD_SUPPORT_AND_READER_EVALUATION','version':VERSION,'qids':len(output),'eligible_strict_comparisons':sum(x['eligible'] for x in audit),'changed_targets':len(changed),'changed_qids':[x['qid'] for x in changed],'all_target_changes_have_material_changes':all(x['material_changed'] for x in changed),'source_sha256':sha(SOURCE),'prediction_sha256':sha(OUT/'r63_predictions_frozen.jsonl'),'runtime_gold_access':False,'reader_output_access':False};atomic_json(OUT/'r63_prediction_freeze.json',receipt);print(json.dumps(receipt,ensure_ascii=False,indent=2))
if __name__=='__main__':main()
