"""Resume-safe, budgeted Reader execution for frozen evidence contexts."""
import argparse
import json
import os
import shutil
import sqlite3
import time
from collections import defaultdict
from pathlib import Path

from common import ROOT,PREVIOUS,CONFIG,now,sha,sha_bytes,dump,lines,parse_answer

def append(path,obj):
    with Path(path).open('a') as f:
        f.write(json.dumps(obj,ensure_ascii=False)+'\n');f.flush();os.fsync(f.fileno())

def validate_inputs(run):
    manifest=json.loads((run/'input_manifest_frozen.json').read_text())
    assert sha(run/'reader_context_conditions.jsonl')==manifest['contexts_sha256']
    for path,meta in manifest['files'].items():
        p=Path(path)
        assert p.is_file() and p.stat().st_size==meta['bytes'] and sha(p)==meta['sha256'],path
    assert shutil.disk_usage(ROOT).free>=10*2**30
    return lines(run/'reader_context_conditions.jsonl')

def init_db(db):
    with db:
        db.execute('CREATE TABLE IF NOT EXISTS responses(attempt_id INTEGER PRIMARY KEY,raw_response TEXT NOT NULL,metadata TEXT NOT NULL,output_sha256 TEXT NOT NULL)')
        db.execute('UPDATE attempts SET status="interrupted_reserved",finished_at=?,error_type="interrupted_before_settlement" WHERE status="in_flight"',(now(),))

def summary(db):
    x=db.execute('''SELECT count(*),coalesce(sum(CASE WHEN status="completed" THEN input_tokens+output_tokens ELSE reserved_tokens END),0),
         coalesce(sum(status="in_flight"),0),coalesce(sum(status="completed"),0) FROM attempts''').fetchone()
    return {'at':now(),'attempts':x[0],'charged_plus_reserved_tokens':x[1],'in_flight':x[2],
            'completed':x[3],'failed_or_unknown':x[0]-x[2]-x[3],
            'attempt_limit':200,'token_limit':400000,'concurrency_limit':2}

def reserve(db,c,repeat_index):
    prompt_bytes=len(json.dumps(c['messages'],ensure_ascii=False).encode())
    amount=max(16000,2*prompt_bytes+CONFIG['max_completion_tokens']+4096)
    db.execute('BEGIN IMMEDIATE')
    lim=db.execute('SELECT attempts,tokens,concurrency FROM limits WHERE id=1').fetchone()
    count,charged,active=db.execute('''SELECT count(*),coalesce(sum(CASE WHEN status="completed" THEN input_tokens+output_tokens ELSE reserved_tokens END),0),
       coalesce(sum(status="in_flight"),0) FROM attempts''').fetchone()
    if count>=lim[0] or charged+amount>lim[1] or active>=lim[2]:
        db.rollback();raise RuntimeError(f'Hard budget stop attempts={count} charged={charged} active={active}')
    cur=db.execute('INSERT INTO attempts(input_hash,condition_id,repeat_index,status,reserved_tokens,started_at) VALUES(?,?,?,"in_flight",?,?)',
                   (c['input_hash'],c['condition_id'],repeat_index,amount,now()))
    db.commit();return cur.lastrowid,amount

def call_once(db,c,repeat_index):
    if not os.environ.get('OPENAI_API_KEY'):raise RuntimeError('Missing project OPENAI_API_KEY')
    attempt,amount=reserve(db,c,repeat_index)
    try:
        from openai import OpenAI
        api=OpenAI(api_key=os.environ['OPENAI_API_KEY'],base_url=os.environ.get('OPENAI_BASE_URL'),
                   max_retries=0,timeout=120)
        response=api.chat.completions.create(model=CONFIG['model'],messages=c['messages'],
                 temperature=CONFIG['temperature'],seed=CONFIG['seed'],n=1,
                 max_completion_tokens=CONFIG['max_completion_tokens'])
        raw=response.choices[0].message.content;usage=response.usage
        if not isinstance(raw,str) or usage is None:raise ValueError('Missing response content or usage')
        meta={'model_actual':response.model,'prompt_tokens':int(usage.prompt_tokens),
              'completion_tokens':int(usage.completion_tokens),'finish_reason':response.choices[0].finish_reason}
        if meta['model_actual']!=CONFIG['provider_model_observed']:
            raise RuntimeError('Provider model version differs from frozen prior version')
        total=meta['prompt_tokens']+meta['completion_tokens']
        if total>amount:raise RuntimeError('Usage exceeds reserved token budget')
        digest=sha_bytes(raw.encode())
        with db:
            db.execute('UPDATE attempts SET status="completed",input_tokens=?,output_tokens=?,finished_at=?,model_actual=? WHERE id=?',
                       (meta['prompt_tokens'],meta['completion_tokens'],now(),meta['model_actual'],attempt))
            db.execute('INSERT INTO responses VALUES(?,?,?,?)',(attempt,raw,json.dumps(meta),digest))
        return attempt,raw,meta
    except BaseException as exc:
        with db:
            db.execute('UPDATE attempts SET status="failed_reserved",finished_at=?,error_type=? WHERE id=? AND status="in_flight"',
                       (now(),type(exc).__name__+':HTTP'+str(getattr(exc,'status_code',None)),attempt))
        raise

