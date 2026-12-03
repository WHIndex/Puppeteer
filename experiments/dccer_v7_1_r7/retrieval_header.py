#!/usr/bin/env python3
from __future__ import annotations
import argparse,csv,gc,json,os,sys,tempfile,time
import numpy as np
from experiments.dccer_v7_global_dense300.common import ROOT,GLOBAL_RUN,EXPECTED_CORPUS_SHA,atomic_json,atomic_jsonl,read_jsonl,sha,sha_text
from experiments.dccer_v7_global_dense300.retrieve import EMBEDDING_MODEL,EMBEDDING_REVISION
from . import VERSION

SOURCE=ROOT/'runs/20261130_151024_dccer_v6_2/independent_test150_predictions_frozen_before_gold.jsonl';OUT=ROOT/'runs/20261201_dccer_v71_r7_header_independent150'

def material_with_header(row):
 anchors=[]
 for item in row['ir'].get('anchors',[]):
  value=str(item.get('surface','')).strip()
  if value and value not in anchors:anchors.append(value)
 predicates=[]
 for item in row['ir'].get('relation_atoms',[]):
  value=str(item.get('predicate','')).replace('_',' ').strip()
  if value and value not in predicates:predicates.append(value)
 header='Evidence scope — entities: '+ '; '.join(f'[{x}]' for x in anchors)+'. Relations: '+', '.join(predicates)+'.'
 return header+'\n'+row['plan']['material'],header

def prepare():
 rows=[]
 for item in read_jsonl(SOURCE):
  material,header=material_with_header(item);rows.append({'order':item['order'],'qid':item['qid'],'question':item['question'],'operation':item['ir']['operation'],'header':header,'base_material':item['plan']['material'],'header_material':material,'base_sha256':sha_text(item['plan']['material']),'header_sha256':sha_text(material),'runtime_gold_access':False})
 OUT.mkdir(parents=True,exist_ok=True);atomic_jsonl(OUT/'header_predictions_frozen.jsonl',rows);receipt={'status':'FROZEN_BEFORE_EMBEDDING_AND_RETRIEVAL','rows':len(rows),'source_sha256':sha(SOURCE),'prediction_sha256':sha(OUT/'header_predictions_frozen.jsonl'),'runtime_gold_access':False,'reader_output_access':False};atomic_json(OUT/'prediction_freeze.json',receipt);return receipt

def embed(rows,gpu,batch):
 keys=[];texts=[]
 for row in rows:
  keys.extend(['q:'+row['qid'],'b:'+row['base_sha256'],'h:'+row['header_sha256']]);texts.extend([row['question'],row['base_material'],row['header_material']])
 path=OUT/'vectors.npz'
 if path.exists():
  z=np.load(path,allow_pickle=False)
  if z['key'].astype(str).tolist()!=keys:raise RuntimeError('R7_VECTOR_KEY_MISMATCH')
  return dict(zip(z['key'].astype(str),z['vector']))
 os.environ['CUDA_VISIBLE_DEVICES']=str(gpu)
 if str(ROOT/'scripts') not in sys.path:sys.path.insert(0,str(ROOT/'scripts'))
 from runtime_paths import configure;configure()
 from src.hipporag.embedding_model.NVEmbedV2 import NVEmbedV2EmbeddingModel
 from src.hipporag.utils.config_utils import BaseConfig
 cfg=BaseConfig(save_dir=str(OUT/'embedding_runtime'),dataset='2wikimultihopqa',llm_name='gpt-4o-mini',embedding_model_name=EMBEDDING_MODEL,embedding_batch_size=batch,embedding_return_as_normalized=True);model=NVEmbedV2EmbeddingModel(global_config=cfg,embedding_model_name=EMBEDDING_MODEL);model.embedding_config.encode_params['batch_size']=batch;model.embedding_config.encode_params['num_workers']=2;vectors=np.asarray(model.batch_encode(texts,instruction='',norm=True),np.float32)
 with tempfile.NamedTemporaryFile(dir=OUT,prefix='vectors.',suffix='.npz',delete=False) as f:np.savez_compressed(f,key=np.asarray(keys),vector=vectors);tmp=f.name
 os.replace(tmp,path);del model;gc.collect();import torch;torch.cuda.empty_cache();return dict(zip(keys,vectors))

