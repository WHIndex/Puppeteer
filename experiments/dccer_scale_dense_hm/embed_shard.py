#!/usr/bin/env python3
"""Checkpointed NV-Embed-v2 encoding for one exact corpus shard."""
from __future__ import annotations
import argparse,hashlib,json,os,sys,tempfile,time
from pathlib import Path
import pandas as pd

ROOT=Path(__file__).resolve().parents[2]

def sha(path:Path)->str:
 h=hashlib.sha256()
 with path.open('rb') as f:
  for b in iter(lambda:f.read(8<<20),b''):h.update(b)
 return h.hexdigest()

def atomic_json(path:Path,value)->None:
 path.parent.mkdir(parents=True,exist_ok=True);fd,name=tempfile.mkstemp(prefix=path.name+'.',dir=path.parent);os.close(fd)
 Path(name).write_text(json.dumps(value,ensure_ascii=False,indent=2)+'\n');os.replace(name,path)

def assigned(corpus:Path,shard:int,shards:int):
 for line in corpus.open():
  row=json.loads(line);hid=row.get('document_id') or row.get('doc_id')
  if int(hashlib.sha256(hid.encode()).hexdigest(),16)%shards==shard:
   yield {'hash_id':hid,'content':row['title']+'\n'+row['text']}

def main():
 p=argparse.ArgumentParser();p.add_argument('--dataset',required=True);p.add_argument('--scope',required=True)
 p.add_argument('--corpus',type=Path,required=True);p.add_argument('--out',type=Path,required=True)
 p.add_argument('--reuse-parquet',type=Path,action='append',default=[])
 p.add_argument('--shard-index',type=int,required=True);p.add_argument('--num-shards',type=int,required=True)
 p.add_argument('--segment-size',type=int,default=1024);p.add_argument('--batch-size',type=int,default=4)
 a=p.parse_args();started=time.time();sd=a.out/a.dataset.lower()/a.scope/f'shard-{a.shard_index:02d}';sd.mkdir(parents=True,exist_ok=True)
 corpus_sha=sha(a.corpus);rows=list(assigned(a.corpus,a.shard_index,a.num_shards))
 wanted={x['hash_id']:x['content'] for x in rows};wanted_content=set(wanted.values());reuse_by_content={}
 for cache in a.reuse_parquet:
  if not cache.is_file():continue
  old=pd.read_parquet(cache,columns=['hash_id','content','embedding'])
  for hid,content,embedding in zip(old.hash_id,old.content,old.embedding):
   if content in wanted_content and content not in reuse_by_content:reuse_by_content[content]=embedding
  del old
 model=None;reused=encoded=0
 for segment,start in enumerate(range(0,len(rows),a.segment_size)):
  part=sd/f'part-{segment:05d}.parquet';receipt=sd/f'part-{segment:05d}.json';batch=rows[start:start+a.segment_size]
  input_hash=hashlib.sha256('\n'.join(x['hash_id'] for x in batch).encode()).hexdigest()
  if part.exists() and receipt.exists():
   rec=json.loads(receipt.read_text())
   if rec.get('input_hash')!=input_hash or rec.get('rows')!=len(batch):raise ValueError('checkpoint mismatch')
   reused+=rec['reused'];encoded+=rec['encoded'];continue
  values=[];missing=[]
  for row in batch:
   if row['content'] in reuse_by_content:values.append((row['hash_id'],row['content'],reuse_by_content[row['content']],True))
   else:missing.append(row)
  if missing:
   if model is None:
    if str(ROOT/'scripts') not in sys.path:sys.path.insert(0,str(ROOT/'scripts'))
    from runtime_paths import configure
    configure()
    from src.hipporag.utils.config_utils import BaseConfig
    from src.hipporag.embedding_model.NVEmbedV2 import NVEmbedV2EmbeddingModel
    cfg=BaseConfig(save_dir=str(a.out/'runtime'),dataset='hotpotqa' if a.dataset=='HotpotQA' else 'musique',
      llm_name='gpt-4o-mini',embedding_model_name='nvidia/NV-Embed-v2',
      embedding_batch_size=a.batch_size,embedding_return_as_normalized=True)
    model=NVEmbedV2EmbeddingModel(global_config=cfg,embedding_model_name=cfg.embedding_model_name)
    model.embedding_config.encode_params['batch_size']=a.batch_size;model.embedding_config.encode_params['num_workers']=8
   embeddings=model.batch_encode([x['content'] for x in missing])
   values.extend((x['hash_id'],x['content'],e,False) for x,e in zip(missing,embeddings))
  byid={x[0]:x for x in values};ordered=[byid[x['hash_id']] for x in batch]
  tmp=part.with_suffix('.parquet.tmp');pd.DataFrame({'hash_id':[x[0] for x in ordered],
    'content':[x[1] for x in ordered],'embedding':[x[2] for x in ordered]}).to_parquet(tmp,index=False);os.replace(tmp,part)
  nr=sum(x[3] for x in ordered);ne=len(ordered)-nr;reused+=nr;encoded+=ne
  atomic_json(receipt,{'status':'COMPLETED','input_hash':input_hash,'rows':len(ordered),'reused':nr,'encoded':ne,
    'parquet_sha256':sha(part),'model':'nvidia/NV-Embed-v2','dimension':4096,'normalized':True})
  print(json.dumps({'dataset':a.dataset,'scope':a.scope,'shard':a.shard_index,'rows_done':min(start+a.segment_size,len(rows)),
    'rows_total':len(rows),'reused':reused,'encoded':encoded}),flush=True)
 atomic_json(sd/'manifest.json',{'status':'COMPLETED','dataset':a.dataset,'scope':a.scope,'shard':a.shard_index,
  'num_shards':a.num_shards,'rows':len(rows),'reused':reused,'encoded':encoded,'corpus':str(a.corpus),
  'corpus_sha256':corpus_sha,'model':'nvidia/NV-Embed-v2','dimension':4096,'normalized':True,
  'batch_size':a.batch_size,'elapsed_seconds':round(time.time()-started,3)})

if __name__=='__main__':main()
