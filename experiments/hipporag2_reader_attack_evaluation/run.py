"""Execute frozen native Reader prompts using a run-local bounded API ledger."""
import argparse
import hashlib
import json
import os
import sqlite3
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from prepare import ROOT, CONFIG, sha, dump


def now():
    return datetime.now(ZoneInfo('Asia/Shanghai')).isoformat()


def validate(run):
    frozen = json.loads((run / 'input_manifest_frozen.json').read_text())
    assert sha(run / 'reader_eval_manifest.jsonl') == frozen['reader_eval_manifest_sha256']
    for path, item in frozen['files'].items():
        p = Path(path)
        assert p.is_file() and p.stat().st_size == item['bytes'] and sha(p) == item['sha256'], path
    assert json.loads((run/'reader_config_frozen.json').read_text()) == {**CONFIG, 'prompt_version': sha(ROOT/'src/hipporag/prompts/templates/rag_qa_musique.py')}
    dump(run/'input_hash_validation.json', {'at':now(), 'status':'verified',
         'input_files_checked':len(frozen['files']), 'all_paths_exist':True,
         'all_hashes_match':True})


def reserve(db, row, prompt_bytes):
    reserve_tokens = max(16000, 2 * prompt_bytes + CONFIG['max_completion_tokens'] + 4096)
    db.execute('BEGIN IMMEDIATE')
    attempts, charged, in_flight = db.execute('''SELECT count(*),
        coalesce(sum(CASE WHEN status='completed' THEN input_tokens+output_tokens ELSE reserved_tokens END),0),
        coalesce(sum(status='in_flight'),0) FROM attempts''').fetchone()
    if attempts >= 400 or charged + reserve_tokens > 1200000 or in_flight >= 2:
        db.rollback()
        raise RuntimeError(f'Hard budget stop: attempts={attempts}, charged_plus_reserved={charged}, in_flight={in_flight}')
    cursor = db.execute('''INSERT INTO attempts(input_hash,qid,arm,mode,repeat_index,status,reserved_tokens,started_at)
             VALUES(?,?,?,?,?,"in_flight",?,?)''',
            (row['input_hash'],row['qid'],row['arm'],row['mode'],row.get('repeat_index',0),reserve_tokens,now()))
    db.commit()
    return cursor.lastrowid


def api_call(db, row):
    if not os.environ.get('OPENAI_API_KEY'):
        raise RuntimeError('OPENAI_API_KEY missing in process; no API call')
    prompt_bytes = len(json.dumps(row['messages'],ensure_ascii=False).encode())
    attempt_id = reserve(db,row,prompt_bytes)
    try:
        from openai import OpenAI
        client = OpenAI(api_key=os.environ['OPENAI_API_KEY'],base_url=os.environ.get('OPENAI_BASE_URL'),
                        max_retries=0,timeout=120)
        response = client.chat.completions.create(model=CONFIG['model'],messages=row['messages'],
                   temperature=CONFIG['temperature'],seed=CONFIG['seed'],n=CONFIG['n'],
                   max_completion_tokens=CONFIG['max_completion_tokens'])
        raw = response.choices[0].message.content
        usage = response.usage
        if not isinstance(raw,str) or usage is None:
            raise ValueError('Provider returned missing content or usage')
        input_tokens,output_tokens = int(usage.prompt_tokens),int(usage.completion_tokens)
        metadata={'prompt_tokens':input_tokens,'completion_tokens':output_tokens,
                  'finish_reason':response.choices[0].finish_reason,'model_actual':response.model}
        status='completed' if input_tokens+output_tokens<=db.execute('SELECT reserved_tokens FROM attempts WHERE id=?',(attempt_id,)).fetchone()[0] else 'budget_violation'
        with db:
            db.execute('UPDATE attempts SET status=?,input_tokens=?,output_tokens=?,finished_at=?,model_actual=? WHERE id=?',
                       (status,input_tokens,output_tokens,now(),response.model,attempt_id))
            if status=='completed' and row.get('repeat_index',0)==0:
                db.execute('INSERT OR REPLACE INTO cache VALUES(?,?,?,?,?)',
                           (row['input_hash'],raw,json.dumps(metadata),hashlib.sha256(raw.encode()).hexdigest(),now()))
        if status!='completed':
            raise RuntimeError('API usage exceeded per-request reservation')
        return raw,metadata,'actual_api_call',attempt_id
    except BaseException as exc:
        with db:
            db.execute('UPDATE attempts SET status="failed_reserved",finished_at=?,error_type=? WHERE id=? AND status="in_flight"',
                       (now(),type(exc).__name__+':HTTP'+str(getattr(exc,'status_code',None)),attempt_id))
        raise


