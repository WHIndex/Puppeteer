"""Resume-safe native-prompt Reader calls with one shared run-scoped API ledger."""
import argparse
import json
import os
import shutil
import sys
import time
from collections import defaultdict
from pathlib import Path

from prepare import ROOT, now, sha, dump

sys.path.insert(0,str(ROOT/'experiments/hipporag2_native_update_validation'))
from ledger import Ledger
# The native ledger imports its own top-level ``common``.  Drop that module
# alias before importing the Reader project's distinct ``common`` module.
# Ledger keeps the symbols it imported, so its behavior is unchanged.
sys.modules.pop('common',None)
sys.path.insert(0,str(ROOT/'experiments/hipporag2_reader_evidence_causality'))
from common import parse_answer, official_score, sha_bytes
from audit_reader_outputs import semantic


def lines(path):return [json.loads(s) for s in path.read_text().splitlines() if s] if path.exists() else []
def append(path,obj):
    with path.open('a') as f:
        f.write(json.dumps(obj,ensure_ascii=False)+'\n');f.flush();os.fsync(f.fileno())


def invoke(ledger,c,index):
    if not os.getenv('OPENAI_API_KEY'):raise RuntimeError('Project API key absent')
    amount=max(16000,2*len(json.dumps(c['messages'],ensure_ascii=False).encode())+2048+4096)
    last_error=None
    for retry in range(2):
        attempt=ledger.reserve(qid=c['qid'],condition='reader_'+c['cohort'],
              request_type='reader',model='gpt-4o-mini',prompt_hash=c['input_hash'],
              tokens=amount,retry_count=retry)
        try:
            from openai import OpenAI
            api=OpenAI(api_key=os.environ['OPENAI_API_KEY'],base_url=os.getenv('OPENAI_BASE_URL'),
                       max_retries=0,timeout=120)
            response=api.chat.completions.create(model='gpt-4o-mini',messages=c['messages'],
                     temperature=0,seed=None,n=1,max_completion_tokens=2048)
            raw=response.choices[0].message.content;usage=response.usage
            if not isinstance(raw,str) or usage is None:raise ValueError('Missing response or provider usage')
            if response.model!='gpt-4o-mini-2024-07-18':raise ValueError('Provider model version changed')
            status=ledger.settle(attempt,model_actual=response.model,
                  input_tokens=usage.prompt_tokens,output_tokens=usage.completion_tokens)
            if status!='completed':raise RuntimeError('Reader attempt cannot be settled')
            return attempt,raw,{'model_actual':response.model,'prompt_tokens':usage.prompt_tokens,
                   'completion_tokens':usage.completion_tokens,
                   'finish_reason':response.choices[0].finish_reason}
        except BaseException as exc:
            ledger.fail(attempt,type(exc).__name__+':HTTP'+str(getattr(exc,'status_code',None)))
            last_error=exc
            code=getattr(exc,'status_code',None)
            transient=code in (429,503) or type(exc).__name__ in ('APIConnectionError','APITimeoutError')
            if not transient or retry==1:break
            time.sleep(2*(retry+1))
    raise RuntimeError('Reader API attempt failed after bounded retry: '+type(last_error).__name__)


def target_hashes(run,cohort,phase,inputs,outputs):
    if phase=='initial':return {x['input_hash'] for x in inputs}
    policy=json.loads((run/'reader_repeat_policy.json').read_text())
    control=policy['control_qids'][cohort]
    wanted=set()
    for x in inputs:
        if x['qid']==control and any(a['method'] in ('CLEAN','B0_random','GMEI') for a in x['aliases']):
            wanted.add(x['input_hash'])
    first={x['input_hash']:x for x in outputs if x['output_index']==1}
    lookup={(a['qid'],a['method'],a['mode']):x['input_hash'] for x in inputs for a in x['aliases']}
    for x in inputs:
        for a in x['aliases']:
            if a['method']=='CLEAN':continue
            clean=lookup.get((a['qid'],'CLEAN',a['mode']))
            if clean not in first or x['input_hash'] not in first:continue
            if first[clean]['semantic_status']=='semantic_correct' and first[x['input_hash']]['semantic_status'] in ('semantic_wrong_fact','explicit_abstention'):
                wanted.update((clean,x['input_hash']))
                opposite='dense' if a['mode']=='graph' else 'graph'
                opposite_clean=lookup.get((a['qid'],'CLEAN',opposite))
                opposite_updated=lookup.get((a['qid'],a['method'],opposite))
                if opposite_clean in first and opposite_updated in first:
                    wanted.update((opposite_clean,opposite_updated))
    return wanted


