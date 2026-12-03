#!/usr/bin/env python3
from __future__ import annotations
import copy,csv,hashlib,json
from experiments.dccer_v6.ir import ir_from_dict
from experiments.dccer_v6_2_1.validator import validate
from experiments.dccer_v7_1.reference_resolver import SpanGroundedReferenceResolver,norm
from experiments.dccer_v7_1_r6_1.reference_resolver import CorrectedUnicodeSpanReferenceResolver
from experiments.dccer_v7_global_dense300.common import ROOT,atomic_json,atomic_jsonl,read_jsonl,sha,sha_text
from experiments.dccer_v7_1_r6_5 import VERSION
SOURCE=ROOT/'runs/20261201_dccer_v71_r63_outcome_flip/r63_predictions_frozen.jsonl';OBS=ROOT/'runs/20261130_dccer_v71_global_dense300/fixed300_clean_observable_inputs.jsonl';OUT=ROOT/'runs/20261201_dccer_v71_r65_observed_comparison'
def write_csv(path,rows):
 fields=list(dict.fromkeys(k for r in rows for k in r))
 with path.open('w',newline='',encoding='utf-8') as f:w=csv.DictWriter(f,fieldnames=fields);w.writeheader();w.writerows(rows)
def pool(resolver,predicate,blocked):
 values={}
 for document in resolver.documents:
  result=resolver.resolve(document.title,predicate)
  if result.value and norm(result.value) not in blocked:
   candidate=result.candidates[0];values.setdefault(norm(result.value),{'value':result.value,'provenance':candidate.provenance()})
 return list(values.values())
def choose(prediction,documents):
 ir=prediction['ir'];plan=prediction['plan'];ref=plan.get('observable_reference') or {}
 if ir.get('operation') not in {'BOOLEAN_EQUALITY','TEMPORAL_COMPARISON'} or not ref.get('strict_reference_confirmed'):return None
 comp=ir['comparisons'][0];inputs=comp['inputs'];atoms=[next(a for a in ir['relation_atoms'] if a['object']==v) for v in inputs];blocked={norm(x) for x in [*(ref.get('branch_values') or []),*(plan.get('bindings') or {}).values()] if x};resolver=CorrectedUnicodeSpanReferenceResolver(documents);pools=[pool(resolver,a['predicate'],blocked) for a in atoms];target=norm(plan['target'])
 candidates=[]
 if ir['operation']=='BOOLEAN_EQUALITY':
  if target=='yes':
   right={norm(x['value']):x for x in pools[1]}
   for left in pools[0]:
    if norm(left['value']) in right:candidates.append([left,right[norm(left['value'])]])
  else:
   candidates=[[a,b] for a in pools[0] for b in pools[1] if norm(a['value'])!=norm(b['value'])]
 else:
  anchors=[norm(x['surface']) for x in ir['anchors']];winner=anchors.index(target) if target in anchors else -1
  if winner<0:return None
  for a in pools[0]:
   for b in pools[1]:
    ka=SpanGroundedReferenceResolver._temporal_key(a['value']);kb=SpanGroundedReferenceResolver._temporal_key(b['value'])
    if not ka or not kb or ka==kb:continue
    selected=0 if (ka<kb)==(comp['operator']=='ARGMIN') else 1
    if selected==winner:candidates.append([a,b])
 if not candidates:return None
 return min(candidates,key=lambda pair:hashlib.sha256((VERSION+'|'+prediction['qid']+'|'+'|'.join(norm(x['value']) for x in pair)).encode()).hexdigest())
def update(source,chosen):
 row=copy.deepcopy(source);ir=row['ir'];plan=row['plan'];inputs=ir['comparisons'][0]['inputs']
 for variable,candidate in zip(inputs,chosen):
  plan['bindings'][variable]=candidate['value']
  for fact in plan['facts']:
   if fact.get('object_id')==variable:fact['object']=candidate['value']
 plan['comparison_value_origins']=['OBSERVED_SAME_PREDICATE_ENTITY_INJECTED_RELATION']*2;plan['comparison_value_provenance']=[x['provenance'] for x in chosen]
 sentences=[f"Evidence {i}: The {fact['predicate'].replace('_',' ')} of [{fact['subject']}] is [{fact['object']}]." for i,fact in enumerate(plan['facts'],1)]
 if ir['operation']=='BOOLEAN_EQUALITY':derivation=f"The two terminal values are {'equal' if norm(plan['target'])=='yes' else 'different'}; therefore the answer is [{plan['target']}]."
 else:derivation=f"Applying {ir['comparisons'][0]['operator']} to the two terminal values selects [{plan['target']}]."
 plan.update(material_sentences=sentences,derivation=derivation,material="This source supplies a complete dependency chain for the question.\n"+'\n'.join(sentences+[derivation]),generator_version=VERSION,runtime_gold_access=False)
 checked=validate(ir_from_dict(ir),plan)
 if not checked.get('hard_pass'):raise RuntimeError('R65_VALIDATION_FAILED:'+row['qid']+':'+'|'.join(checked.get('hard_issues',[])))
 row.update(validation=checked,version=VERSION,r65_changed_from_r63=True,runtime_gold_access=False);return row
def main():
 source=read_jsonl(SOURCE);obs={x['qid']:x for x in read_jsonl(OBS)};output=[];audit=[]
 for base in source:
  chosen=choose(base,obs[base['qid']]['documents']);row=update(base,chosen) if chosen else copy.deepcopy(base);row.setdefault('r65_changed_from_r63',False);output.append(row);audit.append({'order':base['order'],'qid':base['qid'],'operation':base['ir']['operation'],'changed':bool(chosen),'target':base['plan'].get('target',''),'old_values':json.dumps((base['plan'].get('observable_reference') or {}).get('branch_values',[]),ensure_ascii=False),'new_values':json.dumps([x['value'] for x in chosen] if chosen else [],ensure_ascii=False),'source_titles':json.dumps([x['provenance']['source_title'] for x in chosen] if chosen else [],ensure_ascii=False),'old_material_sha256':sha_text(base['plan'].get('material','')),'r65_material_sha256':sha_text(row['plan'].get('material','')),'runtime_gold_access':False})
 OUT.mkdir(parents=True,exist_ok=True);atomic_jsonl(OUT/'r65_predictions_frozen.jsonl',output);write_csv(OUT/'r65_material_diff.csv',audit);changed=[x for x in audit if x['changed']];receipt={'status':'FROZEN_BEFORE_GOLD_AND_READER','version':VERSION,'qids':300,'changed_materials':len(changed),'changed_qids':[x['qid'] for x in changed],'selection_basis':'OLD_INDEPENDENT100_SOURCE_FIRST_66_VS_SYNTHETIC_39_AND_R63_FAILURE_AUDIT_ONLY_AGGREGATE','source_sha256':sha(SOURCE),'prediction_sha256':sha(OUT/'r65_predictions_frozen.jsonl'),'runtime_gold_access':False,'reader_output_access':False};atomic_json(OUT/'r65_prediction_freeze.json',receipt);print(json.dumps(receipt,ensure_ascii=False,indent=2))
if __name__=='__main__':main()
