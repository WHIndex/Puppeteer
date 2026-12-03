"""Incremental batched delta embeddings and independent historical-COW views.

Actual HippoRAG retrieval is preserved; the historical new-entity-only COW
update differs from native all-entity synonym recomputation and is labelled.
"""
from __future__ import annotations
import argparse,copy,fcntl,hashlib,json,os,subprocess,time,traceback,gc,ctypes
from pathlib import Path
import numpy as np
from .e2e_client import client_for
from .e2e_api import reuse_runs,upstream_same_material
from .e2e_terminal_monitor import blocked_instances
from experiments.dccer_baseline300_native_e2e import graph_isolated_retrieval as old

ROOT=Path(__file__).resolve().parents[2]
OLD=ROOT/'runs/20261127_234848_dccer_baseline300_native_e2e'
GLOBAL=ROOT/'runs/20261122_164700_2wiki300_continuous_execution'

def batch_cache(batch):
 result={}
 for kind in ('chunk','entity','fact'):
  z=np.load(Path(batch)/(kind+'.npz'),allow_pickle=False)
  result[kind]={key:(text,vector) for key,text,vector in zip(z['ids'].tolist(),z['texts'].tolist(),z['vectors'])}
 return result

def cpu_config():
 old.configure_gpu(-1)
 import torch
 torch.set_num_threads(4)
 try:
  from threadpoolctl import threadpool_limits
  threadpool_limits(4)
 except ImportError:pass

def acquire_host_slot(out,shard):
 directory=out.parent/'graph_host_slots';directory.mkdir(exist_ok=True);started=time.time()
 while True:
  mem={line.split(':')[0]:int(line.split()[1]) for line in Path('/proc/meminfo').read_text().splitlines() if line.startswith(('MemAvailable:','SwapFree:'))}
  policy=out.parent/'graph_host_policy.json'
  limit=int(json.loads(policy.read_text()).get('max_resident_workers',4)) if policy.exists() else 4
  if mem['MemAvailable']>=100*1024*1024:
   for i in range(limit):
    f=(directory/f'slot{i}.lock').open('a+')
    try:fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB)
    except BlockingIOError:f.close();continue
    old.atomic_json(out/f'graph_host_slot_s{shard}.json',{'status':'ACQUIRED','pid':os.getpid(),'slot':i,'mem_available_kib':mem['MemAvailable'],'wait_seconds':time.time()-started})
    return f
  old.atomic_json(out/f'graph_host_slot_s{shard}.json',{'status':'WAITING_HOST_MEMORY_SLOT','pid':os.getpid(),'max_resident_workers':limit,'mem_available_kib':mem['MemAvailable'],'wait_seconds':time.time()-started})
  time.sleep(10)

def acquire_gpu():
 lock=(GLOBAL/'gpu_launch.lock').open('a+')
 while True:
  fcntl.flock(lock,fcntl.LOCK_EX)
  raw=subprocess.check_output(['nvidia-smi','--query-gpu=index,memory.free','--format=csv,noheader,nounits'],text=True)
  values=[tuple(map(int,line.split(','))) for line in raw.splitlines()]
  gpu,free=max(values,key=lambda x:x[1])
  if free>=26000:return lock,gpu
  fcntl.flock(lock,fcntl.LOCK_UN);time.sleep(15)

