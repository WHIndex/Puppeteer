#!/usr/bin/env python3
"""Build the formal HippoRAG2 graph from frozen OpenIE and chunk vectors."""
from __future__ import annotations
import argparse,hashlib,importlib,json,os,shutil,sys,time
from dataclasses import asdict
from pathlib import Path
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[2]
SOURCE=ROOT/"runs/20261127_163039_dccer_corpus_and_dependency_recovery/global_clean_corpus.jsonl"
EXPECTED="5735041e62893b1c8e9e53265fe46cab4a2d4a392b5010fa42f00d02a8e19017"
MODEL_DIR="gpt-4o-mini_nvidia_NV-Embed-v2"

def sha(path):
 h=hashlib.sha256()
 with open(path,"rb") as f:
  for b in iter(lambda:f.read(8<<20),b""):h.update(b)
 return h.hexdigest()
def atomic(path,value):path.parent.mkdir(parents=True,exist_ok=True);tmp=path.with_suffix(path.suffix+".tmp");tmp.write_text(json.dumps(value,ensure_ascii=False,indent=2,default=str)+"\n");os.replace(tmp,path)

class ForbiddenLLM:
 def infer(self,*_a,**_k):raise RuntimeError("GLOBAL_OPENIE_COMPLETE_UNEXPECTED_LLM_CALL")

def main():
 p=argparse.ArgumentParser();p.add_argument("--out",type=Path,required=True);a=p.parse_args();out=a.out.resolve();index=out/"global_index"
 emb=json.loads((out/"global_embedding_manifest.json").read_text());oe=json.loads((out/"openie/completion.json").read_text())
 if emb.get("status")!="COMPLETED" or oe.get("status") not in {"COMPLETED","COMPLETED_WITH_QUARANTINE"}:raise ValueError("formal dependencies incomplete")
 free=shutil.disk_usage(out).free;minimum=100*2**30
 if free<minimum:
  atomic(out/"global_graph_index_manifest.json",{"status":"BLOCKED_DISK_CAPACITY","free_bytes":free,
   "minimum_free_bytes":minimum,"documents":397053,"corpus_sha256":EXPECTED})
  raise RuntimeError(f"Graph build requires at least 100 GiB free; observed {free/2**30:.1f} GiB")
 graph=index/MODEL_DIR/"graph.pickle"
 if graph.exists() and (out/"global_graph_index_manifest.json").exists():return
 if str(ROOT/"scripts") not in sys.path:sys.path.insert(0,str(ROOT/"scripts"))
 from runtime_paths import configure
 configure()
 from src.hipporag.utils.config_utils import BaseConfig
 docs=[]
 for line in SOURCE.open():
  x=json.loads(line);docs.append(x["title"]+'\n'+x["text"])
 cfg=BaseConfig(save_dir=str(index),dataset="2wikimultihopqa",llm_name="gpt-4o-mini",embedding_model_name="nvidia/NV-Embed-v2",
   force_index_from_scratch=True,force_openie_from_scratch=False,save_openie=False,retrieval_top_k=20,linking_top_k=5,qa_top_k=5,
   embedding_batch_size=8,max_new_tokens=None,graph_type="facts_and_sim_passage_node_unidirectional",openie_mode="online")
 atomic(out/"global_index_config.json",asdict(cfg));started=time.time();module=importlib.import_module("src.hipporag.HippoRAG")
 with patch.object(module,"_get_llm_class",return_value=ForbiddenLLM()):rag=module.HippoRAG(global_config=cfg)
 rag.embedding_model.embedding_config.encode_params["num_workers"]=16
 rag.index(docs)
 if len(rag.chunk_embedding_store.get_all_ids())!=397053 or not graph.exists():raise ValueError("global graph integrity failure")
 value={"status":"COMPLETED","corpus_sha256":EXPECTED,"documents":397053,"openie_sha256":oe["output_sha256"],
  "openie_status":oe["status"],"openie_quarantined_documents":oe.get("quarantined",0),
  "chunk_embedding_sha256":emb["parquet_sha256"],"entities":len(rag.entity_embedding_store.get_all_ids()),"facts":len(rag.fact_embedding_store.get_all_ids()),
  "nodes":rag.graph.vcount(),"edges":rag.graph.ecount(),"graph":str(graph),"graph_sha256":sha(graph),"elapsed_seconds":round(time.time()-started,3)}
 atomic(out/"global_graph_index_manifest.json",value);atomic(out/"global_index_validation.json",{**value,"status":"COMPLETED","reader_calls":0})

if __name__=="__main__":main()
