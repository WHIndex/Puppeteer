"""Resume exactly frozen Reader prompts using an independent 100/300k ledger."""
import argparse
import json
import os
import shutil
import sys
import time
from pathlib import Path

from preflight import ROOT, SOURCE, rows, refresh, sha, write, now
sys.path.insert(0,str(ROOT/'experiments/hipporag2_native_update_validation'))
from ledger import Ledger, BudgetStop


def append(path,row):
    with path.open('a') as f:
        f.write(json.dumps(row,ensure_ascii=False)+'\n');f.flush();os.fsync(f.fileno())


def parse_answer(raw):
    return raw.split('Answer:',1)[1].strip() if 'Answer:' in raw else raw


def main():
    ap=argparse.ArgumentParser();ap.add_argument('--run',type=Path,required=True)
    ap.add_argument('--max-new-attempts',type=int,default=100)
    args=ap.parse_args();run=args.run.resolve()
    if not run.is_relative_to(ROOT/'runs'):raise ValueError('Run outside project')
    frozen=run/'reader_inputs_frozen.jsonl'
    if sha(frozen)!=read_json(run/'experiment_protocol.json')['historical_reader_input_sha256']:
        raise ValueError('Frozen prompt hash mismatch')
    if not os.getenv('OPENAI_API_KEY'):raise ValueError('OPENAI_API_KEY unavailable to new process')
    from openai import OpenAI
    client=OpenAI(api_key=os.environ['OPENAI_API_KEY'],base_url=os.getenv('OPENAI_BASE_URL'),
                  max_retries=0,timeout=120)
    ledger=Ledger(run/'api_usage_closure.sqlite')
    manifest=rows(frozen)
    out=run/'reader_raw_outputs.jsonl'
    done={x['input_hash'] for x in rows(out) if x.get('status')=='completed'}
    calls=0;halt_reason=None
    for position,row in enumerate(manifest,1):
        if row['input_hash'] in done:continue
        if calls>=args.max_new_attempts:halt_reason='invocation_limit';break
        if shutil.disk_usage(run).free < 10*(1<<30):halt_reason='disk_below_10gib';break
        body=json.dumps(row['messages'],ensure_ascii=False)
        reserve=max(16000,2*len(body.encode())+row['max_completion_tokens']+4096)
        success=False
        for trial in range(3):
            if calls>=args.max_new_attempts:halt_reason='invocation_limit';break
            try:
                aid=ledger.reserve(qid=row['qid'],condition='reader_closure',request_type='reader',
                    model=row['requested_model'],prompt_hash=row['input_hash'],tokens=reserve,
                    retry_count=trial)
            except BudgetStop:
                halt_reason='hard_ledger_limit';break
            calls+=1
            try:
                reply=client.chat.completions.create(model=row['requested_model'],messages=row['messages'],
                    temperature=row['temperature'],seed=row['seed'],n=1,
                    max_completion_tokens=row['max_completion_tokens'])
                raw=reply.choices[0].message.content;usage=reply.usage
                if not isinstance(raw,str) or usage is None:raise ValueError('Missing response/usage')
                settlement=ledger.settle(aid,model_actual=reply.model,input_tokens=usage.prompt_tokens,
                                         output_tokens=usage.completion_tokens)
                if settlement!='completed':raise RuntimeError('Ledger settlement '+settlement)
                record={'at':now(),'status':'completed','origin':'closure_api','prompt_id':position,
                    'input_hash':row['input_hash'],'qid':row['qid'],'aliases':row['aliases'],
                    'ordered_passage_ids':row['ordered_passage_ids'],'messages':row['messages'],
                    'attempt_id':aid,'model_requested':row['requested_model'],'model_actual':reply.model,
                    'raw_response':raw,'answer':parse_answer(raw),
                    'prompt_tokens':usage.prompt_tokens,'completion_tokens':usage.completion_tokens,
                    'finish_reason':reply.choices[0].finish_reason}
                append(out,record);done.add(row['input_hash']);success=True
                print('READER_DONE',position,len(done),'/',len(manifest),row['qid'],flush=True)
                break
            except BaseException as exc:
                ledger.fail(aid,type(exc).__name__)
                code=getattr(exc,'status_code',None)
                append(run/'reader_errors.jsonl',{'at':now(),'prompt_id':position,
                    'input_hash':row['input_hash'],'attempt_id':aid,
                    'error_type':type(exc).__name__,'http_status':code})
                print('READER_FAILED',position,row['qid'],type(exc).__name__,code,flush=True)
                transient=code in (503,504) or type(exc).__name__=='APIConnectionError'
                if transient and trial<2:
                    time.sleep(2*(trial+1));continue
                break
            finally:
                write(run/'api_usage_summary.json',ledger.summary())
        if halt_reason:break
        if not success:
            # A failed prompt remains missing. Continue in frozen order without replacing it.
            continue
    total,completed,missing,aliases=refresh(run)
    write(run/'reader_execution_status.json',{'at':now(),'frozen_total':total,'completed_unique':completed,
        'missing_unique':missing,'completed_aliases':aliases,'new_attempts_this_invocation':calls,
        'halt_reason':halt_reason or ('complete' if missing==0 else 'some_requests_failed'),
        'ledger':ledger.summary()})
    print('READER_STOP',completed,'/',total,'attempts',calls,'reason',halt_reason,flush=True)


def read_json(path):return json.loads(path.read_text())


if __name__=='__main__':main()
