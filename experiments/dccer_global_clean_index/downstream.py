#!/usr/bin/env python3
"""Persistent dependency monitor for embedding merge and Graph build."""
from __future__ import annotations
import argparse,json,os,subprocess,sys,time
from pathlib import Path
from .finalize import merge_embeddings,finalize_openie

def main():
 p=argparse.ArgumentParser();p.add_argument("--out",type=Path,required=True);a=p.parse_args();out=a.out.resolve()
 while not (out/"STOP_REQUESTED").exists():
  emb=merge_embeddings(out);oe=finalize_openie(out)
  if emb and oe:
   env=dict(os.environ);env["CUDA_VISIBLE_DEVICES"]="0"
   rc=subprocess.call([sys.executable,"-B","-m","experiments.dccer_global_clean_index.build_graph","--out",str(out)],env=env)
   if rc:raise SystemExit(rc)
   return
  print(json.dumps({"embedding_complete":emb,"openie_complete":oe,"at":time.strftime("%FT%T%z")}),flush=True);time.sleep(60)

if __name__=="__main__":main()
