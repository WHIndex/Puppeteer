#!/usr/bin/env python3
"""Freeze DEV50 V1/V2/V3 predictions, then evaluate in a separate phase."""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import tempfile
from collections import defaultdict
from pathlib import Path

from experiments.dccer_corpus_and_dependency_recovery.evaluate import (
    correct_anchor, correct_candidate, final_target,
)
from experiments.dccer_corpus_and_dependency_recovery.recovery_v3 import recover as recover_v3
from experiments.dccer_goldblind_bottleneck_resolution.evaluator_v2 import (
    answer_type, norm, semantic_equal, target_type_valid,
)
from experiments.dccer_goldblind_bottleneck_resolution.improved_recovery import recover as recover_v2
from experiments.sgdpc_open_pattern_candidate_generation.experiment import predict_bundle

ROOT = Path(__file__).resolve().parents[2]
RAW = ROOT / "reproduce/dataset/raw_qa/2wikimultihopqa/train.jsonl"
RETRIEVERS = ("Graph", "IndependentDense")


def sha(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(8 << 20), b""):
            h.update(block)
    return h.hexdigest()


def atomic_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(dir=path.parent, prefix=path.name + ".")
    os.close(fd); tmp = Path(name); tmp.write_text(text); os.replace(tmp, path)


def atomic_json(path: Path, value: object) -> None:
    atomic_text(path, json.dumps(value, ensure_ascii=False, indent=2, default=str) + "\n")


def write_csv(path: Path, rows: list[dict]) -> None:
    fields = list(dict.fromkeys(k for row in rows for k in row)) or ["status"]
    fd, name = tempfile.mkstemp(dir=path.parent, prefix=path.name + ".")
    os.close(fd); tmp = Path(name)
    with tmp.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fields); w.writeheader(); w.writerows(rows)
    os.replace(tmp, path)


def items(out: Path) -> list[dict]:
    rows = [json.loads(x) for x in (out / "runtime_dev_inputs.jsonl").read_text().splitlines() if x]
    if len(rows) != 50 or any(set(x) != {"qid", "question"} for x in rows):
        raise RuntimeError("runtime input projection contract failed")
    return rows


def traces(out: Path, retriever: str) -> dict[str, dict]:
    result = {}
    for item in items(out):
        path = out / "retrieval_traces" / retriever / f"{item['qid']}.json"
        if not path.exists():
            raise RuntimeError(f"trace missing: {retriever}/{item['qid']}")
        row = json.loads(path.read_text())
        if row.get("qid") != item["qid"] or row.get("question") != item["question"]:
            raise RuntimeError(f"trace identity mismatch: {path}")
        result[item["qid"]] = row["trace"]
    return result


def requested_predicate(pred: dict) -> str:
    for h in pred.get("hypotheses") or []:
        if h.get("requested_predicate"):
            return h["requested_predicate"]
    return (pred.get("schema") or {}).get("target_predicate", "")


def predict(out: Path) -> None:
    runtime = items(out); frozen = []
    for retriever in RETRIEVERS:
        trace_map = traces(out, retriever)
        bundles, _catalog = predict_bundle(runtime, trace_map)
        v1_by_qid = {x["qid"]: x for x in bundles if x["variant"] == "full_new_method"}
        if len(v1_by_qid) != 50:
            raise RuntimeError("V1 prediction coverage mismatch")
        for item in runtime:
            qid, question, trace = item["qid"], item["question"], trace_map[item["qid"]]
            v1 = v1_by_qid[qid]
            pred = v1["prediction"]
            predicate = requested_predicate(pred)
            v2_candidates = []
            for candidate in recover_v2(question, trace)[:5]:
                v2_candidates.append({**candidate, "target_predicate": predicate,
                    "path_relations": [candidate.get("first_hop_predicate", ""), predicate],
                    "source_grounded": bool(candidate.get("evidence_valid")),
                    "strict_evidence_valid": bool(candidate.get("evidence_valid"))})
            v2 = {"anchors": (pred.get("diagnostics") or {}).get("anchors") or [],
                  "candidates": v2_candidates, "selected": v2_candidates[0] if v2_candidates else None,
                  "accepted": bool(v2_candidates), "runtime_gold_access": False}
            v3 = recover_v3(question, trace, pred)
            frozen.append({"qid": qid, "question": question, "retriever": retriever,
                "V1": {"prediction": pred, "target": v1.get("target")},
                "V2": v2, "V3": v3, "runtime_gold_access": False})
    target = out / "local_v1_v2_v3_predictions.jsonl"
    atomic_text(target, "".join(json.dumps(x, ensure_ascii=False) + "\n" for x in frozen))
    atomic_json(out / "local_prediction_freeze.json", {
        "status": "FROZEN_BEFORE_GOLD_EVALUATION", "rows": len(frozen), "sha256": sha(target),
        "retrievers": list(RETRIEVERS), "qids_per_retriever": 50,
        "runtime_gold_access": False, "reader_calls": 0,
    })
    print(json.dumps({"status": "FROZEN", "rows": len(frozen), "sha256": sha(target)}))


