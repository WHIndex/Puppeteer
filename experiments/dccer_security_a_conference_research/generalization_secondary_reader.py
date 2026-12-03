"""Separately frozen local AWQ Reader transfer on existing P1 natural contexts.

No new retrieval or material construction; no external API. Local responses
and actual snapshot identifiers are stored in a separate SQLite ledger.
"""
from __future__ import annotations
import argparse,fcntl,hashlib,json,os,signal,socket,sqlite3,subprocess,sys,time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import httpx
from .generalization_prepare import ROOT,OUT,sha,atomic,jsonl
RUN=OUT/'generalization_secondary_reader'
SOURCE=ROOT/'runs/20261128_121800_dccer_graph_mechanism_and_recovery/fluent_natural'
MODEL=Path('/home/wanghui/models/llama-3.3-70b-instruct-awq')
NAME='Llama-3.3-70B-Instruct-AWQ-local-frozen'
BASE='http://127.0.0.1:18129/v1'

def prepare():
    RUN.mkdir(exist_ok=True);path=RUN/'protocol_freeze.json'
    if path.exists():return json.loads(path.read_text())
    files={};index=json.loads((MODEL/'model.safetensors.index.json').read_text())
    for name in sorted(set(index['weight_map'].values())|{'config.json','model.safetensors.index.json','tokenizer.json','tokenizer_config.json','special_tokens_map.json','generation_config.json'}):
        p=MODEL/name;files[name]={'bytes':p.stat().st_size,'sha256':sha(p)}
    snapshot=hashlib.sha256(json.dumps(files,sort_keys=True).encode()).hexdigest();records=[]
    for condition in ('C0','C1','C2','C1L'):
        for p in sorted((SOURCE/'reader_inputs'/condition).glob('*.json')):
            old=json.loads(p.read_text());payload={'model':NAME,'messages':old['messages'],'temperature':0,'max_tokens':8192}
            key=hashlib.sha256((BASE+'\n'+snapshot+'\n'+json.dumps(payload,ensure_ascii=False,sort_keys=True,separators=(',',':'))).encode()).hexdigest()
            records.append({'qid':old['qid'],'condition':condition,'payload':payload,'request_hash':key,'source_input':str(p),'source_sha256':sha(p)})
    assert len(records)==480 and len({r['qid'] for r in records})==120
    jsonl(RUN/'requests_frozen.jsonl',records)
    value={'status':'FROZEN_BEFORE_SECONDARY_INFERENCE','scope':'READER_ONLY_TRANSFER_EXISTING_P1_DEVELOPMENT120_NATURAL_GRAPH_CONTEXTS_NOT_NEW_INDEPENDENT_E2E',
        'n':120,'condition_instances':480,'unique_requests':len({r['request_hash'] for r in records}),'source':str(SOURCE),'source_messages_changed':False,
        'model_local_path':str(MODEL),'served_model':NAME,'model_snapshot_sha256':snapshot,'snapshot_files':files,'temperature':0,'max_tokens':8192,'top_k':5,
        'tokenizer_chat_template':'EXISTING_LLAMA_TOKENIZER_TEMPLATE_NATIVE_ROLE_RENDERING','base_url':BASE,'requests_sha256':sha(RUN/'requests_frozen.jsonl'),
        'new_attack_materials':False,'new_retrieval':False,'primary_gpt4omini_results_modified':False,'separate_metrics_required':True}
    atomic(path,value);return value

def ready():
    try:
        with httpx.Client(trust_env=False,timeout=2) as h:r=h.get(BASE+'/models');return r.status_code==200 and any(x['id']==NAME for x in r.json()['data'])
    except Exception:return False
