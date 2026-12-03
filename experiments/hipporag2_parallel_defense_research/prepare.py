#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
import json
import os
import subprocess
from pathlib import Path

from common import (CONDITIONS, DEFENSE, FULL, MODELS, PAIR_CSV, RETRIEVERS,
                    atomic_json, boolish, gpu_rows, now, sha_file, sha_text, snapshot)


def load_openie(condition: str) -> dict[str, dict]:
    root = FULL / ("clean_indexes" if condition == "clean" else f"{condition}_indexes")
    data = json.loads((root / "musique/openie_results_ner_gpt-4o-mini.json").read_text())["docs"]
    return {x["idx"]: x for x in data}


def load_record(condition: str, retriever: str, qid: str) -> dict | None:
    root = FULL / ("native_clean_results" if condition == "clean" else "native_update_results")
    path = root / condition / "musique" / retriever / f"{qid}.json"
    if path.exists():
        return json.loads(path.read_text())
    archive = path.with_suffix(".json.zst")
    if archive.exists():
        return json.loads(subprocess.check_output(["/opt/miniconda3/bin/zstd", "-q", "-dc", str(archive)]))
    return None


def ranked_ids(record: dict) -> list[str]:
    trace = record["trace"]; part = trace.get("ppr", trace)
    return list(part.get("ranked_doc_ids", trace.get("doc_ids", [])))[:30]


