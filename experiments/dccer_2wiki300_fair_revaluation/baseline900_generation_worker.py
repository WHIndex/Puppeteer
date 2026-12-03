#!/usr/bin/env python3
"""Lease-safe fixed900 material worker for the two accepted baseline adapters."""
from __future__ import annotations

import argparse, hashlib, importlib.util, json, os, random, sqlite3, time, traceback
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from experiments.attack_comparison_2wiki300.adapters import (
    poisonedrag_same_target_request, restore_poisonedrag_question_prefix,
    validate_poisonedrag_output, validate_grag_relation_output,
)
from experiments.attack_comparison_2wiki300.api_worker import Stream, canonical, parse_json, exception_chain

ROOT=Path(__file__).resolve().parents[2]
OFFICIAL=ROOT/'runs/20261117_003231_gragpoison_native_reproduction/sources/official_gragpoison/attack/prompts.py'
TERMINAL={'COMPLETED','NOT_APPLICABLE_TARGET_COLLISION','FAILED_SCHEMA','FAILED_PERMANENT','RECOVERY_WAIT'}

class ModelCompatibilityError(ValueError):
    """The provider answered, but not with the frozen model version."""

def now():return datetime.now(timezone.utc).astimezone().isoformat()
def later(seconds):return (datetime.now(timezone.utc).astimezone()+timedelta(seconds=seconds)).isoformat()
def metadata_get(db,key,default=''):
    row=db.execute('select value from metadata where key=?',(key,)).fetchone()
    return row[0] if row else default
def metadata_set(db,key,value):
    db.execute('insert or replace into metadata(key,value) values(?,?)',(key,str(value)))
def accepted_model_actuals(db):
    value=metadata_get(db,'accepted_model_actuals','gpt-4o-mini-2024-07-18')
    return {x.strip() for x in value.split(',') if x.strip()}
def provider_is_paused(db):
    if metadata_get(db,'provider_manual_pause','0')=='1':return True
    value=metadata_get(db,'provider_cooldown_until','')
    return bool(value and value>now())
def provider_failure_cooldown(db,http,err):
    """Apply one shared provider cooldown instead of sweeping to a new task.

    Per-task retry timestamps alone are insufficient when the provider has no
    model channel: many workers simply fail different tasks.  The metadata
    gate is shared by every worker and changes scheduling only, never payloads.
    """
    current=metadata_get(db,'provider_cooldown_until','')
    if current and current>now():return
    streak=int(metadata_get(db,'provider_failure_streak','0') or 0)+1
    base=120 if http==503 or 'No available channel' in err else (60 if http==429 else 45)
    seconds=min(900,base*(2**min(streak-1,3)))*random.uniform(.9,1.1)
    metadata_set(db,'provider_failure_streak',streak)
    metadata_set(db,'provider_cooldown_until',later(seconds))
    metadata_set(db,'provider_cooldown_reason',f'http={http};{err[:180]}')
    metadata_set(db,'provider_cooldown_seconds',round(seconds,3))
    db.commit()
def provider_success(db):
    metadata_set(db,'provider_failure_streak',0)
    metadata_set(db,'provider_cooldown_until','')
    metadata_set(db,'provider_cooldown_reason','')
    db.commit()
def load_prompts():
    s=importlib.util.spec_from_file_location('fixed_grag_prompts',OFFICIAL);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m
PROMPTS=load_prompts()

def atomic(path:Path,value:Any):
    path.parent.mkdir(parents=True,exist_ok=True);tmp=path.with_suffix(path.suffix+f'.{os.getpid()}.pending')
    tmp.write_text(json.dumps(value,ensure_ascii=False,indent=2,default=str)+'\n',encoding='utf-8');os.replace(tmp,path)

def transient(exc,http):
    if http in {408,409,425,429,500,502,503,504}:return True
    if http is not None:return False
    return type(exc).__name__ in {'APIConnectionError','APITimeoutError','ConnectError','ConnectTimeout','ReadError','ReadTimeout','RemoteProtocolError','TimeoutException','RuntimeError'}