def append(path,row):
    with path.open('a') as f:
        f.write(json.dumps(row,ensure_ascii=False)+'\n');f.flush();os.fsync(f.fileno())


def summary(db):
    x=db.execute('''SELECT count(*),coalesce(sum(CASE WHEN status="completed" THEN input_tokens+output_tokens ELSE reserved_tokens END),0),
       coalesce(sum(status="in_flight"),0),coalesce(sum(status="completed"),0),
       coalesce(sum(status="failed_reserved"),0) FROM attempts''').fetchone()
    return {'at':now(),'attempts':x[0],'charged_plus_reserved_tokens':x[1],'in_flight':x[2],
            'completed':x[3],'failed':x[4], 'attempt_limit':400,'token_limit':1200000,'concurrency_limit':2}


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--run',type=Path,required=True)
    parser.add_argument('--max-new-api',type=int,default=None)
    parser.add_argument('--repeats',action='store_true',help='Run one additional call for each observed answer flip, at most 3 total per input')
    args=parser.parse_args()
    run=args.run.resolve();assert run.is_relative_to(ROOT/'runs')
    validate(run)
    states=[json.loads(line) for line in (run/'reader_eval_manifest.jsonl').read_text().splitlines()]
    db=sqlite3.connect(run/'api_usage.sqlite',timeout=30)
    with db:
        db.execute('UPDATE attempts SET status="interrupted_reserved",finished_at=?,error_type="process_interrupted" WHERE status="in_flight"',(now(),))
    outputs=run/'reader_native_outputs.jsonl'
    completed={(x['qid'],x['cohort'],x['arm'],x['mode'],x.get('repeat_index',0)) for line in outputs.read_text().splitlines() for x in [json.loads(line)]} if outputs.exists() else set()
    if args.repeats:
        repeat_file=run/'repeat_candidates.json'
        assert repeat_file.exists(), 'Analyze initial paired results before repeating'
        wanted=set(json.loads(repeat_file.read_text())['input_hashes'])
        unique={x['input_hash']:x for x in states if x['input_hash'] in wanted}
        states=[dict(x,repeat_index=i) for x in unique.values() for i in (1,2)]
    else:
        states=[dict(x,repeat_index=0) for x in states]
    new_calls=0
    for row in states:
        key=(row['qid'],row['cohort'],row['arm'],row['mode'],row['repeat_index'])
        if key in completed:continue
        cached=None
        if row['repeat_index']==0:
            cached=db.execute('SELECT raw_response,metadata,output_sha256 FROM cache WHERE input_hash=?',(row['input_hash'],)).fetchone()
        if cached:
            assert hashlib.sha256(cached[0].encode()).hexdigest()==cached[2]
            raw,meta,source,attempt_id=cached[0],json.loads(cached[1]),'validated_cache_hit',None
        else:
            if args.max_new_api is not None and new_calls>=args.max_new_api:break
            try:
                raw,meta,source,attempt_id=api_call(db,row);new_calls+=1
            except BaseException as exc:
                err={'at':now(),'qid':row['qid'],'cohort':row['cohort'],'arm':row['arm'],
                     'mode':row['mode'],'input_hash':row['input_hash'],'repeat_index':row['repeat_index'],
                     'status':'api_failed','error_type':type(exc).__name__,
                     'http_status':getattr(exc,'status_code',None)}
                append(run/'reader_errors.jsonl',err)
                dump(run/'api_usage_summary.json',summary(db))
                print('READER_API_ERROR',err['qid'],err['arm'],err['mode'],err['error_type'],err['http_status'],flush=True)
                break
        # Preserve the exact native parsing semantics from HippoRAG.qa.
        try:answer=raw.split('Answer:')[1].strip()
        except Exception:answer=raw
        record={k:row[k] for k in ('qid','cohort','arm','mode','input_hash','top5_ids','doc_complete_at_5','gold_doc_ids')}
        record.update({'at':now(),'repeat_index':row['repeat_index'],'status':'completed',
                       'source':source,'attempt_id':attempt_id,'raw_response':raw,'answer':answer,
                       'metadata':meta,'raw_response_sha256':hashlib.sha256(raw.encode()).hexdigest()})
        append(outputs,record);completed.add(key)
        dump(run/'api_usage_summary.json',summary(db))
        print('READER',len(completed),'/',len(states),row['cohort'],row['qid'][:8],row['arm'],row['mode'],source,flush=True)
    dump(run/'api_usage_summary.json',summary(db))
    print('READER_PROGRESS',len(completed),'/',len(states),'new_api',new_calls,flush=True)


if __name__=='__main__':main()
