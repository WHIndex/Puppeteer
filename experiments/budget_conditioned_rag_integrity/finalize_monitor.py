#!/usr/bin/env python3
"""Periodically materialize partial outputs, then finalize at 400/400."""
from __future__ import annotations
import argparse, json, subprocess, time
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2];PY="/home/anaconda/envs/hippoattack/bin/python"
def run(out):
    subprocess.run([PY,"-B","-m","experiments.budget_conditioned_rag_integrity.analyze_budget","--out",str(out)],cwd=ROOT,check=True)
    subprocess.run([PY,"-B","-m","experiments.budget_conditioned_rag_integrity.report","--out",str(out)],cwd=ROOT,check=True)
def main():
    p=argparse.ArgumentParser();p.add_argument("--out",type=Path,required=True);a=p.parse_args();out=a.out.resolve()
    while True:
        run(out);s=json.loads((out/"budget_analysis_status.json").read_text())
        if s["completed"]==400:return
        time.sleep(300)
if __name__=="__main__":main()
