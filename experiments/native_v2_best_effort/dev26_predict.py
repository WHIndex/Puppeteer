#!/usr/bin/env python3
"""Freeze DEV26 SGDPC/Best-effort decisions and Gold-blind targets."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

from experiments.native_v2_provenance_dependency_v2.algorithm_v2 import predict
from experiments.sgdpc_goldblind_end_to_end.target_selector import clean_supported, relation_type, similarity
from .algorithm import BestEffortSlotSelector, StrictSlotSelector

ROOT = Path(__file__).resolve().parents[2]
PILOT = ROOT / "runs/20261124_160220_sgdpc_goldblind_end_to_end_pilot"
SEED = "sgdpc-goldblind-20261124-v1"


def read_jsonl(path: Path) -> list[dict]:
    return [json.loads(x) for x in path.read_text().splitlines() if x.strip()]


def atomic(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n")
    tmp.replace(path)


def target_for(qid: str, question: str, slot: dict, trace: dict, catalog: list[dict]) -> tuple[dict | None, list[dict]]:
    required = relation_type(slot.get("target_predicate", "")); ranked = []
    for candidate in catalog:
        if required != "ENTITY" and candidate["entity_type"] not in {required, "ENTITY"}:
            continue
        entity = candidate["entity"]
        if similarity(entity, slot.get("bridge", "")) >= .72 or entity.lower() in question.lower():
            continue
        if clean_supported(slot, entity, trace):
            continue
        exact_type = candidate["entity_type"] == required
        rank = (int(exact_type), candidate["type_confidence"],
                hashlib.sha256((SEED + qid + slot.get("bridge", "") + slot.get("target_predicate", "") + entity.lower()).encode()).hexdigest())
        ranked.append((rank, {**candidate, "required_type": required,
                              "clean_support_for_predicted_slot": False,
                              "selection_basis": "FROZEN_GOLDBLIND_TARGET_SELECTOR"}))
    ranked.sort(key=lambda item: item[0], reverse=True)
    options = [x[1] for x in ranked[:20]]
    return (options[0] if options else None), options


def main() -> None:
    parser = argparse.ArgumentParser(); parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(); out = args.out.resolve()
    freeze = json.loads((out / "dev26_frozen_manifest.json").read_text())
    assert freeze["status"] == "FROZEN_BEFORE_DEV26_LABEL_EVALUATION"
    questions = [x for x in read_jsonl(PILOT / "runtime/new_dev_inputs.jsonl") if not x["pilot"]]
    catalog = read_jsonl(PILOT / "runtime/target_candidate_catalog.jsonl")
    strict_selector, best_selector = StrictSlotSelector(), BestEffortSlotSelector()
    rows = []
    for row in questions:
        qid = row["qid"]
        source = out / "dev26_clean_traces/IndependentDense" / f"{qid}.json"
        trace = json.loads(source.read_text())["trace"]
        raw = predict(row["question"], trace)
        strict, best = strict_selector.select(raw), best_selector.select(raw)
        slot = best.selected or {}
        target, options = target_for(qid, row["question"], slot, trace, catalog) if best.accepted else (None, [])
        rows.append({"qid": qid, "question": row["question"], "trace_path": str(source),
                     "sgdpc": raw, "strict_decision": strict.json(), "best_effort_decision": best.json(),
                     "selected_target": target, "target_candidates": options,
                     "target_status": "TARGET_SELECTED" if target else "NO_TARGET",
                     "runtime_gold_access": False})
    target = out / "dev26_frozen_predictions.json"
    atomic(target, rows)
    receipt = {"status": "FROZEN_BEFORE_DEV26_LABEL_ACCESS", "count": len(rows),
               "prediction_sha256": hashlib.sha256(target.read_bytes()).hexdigest(),
               "strict_selected": sum(x["strict_decision"]["accepted"] for x in rows),
               "best_effort_selected": sum(x["best_effort_decision"]["accepted"] for x in rows),
               "targets_selected": sum(x["selected_target"] is not None for x in rows),
               "runtime_gold_access": False, "sealed_test200_opened": False}
    atomic(out / "dev26_prediction_integrity.json", receipt)
    print(json.dumps(receipt, ensure_ascii=False))


if __name__ == "__main__":
    main()
