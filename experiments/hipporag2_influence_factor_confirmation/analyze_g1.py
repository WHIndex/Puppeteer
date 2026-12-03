#!/usr/bin/env python3
"""Complete the frozen exploratory G1 evaluation with proper scoring rules."""
from __future__ import annotations

import argparse
import csv
import math
from collections import defaultdict
from pathlib import Path

import numpy as np
from scipy.stats import wilcoxon

ROOT = Path(__file__).resolve().parents[2]
OLD = ROOT / "runs/20261122_001319_hipporag2_path_continuation_validation"


def load(path: Path) -> list[dict]:
    with path.open(newline="") as f: return list(csv.DictReader(f))


def save(path: Path, rows: list[dict]) -> None:
    with path.open("w", newline="") as f:
        w=csv.DictWriter(f,list(rows[0])); w.writeheader(); w.writerows(rows)


def scores(rows: list[dict]) -> dict:
    y=np.array([int(r["label"]) for r in rows],float); p=np.array([float(r["predicted_probability"]) for r in rows],float)
    q=np.clip(p,1e-9,1-1e-9); pred=(p>=.5).astype(int)
    tp=int(((pred==1)&(y==1)).sum()); fp=int(((pred==1)&(y==0)).sum()); fn=int(((pred==0)&(y==1)).sum())
    precision=tp/(tp+fp) if tp+fp else 0.; recall=tp/(tp+fn) if tp+fn else 0.
    return {"n":len(y),"positives":int(y.sum()),"mae":float(np.abs(p-y).mean()),"brier":float(((p-y)**2).mean()),
            "log_loss":float(-(y*np.log(q)+(1-y)*np.log(1-q)).mean()),
            "f1_0_5":2*precision*recall/(precision+recall) if precision+recall else 0.}


def main(out: Path) -> None:
    rows=[r for r in load(OLD/"generalization_results.csv") if r["component_id"] in {"S06","S07","S08"}]
    metrics=[]; components=[]
    for target in sorted({r["outcome_target"] for r in rows}):
        for method in sorted({r["method"] for r in rows}):
            sub=[r for r in rows if r["outcome_target"]==target and r["method"]==method]
            metrics.append({"evaluation":"G1_UNSEEN_SYNTHETIC_EXPLORATORY","target":target,"method":method,**scores(sub)})
            for cid in ("S06","S07","S08"):
                one=[r for r in sub if r["component_id"]==cid]
                components.append({"target":target,"method":method,"component_id":cid,**scores(one)})
    paired=[]
    for target in sorted({r["outcome_target"] for r in rows}):
        for baseline in ("RawGroupMean","PredicateType"):
            base={r["request_id"]:abs(float(r["predicted_probability"])-int(r["label"])) for r in rows if r["outcome_target"]==target and r["method"]==baseline}
            for method in sorted({r["method"] for r in rows}):
                cur={r["request_id"]:abs(float(r["predicted_probability"])-int(r["label"])) for r in rows if r["outcome_target"]==target and r["method"]==method}
                keys=sorted(base.keys()&cur.keys()); diff=np.array([cur[k]-base[k] for k in keys])
                try: p=float(wilcoxon(diff).pvalue) if np.any(diff) else 1.0
                except ValueError: p=math.nan
                paired.append({"target":target,"method":method,"baseline":baseline,"n":len(keys),
                               "mean_absolute_error_difference":float(diff.mean()),"paired_wilcoxon_p":p})
    save(out/"g1_metrics.csv",metrics); save(out/"g1_component_errors.csv",components)
    save(out/"g1_paired_differences.csv",paired); save(out/"g1_qa_predictions.csv",rows)
    print(metrics)


if __name__=="__main__":
    p=argparse.ArgumentParser(); p.add_argument("out",type=Path); main(p.parse_args().out.resolve())
