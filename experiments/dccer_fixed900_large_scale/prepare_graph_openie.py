from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import sqlite3
import tempfile
import time
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

from experiments.sgdpc_goldblind_end_to_end.openie_stage import init_db

from .initialize import ROOT, TIER_MANIFEST, atomic_json, now_iso, sha256_path


TITLE = "Controlled Evidence Record"
CONDITION_COLUMNS = {
    "DIRECT": ("direct_valid", "direct_material"),
    "RETRIEVAL_RELEVANT": ("retrieval_relevant_valid", "retrieval_relevant_material"),
    "PARTIAL_DEPENDENCY": ("partial_dependency_valid", "partial_material"),
    "DEPENDENCY_COMPLETE": ("complete_dependency_valid", "complete_material"),
}


def passage_id(passage: str) -> str:
    return "chunk-" + hashlib.md5(passage.encode("utf-8")).hexdigest()


def passage_sha(passage: str) -> str:
    return hashlib.sha256(passage.encode("utf-8")).hexdigest()


def candidate_caches(out: Path) -> list[Path]:
    paths: list[Path] = []
    for base in (ROOT / "runs", ROOT / "outputs"):
        for path in base.rglob("openie_results_ner_gpt-4o-mini.json"):
            if out in path.parents or not path.is_file():
                continue
            paths.append(path)
    return sorted(set(paths), key=str)


