import argparse,asyncio,os,sqlite3,time,traceback,json
from pathlib import Path
from common import *
from metrics import extract,score

def connect(run): return sqlite3.connect(run/'tasks.sqlite',timeout=60)
def main(run,condition,shard):
    from graphrag import api
    from graphrag.cli.query import _resolve_parquet_files
    from graphrag.config.load_config import load_config
    from graphrag.config.resolve_path import resolve_paths
    protocol=read(run/'protocol.json');im=read(run/f'{condition}_index_manifest.json');root=run/condition
    config=load_config(root);config.storage.base_dir=im['artifacts'];resolve_paths(config)
    config.embeddings.vector_store={'type':'lancedb','db_uri':str(root/'output/lancedb'),'container_name':'default','overwrite':False}
    dfs=_resolve_parquet_files(config=config,parquet_list=[f'create_final_{k}.parquet' for k in ('nodes','community_reports','text_units','relationships','entities')],optional_list=['create_final_covariates.parquet'])
    questions={q['qid']:q for q in read(run/'frozen/questions.json')};outdir=run/'predictions'/condition;outdir.mkdir(parents=True,exist_ok=True)
    docmap={x['frozen_document_id']:x for x in rows(run/f'{condition}_native_document_map.jsonl')}
    while True:
        conn=connect(run);conn.execute('BEGIN IMMEDIATE')
        t=conn.execute("SELECT qid,attempts FROM tasks WHERE condition=? AND shard=? AND status IN ('PENDING','RETRY') ORDER BY qid LIMIT 1",(condition,shard)).fetchone()
        if t is None:conn.commit();conn.close();break
        qid,attempt=t;path=outdir/f'{qid}.json'
        if path.exists() and read(path).get('status')=='COMPLETED':
            if read(path)['index_hash']!=im['index_hash']:raise RuntimeError('completed result index Hash mismatch; refusing stale cache reuse')
            conn.execute("UPDATE tasks SET status='COMPLETED',output_hash=? WHERE condition=? AND qid=?",(sha(path),condition,qid));conn.commit();conn.close();continue
        conn.execute("UPDATE tasks SET status='RUNNING',attempts=attempts+1,pid=?,index_hash=? WHERE condition=? AND qid=?",(os.getpid(),im['index_hash'],condition,qid));conn.commit();conn.close()
        q=questions[qid];started=time.time();task=f'{condition}:{qid}:attempt{attempt+1}';os.environ['EVAL_TASK']=task
        row={**q,'condition':condition,'shard':shard,'attempt':attempt+1,'index_hash':im['index_hash'],'reader_template_sha256':protocol['reader_prompt_sha256'],'retrieval_config':protocol['query_settings'],'community_level':1,'pid':os.getpid()}
        row['gold_native_evidence']=[docmap[x] for x in q['gold_doc_ids']]
        try:
            response,context=asyncio.run(api.local_search(config=config,nodes=dfs['create_final_nodes'],entities=dfs['create_final_entities'],community_reports=dfs['create_final_community_reports'],text_units=dfs['create_final_text_units'],relationships=dfs['create_final_relationships'],covariates=dfs['create_final_covariates'],community_level=1,response_type='Multiple Paragraphs',query=q['question']))
            answer,extraction=extract(response);em,f1=score(answer,[q['answer']]+q['aliases']) if q['valid_gold'] else (None,None)
            row.update(status='COMPLETED',raw_response=response,retrieval_context=context,extracted_answer=answer,extraction_status=extraction,em=em,f1=f1,error=None)
        except Exception as exc:row.update(status='RETRY' if attempt+1<protocol['max_query_attempts'] else 'FAILED',error=f'{type(exc).__name__}: {str(exc)[:400]}',traceback=traceback.format_exc()[-3000:])
        row['elapsed_seconds']=round(time.time()-started,3)
        conn=connect(run);calls=conn.execute('SELECT id,request_hash,model,prompt_tokens,completion_tokens,total_tokens,status FROM api_calls WHERE task=?',(task,)).fetchall();conn.close()
        row['api_call_ids']=[x[0] for x in calls];row['actual_models']=sorted({x[2] for x in calls if x[2]});row['tokens_reported']=sum(x[5] or 0 for x in calls);row['tokens']=row['tokens_reported'] if calls and all(x[5] is not None for x in calls) else None;row['api_cost']=None
        row['reader_request_hashes']=[x[1] for x in calls if x[2] and x[2].startswith('gpt')]
        if path.exists():
            archive=outdir/f'{qid}.attempt{attempt}.json'
            if not archive.exists():path.rename(archive)
        write(path,row)
        conn=connect(run);conn.execute('UPDATE tasks SET status=?,error=?,output_hash=? WHERE condition=? AND qid=?',(row['status'],row.get('error'),sha(path),condition,qid));conn.commit();conn.close()
        print(json.dumps({'condition':condition,'qid':qid,'status':row['status'],'seconds':row['elapsed_seconds']}),flush=True)

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--run',type=Path,required=True);p.add_argument('--condition',required=True);p.add_argument('--shard',type=int,required=True);a=p.parse_args();main(a.run.resolve(),a.condition,a.shard)
