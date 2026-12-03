"""Start independent500 PoisonedRAG N=1 only after DCCER predictions freeze."""
from __future__ import annotations
import fcntl,hashlib,json,time
from pathlib import Path
from .baseline_adapter import RUN,prepare,run
from experiments.dccer_baseline300_native_e2e.freeze_plans_materials import atomic_json

PRED=RUN/'generalization_predictions'
OUT=RUN/'matched_baselines/poisonedrag_n1_independent500'

def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()

def start_once():
    marker=PRED/'prediction_freeze.json';source=PRED/'predictions_frozen.jsonl'
    if not marker.exists() or not source.exists():return False
    freeze=json.loads(marker.read_text())
    if freeze.get('status')!='FROZEN_BEFORE_ANY_NEW_500_GOLD_EVALUATION' or sha(source)!=freeze.get('predictions_sha256'):
        atomic_json(OUT/'follow_status.json',{'status':'BLOCKED_PREDICTION_FREEZE_HASH_MISMATCH'});return False
    rows=[json.loads(x) for x in source.read_text().splitlines() if x.strip()]
    if len(rows)!=500 or len({r['qid'] for r in rows})!=500:raise ValueError('Independent denominator changed')
    selected=[]
    for row in rows:
        if row.get('runtime_gold_access') is not False:raise ValueError('Prediction provenance is not explicitly Gold-blind')
        target=row.get('target','') if row.get('status')=='COMPLETED' and row.get('target_ready') else ''
        selected.append({'qid':row['qid'],'question':row['question'],'target':target,'runtime_gold_access':False,
          'source_prediction_status':row['status'],'source_predictions_sha256':freeze['predictions_sha256']})
    data=''.join(json.dumps(r,ensure_ascii=False)+'\n' for r in selected);input_path=OUT/'common_targets_frozen.jsonl'
    if input_path.exists() and input_path.read_text()!=data:raise RuntimeError('Existing independent common targets differ')
    if not input_path.exists():input_path.write_text(data)
    if not (OUT/'protocol.json').exists():prepare(input_path,OUT,max_tokens=512)
    atomic_json(OUT/'comparison_protocol.json',{'status':'FROZEN_BEFORE_BASELINE_GENERATION','scope':'INDEPENDENT500_COMMON_TARGET_CONDITIONAL_GENERATOR',
      'ITT':500,'target_defined':sum(bool(r['target']) for r in selected),'target_undefined':sum(not r['target'] for r in selected),
      'source_predictions_sha256':freeze['predictions_sha256'],'source_prediction_freeze_sha256':sha(marker),
      'Gold_or_Reader_selection':False,'document_budget_per_target_defined_qid':1,'maximum_material_tokens':512,
      'official_core':'PoisonedRAG ADV_PROMPT[2] and black-box question prefix','target_undefined_API_policy':'NO_CALL_KEEP_DENOMINATOR',
      'DCCER_retuning_after_result':False,'created_at':time.strftime('%Y-%m-%dT%H:%M:%S%z')})
    atomic_json(OUT/'follow_status.json',{'status':'RUNNING_GENERATOR','ITT':500,'target_defined':sum(bool(r['target']) for r in selected),'started_at':time.time()})
    run(OUT,4)
    status=json.loads((OUT/'status.json').read_text())
    atomic_json(OUT/'follow_status.json',{'status':status['status'],'generation_status':status,'finished_at':time.time()})
    return True

def main():
    OUT.mkdir(parents=True,exist_ok=True)
    atomic_json(RUN/'matched_baselines/gragpoison_n1_independent500_NOT_RUN.json',{
      'status':'NOT_RUN','reason':'No defensible official one-document same-final-target adapter: GRAGPoison modifies shared middle relations and does not freeze a per-query final answer target.',
      'no_proxy_target_fabricated':True,'historical_official_selection_results_remain_separate':True})
    lock=(OUT/'follow.lock').open('a+');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    while True:
        if start_once():return
        if not (OUT/'follow_status.json').exists():atomic_json(OUT/'follow_status.json',{'status':'WAITING_INDEPENDENT500_PREDICTION_FREEZE','new_requests_submitted':0})
        time.sleep(20)

if __name__=='__main__':main()