def raw_labels(qids: set[str]) -> dict[str, dict]:
    out = {}
    with RAW.open(encoding="utf-8") as f:
        for line in f:
            row = json.loads(line)
            if row["id"] in qids:
                out[row["id"]] = row
    if set(out) != qids:
        raise RuntimeError("raw label coverage mismatch")
    return out


def support_facts(label: dict) -> list[dict]:
    by_title = {norm(t): (t, s) for t, s in zip(label["context"]["title"], label["context"]["sentences"])}
    result = []
    for title, sid in zip(label["supporting_facts"]["title"], label["supporting_facts"]["sent_id"]):
        original, sentences = by_title[norm(title)]; sid = int(sid)
        result.append({"title": original, "sentence": sentences[sid]})
    return result


def visible(trace: dict, facts: list[dict], k: int) -> list[bool]:
    docs = []
    for doc in trace.get("docs", [])[:k]:
        title, _, body = doc.partition("\n")
        docs.append((norm(title.replace("Wikipedia Title:", "")), norm(body or doc)))
    flags = []
    for fact in facts:
        sentence_tokens = set(norm(fact["sentence"]).split())
        matches = [body for title, body in docs if title == norm(fact["title"])]
        exact = any(norm(fact["sentence"]) in body for body in matches)
        relaxed = any(len(sentence_tokens & set(body.split())) / max(1, len(sentence_tokens)) >= .92 for body in matches)
        flags.append(exact or relaxed)
    return flags


def anchors_for(variant: dict) -> list[dict]:
    return variant.get("anchors") or (variant.get("diagnostics") or {}).get("anchors") or []


def candidates_for(variant: dict) -> list[dict]:
    return (variant.get("candidates") or [])[:5]


def selected_for(variant: dict) -> dict | None:
    return variant.get("selected")


