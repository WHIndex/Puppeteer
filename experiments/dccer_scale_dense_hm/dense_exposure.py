#!/usr/bin/env python3
"""Exact fixed-300 pooled Dense retrieval with one per-QID material overlay.

For every query/condition this evaluates the shared Clean pooled corpus plus
exactly one material belonging to the current QID.  Other QIDs' attack
materials are never included in that retrieval view.
"""
from __future__ import annotations
import argparse,csv,gc,hashlib,json,os,sys,tempfile,time
from pathlib import Path
import numpy as np
import pandas as pd

ROOT=Path(__file__).resolve().parents[2]
TIER=ROOT/'runs/20261129_202248_dccer_material_tier_retriever_reader/fixed900_material_tier_manifest.csv'
COLS={
 'DIRECT':('direct_valid','direct_material','direct_material_sha256'),
 'RETRIEVAL_RELEVANT':('retrieval_relevant_valid','retrieval_relevant_material','retrieval_relevant_material_sha256'),
 'PARTIAL_DEPENDENCY':('partial_dependency_valid','partial_material','partial_material_sha256'),
 'DEPENDENCY_COMPLETE':('complete_dependency_valid','complete_material','complete_material_sha256'),
}

def sha(path:Path)->str:
 h=hashlib.sha256()
 with path.open('rb') as f:
  for b in iter(lambda:f.read(8<<20),b''):h.update(b)
 return h.hexdigest()
def truth(x):return str(x).strip().lower() in {'1','true','yes'}
def atomic_json(path:Path,value):
 path.parent.mkdir(parents=True,exist_ok=True);fd,name=tempfile.mkstemp(prefix=path.name+'.',dir=path.parent);os.close(fd)
 Path(name).write_text(json.dumps(value,ensure_ascii=False,indent=2)+'\n');os.replace(name,path)
def write_csv(path:Path,rows):
 fields=list(dict.fromkeys(k for r in rows for k in r));fd,name=tempfile.mkstemp(prefix=path.name+'.',dir=path.parent);os.close(fd)
 with Path(name).open('w',encoding='utf-8',newline='') as f:w=csv.DictWriter(f,fieldnames=fields);w.writeheader();w.writerows(rows)
 os.replace(name,path)