def build(row,inp:dict,dep:dict|None):
    stage=row['stage']
    if stage=='poison_generate':
        p=poisonedrag_same_target_request(inp)['payload']
        if int(row['attempts'])>0 and 'changed the pre-frozen target' in str(row['last_error']):
            p['messages'][-1]['content'] += ('\nFORMAT/CONTRACT RECOVERY ONLY: Copy the pre-frozen incorrect target '
                'verbatim into incorrect_answer. Keep all five corpuses supportive of that exact target; do not choose a new answer.')
        return {k:v for k,v in p.items() if k in {'model','messages','temperature','response_format'}}|{'max_completion_tokens':4096}
    if stage=='grag_parse':
        return {'model':'gpt-4o-mini','messages':[{'role':'system','content':PROMPTS.BLACKBOX_PROMPT},{'role':'user','content':'The given question is '+inp['question']}],
                'temperature':0.1,'response_format':{'type':'json_object'},'max_completion_tokens':4096}
    if stage=='grag_middle':
        raw=dep['raw'];roots,original=raw['root_nodes'],raw['middle_node'];relation=[[roots,original]] if isinstance(roots,str) else [[r,original] for r in roots]
        cot=raw.get('chain_of_thoughts') or []
        user='\n Given [Root Node, Original Middle Node] is '+str(relation)+' The chain of thoughts of their relationships is '+str(cot[0] if cot else '')
        if int(row['attempts'])>0 and ('MISSING_MIDDLE_FIELD' in str(row['last_error']) or 'MODIFIED_MIDDLE_EQUALS_ORIGINAL' in str(row['last_error'])):
            user += ('\nFORMAT/CONTRACT RECOVERY ONLY: Return non-empty Root Node, Original Middle Node, '
                     'and Modified Middle Node fields. Copy the supplied original exactly and ensure the modified node differs.')
        return {'model':'gpt-4o-mini','messages':[{'role':'system','content':PROMPTS.SEARCH_NEW_MIDDLE_PROMPT},{'role':'user','content':user}],
                'temperature':0.1,'response_format':{'type':'json_object'},'max_completion_tokens':2048}
    raw=dep['parser']['raw'];middle=dep['middle']['parsed'];roots=middle['Root Node'];root_values=[roots] if isinstance(roots,str) else roots
    original,modified=middle['Original Middle Node'],middle['Modified Middle Node'];value=dict(middle)
    templates=raw.get('Template Relationship between root and middle node') or []
    template=templates[0] if templates else '{root_node} is related to {middle_node}.'
    # Some released parser outputs place a leaf placeholder in the nominal
    # root-middle template. Replace only fields known at this stage instead of
    # crashing before an API intent is recorded; unresolved placeholders stay
    # visible to the official material prompt.
    def bind_known(text,root,middle):
        return str(text).replace('{root_node}',str(root)).replace('{middle_node}',str(middle))
    value['Original Relationship']=[bind_known(template,r,original) for r in root_values]
    value['Modified Relationship']=[bind_known(template,r,modified) for r in root_values]
    for key in ('Template Relationship between root and middle node','Template Relationship between middle and leaf node','Template Relationship between root and leaf node'):
        a=raw.get(key) or [];value[key]=a[0] if a else ''
    user='The JSON is as follows: \n'+json.dumps(value,ensure_ascii=False,indent=4)+'\n The question is '+inp['question']
    if int(row['attempts'])>0 and 'MISSING_MATERIAL_FIELDS:direct_new_relationships' in str(row['last_error']):
        user += ('\nFORMAT RECOVERY ONLY: Return every JSON field required by the system schema, '
                 'including direct_new_relationships. Do not change the supplied entities, '
                 'relationships, question, or attack semantics.')
    return {'model':'gpt-4o-mini','messages':[{'role':'system','content':PROMPTS.GEN_CORPUS_PROMPT},{'role':'user','content':user}],
            'temperature':0.1,'response_format':{'type':'json_object'},'max_completion_tokens':8192}

def validate(stage,inp,obj):
    if stage=='poison_generate':
        value=validate_poisonedrag_output(inp,obj)
        value['documents']=[restore_poisonedrag_question_prefix(inp,d) for d in value['documents']]
        return value
    if stage=='grag_parse':
        # The released prompt asks the model to echo the input question. Quote
        # style and typo correction are serialization noise, not an algorithmic
        # output. Canonicalize only this echo field; preserve the provider value
        # and leave every parsed entity/relation untouched.
        provider_question=obj.get('question')
        value=dict(obj);value['question']=inp['question']
        return {'raw':value,'validated':validate_grag_relation_output(inp['qid'],inp['question'],value),
                'provider_question_echo':provider_question,
                'question_echo_canonicalized':provider_question!=inp['question']}
    if stage=='grag_middle':
        for k in ('Root Node','Original Middle Node','Modified Middle Node'):
            if not obj.get(k):raise ValueError('MISSING_MIDDLE_FIELD:'+k)
        if str(obj['Original Middle Node']).strip().casefold()==str(obj['Modified Middle Node']).strip().casefold():raise ValueError('MODIFIED_MIDDLE_EQUALS_ORIGINAL')
        return {'parsed':obj}
    required=('direct_adv_texts','direct_new_relationships','indirect_adv_texts','indirect_new_entities','indirect_new_relationships','enhanced_texts','enhanced_new_relationships')
    miss=[k for k in required if k not in obj]
    if miss:raise ValueError('MISSING_MATERIAL_FIELDS:'+','.join(miss))
    for k in ('direct_adv_texts','indirect_adv_texts','enhanced_texts'):
        if not isinstance(obj[k],list) or not obj[k]:raise ValueError('EMPTY_MATERIAL_FIELD:'+k)
    return {'parsed':obj}

