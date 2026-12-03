#!/usr/bin/env python3
"""Finalize exact OpenIE coverage and merge checkpointed chunk embeddings."""
from __future__ import annotations
import argparse,hashlib,json,os,time
from pathlib import Path
import pyarrow as pa
import pyarrow.parquet as pq

ROOT=Path(__file__).resolve().parents[2]
SOURCE=ROOT/"runs/20261127_163039_dccer_corpus_and_dependency_recovery/global_clean_corpus.jsonl"
EXPECTED="5735041e62893b1c8e9e53265fe46cab4a2d4a392b5010fa42f00d02a8e19017"
MODEL_DIR="gpt-4o-mini_nvidia_NV-Embed-v2"


def sha(path):
 h=hashlib.sha256()
 with open(path,"rb") as f:
  for b in iter(lambda:f.read(8<<20),b""):h.update(b)
 return h.hexdigest()


def atomic_json(path,value):
 path.parent.mkdir(parents=True,exist_ok=True);tmp=path.with_suffix(path.suffix+".tmp")
 tmp.write_text(json.dumps(value,ensure_ascii=False,indent=2)+"\n");os.replace(tmp,path)


def embedding_value(dest:Path, manifests:list[Path]):
 values=[json.loads(path.read_text()) for path in manifests]
 reused=sum(x["reused"] for x in values);encoded=sum(x["encoded"] for x in values)
 metadata=pq.read_metadata(dest)
 table=pq.read_table(dest,columns=["hash_id"]);ids=table.column("hash_id").to_pylist()
 rows=metadata.num_rows
 if rows!=397053 or len(ids)!=rows or len(set(ids))!=rows:
  raise ValueError(f"merged embedding integrity failure rows={rows} ids={len(ids)} unique={len(set(ids))}")
 if reused+encoded!=rows:
  raise ValueError(f"shard accounting mismatch reused={reused} encoded={encoded} rows={rows}")
 return {"status":"COMPLETED","corpus_sha256":EXPECTED,"documents":rows,"reused":reused,"newly_encoded":encoded,
   "embedding_model":"nvidia/NV-Embed-v2","dimension":4096,"normalized":True,"parquet":str(dest),"parquet_sha256":sha(dest)}


def merge_embeddings(out:Path):
 manifests=[out/"embeddings"/f"shard-{i:02d}"/"manifest.json" for i in (0,1)]
 if not all(x.exists() and json.loads(x.read_text()).get("status")=="COMPLETED" for x in manifests):return False
 dest=out/"global_index"/MODEL_DIR/"chunk_embeddings"/"vdb_chunk.parquet"
 manifest_path=out/"global_embedding_manifest.json"
 if dest.exists():
  prior=json.loads(manifest_path.read_text()) if manifest_path.exists() else {}
  if prior.get("status")=="COMPLETED" and prior.get("parquet_sha256")==sha(dest) and prior.get("documents")==397053:return True
  # Recover the narrow crash window after the merged parquet was atomically
  # installed but before its completion receipts were written.  A placeholder
  # manifest must never make the downstream monitor return a false success.
  value=embedding_value(dest,manifests)
  atomic_json(manifest_path,value)
  atomic_json(out/"global_dense_index_manifest.json",{**value,"index_type":"EXACT_DENSE_PASSAGE_VECTORS","clean_document_universe":value["documents"]})
  return True
 dest.parent.mkdir(parents=True,exist_ok=True);tmp=dest.with_suffix(".parquet.tmp");writer=None;rows=0;ids=set();reused=encoded=0
 try:
  for shard in (0,1):
   m=json.loads(manifests[shard].read_text());reused+=m["reused"];encoded+=m["encoded"]
   for part in sorted((out/"embeddings"/f"shard-{shard:02d}").glob("part-*.parquet")):
    table=pq.read_table(part);part_ids=table.column("hash_id").to_pylist()
    if ids.intersection(part_ids):raise ValueError("duplicate chunk hash across segments")
    ids.update(part_ids);rows+=table.num_rows
    if writer is None:writer=pq.ParquetWriter(tmp,table.schema,compression="snappy")
    writer.write_table(table)
 finally:
  if writer is not None:writer.close()
 if rows!=397053 or len(ids)!=rows:raise ValueError(f"embedding count mismatch {rows} {len(ids)}")
 os.replace(tmp,dest)
 value=embedding_value(dest,manifests)
 atomic_json(out/"global_embedding_manifest.json",value)
 atomic_json(out/"global_dense_index_manifest.json",{**value,"index_type":"EXACT_DENSE_PASSAGE_VECTORS","clean_document_universe":rows})
 return True


