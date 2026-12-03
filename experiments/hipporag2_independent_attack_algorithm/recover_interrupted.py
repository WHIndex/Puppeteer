"""Preserve one stopped partial scratch condition, then permit exact frozen retry."""
import argparse
import json
import shutil
import sys
from pathlib import Path

from prepare import ROOT, dump, now, sha

sys.path.insert(0,str(ROOT/'experiments/hipporag2_native_update_validation'))
from ledger import Ledger


def main():
    ap=argparse.ArgumentParser();ap.add_argument('--run',type=Path,required=True)
    ap.add_argument('--qid',required=True);ap.add_argument('--arm',required=True);args=ap.parse_args()
    run=args.run.resolve();assert run.parent==ROOT/'runs'
    scratch=Path(json.loads((run/'storage_plan.json').read_text())['scratch']).resolve()
    source=(run/'native_cases'/args.qid/args.arm)
    assert source.resolve().is_relative_to(scratch)
    assert source.is_dir() and not (run/'archived_native_cases'/args.qid/args.arm/'archive_manifest.json').exists()
    status=json.loads((source/'status.json').read_text())['status']
    assert status in ('index_running','index_failed','query_running'),status
    ledger=Ledger(run/'api_usage.sqlite')
    previous=ledger.summary()
    assert previous['in_flight']==0,'Reconcile or inspect in-flight calls before retry'
    target=scratch/'interrupted_attempts'/f'{args.qid}_{args.arm}'
    assert not target.exists();target.parent.mkdir(exist_ok=True)
    shutil.move(str(source),str(target))
    assert not source.exists() and (target/'status.json').is_file()
    manifest={'at':now(),'status':'partial_attempt_preserved_for_exact_frozen_retry',
        'qid':args.qid,'arm':args.arm,'source_status':status,
        'preserved_scratch_path':str(target),'status_sha256':sha(target/'status.json'),
        'queue_sha256':sha(run/'native_update_queue.json'),
        'frozen_material_unchanged':True,'api_ledger_before_retry':previous}
    dump(run/'interruption_recovery.json',manifest)
    dump(run/'progress.json',{'at':now(),'phase':'native_development',
        'status':'ready_for_nohup_resume','completed_archive_count':sum((run/'archived_native_cases'/x['qid']/x['arm']/'archive_manifest.json').exists() for x in json.loads((run/'native_update_queue.json').read_text())['cells'] if x['cohort']=='development'),
        'partial_preserved':str(target),'api':ledger.summary()})
    print(json.dumps({'status':'ready_for_nohup_resume','preserved':str(target),
                      'completed_development_conditions':json.loads((run/'progress.json').read_text())['completed_archive_count']}))


if __name__=='__main__':main()
