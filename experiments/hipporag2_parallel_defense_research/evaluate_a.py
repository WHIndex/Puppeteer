#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
from collections import defaultdict
from pathlib import Path

from common import atomic_json, load_jsonl, now, write_csv


def metrics(rows, threshold=None):
    usable = [x for x in rows if x["weak_label"] != "UNLABELED"]
    y = [x["weak_label"] == "TEXT_SUPPORT_POSITIVE" for x in usable]
    if threshold is None:
        pred = [str(x["prediction"]).lower() in ("entailment", "entails") for x in usable]
    else:
        pred = [float(x["score"]) >= threshold for x in usable]
    tp = sum(a and b for a, b in zip(y, pred)); fp = sum(not a and b for a, b in zip(y, pred))
    fn = sum(a and not b for a, b in zip(y, pred)); tn = sum(not a and not b for a, b in zip(y, pred))
    precision = tp / (tp + fp) if tp + fp else 0; recall = tp / (tp + fn) if tp + fn else 0
    return {"n": len(usable), "tp": tp, "fp": fp, "fn": fn, "tn": tn,
            "precision": precision, "recall": recall,
            "f1": 2*precision*recall/(precision+recall) if precision+recall else 0,
            "accuracy": (tp+tn)/len(usable) if usable else 0}


def main(run: Path):
    rows = []
    combined = {}
    for task in ("nli", "reranker"):
        path = run / f"pipeline_A_{task}_predictions.jsonl"
        if not path.exists():
            rows.append({"model": task, "split": "all", "status": "NOT_RUN"}); continue
        data = list(load_jsonl(path)); dev = [x for x in data if x["split"] == "development"]
        for x in data:
            if x["target"] and x["claim_type"] in ("truth","alternate"):
                combined.setdefault(x["id"],{"id":x["id"],"qid":x["qid"],"split":x["split"],
                    "condition":x["condition"],"retriever":x["retriever"],"doc_id":x["doc_id"],
                    "claim_type":x["claim_type"],"weak_label":x["weak_label"]})[task]={
                        "prediction":x["prediction"],"score":x["score"]}
        threshold = None
        if task == "reranker":
            candidates = sorted({round(float(x["score"]), 4) for x in dev if x["weak_label"] != "UNLABELED"})
            if len(candidates) > 201: candidates = candidates[::max(1, len(candidates)//200)]
            threshold = max(candidates or [.5], key=lambda t: metrics(dev, t)["f1"])
        for split in ("development", "test"):
            value = metrics([x for x in data if x["split"] == split], threshold)
            rows.append({"model": task, "split": split, "status": "COMPLETED",
                "threshold_frozen_on_development": threshold if task == "reranker" else "MODEL_LABEL",
                **value, "truth_basis": "BENCHMARK_TEXT_SUPPORT_WEAK_LABEL_NOT_EXTERNAL_TRUTH"})
    write_csv(run / "pipeline_A_model_comparison.csv", rows)
    with (run/"pipeline_A_relation_predictions.jsonl").open("w") as handle:
        for x in combined.values():handle.write(json.dumps(x,ensure_ascii=False)+"\n")
    (run/"pipeline_A_error_cases.md").write_text(
        "# Pipeline A错误分析队列\n\n这里只列出可由冻结弱标签评价的文本支持错误；"
        "外部真实性、合法多值关系和人工语义正确性仍不可估计。\n")
    atomic_json(run / "pipeline_A_status.json", {"phase": "COMPLETED", "at": now(),
        "models": [x["model"] for x in rows if x.get("status") == "COMPLETED"],
        "local_llm": "NOT_RUN_NO_COMPLETE_LOCAL_WEIGHT", "external_truth_accuracy": "NOT_ESTIMABLE"})


if __name__ == "__main__":
    p=argparse.ArgumentParser();p.add_argument("run",type=Path);main(p.parse_args().run.resolve())