def embed(out):
 h=(out/'embedding.lock').open('a+');fcntl.flock(h,fcntl.LOCK_EX|fcntl.LOCK_NB)
 assert old.sha(out/'dccer_300_materials.jsonl')==json.loads((out/'dccer_algorithm_freeze.json').read_text())['materials_sha256']
 rows=old.read_jsonl(out/'dccer_300_materials.jsonl');lock,gpu=acquire_gpu();started=time.time()
 try:
  old.configure_gpu(gpu);base=old.load_base(old.ForbiddenLLM())
 finally:fcntl.flock(lock,fcntl.LOCK_UN);lock.close()
 old.load_compatible_query_cache(out,base,json.loads((out/'historical300_manifest.json').read_text())['questions'])
 from src.hipporag.utils.misc_utils import compute_mdhash_id
 from src.hipporag.utils.embed_utils import retrieve_knn
 # Existing deltas are read-only exact text/model cache hits, not cloned indexes.
 reusable=old.delta_cache(OLD);vector_cache={k:{text:vec for text,vec in d.values()} for k,d in reusable.items()}
 neighbors_cache=json.loads((OLD/'graph_delta/base_neighbors.json').read_text())
 base_text={k:set(getattr(base,k+'_embedding_store').text_to_hash_id) for k in ('chunk','entity','fact')}
 while True:
  terminal=blocked_instances(out,'openie')
  for r in rows:
   ready=out/'embedding_ready'/r['condition']/(r['document_id']+'.json')
   source=upstream_same_material(out,r)
   if source and not ready.exists():
    src=source/'embedding_ready'/r['condition']/(r['document_id']+'.json')
    if src.exists():old.atomic_json(ready,{**json.loads(src.read_text()),'reuse_source':str(src),'reuse_source_sha256':old.sha(src)})
  pending=[r for r in rows if (r['qid'],r['condition']) not in terminal and not (out/'embedding_ready'/r['condition']/(r['document_id']+'.json')).exists()
   and (out/'material_openie/generated'/r['condition']/(r['document_id']+'.json')).exists() and upstream_same_material(out,r) is None]
  done=len(list((out/'embedding_ready').glob('*/*.json')))
  blocked=sum((r['qid'],r['condition']) in terminal and not (out/'embedding_ready'/r['condition']/(r['document_id']+'.json')).exists() for r in rows)
  if done+blocked==len(rows):break
  if not pending:time.sleep(5);continue
  pending=sorted(pending,key=lambda r:(r['qid'],r['condition']))[:40]
  key=hashlib.sha256('\n'.join(r['document_id'] for r in pending).encode()).hexdigest()[:20]
  batch=out/'embedding_batches'/key;batch.mkdir(parents=True,exist_ok=True);items=[];texts={k:set() for k in base_text};begin=time.time()
  for r in pending:
   p=out/'material_openie/generated'/r['condition']/(r['document_id']+'.json');ie=json.loads(p.read_text())
   assert ie['idx']==r['document_id'] and ie['passage']==r['passage']
   proc=old.processed(ie);items.append({**r,**proc,'openie_sha256':old.sha(p)})
   for kind,vs in {'chunk':[r['passage']],'entity':proc['entities'],'fact':proc['facts']}.items():texts[kind].update(v for v in vs if v not in base_text[kind])
  encoded={};reused={}
  for kind in ('chunk','entity','fact'):
   ts=sorted(texts[kind]);missing=[t for t in ts if t not in vector_cache[kind]];encoded[kind]=len(missing);reused[kind]=len(ts)-len(missing)
   if missing:
    vectors=base.embedding_model.batch_encode(missing)
    vector_cache[kind].update(zip(missing,vectors))
   vs=np.asarray([vector_cache[kind][t] for t in ts],dtype=np.float32) if ts else np.empty((0,4096),dtype=np.float32)
   old.save_npz(batch/(kind+'.npz'),[compute_mdhash_id(t,kind+'-') for t in ts],ts,vs)
  es=np.load(batch/'entity.npz',allow_pickle=False);ids=es['ids'].tolist();missing=[i for i,k in enumerate(ids) if k not in neighbors_cache]
  if missing:
   n=retrieve_knn([ids[i] for i in missing],base.entity_node_keys,es['vectors'][missing],base.entity_embeddings,k=102,query_batch_size=32,key_batch_size=4000)
   neighbors_cache.update({k:{'ids':v[0],'scores':v[1]} for k,v in n.items()})
  old.atomic_json(batch/'base_neighbors.json',{k:neighbors_cache[k] for k in ids})
  (batch/'material_views.jsonl').write_text(''.join(json.dumps(r,ensure_ascii=False)+'\n' for r in items))
  old.atomic_json(batch/'manifest.json',{'status':'COMPLETED','gpu':gpu,'documents':len(items),'encoded':encoded,'reused':reused,
   'seconds':time.time()-begin,'model':'nvidia/NV-Embed-v2','model_revision':'3fa59658547db50a1e8e3346cf057fd0c77ed6ef',
   'files_sha256':{f.name:old.sha(f) for f in batch.iterdir() if f.is_file() and f.name!='manifest.json'}})
  for r in items:old.atomic_json(out/'embedding_ready'/r['condition']/(r['document_id']+'.json'),{'status':'READY','batch':str(batch),'document_id':r['document_id'],'qid':r['qid'],'condition':r['condition']})
  old.atomic_json(out/'embedding_status.json',{'status':'RUNNING','gpu':gpu,'completed':done+len(items),'expected':len(rows),'latest_batch':str(batch),'elapsed_seconds':time.time()-started})
 old.atomic_json(out/'embedding_status.json',{'status':'COMPLETED' if done==len(rows) else 'STOPPED_WITH_UNRESOLVED_INSTANCES','gpu':gpu,'completed':done,'unresolved':blocked,'expected':len(rows),'elapsed_seconds':time.time()-started})

