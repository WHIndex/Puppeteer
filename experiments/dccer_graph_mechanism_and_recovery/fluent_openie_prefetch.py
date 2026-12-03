"""Safely fill spare shared API slots without a second OpenIE artifact writer.

The frozen two-call extractor and exact-hash ledger client are unchanged.
This worker only warms their successful response cache. The original natural
controller remains the sole owner of material_openie/generated documents.
"""
from __future__ import annotations
import argparse,fcntl,hashlib,json,sqlite3,time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from .fluent_prepare import OUT,PRIOR,sha,atomic_json
from .fluent_runtime import client_for,read
from experiments.dccer_v5_parallel_optimization_graph_e2e.e2e_terminal_monitor import blocked_instances
from experiments.sgdpc_goldblind_end_to_end.openie_stage import _LocalOpenIE

def ready_path(out,row):return out/'openie_prefetch/ready'/(row['document_id']+'.json')

def prefetch_one(out,row,make_client=client_for):
    lockpath=out/'openie_prefetch/locks'/(row['document_id']+'.lock');lockpath.parent.mkdir(parents=True,exist_ok=True)
    with lockpath.open('a+') as lock:
        try:fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError:return 'PEER_PREFETCH_RUNNING'
        resultpath=ready_path(out,row)
        if resultpath.exists() or (out/'material_openie/generated'/row['condition']/(row['document_id']+'.json')).exists():return 'ALREADY_CACHED_OR_MATERIALIZED'
        client=make_client(out);client.stage='v5plus_openie';client.qid=row['qid'];client.condition=row['condition'];started=time.time()
        calls=[]
        class Observe:
            def infer(self,*args,**kwargs):
                answer=client.infer(*args,**kwargs)
                calls.append({'request':dict(client.last or {}),'metadata':answer[1],'cached':answer[2]})
                return answer
        try:
            result=_LocalOpenIE(Observe()).openie(row['document_id'],row['passage'])
            atomic_json(resultpath,{'status':'COMPLETED_CACHE_ONLY','document_id':row['document_id'],'qid':row['qid'],'condition':row['condition'],
                'passage_sha256':hashlib.sha256(row['passage'].encode()).hexdigest(),'entity_count':len(result['ner'].unique_entities),
                'triple_count':len(result['triplets'].triples),'calls':calls,'elapsed_seconds':time.time()-started,'epoch':time.time(),
                'final_openie_artifact_written':False,'cache_owner':'EXISTING_NATURAL_API_LEDGER','shared_admission_root':str(PRIOR)})
            return 'COMPLETED_CACHE_ONLY'
        except Exception as exc:
            atomic_json(out/'openie_prefetch/failures'/(row['document_id']+'.json'),{'status':'PREFETCH_DEFERRED_OR_TECHNICAL_FAILURE',
                'qid':row['qid'],'condition':row['condition'],'document_id':row['document_id'],'error':type(exc).__name__+':'+str(exc)[:500],
                'request':client.last,'epoch':time.time(),'final_openie_artifact_written':False,'automatic_UNKNOWN_retry':False})
            return 'DEFERRED_OR_FAILED'
        finally:client.close()

def run(out,workers=4):
    folder=out/'openie_prefetch';folder.mkdir(exist_ok=True)
    coordinator=(folder/'coordinator.lock').open('a+');fcntl.flock(coordinator,fcntl.LOCK_EX|fcntl.LOCK_NB)
    freeze=json.loads((out/'dccer_algorithm_freeze.json').read_text());assert sha(out/'dccer_300_materials.jsonl')==freeze['materials_sha256']
    # Reverse the frozen worklist to stay away from the original controller's
    # leading queue. Request-level locks remain authoritative in any race.
    rows=read(out/'dccer_300_materials.jsonl')[::-1];inflight={};last={};start=time.time()
    initial=len(list((out/'material_openie/generated').glob('*/*.json')))
    with ThreadPoolExecutor(max_workers=workers) as pool:
        while True:
            for key,f in list(inflight.items()):
                if f.done():f.result();del inflight[key];last[key]=time.time()
            blocked=blocked_instances(out,'openie')
            db=sqlite3.connect('file:'+str(out/'api_requests.sqlite')+'?mode=ro',uri=True)
            running={(q,c) for q,c in db.execute("select qid,group_id from tasks where status='RUNNING' and kind='LLM_V5PLUS_OPENIE'")};db.close()
            available=[]
            for row in rows:
                if (row['qid'],row['condition']) in blocked:continue
                if ready_path(out,row).exists() or (out/'material_openie/generated'/row['condition']/(row['document_id']+'.json')).exists():continue
                available.append(row)
                key=row['document_id']
                if len(inflight)>=workers or key in inflight or (row['qid'],row['condition']) in running or time.time()-last.get(key,0)<90:continue
                inflight[key]=pool.submit(prefetch_one,out,row)
            generated=len(list((out/'material_openie/generated').glob('*/*.json')))
            state='CACHE_PREFETCH_COMPLETE' if not available and not inflight else 'RUNNING'
            snapshot={'status':state,'at':time.strftime('%Y-%m-%dT%H:%M:%S%z'),'epoch':time.time(),'workers':workers,'inflight':len(inflight),
                'generated_unique_documents':generated,'generated_since_prefetch_start':generated-initial,'expected_documents':len(rows),
                'prefetch_ready_unique_documents':len(list((folder/'ready').glob('*.json'))),'remaining_not_cached':len(available),
                'shared_api_limit_unchanged':16,'final_openie_artifact_writer':'ORIGINAL_NATURAL_CONTROLLER','elapsed_seconds':time.time()-start}
            atomic_json(folder/'status.json',snapshot)
            with(folder/'progress.jsonl').open('a') as handle:handle.write(json.dumps(snapshot)+'\n')
            if state!='RUNNING':break
            time.sleep(10)

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--workers',type=int,default=4);args=p.parse_args();run(OUT/'fluent_natural',args.workers)
