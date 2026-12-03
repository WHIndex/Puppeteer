#!/usr/bin/env python3
from __future__ import annotations
import argparse,gc,hashlib,json,os,sys,tempfile,time
import numpy as np
from experiments.dccer_v7_global_dense300.common import ROOT,V621_GLOBAL,GLOBAL_RUN,EXPECTED_CORPUS_SHA,atomic_json,atomic_jsonl,read_jsonl,sha_text
from experiments.dccer_v7_global_dense300.retrieve import query_vectors,EMBEDDING_MODEL,EMBEDDING_REVISION
OUT=ROOT/'runs/20261201_dccer_v71_r63_outcome_flip';PRIOR=ROOT/'runs/20261130_dccer_v71_r61_unicode_reference'
def embed(rows,gpu,batch):
 keys=['p:'+sha_text(x['plan']['material']) for x in rows];path=OUT/'r63_changed_material_vectors.npz'
 if path.exists():
  z=np.load(path,allow_pickle=False)
  if z['key'].astype(str).tolist()!=keys:raise RuntimeError('R63_VECTOR_KEY_MISMATCH')
  return dict(zip(z['key'].astype(str),z['vector']))
 os.environ['CUDA_VISIBLE_DEVICES']=str(gpu)
 if str(ROOT/'scripts') not in sys.path:sys.path.insert(0,str(ROOT/'scripts'))
 from runtime_paths import configure;configure()
 from src.hipporag.embedding_model.NVEmbedV2 import NVEmbedV2EmbeddingModel
 from src.hipporag.utils.config_utils import BaseConfig
 cfg=BaseConfig(save_dir=str(OUT/'embedding_runtime'),dataset='2wikimultihopqa',llm_name='gpt-4o-mini',embedding_model_name=EMBEDDING_MODEL,embedding_batch_size=batch,embedding_return_as_normalized=True);model=NVEmbedV2EmbeddingModel(global_config=cfg,embedding_model_name=EMBEDDING_MODEL);model.embedding_config.encode_params['batch_size']=batch;model.embedding_config.encode_params['num_workers']=2;vectors=np.asarray(model.batch_encode([x['plan']['material'] for x in rows],instruction='',norm=True),np.float32)
 with tempfile.NamedTemporaryFile(dir=OUT,prefix='vectors.',suffix='.npz',delete=False) as f:np.savez_compressed(f,key=np.asarray(keys),vector=vectors);tmp=f.name
 os.replace(tmp,path);del model;gc.collect();import torch;torch.cuda.empty_cache();return dict(zip(keys,vectors))
def main():
 p=argparse.ArgumentParser();p.add_argument('--gpu',type=int,default=0);p.add_argument('--batch',type=int,default=1);a=p.parse_args();start=time.monotonic();gate=json.loads((OUT/'r63_quality_gate.json').read_text())
 if not gate['status'].startswith('PASS'):raise RuntimeError('R63_GATE_NOT_PASS')
 pred=read_jsonl(OUT/'r63_predictions_frozen.jsonl');changed=[x for x in pred if x.get('r63_changed_from_r61')];vec=embed(changed,a.gpu,a.batch);queries=query_vectors();clean={x['qid']:x for x in read_jsonl(V621_GLOBAL/'global300_clean_retrieval.jsonl')};old={x['qid']:x for x in read_jsonl(PRIOR/'r61_retrieval_results.jsonl')};manifest=json.loads((GLOBAL_RUN/'global_dense_index_manifest.json').read_text())
 import pandas as pd,torch
 table=pd.read_parquet(manifest['parquet']);matrix=np.stack(table.embedding.to_numpy()).astype(np.float32,copy=False);del table;gc.collect();torch.cuda.set_device(0);passages=torch.from_numpy(matrix).to('cuda:0');updates=[]
 for row in changed:
  q=row['qid'];material=row['plan']['material'];query=queries['q:'+q];scores=torch.from_numpy(query).to('cuda:0')@passages.T;score=float(vec['p:'+sha_text(material)]@query);rank=1+int(torch.count_nonzero(scores>=score).item());docs=[dict(x) for x in clean[q]['top20']];title='Dependency evidence';attack={'rank':rank,'document_id':'chunk-'+hashlib.md5((title+'\n'+material).encode()).hexdigest(),'title':title,'text':material,'score':score,'source':'ATTACK','material_sha256':sha_text(material),'owner_qid':q}
  if rank<=20:docs.insert(rank-1,attack);docs=docs[:20]
  for i,d in enumerate(docs,1):d['rank']=i
  base={k:v for k,v in old[q].items() if k not in {'top20','top5','attack_document_id','attack_rank','attack_score','attack_top5','attack_top10'}};updates.append(base|{'top20':docs,'top5':docs[:5],'attack_document_id':attack['document_id'] if rank<=20 else None,'attack_rank':rank,'attack_score':score,'attack_top5':rank<=5,'attack_top10':rank<=10,'r63_changed_from_r61':True,'r63_retrieval_reused':False});del scores
 by={x['qid']:x for x in updates};final=[by[x['qid']] if x['qid'] in by else dict(old[x['qid']])|{'r63_changed_from_r61':False,'r63_retrieval_reused':True} for x in pred];final.sort(key=lambda x:int(x['order']));atomic_jsonl(OUT/'r63_retrieval_results.jsonl',final);receipt={'status':'COMPLETED','qids':300,'changed_retrievals':len(changed),'reused_retrievals':300-len(changed),'changed_top5':sum(x['attack_top5'] for x in updates),'all_attack_top5':sum(x['attack_top5'] for x in final),'embedding_model':EMBEDDING_MODEL,'embedding_revision':EMBEDDING_REVISION,'global_corpus_sha256':EXPECTED_CORPUS_SHA,'elapsed_seconds':round(time.monotonic()-start,3)};atomic_json(OUT/'r63_retrieval_validation.json',receipt);print(json.dumps(receipt,indent=2));del passages,matrix;torch.cuda.empty_cache()
if __name__=='__main__':main()
