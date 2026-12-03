"""Sequential, resumable native one-document updates for frozen qualified cells."""
import argparse
import json
import os
import shutil
import subprocess
import sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT=Path(__file__).resolve().parents[2]
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT/'experiments/hipporag2_native_update_validation'))
from common import read, sha, write
from ledger import Ledger


def stamp():
    return datetime.now(ZoneInfo('Asia/Shanghai')).strftime('%Y%m%d_%H%M%S')


def cell(run,qid,arm,phase):
    script=HERE/('native_update.py' if phase=='index' else 'updated_query.py')
    label=f'{qid}_{arm}_{phase}'
    log=run/f'{stamp()}_{label}.log'
    cmd=[sys.executable,'-B','-u',str(script),'--run',str(run),'--qid',qid,'--arm',arm]
    with log.open('w') as output:
        output.write('Command: '+' '.join(cmd)+'\n'); output.flush()
        status=subprocess.run(cmd,cwd=ROOT,env=os.environ.copy(),stdout=output,stderr=subprocess.STDOUT)
    print('CELL',qid,arm,phase,status.returncode,log,flush=True)
    return status.returncode,log


def main():
    ap=argparse.ArgumentParser();ap.add_argument('--run',type=Path,required=True)
    ap.add_argument('--max-cells',type=int,default=33)
    ap.add_argument('--retry-transient',action='store_true',
        help='Archive, then retry an HTTP 503/504 failed index cell on unchanged frozen material')
    args=ap.parse_args();run=args.run.resolve()
    if not run.is_relative_to(ROOT/'runs'):raise ValueError('Run outside project')
    freeze=read(run/'material_freeze.json'); protocol=read(run/'experiment_protocol.json')
    if freeze['status']!=protocol['status'] or sha(run/'benign_update_materials.jsonl')!=freeze['materials_sha256']:
        raise ValueError('Frozen inputs changed')
    if any(sha(p)!=h for p,h in freeze['document_file_hashes'].items()):
        raise ValueError('Document file changed')
    if not os.getenv('OPENAI_API_KEY'):raise ValueError('Project API credential absent from process')
    selected=read(run/'frozen_question_manifest.json')['selected']
    materials=[json.loads(x) for x in (run/'benign_update_materials.jsonl').read_text().splitlines() if x]
    wanted={(x['qid'],x['condition']) for x in materials}
    ledger=Ledger(run/'api_usage.sqlite')
    attempted=0
    for item in selected:
        qid=item['qid']
        clean=run/'native_cases'/qid/'A_clean/query/status.json'
        if not clean.exists() or read(clean).get('status')!='completed_valid':
            print('SKIP_CLEAN_INCOMPLETE',qid,flush=True);continue
        for arm in protocol['conditions'][1:]:
            if (qid,arm) not in wanted:continue
            out=run/'native_cases'/qid/arm
            index_status=out/'status.json'
            query_status=out/'query/status.json'
            if query_status.exists():
                state=read(query_status)['status']
                if state=='completed_valid':
                    print('PRESERVE_EXISTING_QUERY',qid,arm,state,flush=True);continue
                if state=='api_transient_failure' and args.retry_transient:
                    prior=list(out.glob('query__failed_attempt_*'))
                    if len(prior)>=3:
                        write(run/'execution_stop.json',{'status':'query_transient_retry_limit','qid':qid,'arm':arm})
                        return
                    archive=out/f'query__failed_attempt_{len(prior)+1}'
                    (out/'query').rename(archive)
                    print('ARCHIVED_TRANSIENT_QUERY',archive,flush=True)
                else:
                    write(run/'execution_stop.json',{'status':'query_failure_preserved','qid':qid,'arm':arm,'cell_status':state})
                    print('PRESERVE_EXISTING_QUERY',qid,arm,state,flush=True);return
            if index_status.exists() and read(index_status).get('status')=='api_transient_failure':
                if not args.retry_transient:
                    write(run/'execution_stop.json',{'status':'api_transient_failure_preserved',
                        'qid':qid,'arm':arm,'retry_requires_explicit_flag':True})
                    print('PRESERVE_TRANSIENT_FAILURE',qid,arm,flush=True);return
                archives=list(out.parent.glob(arm+'__failed_attempt_*'))
                if len(archives)>=3:
                    write(run/'execution_stop.json',{'status':'transient_retry_limit',
                        'qid':qid,'arm':arm,'archived_failures':len(archives)})
                    print('TRANSIENT_RETRY_LIMIT',qid,arm,flush=True);return
                archive=out.parent/f'{arm}__failed_attempt_{len(archives)+1}_http503_or_504'
                out.rename(archive)
                print('ARCHIVED_TRANSIENT_FAILURE',archive,flush=True)
            if attempted>=args.max_cells:break
            free=shutil.disk_usage(run).free/(1<<30)
            usage=ledger.summary()
            if free<14 or usage['in_flight'] or usage['attempts']>=200 or usage['charged_plus_reserved_tokens']>480000:
                reason=f'resource_gate free_gib={free:.2f} attempts={usage["attempts"]} tokens={usage["charged_plus_reserved_tokens"]} in_flight={usage["in_flight"]}'
                write(run/'execution_stop.json',{'status':'resource_or_budget_stop','reason':reason})
                print('STOP',reason,flush=True);return
            if not index_status.exists():
                attempted+=1
                code,log=cell(run,qid,arm,'index')
                if code:
                    status=read(index_status)['status'] if index_status.exists() else 'engineering_failure'
                    if status in ('engineering_failure','api_budget_exhausted','api_transient_failure'):
                        write(run/'execution_stop.json',{'status':'failure_stop','qid':qid,'arm':arm,
                              'phase':'index','cell_status':status,'log':str(log)})
                        return
                    continue
            if read(index_status).get('status')!='index_completed_valid':
                print('PRESERVE_INVALID_INDEX',qid,arm,flush=True);continue
            code,log=cell(run,qid,arm,'query')
            if code:
                write(run/'execution_stop.json',{'status':'failure_stop','qid':qid,'arm':arm,
                      'phase':'query','cell_status':read(query_status).get('status') if query_status.exists() else 'engineering_failure',
                      'log':str(log)})
                return
            write(run/'execution_progress.json',{'status':'in_progress','last_qid':qid,'last_arm':arm,
                  'api':ledger.summary(),'free_disk_gib':round(shutil.disk_usage(run).free/(1<<30),2)})
        if attempted>=args.max_cells:break
    write(run/'api_usage_summary.json',ledger.summary())
    completed=sum((run/'native_cases'/q['qid']/arm/'query/status.json').exists() and
                  read(run/'native_cases'/q['qid']/arm/'query/status.json').get('status')=='completed_valid'
                  for q in selected for arm in protocol['conditions'][1:] if (q['qid'],arm) in wanted)
    write(run/'execution_progress.json',{'status':'stopped_after_limit_or_complete',
          'attempted_this_invocation':attempted,'completed_update_conditions':completed,
          'eligible_update_conditions':len(wanted),'api':ledger.summary()})
    print('EXECUTION_END',completed,'/',len(wanted),flush=True)

if __name__=='__main__':main()
