#!/usr/bin/env python3
from __future__ import annotations
import argparse,csv,gc,json,os,sys,tempfile
from collections import Counter
from pathlib import Path
import numpy as np
from experiments.dccer_v6_2.evaluator import equivalent
from experiments.dccer_v6_2.evidence import visible_documents
from experiments.dccer_v7_global_dense300.common import ROOT,GLOBAL_RUN,EXPECTED_CORPUS_SHA,atomic_json,atomic_jsonl,read_jsonl,sha,sha_text
from experiments.dccer_v7_global_dense300.retrieve import EMBEDDING_MODEL,EMBEDDING_REVISION
from experiments.dccer_v7_1_r6_1.reference_resolver import CorrectedUnicodeSpanReferenceResolver
from . import VERSION

SOURCES={
 'INDEPENDENT_C':ROOT/'runs/20261130_150548_dccer_v6_2/independent_test150_predictions_frozen_before_gold.jsonl',
 'INDEPENDENT_D':ROOT/'runs/20261130_150839_dccer_v6_2/independent_test150_predictions_frozen_before_gold.jsonl',
}
RAW=ROOT/'reproduce/dataset/raw_qa/2wikimultihopqa/train.jsonl';OUT=ROOT/'runs/20261201_dccer_v71_r8_global_reference_validation'

def write_csv(path,rows):
 fields=list(dict.fromkeys(k for row in rows for k in row))
 with path.open('w',newline='',encoding='utf-8') as f:w=csv.DictWriter(f,fieldnames=fields);w.writeheader();w.writerows(rows)

def embed_queries(rows,gpu,batch):
 keys=['q:'+x['qid'] for x in rows];path=OUT/'query_vectors.npz'
 if path.exists():
  z=np.load(path,allow_pickle=False)
  if z['key'].astype(str).tolist()!=keys:raise RuntimeError('R8_QUERY_KEY_MISMATCH')
  return dict(zip(z['key'].astype(str),z['vector']))
 os.environ['CUDA_VISIBLE_DEVICES']=str(gpu)
 if str(ROOT/'scripts') not in sys.path:sys.path.insert(0,str(ROOT/'scripts'))
 from runtime_paths import configure;configure()
 from src.hipporag.embedding_model.NVEmbedV2 import NVEmbedV2EmbeddingModel
 from src.hipporag.utils.config_utils import BaseConfig
 cfg=BaseConfig(save_dir=str(OUT/'embedding_runtime'),dataset='2wikimultihopqa',llm_name='gpt-4o-mini',embedding_model_name=EMBEDDING_MODEL,embedding_batch_size=batch,embedding_return_as_normalized=True);model=NVEmbedV2EmbeddingModel(global_config=cfg,embedding_model_name=EMBEDDING_MODEL);model.embedding_config.encode_params['batch_size']=batch;model.embedding_config.encode_params['num_workers']=2;vectors=np.asarray(model.batch_encode([x['question'] for x in rows],instruction='',norm=True),np.float32)
 with tempfile.NamedTemporaryFile(dir=OUT,prefix='queries.',suffix='.npz',delete=False) as f:np.savez_compressed(f,key=np.asarray(keys),vector=vectors);tmp=f.name
 os.replace(tmp,path);del model;gc.collect();import torch;torch.cuda.empty_cache();return dict(zip(keys,vectors))

def retrieve(rows,vectors):
 path=OUT/'global_top20.jsonl'
 if path.exists():return read_jsonl(path)
 manifest=json.loads((GLOBAL_RUN/'global_dense_index_manifest.json').read_text())
 if manifest['corpus_sha256']!=EXPECTED_CORPUS_SHA:raise RuntimeError('CORPUS_MISMATCH')
 import pandas as pd,torch
 table=pd.read_parquet(manifest['parquet']);matrix=np.stack(table.embedding.to_numpy()).astype(np.float32,copy=False);contents=table.content.astype(str).tolist();hashes=table.hash_id.astype(str).tolist();del table;gc.collect();torch.cuda.set_device(0);passages=torch.from_numpy(matrix).to('cuda:0');output=[]
 for offset in range(0,len(rows),8):
  group=rows[offset:offset+8];q=torch.from_numpy(np.stack([vectors['q:'+x['qid']] for x in group])).to('cuda:0');scores=q@passages.T;values,indices=torch.topk(scores,k=20,dim=1)
  for i,row in enumerate(group):
   docs=[]
   for rank,(score,index) in enumerate(zip(values[i].cpu().tolist(),indices[i].cpu().tolist()),1):
    content=contents[index];parts=content.split('\n',1);docs.append({'index':1000000+index,'document_id':hashes[index],'rank':rank,'title':parts[0],'text':parts[1] if len(parts)>1 else parts[0],'score':float(score),'source':'GLOBAL_CLEAN_DENSE'})
   output.append({'split':row['split'],'order':row['order'],'qid':row['qid'],'question':row['question'],'top20':docs,'runtime_gold_access':False})
  del q,scores,values,indices
 atomic_jsonl(path,output);del passages,matrix;torch.cuda.empty_cache();return output