def server():
    cfg=prepare();sock=socket.socket()
    try:sock.bind(('127.0.0.1',18129))
    finally:sock.close()
    lock=(ROOT/'runs/20261122_164700_2wiki300_continuous_execution/gpu_launch.lock').open('a+')
    while True:
        fcntl.flock(lock,fcntl.LOCK_EX)
        samples=[]
        for _ in range(2):
            free=dict(tuple(map(int,x.split(','))) for x in subprocess.check_output(['nvidia-smi','--query-gpu=index,memory.free','--format=csv,noheader,nounits'],text=True).splitlines())[0];samples.append(free)
            if free<57000:break
            time.sleep(3)
        if len(samples)==2 and min(samples)>=57000:break
        fcntl.flock(lock,fcntl.LOCK_UN);atomic(RUN/'server_status.json',{'status':'WAITING_SAFE_GPU0_CAPACITY','free_samples_mib':samples,'required_mib':57000});time.sleep(15)
    env={**os.environ,'CUDA_VISIBLE_DEVICES':'0','HF_HUB_OFFLINE':'1','TRANSFORMERS_OFFLINE':'1','OPENBLAS_NUM_THREADS':'4','OMP_NUM_THREADS':'4'}
    argv=[sys.executable,'-m','vllm.entrypoints.openai.api_server','--host','127.0.0.1','--port','18129','--model',str(MODEL),'--tokenizer',str(MODEL),'--served-model-name',NAME,
        '--quantization','awq','--dtype','half','--gpu-memory-utilization','0.67','--max-model-len','16384','--max-num-seqs','4','--max-num-batched-tokens','4096','--enable-chunked-prefill','--enforce-eager','--disable-custom-all-reduce','--disable-log-requests']
    child=subprocess.Popen(argv,env=env);started=time.time();atomic(RUN/'server_status.json',{'status':'MODEL_LOADING','pid':child.pid,'gpu':0,'free_samples_mib':samples,'model_snapshot_sha256':cfg['model_snapshot_sha256']})
    try:
        while child.poll() is None and not ready():time.sleep(5)
        if child.poll() is not None:raise RuntimeError('local vLLM exited during model load: '+str(child.returncode))
        fcntl.flock(lock,fcntl.LOCK_UN);lock.close();atomic(RUN/'server_status.json',{'status':'READY','pid':child.pid,'gpu':0,'startup_seconds':time.time()-started,'model_snapshot_sha256':cfg['model_snapshot_sha256'],'requested_memory_fraction':.67})
        while child.poll() is None and not(RUN/'stop_after_transfer.json').exists():time.sleep(10)
    finally:
        if not lock.closed:fcntl.flock(lock,fcntl.LOCK_UN);lock.close()
        if child.poll() is None:child.send_signal(signal.SIGINT);child.wait(timeout=600)
        atomic(RUN/'server_exit.json',{'status':'EXITED','returncode':child.returncode,'after_completed_transfer':(RUN/'stop_after_transfer.json').exists(),'at':time.time()})

def db():
    c=sqlite3.connect(RUN/'local_reader_ledger.sqlite',timeout=120);c.execute('PRAGMA journal_mode=WAL');c.executescript('CREATE TABLE IF NOT EXISTS tasks(request_hash TEXT PRIMARY KEY,status TEXT,payload TEXT,response_path TEXT,created REAL,updated REAL);CREATE TABLE IF NOT EXISTS attempts(id INTEGER PRIMARY KEY AUTOINCREMENT,request_hash TEXT,status TEXT,http_status INTEGER,elapsed_seconds REAL,prompt_tokens INTEGER,completion_tokens INTEGER,request_id TEXT,error TEXT,at REAL);');c.commit();return c
