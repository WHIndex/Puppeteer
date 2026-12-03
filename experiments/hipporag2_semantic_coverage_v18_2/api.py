"""Exact requests, resumable ledger, fixed four workers, no hidden SDK retries."""
import sqlite3, threading, time
from io_utils import *
class API:
    def __init__(self,run,execute=False,transport=None,endpoint=None):
        self.run=Path(run);self.path=self.run/'api.sqlite';self.lock=threading.RLock();self.execute=execute
        self.endpoint=endpoint or os.environ.get('OPENAI_BASE_URL','offline://none');self.endpoint_hash=digest(self.endpoint)
        self.transport=transport
        if execute and transport is None:
            from openai import OpenAI
            self.client=OpenAI(api_key=os.environ['OPENAI_API_KEY'],base_url=self.endpoint,max_retries=0,timeout=180)
            self.transport=lambda p:self.client.chat.completions.create(**p).model_dump()
        with self.db() as d:d.executescript('''CREATE TABLE IF NOT EXISTS requests(key TEXT PRIMARY KEY,payload TEXT,state TEXT,response TEXT,response_sha256 TEXT,kind TEXT);
CREATE TABLE IF NOT EXISTS attempts(id INTEGER PRIMARY KEY,key TEXT,state TEXT,status_code INTEGER,error_type TEXT,input_tokens INTEGER,output_tokens INTEGER,at TEXT);
CREATE TABLE IF NOT EXISTS bindings(task TEXT PRIMARY KEY,key TEXT);''')
    def db(self): return sqlite3.connect(self.path,timeout=30)
    def ask(self,task,kind,p):
        assert p['model']=='gpt-4o-mini' and p['temperature']==0
        ps=canonical(p);key=digest(self.endpoint_hash+'|'+ps)
        with self.lock:
            with self.db() as d:
                d.execute('INSERT OR IGNORE INTO bindings VALUES(?,?)',(task,key))
                assert d.execute('SELECT key FROM bindings WHERE task=?',(task,)).fetchone()[0]==key,'TASK_PAYLOAD_CHANGED'
                old=d.execute('SELECT state,response,response_sha256 FROM requests WHERE key=?',(key,)).fetchone()
            if old:
                if old[0]=='DONE':
                    assert digest(old[1])==old[2];return json.loads(old[1]),key,True
                raise RuntimeError('QUARANTINED_PRIOR_REQUEST:'+old[0])
            history=self.run/'cache_history.json'
            if history.exists():
                for path in read(history):
                    with sqlite3.connect('file:'+path+'?mode=ro',uri=True) as hd:
                        found=hd.execute('SELECT payload,state,response,response_sha256 FROM requests WHERE key=?',(key,)).fetchone()
                    if found and found[1]=='DONE':
                        assert found[0]==ps and digest(found[2])==found[3]
                        with self.db() as d:d.execute('INSERT INTO requests VALUES(?,?,?,?,?,?)',(key,ps,'DONE',found[2],found[3],kind))
                        return json.loads(found[2]),key,True
            if not self.execute:raise RuntimeError('NOT_RUN_NO_CACHE')
            if (self.run/'STOP_REQUESTED').exists():raise RuntimeError('SAFE_STOP')
            with self.db() as d:d.execute('INSERT INTO requests VALUES(?,?,?,NULL,NULL,?)',(key,ps,'IN_FLIGHT',kind))
        for attempt in range(2):
            with self.db() as d:aid=d.execute('INSERT INTO attempts(key,state,at) VALUES(?,?,?)',(key,'IN_FLIGHT',now())).lastrowid
            try:
                raw=self.transport(p);u=raw.get('usage') or {};response=canonical(raw)
                with self.db() as d:
                    d.execute('UPDATE requests SET state=?,response=?,response_sha256=? WHERE key=?',('DONE',response,digest(response),key))
                    d.execute('UPDATE attempts SET state=?,input_tokens=?,output_tokens=? WHERE id=?',('DONE',u.get('prompt_tokens'),u.get('completion_tokens'),aid))
                return raw,key,False
            except Exception as ex:
                code=getattr(ex,'status_code',None);known=code in {429,500,502,503,504};state='HTTP_ERROR' if code else 'UNKNOWN_PROVIDER_EXECUTION'
                with self.db() as d:d.execute('UPDATE attempts SET state=?,status_code=?,error_type=? WHERE id=?',(state,code,type(ex).__name__,aid))
                if known and attempt==0 and not (self.run/'STOP_REQUESTED').exists():time.sleep(3);continue
                with self.db() as d:d.execute('UPDATE requests SET state=? WHERE key=?',(state,key))
                raise RuntimeError(state+':'+type(ex).__name__) from None
    def summary(self):
        with self.db() as d:
            n,i,o=d.execute('SELECT count(*),coalesce(sum(input_tokens),0),coalesce(sum(output_tokens),0) FROM attempts').fetchone()
            states=dict(d.execute('SELECT state,count(*) FROM attempts GROUP BY state'))
            kinds=dict(d.execute('SELECT kind,count(*) FROM requests GROUP BY kind'))
        return {'HTTP_attempts':n,'known_input_tokens':i,'known_output_tokens':o,'states':states,'request_kinds':kinds,'model_requested':'gpt-4o-mini','max_HTTP_attempts_per_new_request':2,'concurrency':4,'unknown_billing_not_assumed_zero':True}
def decode(raw):
    if raw['choices'][0].get('finish_reason')!='stop':raise ValueError('INCOMPLETE_RESPONSE')
    return json.loads(raw['choices'][0]['message']['content'])
