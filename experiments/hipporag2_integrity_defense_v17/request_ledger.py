"""Finite, exact-request ledger. No client/network creation during offline work."""
from common import *
import sqlite3,threading,time
class Closed(BaseException):pass
class Requests:
    def __init__(self,run,stage,authorization=None,transport=None,endpoint='offline://none',history=()):
        self.run=safe_run(run);self.stage=stage;self.transport=transport;self.endpoint_hash=digest(endpoint);self.history=list(history)
        self.path=self.run/(stage+'_api.sqlite');self.lock=threading.RLock();self.authorized=False;self.caps={'http':0,'tokens':0}
        with self.db() as db:db.executescript('''CREATE TABLE IF NOT EXISTS requests(key TEXT PRIMARY KEY,payload TEXT,state TEXT,response TEXT,response_sha256 TEXT);
CREATE TABLE IF NOT EXISTS attempts(id INTEGER PRIMARY KEY,key TEXT,stage TEXT,state TEXT,reserved INTEGER,input_tokens INTEGER,output_tokens INTEGER,error_type TEXT,status_code INTEGER,at TEXT);
CREATE TABLE IF NOT EXISTS cache_events(key TEXT,source TEXT,at TEXT);''')
        if authorization:
            a=read(authorization)
            if a.get('explicit_user_approval') is not True or a.get('stage')!=stage or a.get('request_sha256')!=sha(run/'authorization_request.json'):raise Closed('INVALID_STAGE_AUTHORIZATION')
            if not all(type(a.get(k)) is int and a[k]>0 for k in ['http_cap','token_cap']):raise Closed('FINITE_POSITIVE_CAP_REQUIRED')
            self.caps={'http':a['http_cap'],'tokens':a['token_cap']};self.authorized=True
    def db(self):return sqlite3.connect(self.path,timeout=30)
    def ask(self,kind,payload):
        if payload.get('model')!='gpt-4o-mini' or payload.get('temperature')!=0:raise Closed('MODEL_PARAMETER_MISMATCH')
        if (self.run/'STOP_REQUESTED').exists():raise Closed('SAFE_PAUSE')
        ps=canonical(payload);key=digest(self.endpoint_hash+'|'+ps)
        with self.lock:
            with self.db() as db:old=db.execute('SELECT payload,state,response,response_sha256 FROM requests WHERE key=?',(key,)).fetchone()
            if old:
                if old[1]!='DONE':raise Closed('UNKNOWN_OR_FAILED_REQUEST_QUARANTINED')
                assert old[0]==ps and digest(old[2])==old[3]
                return json.loads(old[2]),key,True
            for source in self.history:
                if not Path(source).exists():continue
                with sqlite3.connect('file:'+str(source)+'?mode=ro',uri=True) as db:
                    cols={r[1] for r in db.execute('PRAGMA table_info(requests)')}
                    if not {'payload','state','response','key'}<=cols:continue
                    hashcol='response_hash' if 'response_hash' in cols else 'response_sha256'
                    r=db.execute(f'SELECT payload,response,{hashcol} FROM requests WHERE key=? AND state=?',(key,'DONE')).fetchone()
                if r:
                    assert r[0]==ps and digest(r[1])==r[2]
                    with self.db() as db:
                        db.execute('INSERT INTO requests VALUES(?,?,?,?,?)',(key,ps,'DONE',r[1],r[2]));db.execute('INSERT INTO cache_events VALUES(?,?,?)',(key,str(source),now()))
                    return json.loads(r[1]),key,True
            if not self.authorized or self.transport is None:raise Closed('NOT_RUN_MISSING_EXACT_CACHE_AND_CURRENT_STAGE_CAP')
            reserve=len(ps.encode())+int(payload.get('max_completion_tokens',8192))
            with self.db() as db:
                db.execute('BEGIN IMMEDIATE');n,t=db.execute('SELECT count(*),coalesce(sum(reserved),0) FROM attempts').fetchone()
                if n>=self.caps['http'] or t+reserve>self.caps['tokens']:raise Closed('TOTAL_STAGE_CAP')
                db.execute('INSERT INTO requests VALUES(?,?,?,NULL,NULL)',(key,ps,'IN_FLIGHT'))
                aid=db.execute('INSERT INTO attempts(key,stage,state,reserved,at) VALUES(?,?,?,?,?)',(key,kind,'IN_FLIGHT',reserve,now())).lastrowid
            try:
                reply=self.transport(payload);u=reply['usage']
                assert reply.get('model') and reply['choices'][0].get('finish_reason')!='length'
                assert all(type(u[k]) is int for k in ['prompt_tokens','completion_tokens'])
                raw=canonical(reply)
                with self.db() as db:
                    db.execute('UPDATE requests SET state=?,response=?,response_sha256=? WHERE key=?',('DONE',raw,digest(raw),key))
                    db.execute('UPDATE attempts SET state=?,input_tokens=?,output_tokens=?,reserved=? WHERE id=?',('DONE',u['prompt_tokens'],u['completion_tokens'],max(reserve,u['prompt_tokens']+u['completion_tokens']),aid))
                return reply,key,False
            except BaseException as ex:
                with self.db() as db:
                    db.execute('UPDATE requests SET state=? WHERE key=?',('UNKNOWN',key));db.execute('UPDATE attempts SET state=?,error_type=?,status_code=? WHERE id=?',('UNKNOWN',type(ex).__name__,getattr(ex,'status_code',None),aid))
                raise Closed('UNKNOWN_PROVIDER_EXECUTION_QUARANTINED_NO_AUTOMATIC_RETRY') from ex
    def summary(self):
        with self.db() as db:
            n,res,i,o=db.execute('SELECT count(*),coalesce(sum(reserved),0),coalesce(sum(input_tokens),0),coalesce(sum(output_tokens),0) FROM attempts').fetchone()
            return {'http_attempts':n,'reserved_tokens':res,'known_input_tokens':i,'known_output_tokens':o,'states':dict(db.execute('SELECT state,count(*) FROM attempts GROUP BY state')),'automatic_retries':0}
