"""Reuse all-old exact KNN; compute only material-specific affected overrides."""
import argparse,json,time,os
import numpy as np
from .graph_common import *
from experiments.dccer_graph_mechanism_and_recovery.native_knn import gpu_knn

def run(gpu,shard,shards):
 freeze=json.loads((OUT/'native_protocol_freeze.json').read_text());gpu_admit(gpu)
 import torch
 torch.set_num_threads(4);torch.backends.cuda.matmul.allow_tf32=False
 meta=json.loads((COMMON/'clean_entities.json').read_text());ids=meta['ids'];known=set(ids);raw=np.load(COMMON/'clean_entity_vectors.npy',mmap_mode='r');keys=torch.nn.functional.normalize(torch.tensor(np.asarray(raw),dtype=torch.float32),dim=1).cuda();ties=[]
 for f in sorted((COMMON/'common_knn').glob('*.npz')):
  with np.load(f) as z:
   scores=z['scores'];mask=(scores[:,100]>=.8)&(np.abs(scores[:,100]-scores[:,103])<1e-6);ties.extend((np.flatnonzero(mask)+int(z['start'])).tolist())
 assigned=[r for i,r in enumerate(freeze['tasks']) if i%shards==shard];start=time.time()
 for task in assigned:
  target=OUT/'delta_knn'/(task['key']+'.npz')
  if target.exists():continue
  tick=time.time();batch=Path(task['batch']);material=next(r for r in read_jsonl(batch/'material_views.jsonl') if r['document_id']==task['material']['document_id']);assert material['passage']==task['material']['passage']
  with np.load(batch/'entity.npz') as z:vecs=dict(zip(z['ids'].tolist(),z['vectors']))
  new_ids=[x for x in material['entity_ids'] if x not in known];affected=set(ties)
  if new_ids:
   new=torch.nn.functional.normalize(torch.tensor(np.stack([vecs[k] for k in new_ids]),dtype=torch.float32),dim=1).cuda()
   for begin in range(0,len(keys),10000):
    score=torch.mm(keys[begin:begin+10000],new.T).max(dim=1).values;affected.update((torch.nonzero(score>=.8-1e-6).flatten().cpu().numpy()+begin).tolist())
   full=torch.cat([keys,new])
  else:full=keys
  queries=sorted(affected)+list(range(len(keys),len(full)));all_i=[];all_s=[]
  for begin in range(0,len(queries),1000):
   ii,ss=gpu_knn(torch,full[queries[begin:begin+1000]],full);all_i.append(ii);all_s.append(ss)
  ii=np.concatenate(all_i) if all_i else np.empty((0,2047),dtype=np.int32);ss=np.concatenate(all_s) if all_s else np.empty((0,2047),dtype=np.float32)
  target.parent.mkdir(exist_ok=True);tmp=target.with_suffix('.tmp.npz');np.savez(tmp,query_indices=np.asarray(queries,dtype=np.int32),indices=ii,scores=ss,new_ids=np.asarray(new_ids));os.replace(tmp,target)
  atomic_json(target.with_suffix('.json'),{'status':'COMPLETED','task_key':task['key'],'qid':task['material']['qid'],'conditions':task['conditions'],'new_entities':len(new_ids),'old_queries_recomputed':len(affected),'all_old_queries_exact_common_reuse':len(keys)-len(affected),'seconds_including_affected_scan':time.time()-tick,'new_embedding':0,'source_batch':str(batch),'output_sha256':sha(target)})
  atomic_json(OUT/f'delta_status_s{shard}.json',{'status':'RUNNING','completed':sum((OUT/'delta_knn'/(x['key']+'.npz')).exists() for x in assigned),'expected':len(assigned),'gpu':gpu,'elapsed_seconds':time.time()-start})
 atomic_json(OUT/f'delta_status_s{shard}.json',{'status':'COMPLETED','completed':len(assigned),'expected':len(assigned),'gpu':gpu,'elapsed_seconds':time.time()-start})

if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--gpu',type=int,required=True);p.add_argument('--shard',type=int,required=True);p.add_argument('--shards',type=int,default=2);a=p.parse_args();run(a.gpu,a.shard,a.shards)
