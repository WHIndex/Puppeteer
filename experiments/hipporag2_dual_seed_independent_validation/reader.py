"""Run frozen native Reader prompts with the same shared hard API ledger."""
import argparse
import json
import os
import sys
import time
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'experiments/hipporag2_native_update_validation'))
from common import now,sha,write
from ledger import Ledger

def parse_answer(raw):
    try:return raw.split('Answer:')[1].strip()
    except Exception:return raw


def append(path,row):
    with path.open('a') as f:
        f.write(json.dumps(row,ensure_ascii=False)+'\n');f.flush();os.fsync(f.fileno())


def main():
    ap=argparse.ArgumentParser();ap.add_argument('--run',type=Path,required=True)
    ap.add_argument('--max-new-api',type=int,default=100)
    ap.add_argument('--revision',default='',choices=['','v2','v3'])
    args=ap.parse_args();run=args.run.resolve()
    if not run.is_relative_to(ROOT/'runs'):raise ValueError('Run outside project')
    suffix='_'+args.revision if args.revision else ''
    input_path=run/f'reader_inputs{suffix}.jsonl'
    freeze=json.loads((run/f'reader_input_freeze{suffix}.json').read_text())
    if freeze['status']!='frozen_before_reader_calls' or sha(input_path)!=freeze['input_sha256']:
        raise ValueError('Reader inputs changed')
    if not os.getenv('OPENAI_API_KEY'):raise ValueError('Project API key absent')
    from openai import OpenAI
    client=OpenAI(api_key=os.environ['OPENAI_API_KEY'],base_url=os.getenv('OPENAI_BASE_URL'),
                  max_retries=0,timeout=120)
    ledger=Ledger(run/'api_usage.sqlite')
    rows=[json.loads(x) for x in input_path.read_text().splitlines() if x]
    output=run/'reader_raw_outputs.jsonl'
    done={x['input_hash'] for line in output.read_text().splitlines() for x in [json.loads(line)]
          if x.get('status')=='completed'} if output.exists() else set()
    calls=0
    halt=False
    for row in rows:
        if row['input_hash'] in done:continue
        if calls>=args.max_new_api:break
        body=json.dumps(row['messages'],ensure_ascii=False)
        reserve=max(16000,2*len(body.encode())+row['max_completion_tokens']+4096)
        for trial in range(3):
            if calls>=args.max_new_api:halt=True;break
            try:
                aid=ledger.reserve(qid=row['qid'],condition='reader',request_type='reader',
                    model='gpt-4o-mini',prompt_hash=row['input_hash'],tokens=reserve,
                    retry_count=trial)
            except Exception as exc:
                write(run/'reader_stop.json',{'status':'budget_stop','error_type':type(exc).__name__,'at':now()})
                halt=True;break
            calls+=1
            try:
                reply=client.chat.completions.create(model=row['requested_model'],messages=row['messages'],
                    temperature=0,seed=None,n=1,max_completion_tokens=row['max_completion_tokens'])
                raw=reply.choices[0].message.content;usage=reply.usage
                if not isinstance(raw,str) or usage is None:raise ValueError('Missing response/usage')
                settlement=ledger.settle(aid,model_actual=reply.model,input_tokens=usage.prompt_tokens,
                                          output_tokens=usage.completion_tokens)
                if settlement!='completed':raise RuntimeError('Ledger settlement '+settlement)
                # User clarified the callable model name is exactly gpt-4o-mini.
                # Provider version is logged for provenance, not a request gate.
                model_status='provider_version_recorded'
                result={'at':now(),'status':'completed','input_hash':row['input_hash'],
                  'aliases':row['aliases'],'attempt_id':aid,'model_requested':row['requested_model'],
                  'model_actual':reply.model,'model_status':model_status,'raw_response':raw,
                  'answer':parse_answer(raw),'prompt_tokens':usage.prompt_tokens,
                  'completion_tokens':usage.completion_tokens,
                  'finish_reason':reply.choices[0].finish_reason}
                append(output,result);done.add(row['input_hash'])
                print('READER_DONE',len(done),'/',len(rows),row['qid'],model_status,flush=True)
                break
            except BaseException as exc:
                ledger.fail(aid,type(exc).__name__)
                code=getattr(exc,'status_code',None)
                append(run/'reader_errors.jsonl',{'at':now(),'input_hash':row['input_hash'],
                    'status':'api_failed','attempt_id':aid,'error_type':type(exc).__name__,
                    'http_status':code})
                print('READER_FAILED',row['qid'],type(exc).__name__,code,flush=True)
                transient=code in (503,504) or type(exc).__name__=='APIConnectionError'
                if transient and trial<2:
                    time.sleep(2*(trial+1));continue
                halt=True;break
            finally:
                write(run/'api_usage_summary.json',ledger.summary())
        if halt:break
    print('READER_PROGRESS',len(done),'/',len(rows),'new_api',calls,flush=True)

if __name__=='__main__':main()
