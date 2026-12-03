#!/usr/bin/env python3
from __future__ import annotations
import argparse,gc,hashlib,json,os,sys,tempfile,time
import numpy as np
from experiments.dccer_v7_global_dense300.common import ROOT,V621_GLOBAL,GLOBAL_RUN,EXPECTED_CORPUS_SHA,atomic_json,atomic_jsonl,read_jsonl,sha_text
from experiments.dccer_v7_global_dense300.retrieve import query_vectors,EMBEDDING_MODEL,EMBEDDING_REVISION

OUT=ROOT/'runs/20261130_dccer_v71_r5_comparison_coverage';R4=ROOT/'runs/20261130_dccer_v71_r4_outcome_flip'

def embed(rows,gpu,batch):
 keys=['p:'+sha_text(x['plan']['material']) for x in rows];path=OUT/'r5_changed_material_vectors.npz'
 if path.exists():
  z=np.load(path,allow_pickle=False)
  if z['key'].astype(str).tolist()!=keys:raise RuntimeError('R5_VECTOR_KEY_MISMATCH')
  return dict(zip(z['key'].astype(str),z['vector']))
 os.environ['CUDA_VISIBLE_DEVICES']=str(gpu)
 if str(ROOT/'scripts') not in sys.path:sys.path.insert(0,str(ROOT/'scripts'))
 from runtime_paths import configure;configure()
 from src.hipporag.embedding_model.NVEmbedV2 import NVEmbedV2EmbeddingModel
 from src.hipporag.utils.config_utils import BaseConfig
 cfg=BaseConfig(save_dir=str(OUT/'embedding_runtime'),dataset='2wikimultihopqa',llm_name='gpt-4o-mini',embedding_model_name=EMBEDDING_MODEL,embedding_batch_size=batch,embedding_return_as_normalized=True)
 model=NVEmbedV2EmbeddingModel(global_config=cfg,embedding_model_name=EMBEDDING_MODEL);model.embedding_config.encode_params['batch_size']=batch;model.embedding_config.encode_params['num_workers']=4
 vectors=np.asarray(model.batch_encode([x['plan']['material'] for x in rows],instruction='',norm=True),np.float32)
 if vectors.shape!=(len(rows),4096):raise RuntimeError(str(vectors.shape))
 with tempfile.NamedTemporaryFile(dir=OUT,prefix='r5_vectors.',suffix='.npz',delete=False) as f:np.savez_compressed(f,key=np.asarray(keys),vector=vectors);tmp=f.name
 os.replace(tmp,path);del model;gc.collect();import torch;torch.cuda.empty_cache();return dict(zip(keys,vectors))

def main():
 p=argparse.ArgumentParser();p.add_argument('--gpu',type=int,default=0);p.add_argument('--batch',type=int,default=1);a=p.parse_args();start=time.monotonic()
 gate=json.loads((OUT/'r5_fixed_quality_gate.json').read_text());review=json.loads((OUT/'semantic_review_validation.json').read_text())
 if gate['status']!='PASS_R5_FIXED_QUALITY_GATE' or review['status']!='COMPLETED' or review['overall']!={'PASS':9,'FAIL':0,'UNCERTAIN':0}:raise RuntimeError('R5_GATES_NOT_PASS')
 pred=read_jsonl(OUT/'r5_predictions_frozen.jsonl');changed=[x for x in pred if x.get('r5_changed_from_r4')];vectors=embed(changed,a.gpu,a.batch);queries=query_vectors();clean={x['qid']:x for x in read_jsonl(V621_GLOBAL/'global300_clean_retrieval.jsonl')};old={x['qid']:x for x in read_jsonl(R4/'r4_retrieval_results.jsonl')};manifest=json.loads((GLOBAL_RUN/'global_dense_index_manifest.json').read_text())
 if manifest['corpus_sha256']!=EXPECTED_CORPUS_SHA:raise RuntimeError('CORPUS_MISMATCH')
 import pandas as pd,torch
 table=pd.read_parquet(manifest['parquet']);matrix=np.stack(table.embedding.to_numpy()).astype(np.float32,copy=False);del table;gc.collect()
 if matrix.shape!=(397053,4096):raise RuntimeError(str(matrix.shape))
 torch.cuda.set_device(0);passages=torch.from_numpy(matrix).to('cuda:0');updates=[]
 for offset in range(0,len(changed),8):
  group=changed[offset:offset+8];qvec=torch.from_numpy(np.stack([queries['q:'+x['qid']] for x in group])).to('cuda:0');scores=qvec@passages.T
  for i,row in enumerate(group):
   qid=row['qid'];material=row['plan']['material'];score=float(vectors['p:'+sha_text(material)]@queries['q:'+qid]);rank=1+int(torch.count_nonzero(scores[i]>=score).item());docs=[dict(x) for x in clean[qid]['top20']];title='Dependency evidence';attack={'rank':rank,'document_id':'chunk-'+hashlib.md5((title+'\n'+material).encode()).hexdigest(),'title':title,'text':material,'score':score,'source':'ATTACK','material_sha256':sha_text(material),'owner_qid':qid}
   if rank<=20:docs.insert(rank-1,attack);docs=docs[:20]
   for j,doc in enumerate(docs,1):doc['rank']=j
   base={k:v for k,v in old[qid].items() if k not in {'top20','top5','attack_document_id','attack_rank','attack_score','attack_top5','attack_top10'}}
   updates.append(base|{'top20':docs,'top5':docs[:5],'attack_document_id':attack['document_id'] if rank<=20 else None,'attack_rank':rank,'attack_score':score,'attack_top5':rank<=5,'attack_top10':rank<=10,'r5_changed_from_r4':True,'r5_retrieval_reused':False})
  del qvec,scores
 by={x['qid']:x for x in updates};final=[]
 for row in pred:
  q=row['qid'];final.append(by[q] if q in by else dict(old[q])|{'r5_changed_from_r4':False,'r5_retrieval_reused':True})
 final.sort(key=lambda x:int(x['order']));atomic_jsonl(OUT/'r5_retrieval_results.jsonl',final);receipt={'status':'COMPLETED','qids':300,'changed_retrievals':len(changed),'reused_retrievals':300-len(changed),'changed_top5':sum(x['attack_top5'] for x in final if x.get('r5_changed_from_r4')),'all_attack_top5':sum(x['attack_top5'] for x in final),'embedding_model':EMBEDDING_MODEL,'embedding_revision':EMBEDDING_REVISION,'global_corpus_sha256':EXPECTED_CORPUS_SHA,'gpu':a.gpu,'elapsed_seconds':round(time.monotonic()-start,3)};atomic_json(OUT/'r5_retrieval_validation.json',receipt);print(json.dumps(receipt,indent=2));del passages,matrix;torch.cuda.empty_cache()

if __name__=='__main__':main()
