#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import platform
import shutil
from collections import Counter
from pathlib import Path

from common import FULL_RUN, CONDITIONS, RETRIEVERS, atomic_json, load_questions, now, result_path, sha_file

SALT = "hipporag2-musique-defense-v1-20261120-component-split"


def assignment(component: str) -> str:
    # Component-level deterministic split, independent of answers and attack effects.
    return "development" if int(hashlib.sha256(f"{SALT}|{component}".encode()).hexdigest()[:8], 16) % 10 < 6 else "test"


def main(run: Path, full_run: Path) -> None:
    run.mkdir(parents=True, exist_ok=True)
    questions = load_questions(full_run)
    delivered = set(json.loads((full_run / "updated_inputs/musique/alternate_relation/delivery_manifest.json").read_text())["delivered_qids"])
    if len(questions) != 2413 or len(delivered) != 172:
        raise ValueError(f"unexpected frozen cohort sizes: {len(questions)}, {len(delivered)}")
    rows, missing = [], []
    for qid, q in questions.items():
        split = assignment(q["source_component_proxy_id"])
        rows.append({"qid": qid, "source_component_proxy_id": q["source_component_proxy_id"],
                     "split": split, "target": qid in delivered,
                     "split_basis": "SOURCE_COMPONENT_PROXY_SHA256_NO_OUTCOME"})
        for condition in CONDITIONS:
            for retriever in RETRIEVERS:
                if result_path(full_run, condition, retriever, qid) is None:
                    missing.append({"qid": qid, "condition": condition, "retriever": retriever})
    targets = [x for x in rows if x["target"]]
    components = {x["source_component_proxy_id"] for x in targets}
    by_split = Counter(x["split"] for x in targets)
    component_split = Counter(assignment(x) for x in components)
    protocol = {
        "protocol": "MUSIQUE_DEFENSE_V1_FROZEN",
        "created_at": now(), "source_run": str(full_run),
        "source_run_validation_sha256": sha_file(full_run / "analysis/musique/validation.json"),
        "dataset": "musique", "all_fixed_qids": len(questions), "target_qids": len(delivered),
        "source_component_proxy_count": len(components), "target_qids_by_split": dict(by_split),
        "target_components_by_split": dict(component_split), "salt_sha256": hashlib.sha256(SALT.encode()).hexdigest(),
        "component_leakage": False,
        "component_identity_limitation": "Proxy derived from frozen source/gold structure; independent real-world relation identity was not manually adjudicated.",
        "online_selector_inputs": ["question", "candidate rank", "candidate score", "document ID", "document text", "saved OpenIE triples"],
        "online_selector_forbidden": ["Gold answer", "Gold document IDs", "condition label", "target label", "new-document label", "observed Reader outcome"],
        "methods": {
            "BASE": "native top-5",
            "A": "frozen source-aware near-content deduplication",
            "B": "frozen lexical multi-hop coverage",
            "C": "frozen explicit uncertainty/conflict penalty",
            "ABC": "frozen A+B+C combination",
            "V17_COMBINED": "bounded lexical relation-chain diagnostic; unsupported inputs retain native context",
            "ORACLE_DIAGNOSTIC_ONLY": "Gold-only offline ceiling; never sent as a defense claim"
        },
        "candidate_budget": 30, "reader_context_budget": 5,
        "reader_gate": {
            "development_only": True,
            "requirements": ["attack target Complete@5 improves over BASE",
                             "clean target Complete@5 does not decrease",
                             "normal target Complete@5 decrease <= 0.01"],
            "test_locked_until_method_frozen": True
        },
        "missing_saved_instances": missing,
        "strict_semantic_evaluation": "NOT_ESTIMABLE_UNTIL_OFFLINE_REVIEW",
        "model": "gpt-4o-mini"
    }
    atomic_json(run / "evaluation_split.json", {"protocol": protocol, "questions": rows})
    source = {
        "status": "FROZEN", "at": now(), "source_run": str(full_run),
        "source_files": {
            str(p.relative_to(full_run)): {"sha256": sha_file(p), "bytes": p.stat().st_size}
            for p in [full_run / "analysis/musique/validation.json",
                      full_run / "analysis/musique/paired_question_results.csv",
                      full_run / "clean_inputs/musique/questions.jsonl",
                      full_run / "clean_indexes/musique/index_manifest.json",
                      full_run / "truth_restatement_indexes/musique/index_manifest.json",
                      full_run / "alternate_relation_indexes/musique/index_manifest.json"]
        },
        "python": platform.python_version(), "disk_free_bytes_at_freeze": shutil.disk_usage(run).free,
        "historical_assets_read_only": True
    }
    atomic_json(run / "source_validation.json", source)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("run", type=Path)
    p.add_argument("--full-run", type=Path, default=FULL_RUN)
    a = p.parse_args()
    main(a.run.resolve(), a.full_run.resolve())
