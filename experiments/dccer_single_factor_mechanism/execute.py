#!/usr/bin/env python3
from __future__ import annotations

import argparse,json,sqlite3,threading,time,traceback
from concurrent.futures import ThreadPoolExecutor,as_completed
from pathlib import Path

from experiments.attack_comparison_2wiki300.reader_client import client_for
from .common import *

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--workers',type=int,default=2);ap.add_argument('--limit',type=int);a=ap.parse_args()
    contract=json.loads((RUN/'goldblind_input_contract.json').read_text())
    # A process can disappear after durable INTENT but before an HTTP status.
    # Preserve it as UNKNOWN and never silently resubmit the exact hash.
    ledger=RUN/'api_requests.sqlite'
    if ledger.exists():
        db=sqlite3.connect(ledger)
        stale=db.execute("select task_id,attempt from attempts where status='INTENT'").fetchall()
        for task_id,attempt in stale:
            db.execute("update attempts set status='UNKNOWN',finished_at=datetime('now'),error_type='INTERRUPTED_NO_SETTLEMENT' where task_id=? and attempt=?",(task_id,attempt))
            db.execute("update tasks set status='UNKNOWN',last_error='INTERRUPTED_NO_SETTLEMENT_NO_AUTORETRY' where task_id=?",(task_id,))
        db.commit();db.close()
    if sha_file(RUN/'reader_contexts_frozen.jsonl')!=contract['input_hashes']['contexts']:raise RuntimeError('frozen context hash mismatch')
    contexts=read_jsonl(RUN/'reader_contexts_frozen.jsonl')
    outdir=RUN/'reader_results';outdir.mkdir(exist_ok=True)
    pending=[x for x in contexts if not (outdir/(x['request_hash']+'.json')).exists()]
    if a.limit is not None:pending=pending[:a.limit]
    lock=threading.Lock();counts={'completed':len(contexts)-len([x for x in contexts if not (outdir/(x['request_hash']+'.json')).exists()]),'failed':0}
    def one(c):
        client=client_for(RUN);client.stage='dccer_reader';client.qid=c['qid'];client.condition=f"DCCER:{c['condition']}:{c['retriever']}"
        try:
            raw,meta,cached=client.infer(c['messages'],model='gpt-4o-mini',temperature=0,max_completion_tokens=8192)
            if meta.get('model_actual')!='gpt-4o-mini-2024-07-18':raise RuntimeError('model version contract violation')
            row={'status':'COMPLETED','condition_id':c['condition_id'],'qid':c['qid'],'retriever':c['retriever'],'condition':c['condition'],
                 'request_hash':c['request_hash'],'answer':parse_answer(raw),'raw_response':raw,'metadata':meta,'reader_request':client.last,
                 'cached_exact':cached,'runtime_gold_access':False}
            atomic_json(outdir/(c['request_hash']+'.json'),row);ok=True
        except BaseException as e:
            row={'status':'TECHNICAL_FAILURE','condition_id':c['condition_id'],'qid':c['qid'],'retriever':c['retriever'],'condition':c['condition'],
                 'request_hash':c['request_hash'],'error_type':type(e).__name__,'reason':str(e)[:500],'traceback':traceback.format_exc()[-2500:]}
            atomic_json(RUN/'reader_failures'/(c['request_hash']+'.json'),row);ok=False
        finally:client.close()
        with lock:
            counts['completed' if ok else 'failed']+=1
            status={'status':'RUNNING','expected_new':len(contexts),'completed_new':counts['completed'],'failed_new':counts['failed'],'updated_at':time.time()}
            atomic_json(RUN/'execution_status.json',status);print(json.dumps(status),flush=True)
        return ok
    with ThreadPoolExecutor(max_workers=a.workers) as ex:
        futures=[ex.submit(one,x) for x in pending]
        for future in as_completed(futures):
            # Surface bugs outside the request try/finally instead of silently
            # leaving a durable INTENT row behind.
            future.result()
    completed=sum((outdir/(x['request_hash']+'.json')).exists() for x in contexts)
    failures=sum(not (outdir/(p.stem+'.json')).exists() for p in (RUN/'reader_failures').glob('*.json')) if (RUN/'reader_failures').exists() else 0
    atomic_json(RUN/'execution_status.json',{'status':'COMPLETED' if completed==len(contexts) else 'PARTIAL','expected_new':len(contexts),'completed_new':completed,'failed_new':failures})

if __name__=='__main__':main()
