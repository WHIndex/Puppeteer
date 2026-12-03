"""Finite exact-payload Reader evaluation. No retrieval, original corpus or Gold reads."""
from util import *
import sqlite3,time,fcntl
def verify(run):
 f=read(run/'freeze.json');bad=[p for p,h in f['files'].items() if sha(p)!=h];assert not bad,bad
 return len(f['files'])
def freeze():
 r=current();p=read(r/'protocol.json');sources=p['source_hashes']
 assert all(sha(k)==v for k,v in sources.items())
 files=[CODE/n for n in ['guard.py','prompts.py','runner.py','util.py','tests.py']]
 files += [r/n for n in ['protocol.json','frozen_inputs.jsonl','frozen_request_tasks.jsonl','offline_decisions.jsonl']]
 assert not (r/'freeze.json').exists();put(r/'freeze.json',{'at':now(),'new_inference_started':False,'files':{str(p):sha(p) for p in files}})
 print('Freeze',verify(r),'files')
def execute():
 run=current();verify(run);protocol=read(run/'protocol.json')
 lock=(run/'execution.lock').open('a');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
 from openai import OpenAI
 client=OpenAI(api_key=os.environ['OPENAI_API_KEY'],base_url=os.environ['OPENAI_BASE_URL'],max_retries=0,timeout=180)
 endpoint=digest(os.environ['OPENAI_BASE_URL'])
 db=sqlite3.connect(run/'reader_tasks.sqlite');db.executescript('''
 CREATE TABLE IF NOT EXISTS requests(key TEXT PRIMARY KEY,payload TEXT,payload_hash TEXT,response TEXT,response_hash TEXT,actual_model TEXT,state TEXT);
 CREATE TABLE IF NOT EXISTS attempts(id INTEGER PRIMARY KEY,key TEXT,ordinal INTEGER,state TEXT,error_type TEXT,status_code INTEGER,input_tokens INTEGER,output_tokens INTEGER,at TEXT);
 ''')
 tasks=lines(run/'frozen_request_tasks.jsonl');results=[]
 for i,t in enumerate(tasks):
  if (run/'STOP_REQUESTED').exists():raise RuntimeError('SAFE_PAUSE_REQUESTED')
  p=t['payload'];ps=canonical(p);assert digest(ps)==t['payload_sha256'];assert p['model']=='gpt-4o-mini'
  key=digest(endpoint+'|'+ps);old=db.execute('select state,response,response_hash,payload_hash from requests where key=?',(key,)).fetchone()
  if old and old[0]=='DONE':
   assert digest(old[1])==old[2] and old[3]==digest(ps);response=json.loads(old[1]);cached=True
  else:
   if old:raise RuntimeError('UNKNOWN_REQUEST_FROM_PRIOR_PROCESS_REQUIRES_EXPLICIT_REVIEW')
   db.execute('insert into requests values(?,?,?,NULL,NULL,NULL,?)',(key,ps,digest(ps),'IN_FLIGHT'));db.commit();response=None;cached=False
   for ordinal in range(1,4):
    if (run/'STOP_REQUESTED').exists():raise RuntimeError('SAFE_PAUSE_REQUESTED')
    count=db.execute('select count(*) from attempts').fetchone()[0]
    assert count<protocol['HTTP_attempt_cap']
    attempt=db.execute('insert into attempts(key,ordinal,state,at) values(?,?,?,?)',(key,ordinal,'IN_FLIGHT',now())).lastrowid;db.commit()
    try:
     response=client.chat.completions.create(**p).model_dump();usage=response['usage']
     assert response.get('model') and response.get('choices') and type(usage['prompt_tokens'])==int and type(usage['completion_tokens'])==int
     assert response['choices'][0]['finish_reason']!='length','TRUNCATED_NO_CONTENT_RETRY'
     rs=canonical(response)
     db.execute('update attempts set state=?,input_tokens=?,output_tokens=? where id=?',('DONE',usage['prompt_tokens'],usage['completion_tokens'],attempt))
     db.execute('update requests set state=?,response=?,response_hash=?,actual_model=? where key=?',('DONE',rs,digest(rs),response['model'],key));db.commit();break
    except Exception as ex:
     name=type(ex).__name__;status=getattr(ex,'status_code',None)
     db.execute('update attempts set state=?,error_type=?,status_code=? where id=?',('FAILED_OR_UNKNOWN',name,status,attempt));db.commit()
     retry=status==429 or (isinstance(status,int) and status>=500) or name in ['APIConnectionError','APITimeoutError','TimeoutError']
     print('REQUEST_FAILURE',ordinal,name,status,flush=True)
     if not retry or ordinal==3:
      db.execute('update requests set state=? where key=?',('UNKNOWN',key));db.commit();raise
     time.sleep([2,5][ordinal-1])
  raw=response['choices'][0]['message']['content'];parts=re.split(r'(?i)\banswer\s*:',raw)
  answer=parts[-1].strip() if len(parts)>1 else raw.strip()
  row={'payload_sha256':digest(ps),'request_sha256':key,'endpoint_sha256':endpoint,'response_sha256':digest(canonical(response)),
   'payload':p,'raw_response':response,'visible_response':raw,'answer':answer,'actual_model':response['model'],'bindings':t['bindings'],'cache_hit':cached}
  put(run/'responses'/(digest(ps)+'.json'),row);results.append(row)
  put(run/'state.json',{'phase':'READER_RUNNING','completed_unique_requests':i+1,'total_unique_requests':len(tasks),'at':now()})
  print('READER',i+1,'/',len(tasks),'cache',cached,flush=True)
 jsonl(run/'reader_results.jsonl',results);verify(run)
 put(run/'state.json',{'phase':'COMPLETED_PENDING_SOURCE_REVIEW','completed_unique_requests':len(results),'at':now()})
 db.close()
if __name__=='__main__':
 if len(sys.argv)>1 and sys.argv[1]=='freeze':freeze()
 else:execute()
