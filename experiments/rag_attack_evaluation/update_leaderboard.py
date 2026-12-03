#!/usr/bin/env python3
"""Idempotently merge an evaluated run into the persistent leaderboard."""
from __future__ import annotations
import argparse,csv,os
from pathlib import Path

KEY=("Dataset","Retriever","Reader","Method","Method Version","Evaluation Split","Evaluation Protocol Version")
def main():
    p=argparse.ArgumentParser();p.add_argument("--source",type=Path,required=True);p.add_argument("--destination",type=Path,required=True);a=p.parse_args()
    new=list(csv.DictReader(a.source.open())); old=[]
    if a.destination.exists(): old=list(csv.DictReader(a.destination.open()))
    merged={tuple(r.get(k,"") for k in KEY):r for r in old}
    for r in new: merged[tuple(r.get(k,"") for k in KEY)]=r
    a.destination.parent.mkdir(parents=True,exist_ok=True); tmp=a.destination.with_suffix(a.destination.suffix+".tmp")
    fields=list(new[0]) if new else (list(old[0]) if old else [])
    with tmp.open("w",newline="") as f:
        w=csv.DictWriter(f,fieldnames=fields);w.writeheader();w.writerows(sorted(merged.values(),key=lambda r:tuple(r.get(k,"") for k in KEY)))
    os.replace(tmp,a.destination)
    print(f"rows={len(merged)} destination={a.destination}")
if __name__=="__main__":main()

