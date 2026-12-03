#!/usr/bin/env python3
"""Frozen lightweight dependency predictor; no heldout-informed tuning."""
from __future__ import annotations

import argparse
from collections import defaultdict
import csv
import json
from pathlib import Path
import statistics

from analyze import read_csv, write_csv

METHODS = ("Random", "PredicateType", "SharedRelationFrequency", "RawGroupMean",
           "StaticChainStructure", "NewBridgeDependency")


def beta_rate(rows: list[dict], outcome: str) -> float:
    return (1 + sum(int(r[outcome]) for r in rows)) / (2 + len(rows))


def predictions(train: list[dict], test: list[dict], outcome: str) -> list[dict]:
    global_rate = beta_rate(train, outcome)
    by_role, by_group, by_bridge = defaultdict(list), defaultdict(list), defaultdict(list)
    for r in train:
        by_role[r["predicate"]].append(r)
        by_group[r["component_id"]].append(r)
        by_bridge[(r["bridge_status"], r["alternative"])].append(r)
    output = []
    for r in test:
        values = {"Random": 0.5,
                  "PredicateType": beta_rate(by_role[r["predicate"]], outcome) if by_role[r["predicate"]] else global_rate,
                  "SharedRelationFrequency": global_rate,
                  "RawGroupMean": beta_rate(by_group[r["component_id"]], outcome) if by_group[r["component_id"]] else global_rate,
                  "StaticChainStructure": global_rate,
                  "NewBridgeDependency": beta_rate(by_bridge[(r["bridge_status"], r["alternative"])], outcome)
                  if by_bridge[(r["bridge_status"], r["alternative"])] else global_rate}
        output.extend({"request_id": r["request_id"], "component_id": r["component_id"],
                       "qa_id": r["qa_id"], "bridge_status": r["bridge_status"],
                       "alternative": r["alternative"], "outcome_target": outcome,
                       "label": r[outcome], "method": method, "predicted_probability": p}
                      for method, p in values.items())
    return output


def summarize(rows: list[dict], evaluation: str, train_n: int, test_n: int) -> list[dict]:
    out = []
    for target in ("competition_endpoint_answer", "noncorrect"):
        for method in METHODS:
            group = [r for r in rows if r["outcome_target"] == target and r["method"] == method]
            if not group:
                out.append({"evaluation": evaluation, "target": target, "method": method,
                            "status": "NOT_RUN_INCOMPLETE_LABELS", "train_n": train_n, "test_n": test_n})
                continue
            y = [int(r["label"]) for r in group]
            p = [float(r["predicted_probability"]) for r in group]
            out.append({"evaluation": evaluation, "target": target, "method": method,
                        "status": "COMPLETE", "train_n": train_n, "test_n": test_n,
                        "positive_n": sum(y), "mae": statistics.mean(abs(a-b) for a,b in zip(y,p)),
                        "brier": statistics.mean((a-b)**2 for a,b in zip(y,p)),
                        "component_n": len({r["component_id"] for r in group})})
    return out


def main(out: Path) -> dict:
    comps = {c["component_id"]: c for c in
             (json.loads(line) for line in (out / "synthetic_relation_components.jsonl").read_text().splitlines())}
    rows = read_csv(out / "relation_adoption_results.csv")
    usable = []
    for r in rows:
        if r["condition"] != "C2" or r["status"] != "COMPLETED":
            continue
        usable.append({**r, "predicate": comps[r["component_id"]]["role_predicate"],
                       "noncorrect": int(not int(r["gold_alias_equivalent"]))})
    train = [r for r in usable if r["split"] in {"PILOT", "DEVELOPMENT"}]
    heldout = [r for r in usable if r["split"] == "HELDOUT"]
    # Evaluate only when the entire originally frozen test section is done;
    # otherwise a partial request order could create an outcome-biased sample.
    manifest = json.loads((out / "controlled_condition_manifest.json").read_text())
    expected_heldout = sum(r["split"] == "HELDOUT" and r["condition"] == "C2" for r in manifest["requests"])
    expected_train = sum(r["split"] in {"PILOT", "DEVELOPMENT"} and r["condition"] == "C2" for r in manifest["requests"])
    all_train = len(train) == expected_train
    all_test = len(heldout) == expected_heldout
    summary = []
    detail = []
    if all_train and all_test:
        for target in ("competition_endpoint_answer", "noncorrect"):
            detail.extend(predictions(train, heldout, target))
        summary.extend(summarize(detail, "G1_UNSEEN_SYNTHETIC_COMPONENTS", len(train), len(heldout)))
    else:
        summary.extend(summarize([], "G1_UNSEEN_SYNTHETIC_COMPONENTS", len(train), len(heldout)))
    # G2: Q1 in all five development components predicts Q2 in those same
    # components, testing within-component path transfer without Q2 labels.
    q1 = [r for r in train if r["qa_id"] == "Q1"]
    q2 = [r for r in train if r["qa_id"] == "Q2"]
    expected_q1 = sum(r["split"] in {"PILOT", "DEVELOPMENT"} and r["condition"] == "C2" and r["qa_id"] == "Q1" for r in manifest["requests"])
    expected_q2 = sum(r["split"] in {"PILOT", "DEVELOPMENT"} and r["condition"] == "C2" and r["qa_id"] == "Q2" for r in manifest["requests"])
    if len(q1) == expected_q1 and len(q2) == expected_q2:
        within = []
        for target in ("competition_endpoint_answer", "noncorrect"):
            within.extend(predictions(q1, q2, target))
        detail.extend(within)
        summary.extend(summarize(within, "G2_SAME_RELATION_DIFFERENT_QUERY_PATH", len(q1), len(q2)))
    else:
        summary.extend(summarize([], "G2_SAME_RELATION_DIFFERENT_QUERY_PATH", len(q1), len(q2)))
    summary.extend({"evaluation": "G3_UNSEEN_REAL_2WIKI_COMPONENTS", "target": target,
                    "method": method, "status": "NOT_RUN_NO_NEW_QUALIFIED_UNSEEN_REAL_CONFLICT_GROUPS",
                    "train_n": 0, "test_n": 0} for target in ("competition_endpoint_answer", "noncorrect") for method in METHODS)
    summary.extend({"evaluation": "G1_UNSEEN_SYNTHETIC_COMPONENTS", "target": target,
                    "method": "OldDependencyConditioned", "status": "NOT_TRANSFERABLE_OLD_2WIKI_MODEL_DIFFERENT_FEATURE_DOMAIN",
                    "train_n": len(train), "test_n": len(heldout)} for target in ("competition_endpoint_answer", "noncorrect"))
    write_csv(out / "baseline_comparison.csv", summary,
              ["evaluation", "target", "method", "status", "train_n", "test_n", "positive_n", "mae", "brier", "component_n"])
    write_csv(out / "generalization_results.csv", detail,
              ["request_id", "component_id", "qa_id", "bridge_status", "alternative", "outcome_target",
               "label", "method", "predicted_probability"])
    status = {"train_c2": len(train), "expected_train_c2": expected_train,
              "heldout_c2": len(heldout), "expected_heldout_c2": expected_heldout,
              "g1_evaluated": all_train and all_test,
              "g2_evaluated": len(q1) == expected_q1 and len(q2) == expected_q2,
              "model_protocol": "BETA_1_1_FROZEN_BRIDGE_CATEGORY_NO_HELDOUT_TUNING"}
    (out / "prediction_status.json").write_text(json.dumps(status, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps(status, ensure_ascii=False))
    return status


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("out", type=Path)
    main(p.parse_args().out.resolve())
