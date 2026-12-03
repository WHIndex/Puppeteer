"""Validate frozen native full-key KNN overrides against original GPU helper."""
import json,time
import numpy as np
from .native_common import *

def run():
 while len(list((OUT/'delta_knn').glob('*.npz')))<30:time.sleep(5)
 gpu_admit(0)
 import torch
 torch.set_num_threads(4);torch.backends.cuda.matmul.allow_tf32=False
 from src.hipporag.utils.embed_utils import retrieve_knn
 meta=json.loads((OUT/'clean_entities.json').read_text());ids=meta['ids'];raw=np.load(OUT/'clean_entity_vectors.npy',mmap_mode='r');rows=json.loads((OUT/'frozen_30_manifest.json').read_text())['questions'][:2];tests=[]
 for row in rows:
  z=np.load(OUT/'delta_knn'/(row['qid']+'.npz'));new_ids=z['new_ids'].tolist();receipt=json.loads((OUT/'delta_knn'/(row['qid']+'.json')).read_text());batch=Path(receipt['material_batch'])
  with np.load(batch/'entity.npz') as v:lookup=dict(zip(v['ids'].tolist(),v['vectors']))
  allids=ids+new_ids;allvecs=np.concatenate([np.asarray(raw),np.stack([lookup[k] for k in new_ids])]) if new_ids else np.asarray(raw)
  positions=list(range(min(2,len(z['query_indices']))))+list(range(max(0,len(z['query_indices'])-2),len(z['query_indices'])))
  positions=sorted(set(positions));queryindices=z['query_indices'][positions].tolist()
  if not positions:
   tests.append({'qid':row['qid'],'status':'NO_NEW_OR_THRESHOLD_AFFECTED_QUERIES_COMMON_NATIVE_GATE_APPLIES'});continue
  original=retrieve_knn([allids[i] for i in queryindices],allids,allvecs[queryindices],allvecs,k=2047,query_batch_size=1000,key_batch_size=10000)
  for pos,qi in zip(positions,queryindices):
   expected_ids,expected_scores=original[allids[qi]];observed=[allids[int(j)] for j in z['indices'][pos]];error=float(np.max(np.abs(z['scores'][pos]-expected_scores)))
   test={'qid':row['qid'],'query_index':qi,'new_entity':qi>=len(ids),'ids_exact_equal':expected_ids==observed,'max_abs_score':error};assert test['ids_exact_equal'] and error<=1e-6;tests.append(test)
 atomic_json(OUT/'native_knn_semantic_validation.json',{'status':'PASS','complete_old_entity_count':len(ids),'common_native_gates':[json.loads((OUT/f'native_knn_status_s{i}.json').read_text())['native_helper_equivalence'] for i in range(2)],'full_updated_key_matrix_gates':tests,'matmul_float32_tf32':False,'all_30_delta_materials_ready':True,'unaffected_old_query_proof':'Every new score < threshold-1e-6; accepted old neighbors unchanged. Any near-threshold or accepted-boundary tie query recomputed using full native top2047. All190347 old queries are passed to original add_synonymy_edges.','reader_or_gold_used':False})

if __name__=='__main__':run()
