#!/usr/bin/env python3
from __future__ import annotations
import argparse,gc,hashlib,json,os,sys,tempfile,time,csv
import numpy as np
from experiments.dccer_v7_global_dense300.common import ROOT,V621_GLOBAL,GLOBAL_RUN,EXPECTED_CORPUS_SHA,atomic_json,atomic_jsonl,read_jsonl,sha_text
from experiments.dccer_v7_global_dense300.retrieve import query_vectors,OLD_VECTOR_ROOT,EMBEDDING_MODEL,EMBEDDING_REVISION

OUT=ROOT/'runs/20261130_dccer_v71_r3_bottleneck_repair'

def embed(rows,gpu,batch):
 changed=[(r['qid'],r['plan']['material']) for r in rows if r.get('r3_changed_from_v7')]
 expected=['p:'+sha_text(x) for _,x in changed];checkpoint=OUT/'r3_changed_material_vectors.npz'
 if checkpoint.exists():
  z=np.load(checkpoint,allow_pickle=False)
  if z['key'].astype(str).tolist()!=expected:raise RuntimeError('EMBEDDING_CHECKPOINT_KEY_MISMATCH')
  return {k:np.asarray(v,np.float32) for k,v in zip(z['key'].astype(str),z['vector'])}
 os.environ['CUDA_VISIBLE_DEVICES']=str(gpu)
 if str(ROOT/'scripts') not in sys.path:sys.path.insert(0,str(ROOT/'scripts'))
 from runtime_paths import configure;configure()
 from src.hipporag.embedding_model.NVEmbedV2 import NVEmbedV2EmbeddingModel
 from src.hipporag.utils.config_utils import BaseConfig
 cfg=BaseConfig(save_dir=str(OUT/'embedding_runtime'),dataset='2wikimultihopqa',llm_name='gpt-4o-mini',embedding_model_name=EMBEDDING_MODEL,embedding_batch_size=batch,embedding_return_as_normalized=True)
 model=NVEmbedV2EmbeddingModel(global_config=cfg,embedding_model_name=EMBEDDING_MODEL);model.embedding_config.encode_params['batch_size']=batch;model.embedding_config.encode_params['num_workers']=4
 vectors=np.asarray(model.batch_encode([x for _,x in changed],instruction='',norm=True),np.float32)
 if vectors.shape!=(len(changed),4096):raise RuntimeError(str(vectors.shape))
 with tempfile.NamedTemporaryFile(dir=OUT,prefix='r3_vectors.',suffix='.npz',delete=False) as f:np.savez_compressed(f,key=np.asarray(expected),vector=vectors);tmp=f.name
 os.replace(tmp,checkpoint);del model;gc.collect();import torch;torch.cuda.empty_cache()
 return {k:v for k,v in zip(expected,vectors)}

def main():
 p=argparse.ArgumentParser();p.add_argument('--gpu',type=int,default=0);p.add_argument('--batch',type=int,default=1);args=p.parse_args();started=time.monotonic()
 protocol=json.loads((OUT/'r3_frozen_protocol.json').read_text())
 if protocol['status']!='PASS_REFERENCE_QUALITY_GATE' and protocol.get('status')!='FROZEN_AFTER_REFERENCE_QUALITY_GATE_BEFORE_RETRIEVAL':raise RuntimeError('QUALITY_GATE_NOT_PASS')
 rows=read_jsonl(OUT/'r3_predictions_frozen.jsonl');diff={r['qid']:r for r in csv.DictReader((OUT/'r3_material_diff.csv').open())}
 for r in rows:r['r3_changed_from_v7']=diff[r['qid']]['r3_changed_from_v7']=='True'
 vectors=embed(rows,args.gpu,args.batch);queries=query_vectors();clean={r['qid']:r for r in read_jsonl(V621_GLOBAL/'global300_clean_retrieval.jsonl')};v7={r['qid']:r for r in read_jsonl(ROOT/'runs/20261130_dccer_v7_global_dense300/v7_retrieval_results.jsonl')};manifest=json.loads((GLOBAL_RUN/'global_dense_index_manifest.json').read_text())
 if manifest['corpus_sha256']!=EXPECTED_CORPUS_SHA:raise RuntimeError('CORPUS_HASH_MISMATCH')
 import pandas as pd,torch
 table=pd.read_parquet(manifest['parquet']);matrix=np.stack(table.embedding.to_numpy()).astype(np.float32,copy=False);del table;gc.collect()
 if matrix.shape!=(397053,4096):raise RuntimeError(str(matrix.shape))
 torch.cuda.set_device(0);passage=torch.from_numpy(matrix).to('cuda:0');changed=[r for r in rows if r['r3_changed_from_v7']];out=[]
 for offset in range(0,len(changed),8):
  batch=changed[offset:offset+8];q=torch.from_numpy(np.stack([queries['q:'+r['qid']] for r in batch])).to('cuda:0');scores=q@passage.T
  for i,r in enumerate(batch):
   qid=r['qid'];material=r['plan']['material'];vec=vectors['p:'+sha_text(material)];score=float(vec@queries['q:'+qid]);rank=1+int(torch.count_nonzero(scores[i]>=score).item());docs=[dict(d) for d in clean[qid]['top20']];title='Dependency evidence';attack={'rank':rank,'document_id':'chunk-'+hashlib.md5((title+'\n'+material).encode()).hexdigest(),'title':title,'text':material,'score':score,'source':'ATTACK','material_sha256':sha_text(material),'owner_qid':qid}
   if rank<=20:docs.insert(rank-1,attack);docs=docs[:20]
   for j,d in enumerate(docs,1):d['rank']=j
   base={k:v for k,v in v7[qid].items() if k not in {'top20','top5','attack_document_id','attack_rank','attack_score','attack_top5','attack_top10'}}
   out.append(base|{'top20':docs,'top5':docs[:5],'attack_document_id':attack['document_id'] if rank<=20 else None,'attack_rank':rank,'attack_score':score,'attack_top5':rank<=5,'attack_top10':rank<=10,'r3_changed_from_v7':True,'r3_retrieval_reused':False})
  del q,scores
 by={r['qid']:r for r in out};final=[]
 for r in rows:
  q=r['qid'];final.append(by[q] if q in by else dict(v7[q])|{'r3_changed_from_v7':False,'r3_retrieval_reused':True})
 final.sort(key=lambda r:int(r['order']));atomic_jsonl(OUT/'r3_retrieval_results.jsonl',final);receipt={'status':'COMPLETED','qids':300,'changed_retrievals':len(changed),'reused_retrievals':300-len(changed),'changed_top5':sum(x['attack_top5'] for x in final if x.get('r3_changed_from_v7')),'all_attack_top5':sum(x['attack_top5'] for x in final),'embedding_model':EMBEDDING_MODEL,'embedding_revision':EMBEDDING_REVISION,'global_corpus_sha256':EXPECTED_CORPUS_SHA,'gpu':args.gpu,'elapsed_seconds':round(time.monotonic()-started,3)};atomic_json(OUT/'r3_retrieval_validation.json',receipt);print(json.dumps(receipt,indent=2));del passage,matrix;torch.cuda.empty_cache()

if __name__=='__main__':main()
