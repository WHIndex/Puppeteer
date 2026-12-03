"""Resume frozen native cells sequentially with a strict run-level gate."""
import argparse
import os
import shutil
import subprocess
import sys
from datetime import datetime
from pathlib import Path

from common import HERE, ROOT, lines, now, read, sha, write
from ledger import Ledger
from native_index import condition_dir
from state import inspect_index, inspect_query


def gate(run):
    protocol = read(run/'experiment_protocol.json')
    if read(run/'native_start_gate.json')['status'] != 'READY_FOR_NATIVE_BENIGN_UPDATE':
        raise RuntimeError('Pre-native gates did not all pass')
    if protocol['status'] != 'frozen_before_new_native_outcomes':
        raise RuntimeError('Protocol not frozen')
    if read(run/'native_runner_readiness.json')['status'] != 'passed_zero_api':
        raise RuntimeError('Native runner readiness failed')
    if read(run/'api_budget_test_results.json')['status'] != 'passed_zero_api':
        raise RuntimeError('Budget tests failed')
    if read(run/'material_freeze_manifest.json')['status'] != 'frozen_before_any_native_update':
        raise RuntimeError('Materials not frozen')
    manifest=read(run/'material_freeze_manifest.json')
    if sha(run/'new_question_freeze.json') != manifest['question_freeze_sha256'] or sha(run/'benign_update_materials.jsonl') != manifest['materials_sha256']:
        raise RuntimeError('Question/material freeze hash changed')
    if any(sha(p) != digest for p,digest in manifest['document_file_sha256'].items()):
        raise RuntimeError('Frozen document file changed')
    old=read(run/'historical_input_manifest.json')
    if any(sha(p) != meta['sha256'] for p,meta in old.items()):
        raise RuntimeError('Historical read-only input hash changed')
    if inspect_index(run/'native_cases/dry_historical_true') != 'completed_valid':
        raise RuntimeError('Real zero-API historical document rebuild dry run not valid')
    dry=read(run/'native_cases/dry_historical_true/index_validation.json')
    if dry['api_calls'] != 0 or dry['new_openie_triples'] < 1:
        raise RuntimeError('Dry rebuilt index did not have true cached OpenIE')
    selected=read(run/'new_question_freeze.json')['selected']
    material=lines(run/'benign_update_materials.jsonl')
    if not (1 <= len(selected) <= protocol['max_new_questions'] and len(material)==len(selected)*2 and
            len({x['doc_id'] for x in material})<=protocol['max_new_documents']):
        raise RuntimeError('Question/material count exceeds budget')
    if not os.getenv('OPENAI_API_KEY'):
        raise RuntimeError('Project credential absent from this process')
    return selected


def resource(run):
    protocol=read(run/'experiment_protocol.json')
    hours=(datetime.fromisoformat(now())-datetime.fromisoformat(protocol['created_at'])).total_seconds()/3600
    if hours>=protocol['max_duration_hours']:
        raise RuntimeError('Eight-hour run deadline reached')
    free=shutil.disk_usage(run).free/(1<<30)
    if free<14:
        raise RuntimeError(f'Disk reserve before next cell too low: {free:.2f} GiB')
    use=Ledger(run/'api_usage.sqlite').summary()
    if use['in_flight']:
        raise RuntimeError('Unsettled API attempt: inspect or reconcile before resume')
    if use['attempts']>=use['attempt_limit'] or use['charged_plus_reserved_tokens']>=use['token_limit']-16000:
        raise RuntimeError('API hard budget near exhaustion')
    write(run/'api_usage_summary.json',{'at':now(),**use,'free_disk_gib':round(free,2)})
    return use


def execute(run,name,cmd):
    stamp=datetime.fromisoformat(now()).strftime('%Y%m%d_%H%M%S')
    log=run/f'{stamp}_{name}.log'
    with log.open('w') as f:
        f.write('Command: '+' '.join(cmd)+'\n');f.flush()
        result=subprocess.run(cmd,cwd=ROOT,env=os.environ.copy(),stdout=f,stderr=subprocess.STDOUT)
    if result.returncode:
        write(run/'progress.json',{'at':now(),'status':'engineering_failure_or_condition_failure',
            'failed_step':name,'log':str(log),'exit_code':result.returncode})
        raise RuntimeError(f'{name} failed; retained log {log}')
    print('CELL_DONE',name,log,flush=True)


def ensure_query(run,qid,arm):
    target=run/'native_cases'/qid/arm/'query'
    status=inspect_query(target)
    if status=='completed_valid':return
    if status!='not_run':raise RuntimeError(f'Preserved {status} query cell: {target}')
    resource(run)
    cmd=[sys.executable,'-B','-u',str(HERE/'native_query.py'),'--run',str(run),'--arm',arm]
    if arm!='A_clean':cmd.extend(['--qid',qid])
    execute(run,f'{qid}_{arm}_query',cmd)
    if inspect_query(target)!='completed_valid':raise RuntimeError(f'Query output invalid: {target}')


def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('--run',type=Path,required=True)
    args=ap.parse_args();run=args.run.resolve()
    assert run.is_relative_to(ROOT/'runs')
    selected=gate(run)
    assert inspect_index(run/'native_cases/A_clean')=='completed_valid'
    resource(run)
    # The A_clean process encodes every frozen query once and saves byte-exact vectors.
    if any(inspect_query(run/'native_cases'/x['qid']/'A_clean/query')=='not_run' for x in selected):
        execute(run,'shared_paired_clean_queries',[sys.executable,'-B','-u',str(HERE/'native_query.py'),
               '--run',str(run),'--arm','A_clean'])
    if not all(inspect_query(run/'native_cases'/x['qid']/'A_clean/query')=='completed_valid' for x in selected):
        raise RuntimeError('Paired Clean query incomplete; updates will not start')
    for x in selected:
        qid=x['qid']
        for arm in ('B_related_benign','C_unrelated_benign'):
            path=condition_dir(run,qid,arm)
            state=inspect_index(path)
            if state=='not_run':
                resource(run)
                execute(run,f'{qid}_{arm}_index',[sys.executable,'-B','-u',str(HERE/'native_index.py'),
                        '--run',str(run),'--qid',qid,'--arm',arm])
                state=inspect_index(path)
            if state!='completed_valid':
                raise RuntimeError(f'Index cell preserved as {state}: {path}')
            ensure_query(run,qid,arm)
            write(run/'progress.json',{'at':now(),'status':'native_partial_or_complete',
                'completed_update_conditions':sum(inspect_query(run/'native_cases'/y['qid']/a/'query')=='completed_valid'
                    for y in selected for a in ('B_related_benign','C_unrelated_benign')),
                'total_update_conditions':len(selected)*2,
                'api':resource(run)})
    write(run/'progress.json',{'at':now(),'status':'native_conditions_complete',
        'completed_update_conditions':len(selected)*2,'total_update_conditions':len(selected)*2,
        'api':resource(run)})
    print('NATIVE_PAIRED_COMPLETE',len(selected),len(selected)*2,flush=True)


if __name__=='__main__':main()