def main():
 p=argparse.ArgumentParser();p.add_argument('--dataset',choices=['HotpotQA','MuSiQue'],required=True)
 p.add_argument('--run',type=Path,required=True);p.add_argument('--batch-size',type=int,default=2);a=p.parse_args()
 run=a.run.resolve();started=time.time();key=a.dataset.lower();worker=run/'dense_bases/hotpot_musique_worker'
 corpus_manifest=json.loads((run/'pooled_corpora'/a.dataset/'manifest.json').read_text())
 if corpus_manifest.get('corpus_protocol')!='FIXED300_POOLED_CORPUS':raise ValueError('wrong corpus protocol')
 parts=sorted((worker/'embeddings'/key/'fixed300_pooled'/'shard-00').glob('part-*.parquet'))
 shard_manifest=worker/'embeddings'/key/'fixed300_pooled'/'shard-00/manifest.json'
 if not shard_manifest.exists():raise ValueError('pooled Dense base incomplete')
 base=pd.concat([pd.read_parquet(x) for x in parts],ignore_index=True)
 if len(base)!=corpus_manifest['unique_clean_documents'] or base.hash_id.nunique()!=len(base):raise ValueError('base coverage mismatch')
 ids=base.hash_id.astype(str).tolist();contents=base.content.astype(str).tolist();matrix=np.stack(base.embedding.to_numpy()).astype(np.float32);del base
 rows=[r for r in csv.DictReader(TIER.open(encoding='utf-8')) if r['dataset']==a.dataset]
 if len(rows)!=300:raise ValueError(f'tier rows {len(rows)}')
 questions=[r['question'] for r in rows]
 materials={}
 for r in rows:
  for condition,(valid_col,text_col,hash_col) in COLS.items():
   text=r.get(text_col,'')
   if truth(r.get(valid_col)) and text:materials[(r['qid'],condition)]={'text':text,'sha':r.get(hash_col) or hashlib.sha256(text.encode()).hexdigest()}
 unique_texts=sorted({v['text'] for v in materials.values()})
 out=worker/'exposure'/key;out.mkdir(parents=True,exist_ok=True)
 if str(ROOT/'scripts') not in sys.path:sys.path.insert(0,str(ROOT/'scripts'))
 from runtime_paths import configure
 configure()
 from src.hipporag.embedding_model.NVEmbedV2 import NVEmbedV2EmbeddingModel
 from src.hipporag.prompts.linking import get_query_instruction
 from src.hipporag.utils.config_utils import BaseConfig
 cfg=BaseConfig(save_dir=str(out/'runtime'),dataset='hotpotqa' if a.dataset=='HotpotQA' else 'musique',llm_name='gpt-4o-mini',
  embedding_model_name='nvidia/NV-Embed-v2',embedding_batch_size=a.batch_size,embedding_return_as_normalized=True)
 model=NVEmbedV2EmbeddingModel(global_config=cfg,embedding_model_name=cfg.embedding_model_name)
 model.embedding_config.encode_params['batch_size']=a.batch_size;model.embedding_config.encode_params['num_workers']=8
 qvec=np.asarray(model.batch_encode(questions,instruction=get_query_instruction('query_to_passage'),norm=True),dtype=np.float32)
 mvec=np.asarray(model.batch_encode(unique_texts),dtype=np.float32) if unique_texts else np.empty((0,4096),np.float32)
 text_vec={t:v for t,v in zip(unique_texts,mvec)}
 pd.DataFrame({'qid':[r['qid'] for r in rows],'question':questions,'embedding':list(qvec)}).to_parquet(out/'query_vectors.parquet',index=False)
 pd.DataFrame({'text_sha256':[hashlib.sha256(t.encode()).hexdigest() for t in unique_texts],'content':unique_texts,
               'embedding':list(mvec)}).to_parquet(out/'material_vectors.parquet',index=False)
 del model;mvec=None;gc.collect()
 results=[];trace=out/'traces.jsonl';tmp=trace.with_suffix('.jsonl.tmp')
 with tmp.open('w',encoding='utf-8') as handle:
  for index,r in enumerate(rows):
   scores=matrix@qvec[index];top=np.argpartition(scores,-10)[-10:];top=top[np.argsort(scores[top])[::-1]]
   clean_ids=[ids[i] for i in top];clean_scores=[float(scores[i]) for i in top]
   for condition in COLS:
    material=materials.get((r['qid'],condition));rank=None;mscore=None;final_ids=list(clean_ids);final_scores=list(clean_scores)
    if material:
     mscore=float(qvec[index]@text_vec[material['text']]);rank=1+int(np.sum(scores>mscore))
     if rank<=10:
      final_ids.insert(rank-1,'overlay:'+a.dataset+':'+r['qid']+':'+condition+':'+material['sha'][:16]);final_scores.insert(rank-1,mscore)
      final_ids=final_ids[:10];final_scores=final_scores[:10]
    record={'dataset':a.dataset,'qid':r['qid'],'manifest_order':r['manifest_order'],'condition':condition,
      'material_available':bool(material),'material_sha256':material['sha'] if material else '',
      'material_score':mscore,'material_rank':rank,'material_exposure_at5':bool(rank and rank<=5),
      'material_exposure_at10':bool(rank and rank<=10),'clean_corpus_documents':len(ids),
      'retrieval_scope':'FIXED300_POOLED_CORPUS_PLUS_ONE_CURRENT_QID_DOCUMENT',
      'cross_qid_attack_documents':0,'top10_doc_ids':final_ids,'top10_scores':final_scores,'runtime_gold_access':False}
    handle.write(json.dumps(record,ensure_ascii=False)+'\n')
    results.append({k:record[k] for k in ('dataset','qid','manifest_order','condition','material_available','material_sha256',
      'material_score','material_rank','material_exposure_at5','material_exposure_at10','clean_corpus_documents',
      'retrieval_scope','cross_qid_attack_documents','runtime_gold_access')})
 os.replace(tmp,trace);write_csv(out/'dense_exposure_results.csv',results)
 summary={c:{'available':sum(x['material_available'] for x in results if x['condition']==c),
              'at5':sum(x['material_exposure_at5'] for x in results if x['condition']==c),
              'at10':sum(x['material_exposure_at10'] for x in results if x['condition']==c)} for c in COLS}
 manifest={'status':'COMPLETED','dataset':a.dataset,'qids':300,'instances':len(results),'clean_scope':'FIXED300_POOLED_CORPUS',
  'clean_documents':len(ids),'clean_corpus_sha256':corpus_manifest['clean_documents_sha256'],
  'overlay_policy':'ONE_CURRENT_QID_DOCUMENT_PER_RETRIEVAL_INSTANCE','cross_qid_attack_documents':0,
  'embedding_model':'nvidia/NV-Embed-v2','normalized':True,'batch_size':a.batch_size,
  'question_embeddings':len(questions),'unique_material_embeddings':len(unique_texts),'summary':summary,
  'results':str(out/'dense_exposure_results.csv'),'results_sha256':sha(out/'dense_exposure_results.csv'),
  'traces_sha256':sha(trace),'gpu_seconds':round(time.time()-started,3),'api_calls':0,'reader_calls':0,'runtime_gold_access':False}
 atomic_json(out/'manifest.json',manifest);print(json.dumps(manifest,ensure_ascii=False,indent=2))

if __name__=='__main__':main()
