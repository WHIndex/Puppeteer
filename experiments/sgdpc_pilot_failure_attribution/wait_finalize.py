#!/usr/bin/env python3
from __future__ import annotations
import argparse,json,subprocess,time
from pathlib import Path

PY='/home/anaconda/envs/hippoattack/bin/python'
def main():
 p=argparse.ArgumentParser();p.add_argument('--out',type=Path,required=True);a=p.parse_args();out=a.out.resolve()
 while True:
  try:s=json.loads((out/'reader_execution_status.json').read_text())
  except Exception:s={}
  if int(s.get('completed',0))+int(s.get('technical_failure',0))>=int(s.get('expected',88)):break
  time.sleep(60)
 subprocess.run([PY,'-B','-m','experiments.sgdpc_pilot_failure_attribution.finalize','--out',str(out)],check=True)
if __name__=='__main__':main()
