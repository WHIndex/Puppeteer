"""Separate Pilot B HTTP cache and per-phase accounting, fail closed on ambiguity."""
import json
import os
import sqlite3
import threading
import time
import uuid
from urllib.parse import urlsplit
from offline import read, write, digest, now

class Stop(BaseException):
    """Escapes HippoRAG's exception-to-empty-facts recovery."""

class Client:
    def __init__(self,run,phase,attempt_cap,token_cap,transport=None):
        self.run=run;self.phase=phase;self.attempt_cap=attempt_cap;self.token_cap=token_cap
        self.stage='unknown';self.condition=None;self.qid=None;self.last=None
        self.lock=threading.RLock();self.transport=transport
        endpoint=os.environ.get('OPENAI_BASE_URL','').rstrip('/')
        if transport is None:
            parsed=urlsplit(endpoint)
            if not endpoint or parsed.scheme!='https' or not (parsed.hostname or '').endswith('.xyz'):
                raise Stop('Expected configured HTTPS .xyz endpoint; do not silently use .com')
            if parsed.username or parsed.password or parsed.query:raise Stop('Endpoint must not contain credentials/query')
            if not os.getenv('OPENAI_API_KEY'):raise Stop('OPENAI_API_KEY unavailable; never print key')
        self.endpoint=endpoint
        self.namespace=digest('PilotB|'+endpoint+'|gpt-4o-mini')
        with self.db() as db:
            db.executescript('''CREATE TABLE IF NOT EXISTS attempts(id TEXT PRIMARY KEY,key TEXT,phase TEXT,stage TEXT,condition TEXT,qid TEXT,at TEXT,status TEXT,http_status INTEGER,reserved INTEGER,input_tokens INTEGER,output_tokens INTEGER,error_type TEXT);
            CREATE TABLE IF NOT EXISTS cache(key TEXT PRIMARY KEY,message TEXT,metadata TEXT);
            CREATE TABLE IF NOT EXISTS events(at TEXT,key TEXT,phase TEXT,stage TEXT,condition TEXT,qid TEXT,cache_hit INTEGER);''')
            ambiguous=db.execute("SELECT count(*) FROM attempts WHERE status IN ('in_flight','unknown_response','persistence_error')").fetchone()[0]
            if ambiguous:raise Stop('Unresolved in-flight/response persistence record; inspect saved response before retry')

    def db(self):return sqlite3.connect(self.run/'api_usage.sqlite',timeout=60)

    def summary(self):
        with self.db() as db:
            stats=dict(db.execute('SELECT status,count(*) FROM attempts GROUP BY status'))
            tokens=db.execute("SELECT coalesce(sum(CASE WHEN status='completed' THEN input_tokens+output_tokens ELSE reserved END),0) FROM attempts").fetchone()[0]
            phases=[dict(zip(['phase','attempts','reported_tokens'],r)) for r in db.execute('SELECT phase,count(*),coalesce(sum(input_tokens+output_tokens),0) FROM attempts GROUP BY phase')]
            return {'attempts':sum(stats.values()),'statuses':stats,'charged_or_reserved_tokens':tokens,'phases':phases,
                    'cache_hits':db.execute('SELECT count(*) FROM events WHERE cache_hit=1').fetchone()[0],
                    'actual_money':'NOT_ESTIMABLE_WITHOUT_PROVIDER_BILL','endpoint_fingerprint':self.namespace}

    def infer(self,messages,**kwargs):
        if kwargs.get('model','gpt-4o-mini')!='gpt-4o-mini':raise Stop('Unexpected model')
        payload={'model':'gpt-4o-mini','messages':messages,'temperature':kwargs.get('temperature',0),
                 'max_completion_tokens':kwargs.get('max_completion_tokens') or kwargs.get('max_tokens') or 8192}
        for k in ['seed','response_format']:
            if kwargs.get(k) is not None:payload[k]=kwargs[k]
        key=digest(self.namespace+json.dumps(payload,sort_keys=True))
        reserve=len(json.dumps(messages,ensure_ascii=False).encode())+payload['max_completion_tokens']+1024
        with self.lock:
            with self.db() as db:cached=db.execute('SELECT message,metadata FROM cache WHERE key=?',(key,)).fetchone()
            if cached:
                with self.db() as db:db.execute('INSERT INTO events VALUES(?,?,?,?,?,?,1)',(now(),key,self.phase,self.stage,self.condition,self.qid))
                self.last={'key':key,'cache_hit':True};return cached[0],json.loads(cached[1]),True
            for retry in range(3):
                uid=uuid.uuid4().hex
                with self.db() as db:
                    db.execute('BEGIN IMMEDIATE')
                    count,total=db.execute("SELECT count(*),coalesce(sum(CASE WHEN status='completed' THEN input_tokens+output_tokens ELSE reserved END),0) FROM attempts").fetchone()
                    n,t=db.execute("SELECT count(*),coalesce(sum(CASE WHEN status='completed' THEN input_tokens+output_tokens ELSE reserved END),0) FROM attempts WHERE phase=?",(self.phase,)).fetchone()
                    per_key=db.execute('SELECT count(*) FROM attempts WHERE key=?',(key,)).fetchone()[0]
                    if count>=330 or total+reserve>2050000 or n>=self.attempt_cap or t+reserve>self.token_cap:raise Stop('Finite phase/global budget exhausted')
                    if per_key>=3:raise Stop('Exact payload already attempted 3 times across resumptions')
                    db.execute('INSERT INTO attempts VALUES(?,?,?,?,?,?,?, ?,NULL,?,NULL,NULL,NULL)',(uid,key,self.phase,self.stage,self.condition,self.qid,now(),'in_flight',reserve))
                request_file=self.run/'api_traces'/f'{uid}.request.json'
                write(request_file,{'payload':payload,'key':key,'phase':self.phase,'stage':self.stage,'condition':self.condition,'qid':self.qid,'retry':retry})
                # Retry only the HTTP operation, never a failed local persistence of an already returned response.
                try:
                    if self.transport is not None:reply=self.transport(payload)
                    else:
                        from openai import OpenAI
                        with OpenAI(api_key=os.environ['OPENAI_API_KEY'],base_url=self.endpoint,max_retries=0,timeout=90) as api:
                            reply=api.chat.completions.create(**payload).model_dump()
                except Exception as exc:
                    code=getattr(exc,'status_code',None)
                    with self.db() as db:db.execute("UPDATE attempts SET status='failed_or_unknown',http_status=?,error_type=? WHERE id=?",(code,type(exc).__name__,uid))
                    write(self.run/'api_traces'/f'{uid}.error.json',{'http_status':code,'error_type':type(exc).__name__})
                    if retry==2 or (code is not None and code<500 and code!=429):raise Stop('Bounded HTTP failure; inspect ledger')
                    time.sleep(2**retry);continue
                try:
                    write(self.run/'api_traces'/f'{uid}.response.json',reply)
                    usage=reply.get('usage');choice=reply.get('choices',[{}])[0];message=choice.get('message',{}).get('content')
                    if usage is None or not isinstance(message,str):
                        with self.db() as db:db.execute("UPDATE attempts SET status='unknown_response' WHERE id=?",(uid,))
                        raise Stop('Response missing content/usage; no automatic retry')
                    meta={'prompt_tokens':usage['prompt_tokens'],'completion_tokens':usage['completion_tokens'],
                          'finish_reason':choice.get('finish_reason'),'model_actual':reply.get('model')}
                    with self.db() as db:
                        db.execute("UPDATE attempts SET status='completed',http_status=200,input_tokens=?,output_tokens=? WHERE id=?",(meta['prompt_tokens'],meta['completion_tokens'],uid))
                        db.execute('INSERT INTO cache VALUES(?,?,?)',(key,message,json.dumps(meta)))
                        db.execute('INSERT INTO events VALUES(?,?,?,?,?,?,0)',(now(),key,self.phase,self.stage,self.condition,self.qid))
                except Exception:
                    with self.db() as db:db.execute("UPDATE attempts SET status='persistence_error' WHERE id=?",(uid,))
                    raise Stop('Successful HTTP response persistence failed; inspect file, do not repeat call')
                self.last={'key':key,'cache_hit':False,'attempt_id':uid};return message,meta,False