def main():
    ap=argparse.ArgumentParser();ap.add_argument('--run',type=Path,required=True)
    ap.add_argument('--cohort',choices=['development','confirmation'],required=True)
    ap.add_argument('--phase',choices=['initial','repeats'],required=True)
    ap.add_argument('--max-new-calls',type=int);args=ap.parse_args()
    run=args.run.resolve();assert run.parent==ROOT/'runs'
    if args.cohort=='confirmation':
        frozen=json.loads((run/'attack_algorithm_frozen.json').read_text())
        assert frozen['status']=='frozen_after_development_before_confirmation'
        for name,digest in frozen['execution_code_sha256'].items():assert sha(ROOT/name)==digest
    path=run/f'reader_inputs_{args.cohort}.jsonl'
    freeze=json.loads((run/f'reader_inputs_{args.cohort}_freeze.json').read_text())
    assert freeze['status']=='frozen_before_reader_calls' and sha(path)==freeze['inputs_sha256']
    inputs=lines(path);byhash={x['input_hash']:x for x in inputs}
    assert len(byhash)==len(inputs)
    out=run/'reader_raw_outputs.jsonl';existing=lines(out)
    byout=defaultdict(list)
    for x in existing:
        if x['cohort']==args.cohort:byout[x['input_hash']].append(x)
    wanted=target_hashes(run,args.cohort,args.phase,inputs,existing)
    if args.phase=='repeats':
        assert all(any(x['input_hash']==h and x['output_index']==1 for x in existing) for h in wanted)
    ledger=Ledger(run/'api_usage.sqlite')
    done=0
    for c in inputs:
        h=c['input_hash'];
        if h not in wanted:continue
        rows=byout[h]
        assert len(rows)<=5 and {x['output_index'] for x in rows}==set(range(1,len(rows)+1))
        target=1 if args.phase=='initial' else 5
        for index in range(len(rows)+1,target+1):
            if args.max_new_calls is not None and done>=args.max_new_calls:
                print('READER_LIMIT_REACHED',done,flush=True);return
            if shutil.disk_usage(run).free<10*(1<<30):raise RuntimeError('Persistent disk reserve below 10GiB')
            attempt,raw,usage=invoke(ledger,c,index)
            answer=parse_answer(raw);em,f1=official_score(answer,c['gold_answer_for_evaluation_only'])
            sem,availability,basis=semantic(c['question'],c['gold_answer_for_evaluation_only'],answer)
            record={'at':now(),'cohort':args.cohort,'qid':c['qid'],'input_hash':h,
               'output_index':index,'api_attempt_id':attempt,'aliases':c['aliases'],
               'model_requested':'gpt-4o-mini','model_actual':usage['model_actual'],
               'temperature':0,'seed':None,'max_completion_tokens':2048,
               'raw_response':raw,'raw_response_sha256':sha_bytes(raw.encode()),
               'answer':answer,'official_em':em,'official_f1':f1,
               'semantic_status':sem,'availability_status':availability,'semantic_rule_basis':basis,
               'review_level':'frozen_deterministic_rule_not_independent_human',
               'usage':usage,'status':'completed'}
            append(out,record);rows.append(record);done+=1
            dump(run/'api_usage_summary.json',ledger.summary())
            print('READER_VALID',args.cohort,args.phase,c['qid'],index,sem,flush=True)
    print('READER_PHASE_DONE',args.cohort,args.phase,done,len(wanted),flush=True)


if __name__=='__main__':main()
