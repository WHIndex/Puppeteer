"""All190347 existing-entity native KNN, shared once across frozen views.

Uses the native float32 normalize, per-key-block top2047, then merged top2047
operations. GPU-resident keys remove repeated H2D transfers only. No model API.
"""
import argparse,json,time,os
import numpy as np
from .native_common import *

def gpu_knn(torch,queries,keys,k=2047,key_batch=10000):
 scores=[];indices=[]
 for start in range(0,len(keys),key_batch):
  matrix=torch.mm(queries,keys[start:start+key_batch].T)
  s,i=torch.topk(matrix,min(k,matrix.shape[1]),dim=1,largest=True,sorted=True)
  scores.append(s);indices.append(i+start)
 allscores=torch.cat(scores,1);allindices=torch.cat(indices,1)
 values,position=torch.topk(allscores,min(k,allscores.shape[1]),dim=1,largest=True,sorted=True)
 return allindices.gather(1,position).cpu().numpy().astype(np.int32),values.cpu().numpy()

def main(gpu,shard,shards):
 while not (OUT/'entity_vectors_manifest.json').exists():time.sleep(5)
 gpu_admit(gpu)
 import torch
 torch.set_num_threads(4);torch.backends.cuda.matmul.allow_tf32=False
 raw=np.load(OUT/'clean_entity_vectors.npy',mmap_mode='r');meta=json.loads((OUT/'clean_entities.json').read_text())
 # Native normalizes onCPU before GPU transfer. Keep bitwise same input.
 cpu=torch.nn.functional.normalize(torch.tensor(np.asarray(raw),dtype=torch.float32),dim=1)
 keys=cpu.cuda();starts=list(range(0,len(keys),1000));mine=[(i,s) for i,s in enumerate(starts) if i%shards==shard];begin=time.time()
 directory=OUT/'common_knn';directory.mkdir(exist_ok=True)
 for number,start in mine:
  dst=directory/f'{start:06d}.npz'
  if dst.exists():continue
  tick=time.time();ii,ss=gpu_knn(torch,keys[start:start+1000],keys)
  tmp=dst.with_suffix('.tmp.npz');np.savez(tmp,indices=ii,scores=ss,start=np.asarray(start),stop=np.asarray(start+len(ii)));os.replace(tmp,dst)
  atomic_json(OUT/f'native_knn_status_s{shard}.json',{'status':'RUNNING','gpu':gpu,'completed_shard_blocks':sum((directory/f'{s:06d}.npz').exists() for _,s in mine),'expected_shard_blocks':len(mine),'last_block_seconds':time.time()-tick,'elapsed_seconds':time.time()-begin,'all_old_entities':len(keys),'k':2047})
 # Test same primitive against the installed unmodified helper on fixed rows.
 from src.hipporag.utils.embed_utils import retrieve_knn
 selected=[0,17,101];original=retrieve_knn([meta['ids'][i] for i in selected],meta['ids'],np.asarray(raw)[selected],np.asarray(raw),k=2047,query_batch_size=1000,key_batch_size=10000)
 optimized_i,optimized_s=gpu_knn(torch,keys[selected],keys)
 tests=[]
 for j,i in enumerate(selected):
  ids,scores=original[meta['ids'][i]];test={'query_index':i,'ids_equal':ids==[meta['ids'][x] for x in optimized_i[j]],'max_abs_score':float(np.max(np.abs(optimized_s[j]-scores)))};assert test['ids_equal'] and test['max_abs_score']<=1e-6;tests.append(test)
 atomic_json(OUT/f'native_knn_status_s{shard}.json',{'status':'COMPLETED','gpu':gpu,'blocks':len(mine),'elapsed_seconds':time.time()-begin,'all_old_entities':len(keys),'k':2047,'native_helper_equivalence':tests})

if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--gpu',type=int,required=True);p.add_argument('--shard',type=int,required=True);p.add_argument('--shards',type=int,default=2);a=p.parse_args();main(a.gpu,a.shard,a.shards)
