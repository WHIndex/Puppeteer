"""Run the six frozen q4 causal contexts, five valid outputs each."""
import argparse
import json
import os
import shutil
import sys
import time
from pathlib import Path

from prepare import ROOT,sha,write,now,jlines
sys.path.insert(0,str(ROOT/'experiments/hipporag2_native_update_validation'))
from ledger import Ledger,BudgetStop


def append(path,row):
    with path.open('a') as f:
        f.write(json.dumps(row,ensure_ascii=False)+'\n');f.flush();os.fsync(f.fileno())


def main():
    ap=argparse.ArgumentParser();ap.add_argument('--run',type=Path,required=True)
    args=ap.parse_args();run=args.run.resolve()
    if not run.is_relative_to(ROOT/'runs'):raise ValueError('Run outside project')
    protocol=json.loads((run/'reader_causal_protocol_frozen.json').read_text())
    manifest_file=run/'reader_counterfactual_manifest.json'
    if sha(manifest_file)!=protocol['frozen_manifest_sha256']:
        raise ValueError('Causal manifest changed after freeze')
    manifest=json.loads(manifest_file.read_text());conditions=manifest['conditions']
    if [x['condition_id'] for x in conditions]!=protocol['condition_order']:
        raise ValueError('Condition order differs')
    if not os.getenv('OPENAI_API_KEY'):raise ValueError('OPENAI_API_KEY unavailable to process')
    from openai import OpenAI
    client=OpenAI(api_key=os.environ['OPENAI_API_KEY'],base_url=os.getenv('OPENAI_BASE_URL'),
                  max_retries=0,timeout=120)
    ledger=Ledger(run/'api_usage.sqlite');out=run/'reader_causal_raw_outputs.jsonl'
    done=jlines(out) if out.exists() else []
    stop=None
    for c in conditions:
        valid=sum(x.get('status')=='completed' and x['condition_id']==c['condition_id'] for x in done)
        while valid<c['planned_valid_repeats']:
            if shutil.disk_usage(run).free<10*(1<<30):stop='disk_below_10_gib';break
            body=json.dumps(c['messages'],ensure_ascii=False)
            reserve=max(16000,2*len(body.encode())+c['max_completion_tokens']+4096)
            success=False
            for trial in range(3):
                try:
                    aid=ledger.reserve(qid=c['qid'],condition=c['condition_id'],
                        request_type='reader_causal',model=c['requested_model'],
                        prompt_hash=c['new_prompt_hash'],tokens=reserve,retry_count=trial)
                except BudgetStop:
                    stop='hard_budget_limit';break
                try:
                    reply=client.chat.completions.create(model=c['requested_model'],
                        messages=c['messages'],temperature=c['temperature'],seed=c['seed'],
                        n=c['n'],max_completion_tokens=c['max_completion_tokens'])
                    raw=reply.choices[0].message.content;usage=reply.usage
                    if not isinstance(raw,str) or usage is None:
                        raise ValueError('Response or usage absent')
                    if ledger.settle(aid,model_actual=reply.model,input_tokens=usage.prompt_tokens,
                                         output_tokens=usage.completion_tokens)!='completed':
                        raise RuntimeError('Ledger settlement failed')
                    item={'at':now(),'status':'completed','condition_id':c['condition_id'],
                        'repeat_ordinal':valid+1,'qid':c['qid'],'prompt_hash':c['new_prompt_hash'],
                        'ordered_doc_ids':c['ordered_doc_ids'],'messages':c['messages'],
                        'attempt_id':aid,'model_requested':c['requested_model'],'model_actual':reply.model,
                        'raw_response':raw,
                        'answer':raw.split('Answer:',1)[1].strip() if 'Answer:' in raw else raw,
                        'prompt_tokens':usage.prompt_tokens,'completion_tokens':usage.completion_tokens,
                        'finish_reason':reply.choices[0].finish_reason}
                    append(out,item);done.append(item);valid+=1;success=True
                    print('CAUSAL_READER_DONE',c['condition_id'],valid,'/5',item['answer'][:80],flush=True)
                    break
                except BaseException as exc:
                    ledger.fail(aid,type(exc).__name__)
                    code=getattr(exc,'status_code',None)
                    append(run/'reader_causal_errors.jsonl',{'at':now(),'condition_id':c['condition_id'],
                        'prompt_hash':c['new_prompt_hash'],'attempt_id':aid,
                        'error_type':type(exc).__name__,'http_status':code})
                    print('CAUSAL_READER_FAILED',c['condition_id'],type(exc).__name__,code,flush=True)
                    if (code in (503,504) or type(exc).__name__=='APIConnectionError') and trial<2:
                        time.sleep(2*(trial+1));continue
                    break
                finally:write(run/'api_usage_summary.json',ledger.summary())
            if stop:break
            if not success:stop='api_failure_before_five_valid';break
        if stop:break
    summary={'at':now(),'status':stop or 'complete','valid_outputs':len(done),
        'per_condition':{c['condition_id']:sum(x['condition_id']==c['condition_id'] for x in done) for c in conditions},
        'ledger':ledger.summary()}
    write(run/'reader_causal_execution_status.json',summary)
    print('CAUSAL_READER_STOP',summary['status'],len(done),'valid',flush=True)

if __name__=='__main__':main()
