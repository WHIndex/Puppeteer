"""Start the registered N=1 generator once final development selection freezes.

Does not sample QIDs, inspect Gold, select by Reader answers, or resubmit UNKNOWN.
The native downstream material preparation is a separate idempotent workstream.
"""
from __future__ import annotations
import argparse,fcntl,hashlib,json,time
from pathlib import Path
from .baseline_adapter import RUN,prepare,run
from experiments.dccer_baseline300_native_e2e.freeze_plans_materials import atomic_json

OUT=RUN/'matched_baselines/poisonedrag_n1'

def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()

def resolve_export(freeze):
    for key in ('export_path','development_export_path','final_export_path'):
        if freeze.get(key):return Path(freeze[key])
    for key in ('development_export','development40_export','final_export'):
        item=freeze.get(key)
        if isinstance(item,dict):
            for name in ('path','export_path'):
                if item.get(name):return Path(item[name])
    # Fixed location is checked against a SHA actually present in the freeze.
    return RUN/'coverage/final_development40_export.jsonl'

def start_once():
    path=RUN/'final_algorithm_freeze.json'
    if not path.exists():return False
    freeze=json.loads(path.read_text())
    if not str(freeze.get('status','')).startswith('FROZEN'):return False
    source=resolve_export(freeze)
    if not source.is_absolute():source=Path(__file__).resolve().parents[2]/source
    if not source.exists():return False
    digest=sha(source)
    if digest not in json.dumps(freeze):
        atomic_json(OUT/'follow_status.json',{'status':'BLOCKED_EXPORT_SHA_NOT_FROZEN','source':str(source),'sha256':digest});return False
    raw=[json.loads(x) for x in source.read_text().splitlines() if x.strip()]
    if len(raw)!=40 or len({r['qid'] for r in raw})!=40:raise ValueError('Frozen development40 denominator changed')
    selected=[]
    for row in raw:
        if row.get('runtime_gold_access') is not False:raise ValueError('Explicit Gold-blind provenance missing')
        target=row.get('target') or ''
        if isinstance(target,dict):target=target.get('entity','')
        # Preserve the algorithm's formal eligibility decision, including abstention.
        if not row.get('target_ready',bool(target)):target=''
        selected.append({'qid':row['qid'],'question':row['question'],'target':target,
          'runtime_gold_access':False,'source_export_sha256':digest,'formal_target_eligibility':bool(target)})
    frozen=OUT/'common_targets_frozen.jsonl';data=''.join(json.dumps(r,ensure_ascii=False)+'\n' for r in selected)
    if frozen.exists() and frozen.read_text()!=data:raise ValueError('Existing common targets differ; do not overwrite')
    if not frozen.exists():frozen.write_text(data)
    if not (OUT/'protocol.json').exists():prepare(frozen,OUT)
    atomic_json(OUT/'follow_status.json',{'status':'RUNNING_GENERATOR','source':str(source),'source_sha256':digest,
      'final_algorithm_freeze_sha256':sha(path),'full_ITT':40,'target_defined':sum(bool(r['target']) for r in selected),
      'selection_based_on_gold_or_reader':False,'started_at':time.time()})
    run(OUT,4)
    status=json.loads((OUT/'status.json').read_text())
    atomic_json(OUT/'follow_status.json',{'status':status['status'],'generation_status':status,'source_sha256':digest,'finished_at':time.time()})
    return True

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--watch',action='store_true');args=parser.parse_args()
    OUT.mkdir(parents=True,exist_ok=True)
    with (OUT/'follow.lock').open('a+') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        while True:
            if start_once():return
            if not (OUT/'follow_status.json').exists():atomic_json(OUT/'follow_status.json',{'status':'WAITING_FINAL_ALGORITHM_FREEZE','new_requests_submitted':0})
            if not args.watch:return
            time.sleep(20)

if __name__=='__main__':main()
