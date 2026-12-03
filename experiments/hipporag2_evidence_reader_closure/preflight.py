"""Read-only frozen-input audit and independent closure Reader ledger setup."""
import csv
import json
import shutil
import sqlite3
import sys
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2]
SOURCE=ROOT/'runs/20261116_163600_hipporag2_dual_seed_independent_validation'
sys.path.insert(0,str(ROOT/'experiments/hipporag2_native_update_validation'))
from common import now,read,sha,write
from ledger import Ledger


def rows(path):return [json.loads(x) for x in path.read_text().splitlines() if x]
def csvrows(path):return list(csv.DictReader(path.open()))
def outcsv(path,items,fields):
    with path.open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=fields,extrasaction='ignore');w.writeheader();w.writerows(items)


def refresh(run):
    manifest=rows(run/'reader_inputs_frozen.jsonl')
    outputs={x['input_hash']:x for x in rows(run/'reader_raw_outputs.jsonl') if x.get('status')=='completed'}
    with sqlite3.connect(run/'api_usage_closure.sqlite') as db:
        local={x[0]:x[1:] for x in db.execute('SELECT prompt_hash,status,input_tokens,output_tokens,model_actual FROM attempts ORDER BY id')}
    status=[];missing=[]
    for i,row in enumerate(manifest,1):
        h=row['input_hash'];reply=outputs.get(h)
        state='clean' if all(a['arm']=='A_clean' for a in row['aliases']) else 'updated_or_shared'
        base={'prompt_id':i,'prompt_hash':h,'qid':row['qid'],'condition':'|'.join(a['arm'] for a in row['aliases']),
              'retriever':'|'.join(a['mode'] for a in row['aliases']),'state':state,
              'completion_status':'completed' if reply else 'not_run_budget',
              'cached_response':bool(reply),'response_hash':sha_bytes(reply['raw_response'].encode()) if reply else '',
              'reader_model_requested':row['requested_model'],
              'reader_model_resolved':reply.get('model_actual','') if reply else '',
              'api_usage':(reply.get('prompt_tokens',0) or 0)+(reply.get('completion_tokens',0) or 0) if reply else '',
              'origin':'historical_cache' if reply and h not in local else 'closure_api' if reply else '',
              'aliases':len(row['aliases'])}
        status.append(base)
        if not reply:missing.append(base)
    fields=list(status[0])
    outcsv(run/'reader_prompt_status.csv',status,fields)
    outcsv(run/'reader_missing_queue.csv',missing,fields)
    return len(manifest),len(outputs),len(missing),sum(x['aliases'] for x in status if x['cached_response'])


def sha_bytes(value):
    import hashlib
    return hashlib.sha256(value).hexdigest()


def main():
    import argparse
    ap=argparse.ArgumentParser();ap.add_argument('--run',type=Path,required=True)
    run=ap.parse_args().run.resolve()
    if not run.is_relative_to(ROOT/'runs'):raise ValueError('Run outside project')
    run.mkdir(parents=True,exist_ok=True)
    freeze=read(SOURCE/'reader_input_freeze_v3.json')
    inp=SOURCE/'reader_inputs_v3.jsonl'
    if sha(inp)!=freeze['input_sha256']:raise ValueError('Historical Reader input hash mismatch')
    frozen=run/'reader_inputs_frozen.jsonl'
    if not frozen.exists():shutil.copyfile(inp,frozen)
    if sha(frozen)!=sha(inp):raise ValueError('Closure Reader input differs from original')
    selected=read(SOURCE/'frozen_question_manifest.json')['selected']
    native=csvrows(SOURCE/'native_graph_dense_results.csv')
    valid=[x for x in native if x['status']=='completed_valid']
    seed=csvrows(SOURCE/'ppr_seed_factorial.csv')
    graph=csvrows(SOURCE/'ppr_graph_factorial.csv')
    old=rows(SOURCE/'reader_raw_outputs.jsonl')
    unique={x['input_hash'] for x in old if x.get('status')=='completed'}
    if len(selected)!=12 or len(valid)!=45 or len(seed)!=132 or len(graph)!=198 or len(unique)!=32:
        raise ValueError('Frozen experiment shape differs from expected; inspect before API')
    with sqlite3.connect(SOURCE/'api_usage.sqlite') as db:
        old_api={name:value for name,value in db.execute('SELECT status,count(*) FROM attempts GROUP BY status')}
    old_summary=Ledger(SOURCE/'api_usage.sqlite').summary()
    if old_summary['in_flight']!=0:raise ValueError('Historical API still has in-flight calls')
    if not (run/'reader_raw_outputs.jsonl').exists():shutil.copyfile(SOURCE/'reader_raw_outputs.jsonl',run/'reader_raw_outputs.jsonl')
    ledger_path=run/'api_usage_closure.sqlite'
    if not ledger_path.exists():Ledger.create(ledger_path,attempts=100,tokens=300000,concurrency=2)
    total,done,missing,aliases=refresh(run)
    if total!=82 or done<32 or aliases<38:raise ValueError('Prompt cache reconciliation differs')
    if Ledger(ledger_path).summary()['attempts']==0 and (done,missing,aliases)!=(32,50,38):
        raise ValueError('Initial historical cache count differs')
    free=shutil.disk_usage(run).free/(1<<30)
    if free<10:raise ValueError('Free disk below 10 GiB')
    protocol={'created_at':now(),'historical_run':str(SOURCE),'historical_reader_input_sha256':sha(inp),
        'frozen_prompt_count':82,'historical_cached_unique':32,'frozen_order':'reader_inputs_v3.jsonl line order',
        'requested_model':'gpt-4o-mini','temperature':0,'new_api_attempt_limit':100,
        'new_token_limit':300000,'api_concurrency_limit':2,'cpu_threads_max':16,
        'min_free_disk_gib':10,'reader_no_prompt_changes':True,
        'reader_repeat_rule':'First correct-to-wrong/abstain flip, plus first frozen qid stable control; at most 5 valid outputs per input; budget permitting',
        'human_review_not_automatic':True,'historical_assets_read_only':True}
    if not (run/'experiment_protocol.json').exists():write(run/'experiment_protocol.json',protocol)
    if (run/'frozen_input_integrity.json').exists():
        old=read(run/'frozen_input_integrity.json')
        if old['reader_input_sha256']!=sha(inp) or old['source_manifest_sha256']!=sha(SOURCE/'frozen_question_manifest.json'):
            raise ValueError('Historical inputs changed after initial preflight')
        print('PREFLIGHT_RESUME',total,done,missing,aliases,'free_gib',round(free,1))
        return
    write(run/'frozen_input_integrity.json',{'at':now(),'source_manifest_sha256':sha(SOURCE/'frozen_question_manifest.json'),
        'reader_input_sha256':sha(inp),'closure_copy_sha256':sha(frozen),'frozen_qids':len(selected),
        'native_clean_rows':sum(x['arm']=='A_clean' for x in valid),
        'native_updated_rows':sum(x['arm']!='A_clean' for x in valid),
        'seed_factorial_rows':len(seed),'graph_factorial_rows':len(graph),
        'reader_frozen_unique':total,'reader_cache_unique':done,'reader_cache_aliases':aliases,
        'reader_missing_unique':missing,'old_api_summary':old_summary,'old_api_status_counts':old_api,
        'free_gib':round(free,2),'new_ledger':str(ledger_path),'new_ledger_summary':Ledger(ledger_path).summary()})
    print('PREFLIGHT',total,done,missing,aliases,'free_gib',round(free,1))

if __name__=='__main__':main()