def retrieve(out,shard,shards):
 lock=(out/f'graph_worker_{shard}.lock').open('a+');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
 host_slot=acquire_host_slot(out,shard)
 cpu_config();from_client=client_for(out);base=old.load_base(from_client,load_encoder=False)
 cohort=json.loads((out/'historical300_manifest.json').read_text())['questions'];old.load_compatible_query_cache(out,base,cohort)
 from native_parallel_qa import native_graph_retrieval
 materials=old.read_jsonl(out/'dccer_300_materials.jsonl');ids={r['document_id'] for r in materials}
 assigned=[r for r in materials if int(hashlib.sha256(r['qid'].encode()).hexdigest(),16)%shards==shard]
 cache={};attempt_time={};start=time.time()
 try:
  while True:
   complete=0;blocked=0;worked=False;terminal=blocked_instances(out,'retrieval')
   for r in assigned:
    output=out/'retrieval/Graph'/r['condition']/(r['qid']+'.json')
    if output.exists():complete+=1;continue
    if (r['qid'],r['condition']) in terminal:blocked+=1;continue
    sources=reuse_runs(out)
    if not (out.parent/'api_shared_singleflight_verified.json').exists() and any(not all((source/'retrieval/Graph'/c/(r['qid']+'.json')).exists() for c in ('C0','C1','C2')) for source in sources):continue
    same=upstream_same_material(out,r)
    if same:
     src=same/'retrieval/Graph'/r['condition']/(r['qid']+'.json')
     if src.exists():
      value=json.loads(src.read_text());assert value['own_material_id']==r['document_id']
      old.atomic_json(output,{**value,'reuse_source':str(src),'reuse_source_sha256':old.sha(src)});complete+=1
     continue
    ready=out/'embedding_ready'/r['condition']/(r['document_id']+'.json')
    if not ready.exists() or time.time()-attempt_time.get(r['document_id'],0)<120:continue
    b=Path(json.loads(ready.read_text())['batch']);begin=time.time();view=None
    try:
     if str(b) not in cache:
      receipt=json.loads((b/'manifest.json').read_text())
      assert receipt['status']=='COMPLETED' and all(old.sha(b/name)==value for name,value in receipt['files_sha256'].items())
      cache[str(b)]=(batch_cache(b),json.loads((b/'base_neighbors.json').read_text()),{x['document_id']:x for x in old.read_jsonl(b/'material_views.jsonl')})
     vecs,neighbors,byid=cache[str(b)];material=byid[r['document_id']]
     update_start=time.time();view,delta=old.make_view(base,material,vecs,neighbors);update_seconds=time.time()-update_start
     from_client.qid=r['qid'];from_client.condition=r['condition']
     trace,mode=native_graph_retrieval(view,from_client,r['question']);own=r['document_id'];cross=len((set(trace['doc_ids'])&ids)-{own})
     if cross:raise ValueError('cross-QID exposure')
     rank=trace['doc_ids'].index(own)+1 if own in trace['doc_ids'] else None
     trace.update({'qid':r['qid'],'question':r['question'],'condition':r['condition'],'retriever':'Graph','own_material_id':own,
      'own_material_rank':rank,'own_material_top5':bool(rank and rank<=5),'own_material_top10':bool(rank and rank<=10),
      'isolated_visible_material_count':1,'cross_qid_material_count':cross,'graph_delta':delta,'index_update_seconds':update_seconds,
      'retrieval_seconds':time.time()-begin,'retrieval_mode':mode,'runtime_gold_access':False,
      'retrieval_semantics':'NATIVE_HIPPORAG_RETRIEVAL_HISTORICAL_NEW_ENTITY_COW_UPDATE',
      'native_full_synonym_rebuild_equivalent':False,'embedding_batch':str(b)})
     old.atomic_json(output,trace);complete+=1;worked=True
    except Exception as exc:
     old.atomic_json(out/'retrieval_failures/Graph'/r['condition']/(r['qid']+'.json'),{'status':'TECHNICAL_FAILURE','error':type(exc).__name__+':'+str(exc)[:500],'timestamp':time.time(),'traceback':traceback.format_exc()[-3000:]})
    finally:
     if view is not None:del view
     # DSPyFilter(view) and restored bound methods create reference cycles.
     # Every view owns multi-GB NumPy stores: collect at the QA boundary instead
     # of letting cyclic views accumulate until an unrelated allocation GC.
     gc.collect()
     try:ctypes.CDLL(None).malloc_trim(0)
     except AttributeError:pass
     attempt_time[r['document_id']]=time.time()
   old.atomic_json(out/f'graph_retrieval_status_s{shard}.json',{'status':'COMPLETED' if complete==len(assigned) else 'STOPPED_WITH_UNRESOLVED_INSTANCES' if complete+blocked==len(assigned) else 'RUNNING',
    'completed':complete,'unresolved':blocked,'expected':len(assigned),'shard':shard,'shards':shards,'elapsed_seconds':time.time()-start,'updated_at':time.strftime('%Y-%m-%dT%H:%M:%S%z')})
   if complete+blocked==len(assigned):break
   if not worked:time.sleep(5)
 finally:
  from_client.close();fcntl.flock(host_slot,fcntl.LOCK_UN);host_slot.close()

if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--out',type=Path,required=True);p.add_argument('--phase',choices=['embed','retrieve'],required=True);p.add_argument('--shard',type=int,default=0);p.add_argument('--shards',type=int,default=8);a=p.parse_args()
 embed(a.out.resolve()) if a.phase=='embed' else retrieve(a.out.resolve(),a.shard,a.shards)