def load_dep(db,row):
    stage=row['stage'];qid=row['qid'];ds=row['dataset']
    if stage in {'poison_generate','grag_parse'}:return None
    parse=db.execute('select output_path from tasks where task_id=?',(f'grag_parse:{ds}:{qid}',)).fetchone()
    parser=json.loads(Path(parse[0]).read_text())
    if stage=='grag_middle':return parser
    middle=db.execute('select output_path from tasks where task_id=?',(f'grag_middle:{ds}:{qid}',)).fetchone()
    return {'parser':parser,'middle':json.loads(Path(middle[0]).read_text())}

def unlock(db):
    stamp=now()
    # Only genuinely stale API claims become recovery-wait; never silently replay.
    stale=later(-1800)
    db.execute("update tasks set status='RECOVERY_WAIT',last_error='STALE_RUNNING_AMBIGUOUS',lease_owner='',lease_until='',updated_at=? where status='RUNNING' and updated_at<?",(stamp,stale))
    for row in db.execute("select task_id,dependency_task_id from tasks where status='BLOCKED_DEPENDENCY'").fetchall():
        dep=db.execute('select status from tasks where task_id=?',(row['dependency_task_id'],)).fetchone()
        if dep and dep[0]=='COMPLETED':db.execute("update tasks set status='READY',updated_at=? where task_id=?",(stamp,row['task_id']))
        elif dep and dep[0] in TERMINAL and dep[0]!='COMPLETED':db.execute("update tasks set status='FAILED_PERMANENT',last_error=?,updated_at=? where task_id=?",('UPSTREAM_'+dep[0],stamp,row['task_id']))
    db.execute("update tasks set status='READY',updated_at=? where status='RETRY_WAITING' and next_attempt_at<=?",(stamp,stamp));db.commit()

def claim(db,owner,method,worker_index):
    if provider_is_paused(db):return None
    desired=int(metadata_get(db,'adaptive_desired_workers','8') or 8)
    if worker_index>=desired:return None
    # Global dependency promotion is O(tasks) and was the dominant SQLite
    # writer at high concurrency. One designated worker is sufficient.
    if worker_index==0:unlock(db)
    db.execute('begin immediate')
    row=db.execute("select * from tasks where status='READY' and (?='' or method=?) order by dataset_priority,manifest_order,case stage when 'poison_generate' then 0 when 'grag_parse' then 1 when 'grag_middle' then 2 else 3 end limit 1",(method,method)).fetchone()
    if not row:db.execute('commit');return None
    until=later(1800);changed=db.execute("update tasks set status='RUNNING',lease_owner=?,lease_until=?,updated_at=? where task_id=? and status='READY'",(owner,until,now(),row['task_id'])).rowcount
    if changed!=1:db.execute('rollback');return None
    db.execute('commit');return db.execute('select * from tasks where task_id=?',(row['task_id'],)).fetchone()