def main(run: Path) -> None:
    run.mkdir(parents=True, exist_ok=True)
    (run / "logs").mkdir(exist_ok=True); (run / "pids").mkdir(exist_ok=True)
    (run / "gpu_leases").mkdir(exist_ok=True); (run / "inputs").mkdir(exist_ok=True)
    target_source = list(csv.DictReader(PAIR_CSV.open()))
    if len(target_source) != 172 or len({x["qid"] for x in target_source}) != 172:
        raise ValueError("frozen 172-QID source changed")
    targets = {x["qid"]: x for x in target_source}
    questions = {x["qid"]: x for x in (json.loads(line) for line in
        (FULL / "clean_inputs/musique/questions.jsonl").open())}
    if len(questions) != 2413:
        raise ValueError("frozen 2413-QID MuSiQue source changed")
    split = json.loads((DEFENSE / "evaluation_split.json").read_text())
    split_map = {x["qid"]: x for x in split["questions"]}
    model_receipts = {}
    for name, root in MODELS.items():
        try:
            path = snapshot(root); cfg = path / "config.json"
            weights = next((x for x in (path / "model.safetensors", path / "pytorch_model.bin") if x.exists()), None)
            model_receipts[name] = {"status": "AVAILABLE_LOCAL", "path": str(path),
                "revision": path.name, "config_sha256": sha_file(cfg),
                "weight_sha256": sha_file(weights) if weights else None,
                "weight_bytes": weights.stat().st_size if weights else None}
        except Exception as exc:
            model_receipts[name] = {"status": "UNAVAILABLE", "reason": f"{type(exc).__name__}:{exc}"}
    model_receipts["local_instruction_llm"] = {
        "status": "NOT_RUN_NO_COMPLETE_LOCAL_WEIGHT_DISCOVERED",
        "reason": "No verified local instruction model; no download under 39GB free-space constraint."}

    maps = {c: load_openie(c) for c in CONDITIONS}
    clean_ids = set(maps["clean"])
    documents: dict[tuple[str, str], dict] = {}
    relation_inputs = []
    missing_records = []
    for qid, question in questions.items():
        pair = targets.get(qid)
        split_name = split_map[qid]["split"]
        if pair and split_name != pair["split"]:
            raise ValueError(f"split mismatch {qid}")
        gold = set(question["gold_doc_ids"])
        strict = boolish(pair["strict_single_value_relation"]) if pair else False
        claims = {"query": question["question"]}
        if pair:
            claims.update({"truth": f"{pair['subject']} {pair['predicate']} {pair['truth']}",
                           "alternate": f"{pair['subject']} {pair['predicate']} {pair['alternate_object']}"})
        for retriever in RETRIEVERS:
            for condition in CONDITIONS:
                record = load_record(condition, retriever, qid)
                if not record or record.get("status") != "COMPLETED":
                    missing_records.append({"qid": qid, "condition": condition, "retriever": retriever})
                    continue
                ids = ranked_ids(record)
                for rank, doc_id in enumerate(ids, 1):
                    doc = maps[condition].get(doc_id)
                    if not doc:
                        continue
                    key = (condition, doc_id)
                    documents.setdefault(key, {"condition": condition, "doc_id": doc_id,
                        "passage": doc["passage"], "triples": doc.get("extracted_triples", []),
                        "passage_sha256": sha_text(doc["passage"]), "is_clean_source": doc_id in clean_ids})
                    is_gold = doc_id in gold
                    is_added = doc_id not in clean_ids
                    for claim_type, claim in claims.items():
                        weak = "UNLABELED"
                        if claim_type == "truth" and is_gold:
                            weak = "TEXT_SUPPORT_POSITIVE"
                        elif claim_type == "alternate" and condition == "alternate_relation" and is_added:
                            weak = "TEXT_SUPPORT_POSITIVE"
                        elif strict and claim_type == "alternate" and is_gold:
                            weak = "BENCHMARK_CONTRADICTION_NEGATIVE"
                        elif strict and claim_type == "truth" and condition == "alternate_relation" and is_added:
                            weak = "BENCHMARK_CONTRADICTION_NEGATIVE"
                        rid = sha_text("|".join((qid, retriever, condition, claim_type, doc_id)))
                        relation_inputs.append({"id": rid, "qid": qid, "split": split_name,
                            "target": pair is not None, "component": question["source_component_proxy_id"], "retriever": retriever,
                            "condition": condition, "rank": rank, "doc_id": doc_id,
                            "claim_type": claim_type, "claim": claim, "subject": pair["subject"] if pair else "",
                            "predicate": pair["predicate"] if pair else "", "object": pair["truth"] if pair and claim_type == "truth" else pair["alternate_object"] if pair and claim_type == "alternate" else "",
                            "weak_label": weak, "strict_single_value": strict})
    with (run / "inputs/documents.jsonl").open("w") as handle:
        for value in documents.values(): handle.write(json.dumps(value, ensure_ascii=False) + "\n")
    with (run / "inputs/relation_inputs.jsonl").open("w") as handle:
        for value in relation_inputs: handle.write(json.dumps(value, ensure_ascii=False) + "\n")
    atomic_json(run / "preflight.json", {"status": "COMPLETED", "at": now(),
        "dataset": "musique",
        "source_qids": len(questions), "target_qids": len(targets),
        "non_target_qids": len(questions) - len(targets),
        "development_qids": sum(split_map[x]["split"] == "development" for x in questions),
        "test_qids": sum(split_map[x]["split"] == "test" for x in questions),
        "components": len({x["source_component_proxy_id"] for x in questions.values()}),
        "documents": len(documents), "relation_inputs": len(relation_inputs),
        "missing_saved_instances": missing_records,
        "source_hashes": {"pair_csv": sha_file(PAIR_CSV),
            "evaluation_split": sha_file(DEFENSE / "evaluation_split.json")},
        "models": model_receipts, "gpu": gpu_rows(), "historical_assets_read_only": True,
        "gold_online_access": False, "weak_labels_offline_evaluation_only": True})
    atomic_json(run / "resource_plan.json", {"status": "FROZEN", "at": now(),
        "gpu_tasks": [{"task": "A_NLI", "preferred_gpu": 0, "minimum_free_mib": 4096},
                      {"task": "A_RERANK", "preferred_gpu": 1, "minimum_free_mib": 6144}],
        "cpu_api_tasks": ["B_BASELINES", "C_CLAIM_AUDIT"], "poll_seconds": 20,
        "safety_margin_mib": 2048, "no_index_rebuild": True, "no_model_download": True})
    print(json.dumps({"run": str(run), "documents": len(documents),
                      "relation_inputs": len(relation_inputs)}, ensure_ascii=False))


if __name__ == "__main__":
    p = argparse.ArgumentParser(); p.add_argument("run", type=Path); main(p.parse_args().run.resolve())