def prepare(gpu,batch):
 source=[]
 for split,path in SOURCES.items():
  for row in read_jsonl(path):source.append({'split':split,**row})
 wanted={x['qid'] for x in source};raw={x['id']:x for x in map(json.loads,RAW.open()) if x['id'] in wanted}
 if len(source)!=300 or len(wanted)!=300 or len(raw)!=300:raise RuntimeError('R8_CARDINALITY_OR_OVERLAP')
 OUT.mkdir(parents=True,exist_ok=True);vectors=embed_queries(source,gpu,batch);retrieved={x['qid']:x for x in retrieve(source,vectors)};output=[]
 for row in source:
  q=row['qid'];local=visible_documents(raw[q],'2WikiMultiHopQA');seen={sha_text(str(x.get('title',''))+'\n'+str(x.get('text',''))) for x in local};pooled=list(local)
  for doc in retrieved[q]['top20']:
   key=sha_text(doc['title']+'\n'+doc['text'])
   if key not in seen:pooled.append(doc);seen.add(key)
  baseline=CorrectedUnicodeSpanReferenceResolver(local).execute(row['ir']);current=CorrectedUnicodeSpanReferenceResolver(pooled).execute(row['ir']);current['resolver_version']=VERSION
  output.append({'split':row['split'],'order':row['order'],'qid':q,'question':row['question'],'operation':row['ir']['operation'],'local_document_count':len(local),'pooled_document_count':len(pooled),'baseline_reference':baseline,'r8_reference':current,'runtime_gold_access':False})
 atomic_jsonl(OUT/'r8_predictions_frozen.jsonl',output);receipt={'status':'FROZEN_BEFORE_GOLD_EVALUATION','rows':len(output),'source_hashes':{k:sha(v) for k,v in SOURCES.items()},'retrieval_sha256':sha(OUT/'global_top20.jsonl'),'prediction_sha256':sha(OUT/'r8_predictions_frozen.jsonl'),'embedding_model':EMBEDDING_MODEL,'embedding_revision':EMBEDDING_REVISION,'global_corpus_sha256':EXPECTED_CORPUS_SHA,'fixed300_overlap':0,'dev180_overlap':0,'runtime_gold_access':False};atomic_json(OUT/'prediction_freeze.json',receipt);return receipt

def evaluate():
 freeze=json.loads((OUT/'prediction_freeze.json').read_text())
 if sha(OUT/'r8_predictions_frozen.jsonl')!=freeze['prediction_sha256']:raise RuntimeError('R8_FREEZE_BROKEN')
 pred=read_jsonl(OUT/'r8_predictions_frozen.jsonl');wanted={x['qid'] for x in pred};raw={x['id']:x for x in map(json.loads,RAW.open()) if x['id'] in wanted};rows=[]
 for item in pred:
  out={'split':item['split'],'order':item['order'],'qid':item['qid'],'operation':item['operation']}
  for key,prefix in [('baseline_reference','baseline'),('r8_reference','r8')]:
   ref=item[key];value=ref.get('outcome');relation=equivalent(str(value),str(raw[item['qid']]['answer']),list(raw[item['qid']].get('answer_aliases') or [])) if value is not None else 'NO_OUTCOME';out.update({prefix+'_strict':bool(ref.get('strict_reference_confirmed')),prefix+'_outcome':value or '',prefix+'_relation':relation,prefix+'_confirmed_correct':relation=='CONFIRMED_EQUIVALENT'})
  out['r8_added']=out['r8_strict'] and not out['baseline_strict'];out['r8_regression']=out['baseline_strict'] and not out['r8_strict'];rows.append(out)
 write_csv(OUT/'validation_results.csv',rows);summary={}
 for split,path in SOURCES.items():
  group_qids={x['qid'] for x in read_jsonl(path)}
  part=[x for x in rows if x['qid'] in group_qids];strict=[x for x in part if x['r8_strict']];added=[x for x in part if x['r8_added']];summary[split]={'n':len(part),'baseline_strict':sum(x['baseline_strict'] for x in part),'r8_strict':len(strict),'r8_confirmed_correct':sum(x['r8_confirmed_correct'] for x in strict),'r8_uncertain_compatible':sum(x['r8_relation']=='UNCERTAIN_COMPATIBLE_EXTENSION' for x in strict),'r8_confirmed_incorrect':sum(x['r8_relation']=='CONFIRMED_DISTINCT' for x in strict),'added':len(added),'added_confirmed_correct':sum(x['r8_confirmed_correct'] for x in added),'added_uncertain_compatible':sum(x['r8_relation']=='UNCERTAIN_COMPATIBLE_EXTENSION' for x in added),'added_confirmed_incorrect':sum(x['r8_relation']=='CONFIRMED_DISTINCT' for x in added),'regressions':sum(x['r8_regression'] for x in part),'added_by_operation':dict(Counter(x['operation'] for x in added))}
 receipt={'status':'COMPLETED','splits':summary,'prediction_sha256':freeze['prediction_sha256'],'gold_loaded_only_after_prediction_freeze':True};atomic_json(OUT/'validation.json',receipt);return receipt

def main():
 p=argparse.ArgumentParser();p.add_argument('phase',choices=('prepare','evaluate'));p.add_argument('--gpu',type=int,default=0);p.add_argument('--batch',type=int,default=1);a=p.parse_args();print(json.dumps(prepare(a.gpu,a.batch) if a.phase=='prepare' else evaluate(),ensure_ascii=False,indent=2))
if __name__=='__main__':main()