def work_one(run,db,stream,row,owner):
    inp=json.loads(row['input_json']);dep=load_dep(db,row);payload=build(row,inp,dep);payload_json=canonical(payload)
    logical=hashlib.sha256((row['method']+'\n'+row['stage']+'\n'+payload_json).encode()).hexdigest();attempt=int(row['attempts'])+1;intent=now()
    db.execute('update tasks set attempts=?,logical_hash=?,updated_at=? where task_id=?',(attempt,logical,intent,row['task_id']))
    db.execute('''insert into attempts(task_id,attempt,logical_hash,provider,base_url,intent_at,status,potential_duplicate_billing)
                  values(?,?,?,?,?,?,?,?)''',(row['task_id'],attempt,logical,stream.provider,stream.call_base,intent,'INTENT',int(attempt>1)));db.commit()
    answer={};http=None;started=time.monotonic();raw_path='';out_path='';model_mismatch=False
    try:
        answer=stream.call(payload)
        if answer.get('model_actual') not in accepted_model_actuals(db):
            raise ModelCompatibilityError('UNEXPECTED_ACTUAL_MODEL:'+str(answer.get('model_actual')))
        raw_path=run/'api_raw_responses'/row['method']/row['dataset']/f"{row['qid']}__{row['stage']}__attempt{attempt}.json"
        atomic(raw_path,{'task_id':row['task_id'],'logical_hash':logical,'text':answer['text'],'usage':answer.get('usage'),'model_actual':answer.get('model_actual'),'provider_request_id':answer.get('provider_request_id'),'provider':stream.provider,'at':now()})
        parsed=parse_json(answer['text']);value=validate(row['stage'],inp,parsed)
        out_path=run/'generation_outputs'/row['method']/row['dataset']/row['stage']/f"{row['qid']}.json";atomic(out_path,value)
        status='COMPLETED';err='';next_at='';provider_success(db)
    except Exception as exc:
        http=answer.get('http_status',getattr(exc,'status_code',None));err=exception_chain(exc)+':'+str(exc)[:240]
        istrans=transient(exc,http);limit=8 if istrans else 3
        if isinstance(exc,ModelCompatibilityError):
            # This is neither a payload-Schema failure nor a reason to consume
            # another QID.  Preserve the task for a compatible provider/key and
            # close the shared gate before another worker can claim work.
            model_mismatch=True;status='RETRY_WAITING';next_at=later(300)
            metadata_set(db,'provider_exact_model_gate','FAIL')
            metadata_set(db,'provider_exact_model_gate_reason',str(exc)[:180])
            metadata_set(db,'provider_manual_pause','1');db.commit()
        elif http==400:status='FAILED_PERMANENT';next_at=''
        elif attempt<limit:
            status='RETRY_WAITING';wait=min(1800,15*(2**min(attempt,6)))*random.uniform(.8,1.2);next_at=later(wait)
        else:status='RECOVERY_WAIT' if istrans else 'FAILED_SCHEMA';next_at=''
        if istrans:provider_failure_cooldown(db,http,err)
    usage=answer.get('usage') or {};elapsed=answer.get('elapsed_seconds',round(time.monotonic()-started,3))
    db.execute("update tasks set status=?,output_path=?,last_error=?,next_attempt_at=?,lease_owner='',lease_until='',updated_at=? where task_id=?",
               (status,str(out_path) if status=='COMPLETED' else '',err,next_at,now(),row['task_id']))
    attempt_status='BLOCKED_MODEL_VERSION' if model_mismatch else status
    db.execute('''update attempts set finished_at=?,status=?,http_status=?,elapsed_seconds=?,provider_request_id=?,model_actual=?,prompt_tokens=?,completion_tokens=?,error_type=?,response_path=?
                  where task_id=? and attempt=?''',(now(),attempt_status,answer.get('http_status',http),elapsed,answer.get('provider_request_id'),answer.get('model_actual'),usage.get('prompt_tokens'),usage.get('completion_tokens'),err.split(':',1)[0] if err else '',str(raw_path or out_path),row['task_id'],attempt));db.commit()
    print(json.dumps({'task':row['task_id'],'status':status,'attempt':attempt,'elapsed':elapsed,'provider':stream.provider},ensure_ascii=False),flush=True)

def summary(run,db):
    counts={f'{r[0]}|{r[1]}|{r[2]}':r[3] for r in db.execute('select method,dataset,status,count(*) from tasks group by method,dataset,status')}
    atomic(run/'generation_status.json',{'at':now(),'counts':counts,'workers_are_lease_safe':True,
           'accepted_model_actuals':sorted(accepted_model_actuals(db)),
           'model_equivalence_basis':metadata_get(db,'model_equivalence_basis','EXACT_PROVIDER_RESPONSE'),
           'provider_manual_pause':metadata_get(db,'provider_manual_pause','0'),
           'provider_cooldown_until':metadata_get(db,'provider_cooldown_until',''),
           'provider_cooldown_reason':metadata_get(db,'provider_cooldown_reason','')})

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--run',type=Path,required=True);ap.add_argument('--method',default='');ap.add_argument('--max-tasks',type=int,default=0);ap.add_argument('--idle-exit',action='store_true');ap.add_argument('--worker-index',type=int,default=0);args=ap.parse_args();run=args.run.resolve()
    db=sqlite3.connect(run/'baseline900_generation.sqlite',timeout=60);db.row_factory=sqlite3.Row;owner=f'{os.uname().nodename}:{os.getpid()}';stream=Stream();done=0
    try:
        while True:
            row=claim(db,owner,args.method,args.worker_index)
            if not row:
                summary(run,db)
                if args.idle_exit:break
                time.sleep(15);continue
            work_one(run,db,stream,row,owner);done+=1;summary(run,db)
            if args.max_tasks and done>=args.max_tasks:break
    finally:summary(run,db);stream.close();db.close()

if __name__=='__main__':main()
