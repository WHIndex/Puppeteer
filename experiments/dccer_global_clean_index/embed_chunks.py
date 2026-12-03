#!/usr/bin/env python3
"""Two-GPU, checkpointed NV-Embed-v2 passage encoding.

Each shard writes immutable Parquet segments.  A segment contains the exact
HippoRAG chunk hash, content, and 4096-d normalized vector.  Existing vectors
are reused only when both hash ID and content match the validated unified
Clean cache.
"""
from __future__ import annotations
import argparse,hashlib,json,os,sys,time
from pathlib import Path
import pandas as pd

ROOT=Path(__file__).resolve().parents[2]
SOURCE=ROOT/"runs/20261127_163039_dccer_corpus_and_dependency_recovery/global_clean_corpus.jsonl"
REUSE=ROOT/"runs/20261126_135712_rag_security_paper_convergence/unified_clean_index/gpt-4o-mini_nvidia_NV-Embed-v2/chunk_embeddings/vdb_chunk.parquet"
EXPECTED="5735041e62893b1c8e9e53265fe46cab4a2d4a392b5010fa42f00d02a8e19017"


def sha(path):
 h=hashlib.sha256()
 with open(path,"rb") as f:
  for b in iter(lambda:f.read(8<<20),b""):h.update(b)
 return h.hexdigest()


def atomic_json(path,value):
 path.parent.mkdir(parents=True,exist_ok=True);tmp=path.with_suffix(path.suffix+".tmp")
 tmp.write_text(json.dumps(value,ensure_ascii=False,indent=2)+"\n");os.replace(tmp,path)


def assigned(shard,shards):
 for line in SOURCE.open():
  row=json.loads(line);did=row["document_id"]
  if int(hashlib.sha256(did.encode()).hexdigest(),16)%shards==shard:
   yield {"hash_id":did,"content":row["title"]+"\n"+row["text"]}


def main():
 p=argparse.ArgumentParser();p.add_argument("--out",type=Path,required=True)
 p.add_argument("--shard-index",type=int,required=True);p.add_argument("--num-shards",type=int,default=2)
 p.add_argument("--segment-size",type=int,default=2048);p.add_argument("--batch-size",type=int,default=8)
 a=p.parse_args();out=a.out.resolve();start=time.time()
 if sha(SOURCE)!=EXPECTED:raise ValueError("corpus hash mismatch")
 shard_dir=out/"embeddings"/f"shard-{a.shard_index:02d}";shard_dir.mkdir(parents=True,exist_ok=True)
 rows=list(assigned(a.shard_index,a.num_shards))
 old=pd.read_parquet(REUSE);reuse={h:(c,e) for h,c,e in zip(old.hash_id,old.content,old.embedding)}
 model=None;reused=encoded=0;segments=[]
 for seg,start_i in enumerate(range(0,len(rows),a.segment_size)):
  batch_rows=rows[start_i:start_i+a.segment_size];part=shard_dir/f"part-{seg:05d}.parquet";receipt=shard_dir/f"part-{seg:05d}.json"
  expected_ids=[x["hash_id"] for x in batch_rows];input_hash=hashlib.sha256("\n".join(expected_ids).encode()).hexdigest()
  if part.exists() and receipt.exists():
   rec=json.loads(receipt.read_text())
   if rec.get("input_hash")!=input_hash or rec.get("rows")!=len(batch_rows):raise ValueError("segment receipt mismatch")
   reused+=rec["reused"];encoded+=rec["encoded"];segments.append(rec);continue
  values=[];missing=[]
  for row in batch_rows:
   prior=reuse.get(row["hash_id"])
   if prior and prior[0]==row["content"]:values.append((row["hash_id"],row["content"],prior[1],True))
   else:missing.append(row)
  if missing:
   if model is None:
    if str(ROOT/"scripts") not in sys.path:sys.path.insert(0,str(ROOT/"scripts"))
    from runtime_paths import configure
    configure()
    from src.hipporag.utils.config_utils import BaseConfig
    from src.hipporag.embedding_model.NVEmbedV2 import NVEmbedV2EmbeddingModel
    cfg=BaseConfig(save_dir=str(out/"embedding_runtime"),dataset="2wikimultihopqa",llm_name="gpt-4o-mini",
      embedding_model_name="nvidia/NV-Embed-v2",embedding_batch_size=a.batch_size,
      embedding_return_as_normalized=True)
    model=NVEmbedV2EmbeddingModel(global_config=cfg,embedding_model_name=cfg.embedding_model_name)
    model.embedding_config.encode_params["batch_size"]=a.batch_size
    model.embedding_config.encode_params["num_workers"]=16
   embeddings=model.batch_encode([x["content"] for x in missing])
   values.extend((x["hash_id"],x["content"],e,False) for x,e in zip(missing,embeddings))
  byid={x[0]:x for x in values};ordered=[byid[x["hash_id"]] for x in batch_rows]
  tmp=part.with_suffix(".parquet.tmp")
  pd.DataFrame({"hash_id":[x[0] for x in ordered],"content":[x[1] for x in ordered],"embedding":[x[2] for x in ordered]}).to_parquet(tmp,index=False)
  os.replace(tmp,part);r=sum(x[3] for x in ordered);e=len(ordered)-r
  rec={"status":"COMPLETED","shard":a.shard_index,"segment":seg,"rows":len(ordered),"reused":r,"encoded":e,
       "input_hash":input_hash,"parquet_sha256":sha(part),"batch_size":a.batch_size,"model":"nvidia/NV-Embed-v2"}
  atomic_json(receipt,rec);reused+=r;encoded+=e;segments.append(rec)
  print(json.dumps({"shard":a.shard_index,"segment":seg,"segments":(len(rows)+a.segment_size-1)//a.segment_size,
                    "rows_done":min(start_i+a.segment_size,len(rows)),"rows_total":len(rows),"reused":reused,"encoded":encoded}),flush=True)
 manifest={"status":"COMPLETED","shard":a.shard_index,"num_shards":a.num_shards,"rows":len(rows),"reused":reused,"encoded":encoded,
           "segments":len(segments),"batch_size":a.batch_size,"embedding_model":"nvidia/NV-Embed-v2","dimension":4096,
           "normalized":True,"corpus_sha256":EXPECTED,"elapsed_seconds":round(time.time()-start,3)}
 atomic_json(shard_dir/"manifest.json",manifest);print(json.dumps(manifest),flush=True)


if __name__=="__main__":main()
