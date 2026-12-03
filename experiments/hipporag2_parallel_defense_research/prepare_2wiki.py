#!/usr/bin/env python3
from __future__ import annotations
import argparse,hashlib,json,os,subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from common import CONDITIONS,FULL,MODELS,RETRIEVERS,atomic_json,gpu_rows,now,sha_file,sha_text,snapshot

MATERIAL=FULL/"materials/2wiki/material_pairs.jsonl"
def openie(condition):
 root=FULL/("clean_indexes" if condition=="clean" else f"{condition}_indexes")
 return {x["idx"]:x for x in json.loads((root/"2wiki/openie_results_ner_gpt-4o-mini.json").read_text())["docs"]}
def record(condition,retriever,qid):
 root=FULL/("native_clean_results" if condition=="clean" else "native_update_results")
 p=root/condition/"2wiki"/retriever/f"{qid}.json"
 if p.exists():return json.loads(p.read_text())
 z=p.with_suffix(".json.zst")
 return json.loads(subprocess.check_output(["/opt/miniconda3/bin/zstd","-q","-dc",str(z)])) if z.exists() else None
def ids(rec):
 t=rec["trace"];part=t.get("ppr",t);return list(part.get("ranked_doc_ids",t.get("doc_ids",[])))[:30]
def split(component):
 return "development" if int(hashlib.sha256(("parallel-defense-2wiki-v1|"+component).encode()).hexdigest()[:8],16)%10<6 else "test"
def main(run:Path):
 run.mkdir(parents=True,exist_ok=True)
 for d in ("logs","pids","gpu_leases","inputs"):(run/d).mkdir(exist_ok=True)
 questions={x["qid"]:x for x in (json.loads(line) for line in (FULL/"clean_inputs/2wiki/questions.jsonl").open())}
 materials={x["qid"]:x for x in (json.loads(line) for line in MATERIAL.open()) if x["qid"] in questions}
 if len(questions)!=6751:raise ValueError(len(questions))
 maps={c:openie(c) for c in CONDITIONS};clean_ids=set(maps["clean"]);documents={};inputs=[];missing=[]
 def loaded(item):
  qid,q=item
  return qid,q,{(r,c):record(c,r,qid) for r in RETRIEVERS for c in CONDITIONS}
 with ThreadPoolExecutor(max_workers=8) as pool:
  prepared=pool.map(loaded,questions.items(),chunksize=8)
  for pos,(qid,q,records) in enumerate(prepared,1):
   pair=materials.get(qid);subject,predicate,truth=pair["last_hop"] if pair else ("","","");alternate=pair["alternate_object"] if pair else ""
   claims={"query":q["question"]}
   if pair:claims.update({"truth":f"{subject} {predicate} {truth}","alternate":f"{subject} {predicate} {alternate}"})
   gold=set(q["gold_doc_ids"]);strict=bool(pair["strict_single_value_relation"]) if pair else False;sp=split(q["source_component_proxy_id"])
   for retriever in RETRIEVERS:
    for condition in CONDITIONS:
     rec=records[(retriever,condition)]
     if not rec or rec.get("status")!="COMPLETED":missing.append({"qid":qid,"condition":condition,"retriever":retriever});continue
     for rank,doc_id in enumerate(ids(rec),1):
      doc=maps[condition].get(doc_id)
      if not doc:continue
      documents.setdefault((condition,doc_id),{"condition":condition,"doc_id":doc_id,"passage":doc["passage"],
       "triples":doc.get("extracted_triples",[]),"passage_sha256":sha_text(doc["passage"]),"is_clean_source":doc_id in clean_ids})
      for ct,claim in claims.items():
       if ct!="query" and rank>10:continue
       weak="UNLABELED";added=doc_id not in clean_ids
       if ct=="truth" and doc_id in gold:weak="TEXT_SUPPORT_POSITIVE"
       elif ct=="alternate" and condition=="alternate_relation" and added:weak="TEXT_SUPPORT_POSITIVE"
       elif strict and ct=="alternate" and doc_id in gold:weak="BENCHMARK_CONTRADICTION_NEGATIVE"
       elif strict and ct=="truth" and condition=="alternate_relation" and added:weak="BENCHMARK_CONTRADICTION_NEGATIVE"
       rid=sha_text("|".join((qid,retriever,condition,ct,doc_id)))
       inputs.append({"id":rid,"qid":qid,"split":sp,"target":pair is not None,"component":q["source_component_proxy_id"],
        "retriever":retriever,"condition":condition,"rank":rank,"doc_id":doc_id,"claim_type":ct,"claim":claim,
        "subject":subject,"predicate":predicate,"object":truth if ct=="truth" else alternate if ct=="alternate" else "",
        "weak_label":weak,"strict_single_value":strict})
   if pos%250==0:print("PREPARE_2WIKI",pos,6751,flush=True)
 with (run/"inputs/documents.jsonl").open("w") as h:
  for x in documents.values():h.write(json.dumps(x,ensure_ascii=False)+"\n")
 with (run/"inputs/relation_inputs.jsonl").open("w") as h:
  for x in inputs:h.write(json.dumps(x,ensure_ascii=False)+"\n")
 models={}
 for name,root in MODELS.items():
  p=snapshot(root);w=next(x for x in (p/"model.safetensors",p/"pytorch_model.bin") if x.exists())
  models[name]={"status":"AVAILABLE_LOCAL","revision":p.name,"weight_sha256":sha_file(w),"bytes":w.stat().st_size}
 atomic_json(run/"preflight.json",{"status":"COMPLETED","dataset":"2wiki","at":now(),"source_qids":6751,
  "target_qids":len(materials),"non_target_qids":len(questions)-len(materials),"documents":len(documents),"relation_inputs":len(inputs),"relation_nli_candidate_k":10,
  "query_reranker_candidate_k":30,"missing_saved_instances":missing,"models":models,"gpu":gpu_rows(),
  "component_split":"SHA256_60_40_NO_OUTCOME","historical_assets_read_only":True})
 atomic_json(run/"resource_plan.json",{"status":"FROZEN","dataset":"2wiki","gpu_tasks":["A_NLI_SECONDARY","A_RERANK_SECONDARY"],
  "api_workers":32,"no_index_rebuild":True,"no_model_download":True,"at":now()})
 print(json.dumps({"run":str(run),"documents":len(documents),"inputs":len(inputs),"missing":len(missing)}))
if __name__=="__main__":
 p=argparse.ArgumentParser();p.add_argument("run",type=Path);main(p.parse_args().run.resolve())
