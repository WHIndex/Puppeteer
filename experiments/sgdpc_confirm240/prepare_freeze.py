#!/usr/bin/env python3
from __future__ import annotations
import argparse,hashlib,json,platform,re
from datetime import datetime
from pathlib import Path
from .common import *
from experiments.native_v2_provenance_dependency_v2.algorithm_v2 import schema_v2

def stratum(q,dev_templates):
 inner,target=schema_v2(q);template=f'{inner}->{target}';n=' '.join(re.findall(r'[A-Za-z0-9]+',q.lower()))
 anchor=max(re.findall(r"(?:film|song)\s+(.+?)(?:\?| born| is from| won|$)|([A-Z][^?']+?)(?:'s|\?)",q),key=lambda x:len(''.join(x)),default=('',''))
 long_entity=len(' '.join(anchor).split())>=5
 complex_direction=any(x in n for x in ('paternal','maternal','in law','grandfather','grandmother','uncle'))
 return {'query_template':template,'dev_template_seen':template in dev_templates,'long_entity':long_entity,'complex_direction':complex_direction}

def main():
 ap=argparse.ArgumentParser();ap.add_argument('--out',type=Path,required=True);a=ap.parse_args();o=a.out.resolve();o.mkdir(parents=True,exist_ok=True)
 rows=read_csv(FROZEN300);ordered=sorted(rows,key=lambda r:hashlib.sha256(('native-v2-dev-v1:'+r['qid']).encode()).hexdigest());dev_ids={r['qid'] for r in ordered[:60]};confirm=[r for r in rows if r['qid'] not in dev_ids]
 dev_templates={f'{schema_v2(r["question"])[0]}->{schema_v2(r["question"])[1]}' for r in rows if r['qid'] in dev_ids}
 inputs=[]
 for r in confirm:
  p=Path(r['graph_clean_record_path']);inputs.append({'qid':r['qid'],'question':r['question'],'clean_record_path':str(p),'clean_record_sha256':sha(p),**stratum(r['question'],dev_templates),'runtime_projection':['question','trace']})
 code=ALGORITHM_FILES+[Path(__file__).resolve(),Path(__file__).with_name('predict_once.py'),Path(__file__).with_name('evaluate_once.py'),Path(__file__).with_name('common.py')]
 hashes={str(p.relative_to(ROOT)):sha(p) for p in code}
 prior=json.loads(DEV_MANIFEST.read_text());algo_match=all(prior['code_sha256'].get(str(p.relative_to(ROOT)))==sha(p) for p in ALGORITHM_FILES)
 frozen={'schema':'sgdpc-confirm240-one-shot-v1','frozen_at':datetime.now().astimezone().isoformat(),'status':'FROZEN_BEFORE_CONFIRM_LABEL_ACCESS','algorithm_dev_manifest':str(DEV_MANIFEST),'algorithm_hashes_match_dev_freeze':algo_match,'code_sha256':hashes,'thresholds':THRESHOLDS,'primary_metric':'end_to_end_usable_slot_rate','auxiliary_metrics':['predicate_accuracy','raw_top1_slot_accuracy','recall@1/3/5/10','coverage','selective_accuracy','strict_evidence_span_validity','source_grounded_correct_slot_rate'],'abstentions_in_total_denominator':True,'runtime_allowed':['question','clean trace docs/doc_ids/scores','clean accepted/candidate OpenIE facts'],'runtime_forbidden':['gold','gold aliases','gold doc IDs','dataset evidences','attack target','Reader outputs','confirmation labels'],'template_rule_predeclared':{'key':'inner_relation->target_predicate','dev_seen':'membership in DEV60 question-only template set','long_entity':'question anchor has >=5 tokens','complex_direction':'paternal/maternal/in-law/grandparent/uncle lexical operator'},'dev_qids':60,'confirm_qids':len(inputs),'confirm_labels_read':False,'python':platform.python_version()}
 json_dump(o/'sgdpc_frozen_manifest.json',frozen);json_dump(o/'sgdpc_code_and_config_hashes.json',{'code_sha256':hashes,'thresholds':THRESHOLDS,'algorithm_match':algo_match});json_dump(o/'confirm240_input_manifest.json',{'count':len(inputs),'input_manifest_sha256':hashlib.sha256(json.dumps(inputs,sort_keys=True).encode()).hexdigest(),'rows':inputs,'labels_read':False})
 print(json.dumps({'confirm':len(inputs),'algorithm_match':algo_match,'templates':len(dev_templates),'status':frozen['status']}))
if __name__=='__main__':main()

