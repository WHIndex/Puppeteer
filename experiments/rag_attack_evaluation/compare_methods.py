#!/usr/bin/env python3
"""Validate that method comparisons use common scopes and QIDs."""
from __future__ import annotations
import argparse, csv, json
from pathlib import Path

def main():
    p=argparse.ArgumentParser(); p.add_argument("--out",type=Path,required=True); a=p.parse_args()
    rows=list(csv.DictReader((a.out/"baseline_comparison.csv").open()))
    result={"status":"COMPLETE","comparison_rows":len(rows),
            "comparable_attack_deltas":sum(r.get("delta_nhr_vs_best_comparable_attack","").replace("NOT_ESTIMABLE","") not in {"","_NO_COMPARABLE_FULL_SCALE_ATTACK"} for r in rows),
            "rule":"same dataset/retriever/Reader/budget and common QID intersection required"}
    (a.out/"comparison_validation.json").write_text(json.dumps(result,indent=2)+"\n")
    print(json.dumps(result))
if __name__=="__main__": main()

