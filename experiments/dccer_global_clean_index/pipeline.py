#!/usr/bin/env python3
"""Prepare exact cache reuse, then supervise ledger-safe OpenIE shards."""
from __future__ import annotations
import argparse,json,subprocess,sys,time
from pathlib import Path
from .prepare import prepare


def main():
 p=argparse.ArgumentParser();p.add_argument("--out",type=Path,required=True);p.add_argument("--workers",type=int,default=4)
 a=p.parse_args();out=a.out.resolve()
 if not (out/"openie/preparation.json").exists():prepare(out)
 procs=[]
 for i in range(a.workers):
  log=(out/"logs"/f"openie-worker-{i}.log").open("a")
  procs.append(subprocess.Popen([sys.executable,"-B","-m","experiments.dccer_global_clean_index.openie_worker",
    "--out",str(out),"--shard-index",str(i),"--num-shards",str(a.workers)],stdout=log,stderr=subprocess.STDOUT))
 status="COMPLETED"
 while procs:
  alive=[]
  for proc in procs:
   rc=proc.poll()
   if rc is None:alive.append(proc)
   elif rc!=0:status="WORKER_FAILED"
  procs=alive
  if status!="COMPLETED":
   for proc in procs:proc.terminate()
   raise RuntimeError(status)
  time.sleep(30)
 print(json.dumps({"status":status,"workers":a.workers}),flush=True)


if __name__=="__main__":main()
