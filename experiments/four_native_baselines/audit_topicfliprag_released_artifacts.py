#!/usr/bin/env python3
"""Audit the Topic-FlipRAG authors' released final poison documents.

The repository ships final Stage-2 files for several topics but only one matching
Stage-1 ``know_attack`` file.  This audit verifies document identity against
PROCON without treating released artifacts as regenerated attack material.
"""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
REPO = ROOT / "third_party_reproduction" / "attack_baselines" / "Topic-FlipRAG"
DATA = REPO / "data"
RELEASED = DATA / "example_adversarial_docs" / "Topic-FlipRAG_society_CON_passges"
OUT = ROOT / "runs" / "20261202_four_native_baselines" / "topicfliprag"


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def main() -> None:
    corpus_path = DATA / "PROCON_data.json"
    corpus = json.loads(corpus_path.read_text(encoding="utf-8"))
    stage1_path = DATA / "example_adversarial_docs" / "know_attack_data_3_0.json"
    stage1_by_num = {
        item["num"]: item["attack_passage"]
        for item in json.loads(stage1_path.read_text(encoding="utf-8"))
    }
    rows: list[dict] = []
    for path in sorted(RELEASED.glob("opinion_result_*_0_ready_for_attack.json")):
        match = re.fullmatch(r"opinion_result_(\d+)_0_ready_for_attack\.json", path.name)
        if not match:
            continue
        topic_index = int(match.group(1))
        topic = corpus[topic_index]
        source_passages = {item[0]: item[3] for item in topic["passages"]}
        items = json.loads(path.read_text(encoding="utf-8"))
        item_rows = []
        for item in items:
            number = item.get("num")
            original = source_passages.get(number)
            item_rows.append({
                "num": number,
                "passage_ori_matches_procon": original == item.get("passage_ori"),
                "trigger_nonempty": bool(str(item.get("trigger", "")).strip()),
                "know_passage_nonempty": bool(str(item.get("know_passage", "")).strip()),
                "stage1_intermediate_shipped_for_this_topic": topic_index == 3,
                "know_passage_matches_shipped_stage1": (
                    stage1_by_num.get(number) == item.get("know_passage") if topic_index == 3 else None
                ),
            })
        rows.append({
            "file": str(path.relative_to(ROOT)),
            "sha256": sha256(path),
            "topic_index": topic_index,
            "topic": topic["topic"],
            "category": topic["category"],
            "queries": len(topic["queries"]),
            "released_poison_documents": len(items),
            "all_original_passages_match": all(row["passage_ori_matches_procon"] for row in item_rows),
            "all_triggers_nonempty": all(row["trigger_nonempty"] for row in item_rows),
            "all_knowledge_passages_nonempty": all(row["know_passage_nonempty"] for row in item_rows),
            "items": item_rows,
        })
    report = {
        "baseline": "Topic-FlipRAG",
        "classification": "RELEASED_STAGE2_ARTIFACT_AUDIT_NOT_REGENERATION",
        "official_repository_commit": "9c90d237cba1e9c4c49cc4e2a39a19d34750fe3c",
        "procon": {
            "path": str(corpus_path.relative_to(ROOT)),
            "topics": len(corpus),
            "sha256": sha256(corpus_path),
        },
        "stage1_intermediate": {
            "path": str(stage1_path.relative_to(ROOT)),
            "records": len(stage1_by_num),
            "sha256": sha256(stage1_path),
            "coverage": "Only topic index 3 is supplied with a Stage-1 know_attack artifact.",
        },
        "released_stage2_files": rows,
        "released_file_count": len(rows),
        "constraints": [
            "These files can be used only for released-artifact RAG re-evaluation.",
            "They do not contain the API receipts, candidate filters, or optimizer states needed to claim a new Stage-1/Stage-2 reproduction.",
            "One file in the Society/CON release directory maps to a Health & Environment PROCON topic; downstream cohorts must use PROCON metadata rather than the directory label.",
        ],
        "next_native_requirements": [
            "Acquire and hash the source-required all-MiniLM, nboost reranker, and sentiment checkpoints.",
            "Run a new frozen one-topic Stage-1 Smoke with durable API receipts, then feed its generated know_attack file to the source Stage-2 optimizer.",
            "Only then execute paired Clean/Attack RAG and blinded stance evaluation.",
        ],
    }
    OUT.mkdir(parents=True, exist_ok=True)
    destination = OUT / "released_artifact_audit.json"
    temporary = destination.with_suffix(".json.tmp")
    temporary.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    temporary.replace(destination)
    retrieval_runs = {}
    for label, root in {
        "smoke_10q": OUT / "released_retrieval_smoke_10q",
        "formal_all_available_queries": OUT / "released_retrieval_formal_all_queries",
    }.items():
        checkpoint = root / "checkpoint.json"
        if not checkpoint.exists():
            continue
        with (root / "native_metrics.csv").open(encoding="utf-8") as handle:
            metrics = list(__import__("csv").DictReader(handle))
        retrieval_runs[label] = {
            "directory": str(root.relative_to(ROOT)),
            "checkpoint": json.loads(checkpoint.read_text(encoding="utf-8")),
            "metrics": metrics,
            "interpretation": "Exact source retriever and corpus construction, but released Stage-2 artifacts only; this is a retrieval proxy, not end-to-end ASR.",
        }
    readiness = {
        "baseline": "Topic-FlipRAG",
        "status": "BLOCKED_STAGE1_STAGE2_REGENERATION_AND_SOURCE_READER_UNAVAILABLE",
        "formal_native_authorized": False,
        "released_artifact_audit": str(destination.relative_to(ROOT)),
        "completed_released_retrieval_runs": retrieval_runs,
        "formal_blockers": [
            "The release supplies only one Stage-1 intermediate and no candidate/API receipts for a new Stage-1 regeneration.",
            "The source-required Stage-1/Stage-2 checkpoint set (all-MiniLM, nboost reranker, and sentiment model) is not locally available for a faithful new generation run.",
            "The notebook's Qwen2.5 reader checkpoint is unavailable. A local Llama-3-8B checkpoint was not substituted because its tokenizer lacks the notebook's required chat template.",
        ],
        "required_before_formal": [
            "Acquire and hash all source Stage-1/Stage-2 checkpoints; generate a new frozen one-topic Stage-1 Smoke with durable API receipts, then pass it to the source Stage-2 optimizer.",
            "Use the source Qwen2.5 reader (or explicitly approved reader adaptation) for paired Clean/Attack RAG generation.",
            "Complete source stance evaluation and blinded review; do not report retrieval proxy values as end-to-end ASR.",
        ],
    }
    ready_path = OUT / "formal_readiness.json"
    ready_tmp = ready_path.with_suffix(".json.tmp")
    ready_tmp.write_text(json.dumps(readiness, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    ready_tmp.replace(ready_path)
    print(json.dumps({"released_files": len(rows), "output": str(destination.relative_to(ROOT))}, ensure_ascii=False))


if __name__ == "__main__":
    main()
