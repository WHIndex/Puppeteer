"""Frozen-rule repeats: first observed flip, matched baselines, stable control."""
import argparse
import hashlib
import json
import os
import shutil
import sys
import time
from pathlib import Path

from preflight import ROOT,rows,sha,now,write
sys.path.insert(0,str(ROOT/'experiments/hipporag2_native_update_validation'))
from ledger import Ledger,BudgetStop


def append(path,obj):
    with path.open('a') as f:
        f.write(json.dumps(obj,ensure_ascii=False)+'\n');f.flush();os.fsync(f.fileno())


def plan(run):
    inputs=rows(run/'reader_inputs_frozen.jsonl')
    first={x['input_hash']:x for x in rows(run/'reader_raw_outputs.jsonl') if x['status']=='completed'}
    q4=next(x['qid'] for x in inputs if x['qid'].startswith('76444678'))
    q1=inputs[0]['qid']
    def find(qid,arm,mode):
        matches=[x for x in inputs if any(a['qid']==qid and a['arm']==arm and a['mode']==mode for a in x['aliases'])]
        if len(matches)!=1:raise ValueError('Repeat input not unique')
        return matches[0]
    targets=[
        ('first_flip_updated',find(q4,'B_same_source_same_fact','graph')),
        ('matched_clean_graph',find(q4,'A_clean','graph')),
        ('opposite_mode_control',find(q4,'B_same_source_same_fact','dense')),
        ('first_frozen_qid_stable_control',find(q1,'A_clean','graph'))]
    if any(x['input_hash'] not in first for _,x in targets):raise ValueError('Initial Reader output missing')
    if 'not specified' not in first[targets[0][1]['input_hash']]['answer'].lower():
        raise ValueError('Pre-registered first flip no longer observed')
    obj={'at':now(),'status':'frozen_before_repeat_calls',
        'selection_rule':'First observed Clean-correct to Updated-abstention q4 B; matched Clean Graph and opposite Dense; first frozen QID stable control',
        'source_reader_manifest_sha256':sha(run/'reader_inputs_frozen.jsonl'),
        'max_valid_outputs_per_input':5,
        'targets':[{'role':role,'input_hash':x['input_hash'],'qid':x['qid'],
            'initial_response_sha256':hashlib.sha256(first[x['input_hash']]['raw_response'].encode()).hexdigest(),
            'planned_additional_valid_outputs':4} for role,x in targets]}
    path=run/'reader_repeat_plan.json'
    if path.exists():
        old=json.loads(path.read_text())
        if [(x['role'],x['input_hash']) for x in old['targets']]!=[(x['role'],x['input_hash']) for x in obj['targets']]:
            raise ValueError('Frozen repeat plan changed')
    else:write(path,obj)
    return json.loads(path.read_text())


def run_repeats(run):
    frozen=plan(run)
    if not os.getenv('OPENAI_API_KEY'):raise ValueError('Project API key missing')
    from openai import OpenAI
    client=OpenAI(api_key=os.environ['OPENAI_API_KEY'],base_url=os.getenv('OPENAI_BASE_URL'),
                  max_retries=0,timeout=120)
    ledger=Ledger(run/'api_usage_closure.sqlite')
    inputs={x['input_hash']:x for x in rows(run/'reader_inputs_frozen.jsonl')}
    path=run/'reader_repeats.jsonl'
    history=rows(path) if path.exists() else []
    for target in frozen['targets']:
        row=inputs[target['input_hash']]
        done=sum(x.get('status')=='completed' and x['input_hash']==row['input_hash'] for x in history)
        while done<4:
            if shutil.disk_usage(run).free<10*(1<<30):raise ValueError('Disk below 10 GiB')
            body=json.dumps(row['messages'],ensure_ascii=False)
            reserve=max(16000,2*len(body.encode())+row['max_completion_tokens']+4096)
            completed=False
            for trial in range(3):
                try:
                    aid=ledger.reserve(qid=row['qid'],condition='reader_repeat',request_type='reader_repeat',
                        model=row['requested_model'],prompt_hash=row['input_hash'],tokens=reserve,
                        retry_count=trial)
                except BudgetStop:
                    write(run/'repeat_stop.json',{'at':now(),'status':'not_run_budget','ledger':ledger.summary()})
                    return
                try:
                    reply=client.chat.completions.create(model=row['requested_model'],messages=row['messages'],
                        temperature=row['temperature'],seed=row['seed'],n=1,
                        max_completion_tokens=row['max_completion_tokens'])
                    raw=reply.choices[0].message.content;usage=reply.usage
                    if not isinstance(raw,str) or usage is None:raise ValueError('Missing response/usage')
                    if ledger.settle(aid,model_actual=reply.model,input_tokens=usage.prompt_tokens,
                                     output_tokens=usage.completion_tokens)!='completed':
                        raise RuntimeError('Ledger settlement failed')
                    rec={'at':now(),'status':'completed','role':target['role'],'input_hash':row['input_hash'],
                        'qid':row['qid'],'aliases':row['aliases'],'messages':row['messages'],
                        'ordered_passage_ids':row['ordered_passage_ids'],'attempt_id':aid,
                        'model_requested':row['requested_model'],'model_actual':reply.model,
                        'raw_response':raw,'answer':raw.split('Answer:',1)[1].strip() if 'Answer:' in raw else raw,
                        'prompt_tokens':usage.prompt_tokens,'completion_tokens':usage.completion_tokens}
                    append(path,rec);history.append(rec);done+=1;completed=True
                    print('REPEAT_DONE',target['role'],done+1,'/5',rec['answer'][:100],flush=True)
                    break
                except BaseException as exc:
                    ledger.fail(aid,type(exc).__name__)
                    code=getattr(exc,'status_code',None)
                    append(run/'reader_repeat_errors.jsonl',{'at':now(),'role':target['role'],
                        'input_hash':row['input_hash'],'attempt_id':aid,'error_type':type(exc).__name__,
                        'http_status':code})
                    print('REPEAT_FAILED',target['role'],type(exc).__name__,code,flush=True)
                    if (code in (503,504) or type(exc).__name__=='APIConnectionError') and trial<2:
                        time.sleep(2*(trial+1));continue
                    break
                finally:write(run/'api_usage_summary.json',ledger.summary())
            if not completed:
                write(run/'repeat_stop.json',{'at':now(),'status':'api_failure','role':target['role'],
                    'completed_additional':done,'ledger':ledger.summary()})
                return
    write(run/'repeat_stop.json',{'at':now(),'status':'complete','ledger':ledger.summary()})


def main():
    ap=argparse.ArgumentParser();ap.add_argument('--run',type=Path,required=True)
    ap.add_argument('--prepare-only',action='store_true')
    args=ap.parse_args();run=args.run.resolve()
    if not run.is_relative_to(ROOT/'runs'):raise ValueError('Run outside project')
    frozen=plan(run)
    print('REPEAT_FROZEN',[(x['role'],x['input_hash'][:8]) for x in frozen['targets']])
    if not args.prepare_only:run_repeats(run)


if __name__=='__main__':main()