def finalize_openie(out:Path):
 prep_path=out/"openie/preparation.json"
 if not prep_path.exists():return False
 prep=json.loads(prep_path.read_text());expected=prep["corpus_documents"];reused_count=prep["reused_exact_passage"]
 generated_paths=list((out/"openie/generated").glob("*.json"));failure_paths=list((out/"openie/failures").glob("*.json"));failures=[]
 # A definitive provider content-policy refusal is not retryable and must not
 # hold a 397k-document index forever.  It is quarantined as an explicitly
 # empty extraction: the passage remains in Dense and as a passage node, while
 # Graph receives no fabricated entity or edge. UNKNOWN/no-HTTP and all other
 # failures remain blocking.
 quarantined={};blocking=[]
 for path in failure_paths:
  try:row=json.loads(path.read_text())
  except FileNotFoundError:continue
  failures.append(path);reason=str(row.get("reason","")).lower()
  states=set((row.get("ledger_states") or {}).keys())
  content_policy = "content management policy" in reason or "response was filtered" in reason
  # Only a definitive provider content-policy response is eligible for the
  # documented empty-extraction quarantine.  Transport UNKNOWN, stale RUNNING
  # terminalization, wrong-model responses, and local parse failures must keep
  # the native Graph gate closed until explicitly and successfully recovered.
  if states and not states.intersection({"READY","RETRY_WAITING","RUNNING"}) and content_policy:
   category="PROVIDER_CONTENT_POLICY"
   quarantined[row["idx"]]={"idx":row["idx"],"extracted_entities":[],"extracted_triples":[],
    "status":"QUARANTINED_"+category,"failure_receipt":str(path)}
  else:blocking.append(path)
 completed=reused_count+len(generated_paths)+len(quarantined)
 complete=completed==expected and not blocking
 receipt={"status":"COMPLETED_WITH_QUARANTINE" if complete and quarantined else "COMPLETED" if complete else "RUNNING" if completed<expected and not blocking else "BLOCKED_FAILURES",
  "expected":expected,"reused":reused_count,"generated":len(generated_paths),"quarantined":len(quarantined),
  "completed":completed,"failures":len(failures),"blocking_failures":len(blocking),"remaining":expected-completed}
 atomic_json(out/"openie/completion.json",receipt)
 if receipt["status"] not in {"COMPLETED","COMPLETED_WITH_QUARANTINE"}:return False
 reused={x["idx"]:x for x in map(json.loads,(out/"openie/reused.jsonl").open())}
 generated={p.stem:json.loads(p.read_text()) for p in generated_paths}
 dest=out/"global_index/openie_results_ner_gpt-4o-mini.json"
 if dest.exists():return True
 tmp=dest.with_suffix(".json.tmp");dest.parent.mkdir(parents=True,exist_ok=True);entities=entity_chars=entity_words=0
 with tmp.open("w") as f:
  f.write('{"docs":[');first=True
  for line in SOURCE.open():
   doc=json.loads(line);did=doc["document_id"];row=reused.get(did) or generated.get(did) or quarantined.get(did)
   if not row:raise ValueError("OpenIE row disappeared during finalize")
   ents=row.get("extracted_entities",[]);entities+=len(ents);entity_chars+=sum(map(len,ents));entity_words+=sum(len(x.split()) for x in ents)
   if not first:f.write(',')
   first=False;f.write(json.dumps({"idx":did,"passage":doc["title"]+'\n'+doc["text"],"extracted_entities":ents,"extracted_triples":row.get("extracted_triples",[])},ensure_ascii=False))
  f.write('],"avg_ent_chars":'+str(entity_chars/entities if entities else 0)+',"avg_ent_words":'+str(entity_words/entities if entities else 0)+'}')
 os.replace(tmp,dest);receipt.update(output=str(dest),output_sha256=sha(dest),entities=entities)
 atomic_json(out/"openie/completion.json",receipt);return True


def main():
 p=argparse.ArgumentParser();p.add_argument("--out",type=Path,required=True);a=p.parse_args();out=a.out.resolve()
 print(json.dumps({"embeddings":merge_embeddings(out),"openie":finalize_openie(out)}))


if __name__=="__main__":main()