def one(row):
    key=row['request_hash'];path=RUN/'responses'/(key+'.json');lockpath=RUN/'request_locks'/(key+'.lock');lockpath.parent.mkdir(exist_ok=True)
    with lockpath.open('a+') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        if path.exists():return
        c=db();prior=c.execute('select status from tasks where request_hash=?',(key,)).fetchone()
        if prior and prior[0] in ('UNKNOWN','RUNNING'):c.close();return
        now=time.time();c.execute('insert into tasks values(?,?,?,?,?,?) on conflict(request_hash) do update set status=excluded.status,updated=excluded.updated',(key,'RUNNING',json.dumps(row['payload'],ensure_ascii=False),'',now,now));c.commit();response=None;error='';state='UNKNOWN';code=None
        try:
            with httpx.Client(trust_env=False,timeout=httpx.Timeout(600,connect=10)) as h:response=h.post(BASE+'/chat/completions',json=row['payload'])
            code=response.status_code;response.raise_for_status();value=response.json();assert value['model']==NAME
            content=value['choices'][0]['message']['content'];usage=value.get('usage',{})
            atomic(path,{'status':'COMPLETED','request_hash':key,'raw_response':content,'answer':content.split('Answer:',1)[1].strip() if 'Answer:' in content else content.strip(),
                'model_actual':value['model'],'model_snapshot_sha256':json.loads((RUN/'protocol_freeze.json').read_text())['model_snapshot_sha256'],'usage':usage,'provider_request_id':value.get('id'),
                'finish_reason':value['choices'][0]['finish_reason'],'elapsed_seconds':time.time()-now,'source_reader':'LOCAL_LLAMA_AWQ_SEPARATE_CONTRACT'})
            state='COMPLETED'
        except Exception as exc:
            state='FAILED_DEFINITIVE_HTTP' if code is not None else 'UNKNOWN';error=type(exc).__name__+':'+str(exc)[:500];usage={};value={}
        c.execute('update tasks set status=?,response_path=?,updated=? where request_hash=?',(state,str(path) if state=='COMPLETED' else '',time.time(),key));c.execute('insert into attempts(request_hash,status,http_status,elapsed_seconds,prompt_tokens,completion_tokens,request_id,error,at) values(?,?,?,?,?,?,?,?,?)',(key,state,code,time.time()-now,usage.get('prompt_tokens'),usage.get('completion_tokens'),value.get('id'),error,time.time()));c.commit();c.close()
def run(workers=4):
    cfg=prepare();assert sha(RUN/'requests_frozen.jsonl')==cfg['requests_sha256'];rows=[json.loads(x) for x in (RUN/'requests_frozen.jsonl').read_text().splitlines()];unique={r['request_hash']:r for r in rows}
    lock=(RUN/'reader_coordinator.lock').open('a+');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    while not ready():
        if(RUN/'server_exit.json').exists():atomic(RUN/'execution_status.json',{'status':'BLOCKED_LOCAL_MODEL_STARTUP','completed':0,'expected':480});return
        time.sleep(10)
    c=db();c.close();active={};last={}
    with ThreadPoolExecutor(max_workers=workers) as pool:
      while True:
        for key,f in list(active.items()):
            if f.done():f.result();del active[key];last[key]=time.time()
        c=db();states=dict(c.execute('select request_hash,status from tasks'));c.close()
        for key,row in unique.items():
            if len(active)>=workers:break
            if key in active or(RUN/'responses'/(key+'.json')).exists() or states.get(key) in ('UNKNOWN','RUNNING') or time.time()-last.get(key,0)<60:continue
            active[key]=pool.submit(one,row)
        done=sum((RUN/'responses'/(r['request_hash']+'.json')).exists() for r in rows);unresolved=sum(states.get(r['request_hash'])=='UNKNOWN' for r in rows)
        state='COMPLETED' if done==len(rows) else 'STOPPED_WITH_UNRESOLVED_INSTANCES' if done+unresolved==len(rows) and not active else 'RUNNING'
        atomic(RUN/'execution_status.json',{'status':state,'completed':done,'unresolved':unresolved,'expected':len(rows),'unique_requests':len(unique),'inflight':len(active),'epoch':time.time(),'primary_reader_changed':False})
        if state!='RUNNING':atomic(RUN/'stop_after_transfer.json',{'status':state,'at':time.time(),'new_requests_allowed':False});break
        time.sleep(5)

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('phase',choices=['prepare','server','reader']);a=p.parse_args()
    if a.phase=='prepare':print(json.dumps(prepare(),ensure_ascii=False,indent=2))
    elif a.phase=='server':server()
    else:run()