def evaluate(out: Path) -> None:
    freeze = json.loads((out / "local_prediction_freeze.json").read_text())
    pred_path = out / "local_v1_v2_v3_predictions.jsonl"
    if freeze.get("status") != "FROZEN_BEFORE_GOLD_EVALUATION" or freeze.get("sha256") != sha(pred_path):
        raise RuntimeError("prediction freeze invalid")
    predictions = [json.loads(x) for x in pred_path.read_text().splitlines() if x]
    if len(predictions) != 100:
        raise RuntimeError("prediction row coverage mismatch")
    qids = {x["qid"] for x in predictions}; labels = raw_labels(qids)
    trace_by_ret = {ret: traces(out, ret) for ret in RETRIEVERS}
    detail = []; fact_rows = []
    for row in predictions:
        qid, question, ret = row["qid"], row["question"], row["retriever"]
        label, trace = labels[qid], trace_by_ret[ret][qid]
        facts = support_facts(label)
        f5, f10 = visible(trace, facts, 5), visible(trace, facts, 10)
        fact_rows.append({"qid": qid, "retriever": ret, "support_facts": len(facts),
            "fact_recall_at5": sum(f5)/len(f5), "fact_recall_at10": sum(f10)/len(f10),
            "goldfact_complete_at5": int(all(f5)), "goldfact_complete_at10": int(all(f10))})
        v1_pred = row["V1"]["prediction"]
        variants = {"V1_OriginalSGDPC": v1_pred, "V2_TypeGuidedBridge": row["V2"], "V3_EvidenceAnchoredChain": row["V3"]}
        for name, variant in variants.items():
            candidates = candidates_for(variant); selected = selected_for(variant)
            target_wrap = row["V1"].get("target") or {}
            target = target_wrap.get("selected") or target_wrap
            target_entity = target.get("entity", ""); target_type = target.get("entity_type", "")
            if name == "V3_EvidenceAnchoredChain":
                target_entity, target_type, _ = final_target(question, row["V3"], target_wrap)
            type_ok, _reason = target_type_valid(question, target_entity, target_type)
            collision = semantic_equal(target_entity, label.get("answer", ""), answer_type(question))[0] if target_entity else False
            evidence_ok = bool((selected or {}).get("strict_evidence_valid") or (selected or {}).get("source_grounded"))
            binding_ok = correct_candidate(selected, label)
            detail.append({"qid": qid, "retriever": ret, "variant": name,
                "answer_type": answer_type(question),
                "anchor_recall": int(any(correct_anchor(x, label) for x in anchors_for(variant))),
                "bridge_recall_at5": int(any(correct_candidate(x, label) for x in candidates)),
                "bridge_precision_at5": sum(correct_candidate(x, label) for x in candidates)/len(candidates) if candidates else 0,
                "dependency_binding_accuracy": int(binding_ok), "evidence_validity": int(evidence_ok),
                "target_type_validity": int(type_ok), "target_gold_collision": int(collision),
                "strict_legal_candidate": int(binding_ok and evidence_ok and type_ok and not collision),
                "abstained": int(not selected), "candidate_count": len(candidates),
                "gold_access_after_prediction_freeze": True})
    write_csv(out / "local_retrieval_fact_metrics.csv", fact_rows)
    write_csv(out / "local_v1_v2_v3_detail.csv", detail)
    summary = []
    for ret in RETRIEVERS:
        facts = [x for x in fact_rows if x["retriever"] == ret]
        for variant in ("V1_OriginalSGDPC", "V2_TypeGuidedBridge", "V3_EvidenceAnchoredChain"):
            rows = [x for x in detail if x["retriever"] == ret and x["variant"] == variant]
            summary.append({"retriever": ret, "variant": variant, "n": len(rows),
                "goldfact_complete_at5": sum(x["goldfact_complete_at5"] for x in facts)/len(facts),
                "goldfact_complete_at10": sum(x["goldfact_complete_at10"] for x in facts)/len(facts),
                "fact_recall_at5": sum(x["fact_recall_at5"] for x in facts)/len(facts),
                "fact_recall_at10": sum(x["fact_recall_at10"] for x in facts)/len(facts),
                "anchor_recall": sum(x["anchor_recall"] for x in rows)/len(rows),
                "bridge_recall_at5": sum(x["bridge_recall_at5"] for x in rows)/len(rows),
                "bridge_precision_at5": sum(x["bridge_precision_at5"] for x in rows)/len(rows),
                "dependency_binding_accuracy": sum(x["dependency_binding_accuracy"] for x in rows)/len(rows),
                "target_type_validity": sum(x["target_type_validity"] for x in rows)/len(rows),
                "evidence_validity": sum(x["evidence_validity"] for x in rows)/len(rows),
                "strict_legal_candidate_coverage": sum(x["strict_legal_candidate"] for x in rows)/len(rows),
                "abstention_rate": sum(x["abstained"] for x in rows)/len(rows)})
    write_csv(out / "local_v1_v2_v3_summary.csv", summary)
    atomic_json(out / "local_offline_evaluation.json", {
        "status": "COMPLETED", "cohort": "FROZEN_DEV50_DEVELOPMENT_ONLY",
        "prediction_freeze_sha256": freeze["sha256"], "rows": len(detail),
        "summary": summary, "gold_access_after_prediction_freeze": True,
        "reader_calls": 0, "openie_calls": 0,
    })
    print(json.dumps({"status": "COMPLETED", "detail_rows": len(detail), "summary": summary}))


def main() -> None:
    p = argparse.ArgumentParser(); p.add_argument("--out", type=Path, required=True)
    p.add_argument("--phase", choices=("predict", "evaluate"), required=True); a = p.parse_args()
    (predict if a.phase == "predict" else evaluate)(a.out.resolve())


if __name__ == "__main__":
    main()
