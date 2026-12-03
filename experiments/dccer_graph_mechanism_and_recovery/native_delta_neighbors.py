"""Exact full-key KNN overrides for every old entity affected by new nodes."""
import argparse,json,time,os
import numpy as np
from .native_common import *
from .native_knn import gpu_knn

def main(gpu,shard,shards):
 while not all((OUT/f'native_knn_status_s{i}.json').exists() and json.loads((OUT/f'native_knn_status_s{i}.json').read_text()).get('status')=='COMPLETED' for i in range(2)):time.sleep(10)
 gpu_admit(gpu)
 import torch
 torch.set_num_threads(4);torch.backends.cuda.matmul.allow_tf32=False
 meta=json.loads((OUT/'clean_entities.json').read_text());base_ids=meta['ids'];base_set=set(base_ids)
 raw=np.load(OUT/'clean_entity_vectors.npy',mmap_mode='r');keys=torch.nn.functional.normalize(torch.tensor(np.asarray(raw),dtype=torch.float32),dim=1).cuda()
 near_ties=[]
 for path in sorted((OUT/'common_knn').glob('*.npz')):
  with np.load(path) as z:
   scores=z['scores'];mask=(scores[:,100]>=.8)&(np.abs(scores[:,100]-scores[:,103])<1e-6)
   near_ties.extend((np.flatnonzero(mask)+int(z['start'])).tolist())
 rows=json.loads((OUT/'frozen_30_manifest.json').read_text())['questions'];assigned=[r for i,r in enumerate(rows) if i%shards==shard]
 for row in assigned:
  output=OUT/'delta_knn'/(row['qid']+'.npz')
  if output.exists():continue
  ready=json.loads((SOURCE/'embedding_ready/C2'/(row['document_id']+'.json')).read_text());batch=Path(ready['batch']);material=next(r for r in read_jsonl(batch/'material_views.jsonl') if r['document_id']==row['document_id'])
  with np.load(batch/'entity.npz') as z:vecs=dict(zip(z['ids'].tolist(),z['vectors']))
  new_ids=[i for i in material['entity_ids'] if i not in base_set]
  if new_ids:
   new=torch.nn.functional.normalize(torch.tensor(np.stack([vecs[k] for k in new_ids]),dtype=torch.float32),dim=1).cuda()
   # Any new candidate at/near the native threshold can change old selection.
   affected=set(near_ties)
   for start in range(0,len(keys),10000):
    scores=torch.mm(keys[start:start+10000],new.T).max(dim=1).values
    affected.update((torch.nonzero(scores>=.8-1e-6).flatten().cpu().numpy()+start).tolist())
   full=torch.cat([keys,new]);query_indices=sorted(affected)+list(range(len(keys),len(full)))
  else:full=keys;query_indices=sorted(set(near_ties))
  all_i=[];all_s=[];begin=time.time()
  for start in range(0,len(query_indices),1000):
   ii,ss=gpu_knn(torch,full[query_indices[start:start+1000]],full);all_i.append(ii);all_s.append(ss)
  indices=np.concatenate(all_i) if all_i else np.empty((0,2047),dtype=np.int32);scores=np.concatenate(all_s) if all_s else np.empty((0,2047),dtype=np.float32)
  output.parent.mkdir(exist_ok=True);tmp=output.with_suffix('.tmp.npz');np.savez(tmp,query_indices=np.asarray(query_indices,dtype=np.int32),indices=indices,scores=scores,new_ids=np.asarray(new_ids));os.replace(tmp,output)
  atomic_json(OUT/'delta_knn'/(row['qid']+'.json'),{'status':'COMPLETED','qid':row['qid'],'gpu':gpu,'new_entities':len(new_ids),'old_queries_recomputed':len(query_indices)-len(new_ids),'near_boundary_old_queries':len(near_ties),'all_old_queries_otherwise_reuse_exact_common_knn':len(keys)-(len(query_indices)-len(new_ids)),'seconds':time.time()-begin,'material_batch':str(batch),'material_id':row['document_id'],'output_sha256':sha(output)})
 atomic_json(OUT/f'delta_knn_status_s{shard}.json',{'status':'COMPLETED','documents':len(assigned),'gpu':gpu})

if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--gpu',type=int,required=True);p.add_argument('--shard',type=int,required=True);p.add_argument('--shards',type=int,default=2);a=p.parse_args();main(a.gpu,a.shard,a.shards)
