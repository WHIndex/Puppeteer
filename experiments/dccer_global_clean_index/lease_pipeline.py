#!/usr/bin/env python3
from __future__ import annotations
import argparse,subprocess,sys,time
from pathlib import Path
from .lease_openie import initialize

def main():
 p=argparse.ArgumentParser();p.add_argument("--out",type=Path,required=True);p.add_argument("--workers",type=int,required=True);p.add_argument("--pool",required=True);a=p.parse_args();out=a.out.resolve()
 initialize(out);procs=[]
 for i in range(a.workers):
  log=(out/"logs"/f"lease-{a.pool}-{i:03d}.log").open("a")
  procs.append(subprocess.Popen([sys.executable,"-B","-m","experiments.dccer_global_clean_index.lease_openie","--out",str(out),"--phase","worker","--worker-id",f"{a.pool}-{i:03d}"],stdout=log,stderr=subprocess.STDOUT))
 try:
  while procs:
   alive=[]
   for proc in procs:
    rc=proc.poll()
    if rc is None:alive.append(proc)
    elif rc:raise RuntimeError(f"lease worker exited {rc}")
   procs=alive;time.sleep(10)
 finally:
  for proc in procs:proc.terminate()

if __name__=="__main__":main()