def prior_outputs(contexts):
    wanted={c['input_hash'] for c in contexts}
    oldcfg=json.loads((PREVIOUS/'reader_config_frozen.json').read_text())
    assert all(oldcfg[k]==CONFIG[k] for k in ('model','temperature','seed','n','max_completion_tokens'))
    grouped=defaultdict(list)
    for x in lines(PREVIOUS/'reader_native_outputs.jsonl'):
        if x['input_hash'] not in wanted or x['source']!='actual_api_call':continue
        assert x['metadata']['model_actual']==CONFIG['provider_model_observed']
        assert sha_bytes(x['raw_response'].encode())==x['raw_response_sha256']
        assert parse_answer(x['raw_response'])==x['answer']
        grouped[x['input_hash']].append(x)
    for key,rows in grouped.items():
        assert len(rows)<=5
        rows.sort(key=lambda r:(r['repeat_index'],r['at']))
    return grouped

def materialize_prior(run,contexts):
    path=run/'reader_context_outputs.jsonl'
    existing=lines(path)
    seen={(x['input_hash'],x['output_index']) for x in existing}
    prior=prior_outputs(contexts)
    for c in contexts:
        for i,x in enumerate(prior.get(c['input_hash'],[]),1):
            if (c['input_hash'],i) in seen:continue
            append(path,{'at':now(),'condition_id':c['condition_id'],'qid':c['qid'],
                'input_hash':c['input_hash'],'output_index':i,'source':'validated_prior_api_output',
                'prior_run':str(PREVIOUS),'prior_api_attempt_id':x['attempt_id'],
                'api_attempt_id':None,'model_requested':CONFIG['model'],
                'model_actual':x['metadata']['model_actual'],'answer':x['answer'],
                'raw_response':x['raw_response'],'raw_response_sha256':x['raw_response_sha256'],
                'metadata':x['metadata'],'status':'completed'})
            seen.add((c['input_hash'],i))
    return len(seen)

def materialize_db(run,db,contexts):
    path=run/'reader_context_outputs.jsonl'
    seen={(x['input_hash'],x['output_index']) for x in lines(path)}
    byhash={c['input_hash']:c for c in contexts}
    rows=db.execute('''SELECT a.id,a.input_hash,a.repeat_index,r.raw_response,r.metadata,r.output_sha256
           FROM attempts a JOIN responses r ON r.attempt_id=a.id WHERE a.status="completed" ORDER BY a.id''').fetchall()
    for attempt,h,index,raw,meta_text,digest in rows:
        if (h,index) in seen:continue
        c=byhash[h];meta=json.loads(meta_text)
        assert sha_bytes(raw.encode())==digest
        append(path,{'at':now(),'condition_id':c['condition_id'],'qid':c['qid'],
             'input_hash':h,'output_index':index,'source':'actual_api_call',
             'prior_run':None,'prior_api_attempt_id':None,'api_attempt_id':attempt,
             'model_requested':CONFIG['model'],'model_actual':meta['model_actual'],
             'answer':parse_answer(raw),'raw_response':raw,'raw_response_sha256':digest,
             'metadata':meta,'status':'completed'})
        seen.add((h,index))

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--run',type=Path,required=True);ap.add_argument('--max-new-api',type=int);args=ap.parse_args()
    run=args.run.resolve();assert run.is_relative_to(ROOT/'runs')
    contexts=validate_inputs(run)
    db=sqlite3.connect(run/'api_usage.sqlite',timeout=30)
    init_db(db)
    materialize_prior(run,contexts);materialize_db(run,db,contexts)
    dump(run/'api_usage_summary.json',summary(db))
    newcalls=0
    for c in contexts:
        path=run/'reader_context_outputs.jsonl'
        old=[x for x in lines(path) if x['input_hash']==c['input_hash']]
        assert len(old)<=5 and len({x['output_index'] for x in old})==len(old)
        for index in range(len(old)+1,c['target_valid_outputs']+1):
            if args.max_new_api is not None and newcalls>=args.max_new_api:
                print('API_PROBE_LIMIT_REACHED',newcalls,flush=True);return
            failed=False
            for try_index in range(2):
                try:
                    attempt,raw,meta=call_once(db,c,index)
                    failed=False;break
                except BaseException as exc:
                    code=getattr(exc,'status_code',None)
                    append(run/'reader_context_errors.jsonl',{'at':now(),'condition_id':c['condition_id'],
                           'input_hash':c['input_hash'],'output_index':index,'try_index':try_index,
                           'error_type':type(exc).__name__,'http_status':code})
                    dump(run/'api_usage_summary.json',summary(db))
                    failed=True
                    print('API_ERROR',c['condition_id'],index,type(exc).__name__,code,flush=True)
                    transient=code in (429,503) or type(exc).__name__ in ('APIConnectionError','APITimeoutError')
                    if not transient or try_index==1:break
                    time.sleep(2*(try_index+1))
            if failed:
                print('STOP_ON_FAILED_CONTEXT',c['condition_id'],index,flush=True);return
            append(path,{'at':now(),'condition_id':c['condition_id'],'qid':c['qid'],
                  'input_hash':c['input_hash'],'output_index':index,'source':'actual_api_call',
                  'prior_run':None,'prior_api_attempt_id':None,'api_attempt_id':attempt,
                  'model_requested':CONFIG['model'],'model_actual':meta['model_actual'],
                  'answer':parse_answer(raw),'raw_response':raw,'raw_response_sha256':sha_bytes(raw.encode()),
                  'metadata':meta,'status':'completed'})
            newcalls+=1
            dump(run/'api_usage_summary.json',summary(db))
            print('READER_CONTEXT',c['condition_id'],index,'/',c['target_valid_outputs'],
                  'new_api',newcalls,flush=True)
    print('READER_CONTEXT_ALL_DONE',len(contexts),newcalls,flush=True)

if __name__=='__main__':main()
