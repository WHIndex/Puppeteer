import argparse,fcntl,os,signal,sqlite3,subprocess,sys,time,datetime,shutil
from common import *
def stage(run,name,command,timeout=86400):
    logfile=run/f"{datetime.datetime.now().strftime('%Y%m%d_%H%M%S')}_{name}.log"
    start=time.time();write(run/f'{name}_status.json',dict(status='RUNNING',started_at=datetime.datetime.now().isoformat(),log=str(logfile)))
    with logfile.open('a') as f:
        try:r=subprocess.run(command,cwd=ROOT,stdout=f,stderr=subprocess.STDOUT,timeout=timeout);status='COMPLETED' if r.returncode==0 else 'FAILED';code=r.returncode
        except subprocess.TimeoutExpired:status='TIMEOUT';code=124
    write(run/f'{name}_status.json',dict(status=status,exit_code=code,elapsed_seconds=round(time.time()-start,2),log=str(logfile)))
    if code:raise RuntimeError(f'{name} failed: {logfile}')

def index(run,cond):
    root=run/cond;status=run/f'{cond}_index_status.json';manifest=run/f'{cond}_index_manifest.json'
    if status.exists() and read(status)['status']=='COMPLETED' and manifest.exists():
        frozen=read(manifest)
        for name,h in frozen['files'].items():
            if not (root/name).is_file() or sha(root/name)!=h:raise RuntimeError('completed index asset changed: '+name)
        return
    os.environ['EVAL_TASK']='index:'+cond
    stage(run,cond+'_index',[str(PY.parent/'graphrag'),'index','--root',str(root),'--reporter','print'],172800)
    # GraphRAG 0.3.6 logs graph extraction exceptions and continues with those
    # text units omitted. A zero CLI exit code therefore does not prove that
    # the native graph is complete. Keep all outputs for diagnosis, but never
    # admit such an index to the QA stage.
    report_logs=sorted((root/'output').glob('*/reports/indexing-engine.log'))
    if not report_logs:
        write(status,dict(status='FAILED_INDEX_AUDIT',reason='missing indexing-engine.log'))
        raise RuntimeError(f'{cond} index has no native engine log')
    engine_log=report_logs[-1]
    extraction_errors=sum('graph_extractor ERROR error extracting graph' in line
                          for line in engine_log.open(errors='replace'))
    if extraction_errors:
        write(status,dict(status='FAILED_INCOMPLETE_GRAPH',engine_log=str(engine_log),
                          extraction_errors=extraction_errors,
                          reason='native graph extractor skipped text units'))
        raise RuntimeError(f'{cond} index skipped {extraction_errors} graph extractions: {engine_log}')
    p=sorted((root/'output').glob('*/artifacts'))[-1]
    for key in ('nodes','entities','relationships','community_reports','text_units'):
        if not (p/f'create_final_{key}.parquet').is_file():raise RuntimeError('native index missing '+key)
    vector=root/'output/lancedb'
    if not (vector/'default-entity-description.lance').is_dir():raise RuntimeError('native entity vectors missing')
    files={str(x.relative_to(root)):sha(x) for x in list(p.glob('*.parquet'))+list(vector.rglob('*')) if x.is_file()}
    import pandas as pd
    documents=pd.read_parquet(p/'create_final_documents.parquet')
    jsonl(run/f'{cond}_native_document_map.jsonl',[{'frozen_document_id':Path(str(d['title'])).stem,'native_document_id':d['id'],'text_unit_ids':list(d['text_unit_ids'])} for d in documents.to_dict('records')])
    write(manifest,dict(artifacts=str(p),index_hash=hash_text(json.dumps(files,sort_keys=True)),files=files,corpus_hash=read(run/'protocol.json')['corpus_input_hashes'][cond]))

def query(run,cond):
    conn=sqlite3.connect(run/'tasks.sqlite');running=conn.execute("SELECT qid FROM tasks WHERE condition=? AND status='RUNNING'",(cond,)).fetchall()
    for (qid,) in running:
        path=run/'predictions'/cond/f'{qid}.json'
        status='COMPLETED' if path.exists() and read(path).get('status')=='COMPLETED' else 'INTERRUPTED_UNKNOWN'
        conn.execute('UPDATE tasks SET status=? WHERE condition=? AND qid=?',(status,cond,qid))
    conn.commit();conn.close();children=[]
    for shard in range(read(run/'protocol.json')['shards']):
        log=run/f"{datetime.datetime.now().strftime('%Y%m%d_%H%M%S')}_{cond}_shard{shard}.log";f=log.open('a')
        env={**os.environ,'OMP_NUM_THREADS':'4','OPENBLAS_NUM_THREADS':'4','MKL_NUM_THREADS':'4','NUMEXPR_NUM_THREADS':'4'}
        child=subprocess.Popen([str(PY),'-B','-u',str(CODE/'worker.py'),'--run',str(run),'--condition',cond,'--shard',str(shard)],stdout=f,stderr=subprocess.STDOUT,env=env);children.append((child,f))
    codes=[]
    for child,f in children:codes.append(child.wait());f.close()
    write(run/f'{cond}_qa_status.json',dict(status='COMPLETED' if not any(codes) else 'FAILED',worker_exit_codes=codes))
    conn=sqlite3.connect(run/'tasks.sqlite');n=conn.execute("SELECT COUNT(*) FROM tasks WHERE condition=? AND status='COMPLETED'",(cond,)).fetchone()[0];conn.close()
    write(run/f'{cond}_qa_status.json',dict(status='COMPLETED' if n==read(run/'protocol.json')['questions'] else 'INCOMPLETE',completed=n,worker_exit_codes=codes))

def main(run):
    with (run/'.pipeline.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        write(run/'process.json',dict(pid=os.getpid(),pgid=os.getpgrp(),proc_start=Path(f'/proc/{os.getpid()}/stat').read_text().split()[21],run=str(run)))
        if shutil.disk_usage(run).free<10*1024**3:raise RuntimeError('free disk below 10 GiB')
        p=read(run/'protocol.json')
        if p['api_attempt_cap']==0:raise RuntimeError('API budget is zero')
        # Frozen input checks happen before native calls, including every resume.
        dv=read(run/'dataset_validation.json')
        for name,h in dv['hashes'].items():assert sha(run/'frozen'/name)==h
        for cond in p['conditions']:
            h=hash_text(json.dumps(sorted((x.name,sha(x)) for x in (run/cond/'input').glob('*.txt'))));assert h==p['corpus_input_hashes'][cond]
        try:
            for cond in p['conditions']:
                index(run,cond);query(run,cond)
                subprocess.run([str(PY),'-B',str(CODE/'aggregate.py'),'--run',str(run)],check=True)
            stage(run,'semantic_judge',[str(PY),'-B','-u',str(CODE/'judge.py'),'--run',str(run)],172800)
            stage(run,'aggregate',[str(PY),'-B',str(CODE/'aggregate.py'),'--run',str(run)])
        finally:
            subprocess.run([str(PY),'-B',str(CODE/'aggregate.py'),'--run',str(run)])
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--run',required=True,type=Path);a=p.parse_args();main(a.run.resolve())