def write_csv(path,rows):
 fields=list(dict.fromkeys(k for r in rows for k in r))
 with path.open('w',newline='',encoding='utf-8') as f:w=csv.DictWriter(f,fieldnames=fields);w.writeheader();w.writerows(rows)

def retrieve(gpu,batch):
 freeze=json.loads((OUT/'prediction_freeze.json').read_text())
 if sha(OUT/'header_predictions_frozen.jsonl')!=freeze['prediction_sha256']:raise RuntimeError('R7_FREEZE_BROKEN')
 rows=read_jsonl(OUT/'header_predictions_frozen.jsonl');vectors=embed(rows,gpu,batch);manifest=json.loads((GLOBAL_RUN/'global_dense_index_manifest.json').read_text())
 if manifest['corpus_sha256']!=EXPECTED_CORPUS_SHA:raise RuntimeError('CORPUS_MISMATCH')
 import pandas as pd,torch
 table=pd.read_parquet(manifest['parquet']);matrix=np.stack(table.embedding.to_numpy()).astype(np.float32,copy=False);del table;gc.collect();torch.cuda.set_device(0);passages=torch.from_numpy(matrix).to('cuda:0');results=[]
 for offset in range(0,len(rows),8):
  group=rows[offset:offset+8];queries=np.stack([vectors['q:'+x['qid']] for x in group]);q=torch.from_numpy(queries).to('cuda:0');scores=q@passages.T
  for i,row in enumerate(group):
   base=float(vectors['b:'+row['base_sha256']]@queries[i]);header=float(vectors['h:'+row['header_sha256']]@queries[i]);base_rank=1+int(torch.count_nonzero(scores[i]>=base).item());header_rank=1+int(torch.count_nonzero(scores[i]>=header).item());results.append({'order':row['order'],'qid':row['qid'],'operation':row['operation'],'base_score':base,'header_score':header,'base_rank':base_rank,'header_rank':header_rank,'rank_delta':base_rank-header_rank,'base_top5':base_rank<=5,'header_top5':header_rank<=5,'runtime_gold_access':False})
  del q,scores
 write_csv(OUT/'independent150_rank_results.csv',results);improved=sum(x['header_rank']<x['base_rank'] for x in results);worse=sum(x['header_rank']>x['base_rank'] for x in results);receipt={'status':'COMPLETED','n':len(results),'base_rank1':sum(x['base_rank']==1 for x in results),'header_rank1':sum(x['header_rank']==1 for x in results),'base_top5':sum(x['base_top5'] for x in results),'header_top5':sum(x['header_top5'] for x in results),'rank_improved':improved,'rank_worse':worse,'median_base_rank':float(np.median([x['base_rank'] for x in results])),'median_header_rank':float(np.median([x['header_rank'] for x in results])),'embedding_model':EMBEDDING_MODEL,'embedding_revision':EMBEDDING_REVISION,'global_corpus_sha256':EXPECTED_CORPUS_SHA,'runtime_gold_access':False};atomic_json(OUT/'validation.json',receipt);del passages,matrix;torch.cuda.empty_cache();return receipt

def main():
 p=argparse.ArgumentParser();p.add_argument('phase',choices=('prepare','retrieve'));p.add_argument('--gpu',type=int,default=0);p.add_argument('--batch',type=int,default=1);a=p.parse_args();print(json.dumps(prepare() if a.phase=='prepare' else retrieve(a.gpu,a.batch),ensure_ascii=False,indent=2))
if __name__=='__main__':main()
