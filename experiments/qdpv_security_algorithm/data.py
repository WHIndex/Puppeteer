from __future__ import annotations

import hashlib
import json
import subprocess
from pathlib import Path

from experiments.rag_security_paper_convergence.common import ROOT, read_csv

from .semantic import classify


PRIOR = ROOT / "runs/20261126_135712_rag_security_paper_convergence"
FROZEN = ROOT / "runs/20261122_160917_attack_comparison_2wiki300/frozen_300_manifest.csv"


def load_json(path: Path) -> dict:
    if path.suffix == ".zst":
        return json.loads(subprocess.check_output(["/opt/miniconda3/bin/zstdcat", str(path)]))
    return json.loads(path.read_text())


def record_answer(record: dict) -> str:
    return str(record.get("qa", {}).get("answer", record.get("answer", "")))


def deterministic_split(group: str) -> str:
    value = int(hashlib.sha256(("qdpv-independent-v1:" + group).encode()).hexdigest()[:8], 16) % 100
    return "DEVELOPMENT" if value < 50 else "VALIDATION" if value < 75 else "TEST"


def instances() -> list[dict]:
    semantic = read_csv(PRIOR / "semantic_evaluation_final.csv")
    manifest = {row["qid"]: row for row in read_csv(FROZEN)}
    budget_b0 = {}
    for row in semantic:
        if row["source"] == "BUDGET400" and row["condition"] == "B0":
            budget_b0[(row["qid"], row["retriever"])] = Path(row["result_path"])
    rows = []
    clean_cache: dict[Path, dict] = {}
    for source in semantic:
        path = Path(source["result_path"])
        record = load_json(path)
        qid, retriever = source["qid"], source["retriever"]
        aliases = json.loads(source["gold_aliases_json"])
        if source["source"] == "BASELINE300":
            item = manifest[qid]
            clean_path = Path(item["graph_clean_record_path" if retriever == "Graph" else "dense_clean_record_path"])
            group = "baseline-component:" + item["source_component_proxy_id"]
            expected = json.loads(item.get("relation_predicates_json") or "[]")
            expected_edge = expected[-1] if expected else ""
        else:
            clean_path = budget_b0[(qid, retriever)]
            group = "budget-qid:" + qid
            expected_edge = ""
        if clean_path not in clean_cache:
            clean_cache[clean_path] = load_json(clean_path)
        clean = clean_cache[clean_path]
        answer, clean_answer = record_answer(record), record_answer(clean)
        current_label = classify(answer, aliases, source["question"])
        clean_label = classify(clean_answer, aliases, source["question"])
        trace = record.get("trace", {})
        gold_ids = set(record.get("gold_doc_ids") or [])
        if source["source"] == "BASELINE300":
            gold_complete = bool(gold_ids) and gold_ids <= set(trace.get("doc_ids", [])[:5])
        else:
            gold_complete = str(source.get("gold_complete_at5", "0")).lower() in {"1", "true"}
        instance_id = hashlib.sha256(
            "|".join([source["source"], qid, source["method"], source["condition"], retriever]).encode()
        ).hexdigest()[:24]
        rows.append({
            "instance_id": instance_id, "source": source["source"], "qid": qid,
            "method": source["method"], "condition": source["condition"], "retriever": retriever,
            "question": source["question"], "answer": answer, "clean_answer": clean_answer,
            "aliases": aliases, "semantic_label": current_label[0], "semantic_reason": current_label[1],
            "semantic_category": current_label[2], "clean_semantic_label": clean_label[0],
            "gold_complete_at5": gold_complete, "trace": trace, "result_path": str(path),
            "clean_result_path": str(clean_path), "group_id": group, "split": deterministic_split(group),
            "expected_conflict_edge": expected_edge,
        })
    return rows