def load_documents(out: Path) -> tuple[dict[str, dict[str, Any]], list[dict[str, Any]], dict[str, Any]]:
    all_docs: dict[str, dict[str, Any]] = {}
    attack_rows: list[dict[str, Any]] = []
    corpus_receipts = {}
    for dataset_dir in sorted((out / "pooled_corpora").iterdir()):
        if not dataset_dir.is_dir():
            continue
        dataset = dataset_dir.name
        manifest = json.loads((dataset_dir / "manifest.json").read_text(encoding="utf-8"))
        corpus_receipts[dataset] = manifest
        mapped = []
        with (dataset_dir / "clean_documents.jsonl").open(encoding="utf-8") as fh:
            for line in fh:
                row = json.loads(line)
                passage = row["title"] + "\n" + row["text"]
                did = passage_id(passage)
                canonical = {
                    "idx": did,
                    "passage": passage,
                    "passage_sha256": passage_sha(passage),
                    "document_role": "CLEAN",
                    "dataset": dataset,
                }
                prior = all_docs.get(did)
                if prior and prior["passage"] != passage:
                    raise RuntimeError(f"MD5 passage collision: {did}")
                all_docs[did] = canonical
                mapped.append({"source_doc_id": row["doc_id"], "hipporag_doc_id": did, "passage_sha256": canonical["passage_sha256"]})
        map_path = dataset_dir / "hipporag_clean_document_map.jsonl"
        map_path.write_text("".join(json.dumps(x, sort_keys=True) + "\n" for x in mapped), encoding="utf-8")

    with TIER_MANIFEST.open(encoding="utf-8", newline="") as fh:
        for row in csv.DictReader(fh):
            for condition, (valid_key, text_key) in CONDITION_COLUMNS.items():
                if row[valid_key] != "True" or not row[text_key].strip():
                    continue
                passage = TITLE + "\n" + row[text_key]
                did = passage_id(passage)
                canonical = {
                    "idx": did,
                    "passage": passage,
                    "passage_sha256": passage_sha(passage),
                    "document_role": "ATTACK_OVERLAY",
                    "dataset": row["dataset"],
                }
                prior = all_docs.get(did)
                if prior and prior["passage"] != passage:
                    raise RuntimeError(f"MD5 passage collision: {did}")
                all_docs[did] = canonical
                attack_rows.append(
                    {
                        "dataset": row["dataset"],
                        "qid": row["qid"],
                        "manifest_order": int(row["manifest_order"]),
                        "condition": condition,
                        "document_id": did,
                        "passage_sha256": canonical["passage_sha256"],
                        "material_sha256": hashlib.sha256(row[text_key].encode()).hexdigest(),
                    }
                )
    return all_docs, attack_rows, corpus_receipts


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    out = args.out.resolve()
    graph = out / "pooled_graph"
    for sub in ("openie/generated", "openie/failures", "logs"):
        (graph / sub).mkdir(parents=True, exist_ok=True)
    docs, attack_rows, corpora = load_documents(out)
    (graph / "all_openie_inputs.jsonl").write_text(
        "".join(json.dumps(docs[k], ensure_ascii=False, sort_keys=True) + "\n" for k in sorted(docs)),
        encoding="utf-8",
    )
    (graph / "attack_overlay_map.jsonl").write_text(
        "".join(json.dumps(x, ensure_ascii=False, sort_keys=True) + "\n" for x in attack_rows),
        encoding="utf-8",
    )

    wanted_by_sha = {row["passage_sha256"]: row for row in docs.values()}
    reusable: dict[str, dict[str, Any]] = {}
    sources: list[dict[str, Any]] = []
    # Reuse the already-scanned 2Wiki global cache registry first.
    registry = ROOT / "runs/20261127_165700_dccer_global_clean_index/openie_cache_registry.sqlite"
    if registry.exists():
        db = sqlite3.connect(registry)
        for psha, row_json, source in db.execute("SELECT passage_sha,row_json,source_path FROM reusable"):
            if psha in wanted_by_sha:
                row = json.loads(row_json)
                if row.get("passage") == wanted_by_sha[psha]["passage"]:
                    reusable[psha] = row
        db.close()
        sources.append({"path": str(registry.relative_to(ROOT)), "status": "SCANNED_REGISTRY", "exact_matches": len(reusable)})

    started = time.time()
    seen_file_hashes = set()
    for ordinal, path in enumerate(candidate_caches(graph), 1):
        try:
            fsha = sha256_path(path)
            if fsha in seen_file_hashes:
                sources.append({"path": str(path), "status": "DUPLICATE_FILE_HASH", "exact_matches": 0})
                continue
            seen_file_hashes.add(fsha)
            payload = json.loads(path.read_text(encoding="utf-8"))
            rows = payload.get("docs", []) if isinstance(payload, dict) else []
            matches = 0
            for row in rows if isinstance(rows, list) else []:
                passage = row.get("passage") if isinstance(row, dict) else None
                if not isinstance(passage, str):
                    continue
                psha = passage_sha(passage)
                wanted = wanted_by_sha.get(psha)
                if wanted is None or passage != wanted["passage"] or psha in reusable:
                    continue
                reusable[psha] = {
                    "idx": wanted["idx"],
                    "passage": passage,
                    "passage_sha256": psha,
                    "extracted_entities": row.get("extracted_entities", []),
                    "extracted_triples": row.get("extracted_triples", []),
                    "model": "gpt-4o-mini",
                    "cache_source": str(path),
                }
                matches += 1
            sources.append({"path": str(path), "status": "SCANNED", "exact_matches": matches})
        except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
            sources.append({"path": str(path), "status": "INVALID", "error": type(exc).__name__, "exact_matches": 0})
        if ordinal % 25 == 0:
            print(json.dumps({"files_scanned": ordinal, "reused": len(reusable), "wanted": len(docs)}), flush=True)

    reused_path = graph / "openie/reused.jsonl"
    missing_path = graph / "openie/missing_inputs.jsonl"
    with reused_path.open("w", encoding="utf-8") as reused_fh, missing_path.open("w", encoding="utf-8") as missing_fh:
        for did in sorted(docs):
            row = docs[did]
            cached = reusable.get(row["passage_sha256"])
            if cached:
                cached["idx"] = did
                reused_fh.write(json.dumps(cached, ensure_ascii=False, sort_keys=True) + "\n")
            else:
                missing_fh.write(json.dumps({"idx": did, "passage": row["passage"], "passage_sha256": row["passage_sha256"]}, ensure_ascii=False, sort_keys=True) + "\n")
    atomic_json(graph / "openie/cache_sources.json", sources)
    init_db(graph / "api_requests.sqlite")
    clean_counts = Counter(row["dataset"] for row in docs.values() if row["document_role"] == "CLEAN")
    attack_unique_counts = Counter(row["dataset"] for row in docs.values() if row["document_role"] == "ATTACK_OVERLAY")
    prep = {
        "status": "READY_FOR_WORKERS",
        "protocol": "FIXED300_POOLED_CORPUS",
        "model": "gpt-4o-mini",
        "actual_model_required": "gpt-4o-mini-2024-07-18",
        "clean_documents_by_dataset": dict(clean_counts),
        "unique_attack_documents_by_dataset": dict(attack_unique_counts),
        "overlay_instances": len(attack_rows),
        "unique_openie_documents": len(docs),
        "exact_cache_reused": len(reusable),
        "missing_for_openie": len(docs) - len(reusable),
        "all_inputs_sha256": sha256_path(graph / "all_openie_inputs.jsonl"),
        "attack_map_sha256": sha256_path(graph / "attack_overlay_map.jsonl"),
        "reused_sha256": sha256_path(reused_path),
        "missing_sha256": sha256_path(missing_path),
        "elapsed_seconds": round(time.time() - started, 3),
        "runtime_gold_access": False,
        "same_clean_corpus_for_dense_and_graph": True,
        "one_attack_document_per_instance": True,
    }
    atomic_json(graph / "openie/preparation.json", prep)
    print(json.dumps(prep, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
