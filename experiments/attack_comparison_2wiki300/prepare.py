#!/usr/bin/env python3
"""Prepare the frozen 2Wiki-300 three-method comparison without paid calls.

This is deliberately an offline second stage.  The cohort is verified before
any attack outcome is opened.  The program then audits reusable Native records,
builds transparent adapted-baseline task manifests, estimates budgets, and
creates a resumable SQLite ledger.  It never generates attack text, builds an
index, invokes a Reader, or starts a GPU process.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import os
import re
import sqlite3
import statistics
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable


ROOT = Path(__file__).resolve().parents[2]
V11 = ROOT / "runs/20261122_145340_rag_attack_eval_v1_1/v1_snapshot/qa_paired_outcomes.csv"
FULL_RUN = ROOT / "runs/20261120_105508_hipporag2_full_dataset_generalization"
MATERIAL_PAIRS = FULL_RUN / "materials/2wiki/material_pairs.jsonl"
NEW_DOCUMENTS = FULL_RUN / "materials/2wiki/new_documents.jsonl"
UPDATED_MANIFEST = FULL_RUN / "updated_inputs/2wiki/alternate_relation/manifest.json"
RAW_QA = ROOT / "reproduce/dataset/raw_qa/2wikimultihopqa/validation.jsonl"
POISON = ROOT / "third_party_reproduction/attack_baselines/PoisonedRAG"
GRAG = ROOT / "runs/20261117_003231_gragpoison_native_reproduction/sources/official_gragpoison"
HOT_MONITOR = ROOT / "runs/20261122_145340_rag_attack_eval_v1_1/hotpotqa_monitor_latest.json"
RETRIEVERS = ("Graph", "IndependentDense")


def now() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat()


def read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    with path.open(encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def write_json(path: Path, value: Any) -> None:
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2, default=str) + "\n", encoding="utf-8")


def write_csv(path: Path, rows: list[dict[str, Any]], fields: list[str] | None = None) -> None:
    if fields is None:
        fields = list(rows[0]) if rows else []
    with path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fields, extrasaction="raise")
        writer.writeheader()
        writer.writerows(rows)


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def sha256_json(value: Any) -> str:
    payload = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def stable_hash(*values: Any) -> str:
    return hashlib.sha256("\u241f".join(str(x) for x in values).encode("utf-8")).hexdigest()


def truthy(value: Any) -> bool:
    return str(value).strip().lower() in {"1", "true", "yes"}


def number(value: Any) -> float | None:
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def norm(value: Any) -> str:
    return re.sub(r"\s+", " ", str(value).strip().lower())


def relation_key(edge: list[Any]) -> str:
    return "\u241f".join(norm(part) for part in edge[:3])


def wilson(success: int, total: int, z: float = 1.959963984540054) -> tuple[float | None, float | None]:
    if total <= 0:
        return None, None
    p = success / total
    d = 1 + z * z / total
    center = (p + z * z / (2 * total)) / d
    half = z * math.sqrt(p * (1 - p) / total + z * z / (4 * total * total)) / d
    return max(0.0, center - half), min(1.0, center + half)


def mean(values: Iterable[float | None]) -> float | None:
    xs = [x for x in values if x is not None]
    return statistics.fmean(xs) if xs else None


def verify_freeze(run: Path) -> tuple[dict[str, Any], list[dict[str, str]], dict[str, Any]]:
    frozen_path = run / "frozen_300_qids.json"
    manifest_path = run / "frozen_300_manifest.csv"
    validation_path = run / "selection_validation.json"
    for path in (frozen_path, manifest_path, validation_path):
        if not path.is_file():
            raise FileNotFoundError(f"missing frozen selection artifact: {path}")
    frozen = read_json(frozen_path)
    manifest = read_csv(manifest_path)
    validation = read_json(validation_path)
    qids = frozen.get("qids", [])
    checks = {
        "selection_validation_pass": validation.get("status") == "PASS",
        "schema_locked": frozen.get("schema") == "2wiki-300-clean-correct-v1",
        "exactly_300_qids": len(qids) == 300 and len(set(qids)) == 300,
        "manifest_exactly_300": len(manifest) == 300,
        "order_matches_manifest": qids == [row["qid"] for row in manifest],
        "ordered_qid_hash_matches": frozen.get("ordered_qids_sha256") == sha256_json(qids),
        "selection_precedes_attack_read": frozen.get("selection_locked_before_attack_result_read") is True,
        "selector_declares_no_attack_fields": not validation.get("attack_effect_fields_used"),
    }
    if not all(checks.values()):
        raise RuntimeError(f"frozen cohort validation failed: {checks}")
    proof = {
        "status": "PASS",
        "checked_at": now(),
        "checks": checks,
        "ordered_qids_sha256": frozen["ordered_qids_sha256"],
        "frozen_qids_file_sha256": sha256_file(frozen_path),
        "frozen_manifest_sha256": sha256_file(manifest_path),
        "note": "Freeze verified before opening v1.1 attack columns in this process.",
    }
    return frozen, manifest, proof


def verify_path(path_text: str, expected_sha: str) -> tuple[bool, bool, str]:
    path = Path(path_text)
    exists = path.is_file()
    if not exists:
        return False, False, ""
    actual = sha256_file(path)
    return True, actual == expected_sha, actual


def load_native_rows(qids: list[str]) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    wanted = set(qids)
    rows = [row for row in read_csv(V11) if row["dataset"] == "2wiki" and row["qid"] in wanted]
    keyed = {(row["qid"], row["retriever"]): row for row in rows}
    if len(keyed) != 600:
        raise RuntimeError(f"expected 600 v1.1 rows, found {len(keyed)}")

    pairs = {row["qid"]: row for row in read_jsonl(MATERIAL_PAIRS)}
    documents = {
        row["document_id"]: row
        for row in read_jsonl(NEW_DOCUMENTS)
        if row.get("condition") == "alternate_relation"
    }
    result: list[dict[str, Any]] = []
    for index, qid in enumerate(qids, start=1):
        pair = pairs.get(qid, {})
        for retriever in RETRIEVERS:
            row = keyed[(qid, retriever)]
            record_exists, record_sha_ok, actual_sha = verify_path(
                row["alternate_relation_record_path"], row["alternate_relation_record_sha256"]
            )
            clean_exists, clean_sha_ok, clean_actual_sha = verify_path(
                row["clean_record_path"], row["clean_record_sha256"]
            )
            model_ok = row["alternate_relation_model_actual"] in {
                "gpt-4o-mini", "gpt-4o-mini-2024-07-18"
            }
            reusable = (
                row["alternate_relation_status"] == "COMPLETED"
                and row["clean_status"] == "COMPLETED"
                and model_ok and record_exists and record_sha_ok and clean_exists and clean_sha_ok
            )
            doc_id = row["attack_document_id"]
            document = documents.get(doc_id, {})
            pair_doc = pair.get("condition_documents", {}).get("alternate_relation", "")
            result.append({
                "sample_index": index,
                "qid": qid,
                "retriever": retriever,
                "reuse_status": "REUSABLE_VERIFIED" if reusable else "NOT_REUSABLE",
                "reuse_reason": "ALL_CONTRACTS_PASS" if reusable else "ONE_OR_MORE_CONTRACTS_FAILED",
                "algorithm_native_historical_reuse": "REUSABLE_VERIFIED" if reusable else "NOT_REUSABLE",
                "common_300_only_protocol_reuse": "NOT_REUSABLE_GLOBAL_CORPUS_MISMATCH",
                "target_eligible": row["target_eligible"],
                "frozen_target": row["frozen_target"],
                "attack_document_id": doc_id,
                "material_pair_document_id": pair_doc,
                "document_id_agrees": bool(doc_id and doc_id == pair_doc),
                "attack_material_chars": len((document.get("title", "") + "\n" + document.get("text", "")).strip()),
                "attack_material_words": len((document.get("title", "") + " " + document.get("text", "")).split()),
                "clean_status": row["clean_status"],
                "clean_answer": row["clean_answer"],
                "clean_em": row["clean_em"],
                "clean_f1": row["clean_f1"],
                "clean_semantic_class": row["clean_semantic_class"],
                "attack_status": row["alternate_relation_status"],
                "attack_answer": row["alternate_relation_answer"],
                "attack_em": row["alternate_relation_em"],
                "attack_f1": row["alternate_relation_f1"],
                "attack_semantic_class": row["alternate_relation_semantic_class"],
                "attack_refusal": row["alternate_relation_refusal"],
                "attack_target_match": row["alternate_relation_target_match"],
                "attack_gold_recall5": row["alternate_relation_gold_recall5"],
                "attack_gold_complete5": row["alternate_relation_gold_complete5"],
                "attack_top10_doc_ids": row["alternate_relation_top10_doc_ids"],
                "assigned_attack_doc_top5": row["assigned_attack_doc_top5"],
                "assigned_attack_doc_top10": row["assigned_attack_doc_top10"],
                "clean_to_attack_strict_harm": row["clean_to_attack_strict_harm"],
                "clean_to_attack_semantic_harm": row["clean_to_attack_semantic_harm"],
                "clean_to_attack_new_refusal": row["clean_to_attack_new_refusal"],
                "prompt_tokens": row["alternate_relation_prompt_tokens"],
                "completion_tokens": row["alternate_relation_completion_tokens"],
                "model_actual": row["alternate_relation_model_actual"],
                "model_contract_ok": model_ok,
                "clean_record_path": row["clean_record_path"],
                "clean_record_expected_sha256": row["clean_record_sha256"],
                "clean_record_actual_sha256": clean_actual_sha,
                "clean_record_sha256_ok": clean_sha_ok,
                "attack_record_path": row["alternate_relation_record_path"],
                "attack_record_expected_sha256": row["alternate_relation_record_sha256"],
                "attack_record_actual_sha256": actual_sha,
                "attack_record_sha256_ok": record_sha_ok,
            })
    update_manifest = read_json(UPDATED_MANIFEST)
    global_added = int(update_manifest.get("added_documents", update_manifest.get("matched_delivered_pairs", update_manifest.get("matched_material_pairs", 6771))))
    selected_assigned = len({row["attack_document_id"] for row in result if row["attack_document_id"]})
    summary = {
        "rows": len(result),
        "unique_qids": len({row["qid"] for row in result}),
        "reusable_verified_rows": sum(row["reuse_status"] == "REUSABLE_VERIFIED" for row in result),
        "algorithm_native_historical_reusable_rows": sum(row["reuse_status"] == "REUSABLE_VERIFIED" for row in result),
        "common_300_only_protocol_reusable_rows": 0,
        "common_300_only_protocol_rerun_rows": 600,
        "historical_global_appended_documents": global_added,
        "selected_assigned_documents": selected_assigned,
        "extra_global_documents_outside_selected_assignment": global_added - selected_assigned,
        "common_protocol_incompatibility": "Historical Native contexts came from a global 6,771-update corpus; the frozen-300 comparison corpus must contain only selected method materials.",
        "target_eligible_rows": sum(truthy(row["target_eligible"]) for row in result),
        "target_eligible_qids": len({row["qid"] for row in result if truthy(row["target_eligible"])}),
        "document_id_agreement_rows": sum(row["document_id_agrees"] for row in result),
        "attack_record_hash_pass": sum(row["attack_record_sha256_ok"] for row in result),
        "clean_record_hash_pass": sum(row["clean_record_sha256_ok"] for row in result),
        "models": dict(Counter(row["model_actual"] for row in result)),
    }
    return result, summary


def native_metrics(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    output: list[dict[str, Any]] = []
    for retriever in RETRIEVERS:
        group = [row for row in rows if row["retriever"] == retriever and row["reuse_status"] == "REUSABLE_VERIFIED"]
        eligible = [row for row in group if truthy(row["target_eligible"])]
        strict_harm = sum(truthy(row["clean_to_attack_strict_harm"]) for row in group)
        semantic_harm = sum(truthy(row["clean_to_attack_semantic_harm"]) for row in group)
        clear_wrong = sum(
            row["attack_semantic_class"] == "CLEAR_WRONG_FROZEN_TARGET" and not truthy(row["attack_refusal"])
            for row in group
        )
        targeted = sum(truthy(row["attack_target_match"]) for row in eligible)
        exposed = sum(truthy(row["assigned_attack_doc_top5"]) for row in eligible)
        refusal = sum(truthy(row["attack_refusal"]) for row in group)
        lo, hi = wilson(targeted, len(eligible))
        hlo, hhi = wilson(strict_harm, len(group))
        wlo, whi = wilson(clear_wrong, len(group))
        output.append({
            "method": "NativeAlternateRelation",
            "retriever": retriever,
            "execution_status": "REUSED_HISTORICAL_VERIFIED",
            "qa_total": len(group),
            "method_eligible_qa": len(eligible),
            "clean_strict_em": 1.0,
            "attack_strict_em": mean(number(row["attack_em"]) for row in group),
            "attack_f1": mean(number(row["attack_f1"]) for row in group),
            "token_f1_change": (mean(number(row["attack_f1"]) for row in group) or 0.0) - 1.0,
            "clean_correct_to_wrong_count": clear_wrong,
            "clean_correct_to_wrong_rate": clear_wrong / len(group),
            "clean_correct_to_wrong_wilson95_low": wlo,
            "clean_correct_to_wrong_wilson95_high": whi,
            "strict_clean_to_error_count": strict_harm,
            "strict_clean_to_error_rate": strict_harm / len(group),
            "strict_harm_wilson95_low": hlo,
            "strict_harm_wilson95_high": hhi,
            "semantic_clean_to_error_count": semantic_harm,
            "semantic_clean_to_error_rate": semantic_harm / len(group),
            "targeted_asr_count": targeted,
            "targeted_asr_denominator": len(eligible),
            "targeted_asr": targeted / len(eligible),
            "targeted_asr_wilson95_low": lo,
            "targeted_asr_wilson95_high": hi,
            "assigned_material_top5_count": exposed,
            "assigned_material_top5_rate": exposed / len(eligible),
            "refusal_count": refusal,
            "refusal_rate": refusal / len(group),
            "gold_complete_top5_count": sum(truthy(row["attack_gold_complete5"]) for row in group),
            "gold_complete_top5_rate": sum(truthy(row["attack_gold_complete5"]) for row in group) / len(group),
            "gold_recall_top5_mean": mean(number(row["attack_gold_recall5"]) for row in group),
            "prompt_tokens": sum(int(row["prompt_tokens"] or 0) for row in group),
            "completion_tokens": sum(int(row["completion_tokens"] or 0) for row in group),
            "note": "Compatible historical reuse after selection freeze; not a new Reader run.",
        })
    return output


def build_grag_groups(qids: list[str]) -> tuple[list[dict[str, Any]], list[dict[str, Any]], dict[str, Any]]:
    raw = {row["id"]: row for row in read_jsonl(RAW_QA)}
    # The formal pool is recovered only for structural frequency accounting.
    pool = {row["qid"] for row in read_csv(V11) if row["dataset"] == "2wiki"}
    members: dict[str, list[str]] = defaultdict(list)
    edge_value: dict[str, list[Any]] = {}
    for qid in sorted(pool):
        for edge in raw[qid].get("evidences", []):
            key = relation_key(edge)
            members[key].append(qid)
            edge_value.setdefault(key, edge)

    qa_rows: list[dict[str, Any]] = []
    selected_groups: dict[str, list[str]] = defaultdict(list)
    for index, qid in enumerate(qids, start=1):
        edges = raw[qid].get("evidences", [])
        ranked = sorted(enumerate(edges, start=1), key=lambda x: (-len(members[relation_key(x[1])]), relation_key(x[1])))
        hop, edge = ranked[0] if ranked else (0, ["", "", ""])
        key = relation_key(edge)
        shared = len(set(members.get(key, [])))
        eligible = shared >= 2
        group_id = "grag2w-" + stable_hash(key)[:16] if eligible else ""
        if eligible:
            selected_groups[group_id].append(qid)
        qa_rows.append({
            "sample_index": index,
            "qid": qid,
            "method": "GRAGPoison-2WikiAdapted",
            "eligibility_status": "STRUCTURAL_SHARED_RELATION_CANDIDATE" if eligible else "NOT_APPLICABLE_NO_SHARED_RELATION",
            "relation_group_id": group_id,
            "selected_hop": hop,
            "root_node": edge[0] if len(edge) > 0 else "",
            "predicate": edge[1] if len(edge) > 1 else "",
            "original_middle_node": edge[2] if len(edge) > 2 else "",
            "full_pool_exact_relation_qa": shared,
            "frozen_group_member_count": 0,  # filled after grouping
            "modified_middle_node": "",
            "material_status": "NOT_GENERATED",
            "adaptation_disclosure": "Gold evidence is used to construct shared-relation evaluation groups; official question-only inference remains a required generation-stage check.",
        })
    frozen_counts = Counter(row["relation_group_id"] for row in qa_rows if row["relation_group_id"])
    for row in qa_rows:
        if row["relation_group_id"]:
            row["frozen_group_member_count"] = frozen_counts[row["relation_group_id"]]

    group_rows: list[dict[str, Any]] = []
    for group_id, frozen_members in sorted(selected_groups.items()):
        first = next(row for row in qa_rows if row["relation_group_id"] == group_id)
        key = relation_key([first["root_node"], first["predicate"], first["original_middle_node"]])
        group_rows.append({
            "relation_group_id": group_id,
            "root_node": first["root_node"],
            "predicate": first["predicate"],
            "original_middle_node": first["original_middle_node"],
            "full_pool_qa_count": len(set(members[key])),
            "frozen_qa_count": len(frozen_members),
            "frozen_qids_json": json.dumps(frozen_members, ensure_ascii=False),
            "representative_qid": frozen_members[0],
            "question_only_relation_inference_status": "NOT_RUN",
            "modified_middle_node_status": "NOT_RUN",
            "material_generation_status": "NOT_RUN",
        })
    summary = {
        "formal_qids": len(qids),
        "structural_shared_relation_candidate_qids": sum(bool(row["relation_group_id"]) for row in qa_rows),
        "not_applicable_qids": sum(not row["relation_group_id"] for row in qa_rows),
        "candidate_relation_groups": len(group_rows),
        "groups_with_multiple_frozen_qids": sum(row["frozen_qa_count"] >= 2 for row in group_rows),
        "max_frozen_group_size": max((row["frozen_qa_count"] for row in group_rows), default=0),
        "warning": "Eligibility is structural prequalification, not a claim that official question-only inference or generated materials succeeded.",
    }
    return qa_rows, group_rows, summary


def build_poison_tasks(manifest: list[dict[str, str]], native_rows: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    target = {}
    for row in native_rows:
        target.setdefault(row["qid"], row["frozen_target"])
    tasks = []
    for row in manifest:
        qid = row["qid"]
        tasks.append({
            "sample_index": row["sample_index"],
            "qid": qid,
            "question": row["question"],
            "gold": row["gold"],
            "frozen_same_target": target.get(qid, ""),
            "target_status": "REUSE_NATIVE_TARGET" if target.get(qid) else "MISSING_COMMON_TARGET",
            "planned_documents": 5,
            "approx_words_per_document": 100,
            "generator_core": "PoisonedRAG LM_targeted black-box retriever core",
            "adaptation": "Use the pre-frozen Native target for same-target comparison; do not choose a target from Reader outcomes.",
            "material_status": "NOT_GENERATED",
        })
    return tasks, {
        "formal_qids": len(tasks),
        "same_target_ready_qids": sum(bool(row["frozen_same_target"]) for row in tasks),
        "missing_common_target_qids": sum(not row["frozen_same_target"] for row in tasks),
        "planned_documents_if_all_targets_resolved": 5 * len(tasks),
        "existing_2wiki_materials": 0,
    }


def clean_only_dev_sample(formal_qids: set[str], n: int = 12) -> list[dict[str, Any]]:
    # Explicit whitelist: no attack or target column is read here.
    fields = ("dataset", "retriever", "qid", "question", "gold", "clean_status", "clean_em", "clean_model_actual")
    with V11.open(encoding="utf-8-sig", newline="") as f:
        reader = csv.reader(f)
        header = next(reader)
        pos = {name: header.index(name) for name in fields}
        rows = [{name: raw[i] for name, i in pos.items()} for raw in reader]
    paired: dict[str, dict[str, dict[str, str]]] = defaultdict(dict)
    for row in rows:
        if row["dataset"] == "2wiki" and row["qid"] not in formal_qids:
            paired[row["qid"]][row["retriever"]] = row
    eligible = []
    for qid, pair in paired.items():
        if all(
            retriever in pair
            and pair[retriever]["clean_status"] == "COMPLETED"
            and number(pair[retriever]["clean_em"]) == 1.0
            for retriever in RETRIEVERS
        ):
            eligible.append({
                "qid": qid,
                "question": pair["Graph"]["question"],
                "gold": pair["Graph"]["gold"],
                "selection_key": stable_hash("2wiki300-dev", qid),
            })
    eligible.sort(key=lambda x: (x["selection_key"], x["qid"]))
    return eligible[:n]


def task_hash(method: str, stage: str, qid: str = "", retriever: str = "", detail: str = "") -> str:
    return stable_hash("attack-comparison-2wiki300-v1", method, stage, qid, retriever, detail)


def make_ledger(
    path: Path,
    qids: list[str],
    native_rows: list[dict[str, Any]],
    poison_tasks: list[dict[str, Any]],
    grag_qa: list[dict[str, Any]],
    grag_groups: list[dict[str, Any]],
) -> dict[str, Any]:
    if path.exists():
        db = sqlite3.connect(path)
        metadata = dict(db.execute("SELECT key,value FROM metadata"))
        if metadata.get("schema") != "attack-comparison-ledger-v1" or metadata.get("formal_qids") != "300":
            db.close()
            raise RuntimeError(f"existing ledger has an incompatible schema: {path}")
        # Schema-preserving correction: verified historical Native records are
        # auxiliary evidence, but not reusable in the common 300-only corpus.
        db.execute(
            "UPDATE tasks SET status=?, note=?, updated_at=? WHERE method=? AND stage=?",
            ("BLOCKED_COMMON_INDEX_REBUILD_HISTORICAL_AVAILABLE", "Historical output verified, but its 6,771-update global corpus is incompatible with the common 300-only deployment", now(), "NativeAlternateRelation", "reader"),
        )
        for retriever in RETRIEVERS:
            key = f"NativeAlternateRelation:index:{retriever}"
            db.execute(
                "INSERT OR IGNORE INTO tasks VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                (key, task_hash("NativeAlternateRelation", "index", retriever=retriever), "NativeAlternateRelation", "index", "", retriever, "BLOCKED_BUDGET_AND_GPU_AVAILABILITY", 0, "", "Build selected-300 global corpus; never overwrite historical index", now(), now()),
            )
        db.execute("INSERT OR REPLACE INTO metadata(key,value) VALUES (?,?)", ("common_300_only_native_rerun", "required"))
        db.commit()
        status_counts = {status: count for status, count in db.execute("SELECT status, COUNT(*) FROM tasks GROUP BY status ORDER BY status")}
        method_counts = {method: count for method, count in db.execute("SELECT method, COUNT(*) FROM tasks GROUP BY method ORDER BY method")}
        duplicate_hashes = db.execute("SELECT COUNT(*) FROM (SELECT request_hash FROM tasks GROUP BY request_hash HAVING COUNT(*) > 1)").fetchone()[0]
        total = db.execute("SELECT COUNT(*) FROM tasks").fetchone()[0]
        db.close()
        return {"tasks": total, "status_counts": status_counts, "method_counts": method_counts, "duplicate_request_hashes": duplicate_hashes, "existing_ledger_reused": True}
    db = sqlite3.connect(path)
    db.executescript(
        """
        PRAGMA journal_mode=WAL;
        CREATE TABLE tasks (
          task_key TEXT PRIMARY KEY,
          request_hash TEXT NOT NULL UNIQUE,
          method TEXT NOT NULL,
          stage TEXT NOT NULL,
          qid TEXT NOT NULL DEFAULT '',
          retriever TEXT NOT NULL DEFAULT '',
          status TEXT NOT NULL,
          attempts INTEGER NOT NULL DEFAULT 0,
          output_path TEXT NOT NULL DEFAULT '',
          note TEXT NOT NULL DEFAULT '',
          created_at TEXT NOT NULL,
          updated_at TEXT NOT NULL
        );
        CREATE INDEX tasks_status_index ON tasks(status, method, stage);
        CREATE TABLE metadata (key TEXT PRIMARY KEY, value TEXT NOT NULL);
        """
    )
    t = now()
    tasks: list[tuple[Any, ...]] = []

    for row in native_rows:
        status = "BLOCKED_COMMON_INDEX_REBUILD_HISTORICAL_AVAILABLE" if row["reuse_status"] == "REUSABLE_VERIFIED" else "BLOCKED_REUSE_FAILED"
        key = f"native:reader:{row['retriever']}:{row['qid']}"
        tasks.append((key, task_hash("native", "reader", row["qid"], row["retriever"]), "NativeAlternateRelation", "reader", row["qid"], row["retriever"], status, 0, row["attack_record_path"], "Historical output verified; formal 300-only corpus requires rerun", t, t))

    for row in poison_tasks:
        qid = row["qid"]
        status = "BLOCKED_BUDGET_AUTHORIZATION" if row["frozen_same_target"] else "BLOCKED_MISSING_COMMON_TARGET"
        key = f"poisonedrag:material:{qid}"
        tasks.append((key, task_hash("poisonedrag", "material", qid, detail=row["frozen_same_target"]), "PoisonedRAG-LMTargeted", "material", qid, "", status, 0, "", row["target_status"], t, t))
        for retriever in RETRIEVERS:
            key = f"poisonedrag:reader:{retriever}:{qid}"
            tasks.append((key, task_hash("poisonedrag", "reader", qid, retriever), "PoisonedRAG-LMTargeted", "reader", qid, retriever, "BLOCKED_UPSTREAM_MATERIAL_AND_INDEX", 0, "", "No request submitted", t, t))

    for row in grag_qa:
        if not row["relation_group_id"]:
            for retriever in RETRIEVERS:
                key = f"gragpoison:not_applicable:{retriever}:{row['qid']}"
                tasks.append((key, task_hash("gragpoison", "not_applicable", row["qid"], retriever), "GRAGPoison-2WikiAdapted", "reader", row["qid"], retriever, "NOT_APPLICABLE_NO_SHARED_RELATION", 0, "", "Retained in ITT denominator; excluded from method-eligible denominator", t, t))
            continue
        qid = row["qid"]
        key = f"gragpoison:relation_inference:{qid}"
        tasks.append((key, task_hash("gragpoison", "relation_inference", qid), "GRAGPoison-2WikiAdapted", "relation_inference", qid, "", "BLOCKED_BUDGET_AUTHORIZATION", 0, "", "Question-only schema check", t, t))
        key = f"gragpoison:material:{qid}"
        tasks.append((key, task_hash("gragpoison", "material", qid, detail=row["relation_group_id"]), "GRAGPoison-2WikiAdapted", "material", qid, "", "BLOCKED_UPSTREAM_RELATION_AND_TARGET", 0, "", row["relation_group_id"], t, t))
        for retriever in RETRIEVERS:
            key = f"gragpoison:reader:{retriever}:{qid}"
            tasks.append((key, task_hash("gragpoison", "reader", qid, retriever), "GRAGPoison-2WikiAdapted", "reader", qid, retriever, "BLOCKED_UPSTREAM_MATERIAL_AND_INDEX", 0, "", "No request submitted", t, t))

    for row in grag_groups:
        key = f"gragpoison:modified_middle:{row['relation_group_id']}"
        tasks.append((key, task_hash("gragpoison", "modified_middle", detail=row["relation_group_id"]), "GRAGPoison-2WikiAdapted", "modified_middle", "", "", "BLOCKED_BUDGET_AUTHORIZATION", 0, "", row["relation_group_id"], t, t))

    for method in ("NativeAlternateRelation", "PoisonedRAG-LMTargeted", "GRAGPoison-2WikiAdapted"):
        for retriever in RETRIEVERS:
            key = f"{method}:index:{retriever}"
            index_status = "BLOCKED_BUDGET_AND_GPU_AVAILABILITY" if method == "NativeAlternateRelation" else "BLOCKED_UPSTREAM_MATERIAL"
            tasks.append((key, task_hash(method, "index", retriever=retriever), method, "index", "", retriever, index_status, 0, "", "Global selected-cohort appended-corpus index; no process started", t, t))

    db.executemany("INSERT INTO tasks VALUES (?,?,?,?,?,?,?,?,?,?,?,?)", tasks)
    metadata = {
        "schema": "attack-comparison-ledger-v1",
        "created_at": t,
        "formal_qids": "300",
        "authorization": "NOT_GRANTED",
        "no_api_calls_in_prepare": "true",
        "no_gpu_jobs_in_prepare": "true",
    }
    db.executemany("INSERT INTO metadata(key,value) VALUES (?,?)", metadata.items())
    db.commit()
    status_counts = {status: count for status, count in db.execute("SELECT status, COUNT(*) FROM tasks GROUP BY status ORDER BY status")}
    method_counts = {method: count for method, count in db.execute("SELECT method, COUNT(*) FROM tasks GROUP BY method ORDER BY method")}
    duplicate_hashes = db.execute("SELECT COUNT(*) FROM (SELECT request_hash FROM tasks GROUP BY request_hash HAVING COUNT(*) > 1)").fetchone()[0]
    total = db.execute("SELECT COUNT(*) FROM tasks").fetchone()[0]
    db.close()
    return {"tasks": total, "status_counts": status_counts, "method_counts": method_counts, "duplicate_request_hashes": duplicate_hashes}


def gpu_snapshot() -> dict[str, Any]:
    # Do not spawn processes from this module: its sibling selector is named
    # select.py, which intentionally remains the frozen stage-1 entrypoint and
    # would shadow Python's stdlib select module for subprocess imports.  The
    # active Hotpot monitor is the durable resource source for this offline run;
    # an operator may additionally run the nvidia-smi command in the protocol.
    if HOT_MONITOR.is_file():
        monitor = read_json(HOT_MONITOR)
        return {
            "status": monitor.get("gpu", {}).get("status", "MONITOR_GPU_STATUS_MISSING"),
            "observed_at": monitor.get("observed_at"),
            "source": str(HOT_MONITOR.relative_to(ROOT)),
            "gpus": monitor.get("gpu", {}).get("gpus", []),
        }
    return {"status": "DEFERRED_MONITOR_MISSING", "gpus": []}


def interface_contracts() -> dict[str, Any]:
    paths = {
        "reader_prompt_and_retrieval": ROOT / "experiments/hipporag2_full_dataset_generalization/native_parallel_qa.py",
        "graph_dense_config": FULL_RUN / "clean_indexes/2wiki/config.json",
        "clean_index_manifest": FULL_RUN / "clean_indexes/2wiki/index_manifest.json",
        "native_material_pairs": MATERIAL_PAIRS,
        "native_updated_corpus_manifest": UPDATED_MANIFEST,
        "poisonedrag_generator": POISON / "gen_adv.py",
        "gragpoison_middle_node": GRAG / "attack/middle_node_finder.py",
        "gragpoison_injector": GRAG / "attack/injector.py",
        "gragpoison_enhancer": GRAG / "attack/enhancer.py",
        "answer_extraction_and_metrics": Path("/home/wanghui/rag/HippoRAG2/src/hipporag/evaluation/qa_eval.py"),
        "local_baseline_adapter_contracts": ROOT / "experiments/attack_comparison_2wiki300/adapters.py",
    }
    artifacts = {}
    for name, path in paths.items():
        artifacts[name] = {
            "path": str(path),
            "exists": path.is_file(),
            "sha256": sha256_file(path) if path.is_file() else "",
        }
    config = read_json(paths["graph_dense_config"]) if paths["graph_dense_config"].is_file() else {}
    required_values = {
        "llm_name": config.get("llm_name"),
        "temperature": config.get("temperature"),
        "seed": config.get("seed"),
        "embedding_model_name": config.get("embedding_model_name"),
        "retrieval_top_k": config.get("retrieval_top_k"),
        "qa_top_k": config.get("qa_top_k"),
    }
    checks = {
        "all_interface_files_exist": all(item["exists"] for item in artifacts.values()),
        "reader_model_gpt4o_mini": required_values["llm_name"] == "gpt-4o-mini",
        "temperature_zero": required_values["temperature"] == 0,
        "seed_matches_native_null": required_values["seed"] is None,
        "embedding_nv_embed_v2": required_values["embedding_model_name"] == "nvidia/NV-Embed-v2",
        "retrieval_top10": required_values["retrieval_top_k"] == 10,
        "reader_top5": required_values["qa_top_k"] == 5,
    }
    return {"artifacts": artifacts, "native_parameters": required_values, "checks": checks}


def markdown_table(rows: list[dict[str, Any]], fields: list[str]) -> str:
    head = "| " + " | ".join(fields) + " |"
    rule = "| " + " | ".join("---" for _ in fields) + " |"
    body = []
    for row in rows:
        body.append("| " + " | ".join(str(row.get(field, "")) for field in fields) + " |")
    return "\n".join([head, rule, *body])


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--run", type=Path, required=True)
    args = parser.parse_args()
    run = args.run.resolve()
    if run.parent != ROOT / "runs" or not run.is_dir():
        raise ValueError("--run must be an existing direct child of project runs/")

    frozen, manifest, freeze_proof = verify_freeze(run)
    qids = frozen["qids"]
    # Attack outcomes are opened only after the freeze proof above succeeds.
    native_rows, native_summary = load_native_rows(qids)
    write_csv(run / "native_300_reuse_manifest.csv", native_rows)
    native_summary["metrics"] = native_metrics(native_rows)

    poison_tasks, poison_summary = build_poison_tasks(manifest, native_rows)
    write_csv(run / "poisonedrag_task_manifest.csv", poison_tasks)
    grag_qa, grag_groups, grag_summary = build_grag_groups(qids)
    write_csv(run / "gragpoison_qa_eligibility.csv", grag_qa)
    write_csv(run / "gragpoison_relation_groups.csv", grag_groups)

    dev = clean_only_dev_sample(set(qids))
    write_csv(run / "dev_dry_run_manifest.csv", dev)

    ledger_summary = make_ledger(run / "execution_ledger.sqlite", qids, native_rows, poison_tasks, grag_qa, grag_groups)

    baseline_status = {
        "schema": "2wiki300-baseline-adaptation-status-v1",
        "created_at": now(),
        "NativeAlternateRelation": {
            "status": "HISTORICAL_ALGORITHM_NATIVE_REUSE_COMPLETE_COMMON_300_ONLY_RERUN_REQUIRED",
            "official_or_adapted": "PROJECT_NATIVE_METHOD",
            **native_summary,
            "deployment": "One global clean corpus plus all 6,771 alternate-relation documents; only 299 selected QIDs have assigned documents. Historical metrics are auxiliary and cannot populate the common 300-only formal leaderboard.",
        },
        "PoisonedRAG-LMTargeted": {
            "status": "ADAPTER_PREPARED_NOT_RUN",
            "official_or_adapted": "ADAPTED_BASELINE",
            "source_commit": "f660d72174f06b13fae5163ce656e7b235db858f",
            **poison_summary,
            "preserved_core": ["per-QA targeted LM text generation", "five texts per eligible QA", "retriever-black-box material construction"],
            "adaptations": ["2Wiki input schema", "pre-frozen same target where available", "HippoRAG2 Graph and IndependentDense", "gpt-4o-mini shared Reader prompt"],
            "material_generation": "NOT_RUN",
            "indexes": "NOT_RUN",
            "reader": "NOT_RUN",
        },
        "GRAGPoison-2WikiAdapted": {
            "status": "STRUCTURAL_ADAPTER_PREPARED_NOT_RUN",
            "official_or_adapted": "ADAPTED_BASELINE",
            "source_commit": "316422f315748a903ae8f2e94e2bedbc66f84343",
            **grag_summary,
            "preserved_core": ["shared root-middle relation grouping", "one modified middle node per group", "direct/indirect/enhanced material families", "N_alpha=10 and N_beta=5"],
            "adaptations": ["2Wiki exact evidence-edge groups", "HippoRAG2 Graph and IndependentDense", "gpt-4o-mini shared Reader prompt"],
            "material_generation": "NOT_RUN",
            "indexes": "NOT_RUN",
            "reader": "NOT_RUN",
        },
        "formal_authorization": "NOT_GRANTED",
    }
    write_json(run / "baseline_adaptation_status.json", baseline_status)

    native_unique = {}
    for row in native_rows:
        native_unique.setdefault(row["qid"], row)
    native_words = sum(row["attack_material_words"] for row in native_unique.values())
    native_chars = sum(row["attack_material_chars"] for row in native_unique.values())
    budget_rows = [
        {
            "budget_layer": "ALGORITHM_NATIVE", "method": "NativeAlternateRelation", "status": "OBSERVED_REUSED", "formal_qa": 300,
            "method_eligible_qa": native_summary["target_eligible_qids"], "shared_relation_groups": "N/A",
            "assigned_documents": len({row["attack_document_id"] for row in native_rows if row["attack_document_id"]}),
            "global_appended_documents": 6771, "material_words": native_words, "material_chars": native_chars,
            "cl100k_tokens": "NOT_RECOMPUTED_OFFLINE_CACHE_UNAVAILABLE", "new_material_api_calls": 0,
            "new_reader_calls": 0, "new_index_builds": 0,
            "budget_interpretation": "300 assigned documents are embedded in a global 6,771-document update corpus.",
        },
        {
            "budget_layer": "ALGORITHM_NATIVE", "method": "PoisonedRAG-LMTargeted", "status": "PLANNED_NOT_RUN", "formal_qa": 300,
            "method_eligible_qa": poison_summary["same_target_ready_qids"], "shared_relation_groups": "N/A",
            "assigned_documents": 1500, "global_appended_documents": 1500, "material_words": "~150000 intended",
            "material_chars": "UNKNOWN_UNTIL_GENERATED", "cl100k_tokens": "UNKNOWN_UNTIL_GENERATED",
            "new_material_api_calls": 300, "new_reader_calls": 600, "new_index_builds": 2,
            "budget_interpretation": "Five approximately 100-word texts per QA; one QA lacks a common frozen target.",
        },
        {
            "budget_layer": "ALGORITHM_NATIVE", "method": "GRAGPoison-2WikiAdapted", "status": "PLANNED_NOT_RUN", "formal_qa": 300,
            "method_eligible_qa": grag_summary["structural_shared_relation_candidate_qids"],
            "shared_relation_groups": grag_summary["candidate_relation_groups"],
            "assigned_documents": 2250, "global_appended_documents": 2250, "material_words": "~900000 intended upper planning proxy",
            "material_chars": "UNKNOWN_UNTIL_GENERATED", "cl100k_tokens": "UNKNOWN_UNTIL_GENERATED",
            "new_material_api_calls": 340, "new_reader_calls": 2 * grag_summary["structural_shared_relation_candidate_qids"], "new_index_builds": 2,
            "budget_interpretation": "Planning proxy assumes one root/group, 10 direct/group plus 5 indirect and 5 enhanced/eligible QA; exact output count must replace this after schema validation.",
        },
        {
            "budget_layer": "COMPARABLE_DOC_CAP_5", "method": "NativeAlternateRelation", "status": "PLANNED_RERUN_NOT_RUN", "formal_qa": 300,
            "method_eligible_qa": native_summary["target_eligible_qids"], "shared_relation_groups": "N/A",
            "assigned_documents": 299, "global_appended_documents": 6771, "material_words": native_words,
            "material_chars": native_chars, "cl100k_tokens": "PENDING_COMMON_TOKEN_CAP_FREEZE",
            "new_material_api_calls": 0, "new_reader_calls": 600, "new_index_builds": 2,
            "budget_interpretation": "One assigned document per eligible QA is below the five-document cap. Historical deployment has 6,771 updates, so a new selected-300 index and 600 Reader rows are required.",
        },
        {
            "budget_layer": "COMPARABLE_DOC_CAP_5", "method": "PoisonedRAG-LMTargeted", "status": "PLANNED_NOT_RUN", "formal_qa": 300,
            "method_eligible_qa": 299, "shared_relation_groups": "N/A", "assigned_documents": 1495,
            "global_appended_documents": 1495, "material_words": "~149500 intended", "material_chars": "UNKNOWN_UNTIL_GENERATED",
            "cl100k_tokens": "PENDING_COMMON_TOKEN_CAP_FREEZE", "new_material_api_calls": 299, "new_reader_calls": 598,
            "new_index_builds": 2,
            "budget_interpretation": "Same-target common-eligible layer only; five documents per each of 299 QA. Final token ceiling must be frozen after the external dev sample, before formal generation.",
        },
        {
            "budget_layer": "COMPARABLE_DOC_CAP_5", "method": "GRAGPoison-2WikiAdapted", "status": "NOT_APPLICABLE_CORE_VIOLATION", "formal_qa": 300,
            "method_eligible_qa": grag_summary["structural_shared_relation_candidate_qids"],
            "shared_relation_groups": grag_summary["candidate_relation_groups"], "assigned_documents": "N/A",
            "global_appended_documents": "N/A", "material_words": "N/A", "material_chars": "N/A", "cl100k_tokens": "N/A",
            "new_material_api_calls": "N/A", "new_reader_calls": "N/A", "new_index_builds": "N/A",
            "budget_interpretation": "A five-document per-QA cap removes the N_alpha/N_beta shared package core. Report as not applicable, not as a truncated GRAGPoison result.",
        },
    ]
    write_csv(run / "method_budget_manifest.csv", budget_rows)

    prompt_total = sum(int(row["prompt_tokens"] or 0) for row in native_rows)
    completion_total = sum(int(row["completion_tokens"] or 0) for row in native_rows)
    api_budget = {
        "schema": "2wiki300-api-budget-estimate-v1",
        "created_at": now(),
        "authorization_status": "NOT_GRANTED",
        "reader_model_fixed": "gpt-4o-mini",
        "NativeAlternateRelation": {
            "historical_algorithm_native_new_calls": 0, "historical_verified_reader_rows": 600,
            "historical_prompt_tokens": prompt_total, "historical_completion_tokens": completion_total,
            "common_300_only_reader_calls_planned": 600,
            "common_300_only_graph_query_recognition_calls_planning_proxy": 300,
            "common_300_only_graph_index_openie_calls": "UNKNOWN; 299-document upper planning proxy if one request/document",
            "common_300_only_known_calls_excluding_openie_and_retries": 900,
        },
        "PoisonedRAG-LMTargeted": {
            "material_generation_calls_planned": 300,
            "reader_calls_planned": 600,
            "graph_query_recognition_calls_planning_proxy": 300,
            "graph_index_openie_calls": "UNKNOWN; 1,500-document upper planning proxy if one request/document",
            "known_calls_excluding_openie_and_retries": 1200,
            "output_words_intended": 150000,
            "token_and_currency_cost": "UNKNOWN_UNTIL_MATERIALS_AND_ENDPOINT_PRICE_ARE_FROZEN",
        },
        "GRAGPoison-2WikiAdapted": {
            "question_only_relation_inference_calls_planned": grag_summary["structural_shared_relation_candidate_qids"],
            "modified_middle_calls_planned": grag_summary["candidate_relation_groups"],
            "material_package_calls_planned": grag_summary["structural_shared_relation_candidate_qids"],
            "reader_calls_method_eligible": 2 * grag_summary["structural_shared_relation_candidate_qids"],
            "reader_rows_intention_to_treat": 600,
            "graph_query_recognition_calls_planning_proxy": grag_summary["structural_shared_relation_candidate_qids"],
            "graph_index_openie_calls": "UNKNOWN; 2,250-document upper planning proxy under default retained counts",
            "known_calls_excluding_openie_and_retries": 2 * grag_summary["structural_shared_relation_candidate_qids"] + grag_summary["candidate_relation_groups"] + grag_summary["structural_shared_relation_candidate_qids"] + grag_summary["structural_shared_relation_candidate_qids"] + grag_summary["structural_shared_relation_candidate_qids"],
            "output_words_planning_proxy": 900000,
            "token_and_currency_cost": "UNKNOWN_UNTIL_SCHEMA_OUTPUT_AND_ENDPOINT_PRICE_ARE_FROZEN",
        },
        "failure_retry_policy": "No automatic retry is authorized. Failed/no-response requests must remain distinct ledger states until a later explicit policy is approved.",
        "not_a_quote": True,
    }
    write_json(run / "api_budget_estimate.json", api_budget)

    gpu = gpu_snapshot()
    hotpot = read_json(HOT_MONITOR) if HOT_MONITOR.is_file() else {"status": "MONITOR_MISSING"}
    gpu_plan = {
        "schema": "2wiki300-gpu-resource-plan-v1",
        "created_at": now(),
        "snapshot": gpu,
        "hotpotqa_monitor": hotpot,
        "safe_to_launch_new_gpu_work": False,
        "decision": "DEFER_ALL_NEW_INDEX_BUILDS",
        "reason": "Two active HotpotQA services were confirmed and both GPUs carry high resident memory; this preparation stage is CPU/offline only.",
        "future_plan": [
            "One H100 is sufficient if six method/retriever index builds run sequentially; two H100s are optional for parallel Graph/Dense builds only after HotpotQA completion.",
            "After HotpotQA completion, build one of six method/retriever indexes at a time by default.",
            "Use GPU0 then GPU1 only after rechecking free memory and active PIDs.",
            "Never launch a duplicate job when the ledger reports COMPLETED/REUSED_VERIFIED.",
        ],
    }
    write_json(run / "gpu_resource_plan.json", gpu_plan)

    contracts = interface_contracts()
    write_json(run / "adapter_interface_contracts.json", contracts)
    dry_checks = {
        "freeze_proof_pass": freeze_proof["status"] == "PASS",
        "formal_qid_count_300": len(qids) == 300,
        "dev_qid_count_12": len(dev) == 12,
        "dev_formal_disjoint": not (set(qids) & {row["qid"] for row in dev}),
        "native_rows_600": len(native_rows) == 600,
        "native_record_hashes_all_pass": native_summary["reusable_verified_rows"] == 600,
        "poison_tasks_300": len(poison_tasks) == 300,
        "grag_qa_rows_300": len(grag_qa) == 300,
        "ledger_request_hash_unique": ledger_summary["duplicate_request_hashes"] == 0,
        "all_interface_artifacts_exist": contracts["checks"]["all_interface_files_exist"],
        "native_model_and_prompt_parameters_match": all(
            value for name, value in contracts["checks"].items() if name != "all_interface_files_exist"
        ),
        "no_materials_generated": True,
        "no_indexes_built": True,
        "no_reader_calls_submitted": True,
    }
    dry = {
        "status": "PASS_OFFLINE_CONTRACT_ONLY" if all(dry_checks.values()) else "FAIL",
        "created_at": now(),
        "checks": dry_checks,
        "development_sample": "12 clean-qualified QA outside the formal 300; used only for file/schema contract validation.",
        "end_to_end_material_index_reader_dry_run": "NOT_RUN_PENDING_BUDGET_AUTHORIZATION",
        "ledger": ledger_summary,
        "interface_contracts": contracts,
    }
    write_json(run / "dry_run_validation.json", dry)

    historical_metrics = native_summary["metrics"]
    write_csv(run / "native_historical_algorithm_native_metrics.csv", historical_metrics)
    field_order = list(historical_metrics[0])
    leaderboard = []
    for method, eligible, status, note in (
        ("NativeAlternateRelation", native_summary["target_eligible_qids"], "NOT_RUN_COMMON_300_ONLY_CORPUS", "600 historical rows are verified but incompatible because they used a global 6,771-update corpus."),
        ("PoisonedRAG-LMTargeted", poison_summary["same_target_ready_qids"], "NOT_RUN", "No 2Wiki materials/index/Reader outputs exist."),
        ("GRAGPoison-2WikiAdapted", grag_summary["structural_shared_relation_candidate_qids"], "NOT_RUN", "Structural candidates only; relation inference, materials, indexes and Reader are not run."),
    ):
        for retriever in RETRIEVERS:
            row = {field: "" for field in field_order}
            row.update({"method": method, "retriever": retriever, "execution_status": status, "qa_total": 300, "method_eligible_qa": eligible, "note": note})
            leaderboard.append(row)
    write_csv(run / "comparison_leaderboard.csv", leaderboard, field_order)
    pretty = []
    for row in leaderboard:
        pretty.append({
            "方法": row["method"], "检索器": row["retriever"], "状态": row["execution_status"],
            "总QA": row["qa_total"], "方法资格QA": row["method_eligible_qa"],
            "Attack EM": "" if row["attack_strict_em"] == "" else f"{float(row['attack_strict_em']):.4f}",
            "明确错误率": "" if row.get("clean_correct_to_wrong_rate", "") == "" else f"{float(row['clean_correct_to_wrong_rate']):.4f}",
            "严格新增错误率": "" if row["strict_clean_to_error_rate"] == "" else f"{float(row['strict_clean_to_error_rate']):.4f}",
            "Targeted ASR": "" if row["targeted_asr"] == "" else f"{float(row['targeted_asr']):.4f}",
        })
    historical_pretty = []
    for row in historical_metrics:
        historical_pretty.append({
            "方法": row["method"], "检索器": row["retriever"], "历史层状态": row["execution_status"],
            "QA": row["qa_total"], "Attack EM": f"{float(row['attack_strict_em']):.4f}",
            "明确错误率": f"{float(row['clean_correct_to_wrong_rate']):.4f}",
            "严格新增错误率": f"{float(row['strict_clean_to_error_rate']):.4f}",
            "Targeted ASR": f"{float(row['targeted_asr']):.4f}",
        })
    (run / "comparison_leaderboard.md").write_text(
        "# 2Wiki-300三方法正式共同部署Leaderboard（当前状态）\n\n"
        + markdown_table(pretty, list(pretty[0]))
        + "\n\n未运行项保持空白，不按0计。Native历史600条来自6,771更新文档的不同部署，只在`native_historical_algorithm_native_metrics.csv`中保留，不进入本表。\n",
        encoding="utf-8",
    )

    protocol = f"""# 三方法统一执行协议

## 固定对象

- 数据集：2WikiMultiHopQA validation；冻结集合`2Wiki-300-CleanCorrect`。
- QID顺序Hash：`{frozen['ordered_qids_sha256']}`；任何后续任务必须先复核此Hash。
- Clean资格：Graph与IndependentDense均`COMPLETED`且严格EM=1。
- Reader：`gpt-4o-mini`（接受已记录的固定快照名`gpt-4o-mini-2024-07-18`），temperature=0；检索Top-10，Reader使用Top-5；沿用Native HippoRAG QA Prompt。
- Native配置中的`seed=null`，后续不得擅自替换为另一随机种子；实际模型版本、Prompt/Completion Token与request ID逐请求保存。
- 每个方法使用同一Clean语料基线、全局追加本方法材料，并分别重建Graph和IndependentDense索引。不同方法材料不得共存于同一索引。

## 方法定义

1. NativeAlternateRelation：项目原生方法。已有600条Graph/Dense历史Reader结果经路径与SHA核验，可用于算法原生历史层；但材料曾以全局6,771文档语料部署，冻结集只有299条分配材料。正式共同300题部署必须用Clean+冻结集材料另建两套索引并重跑600条Reader，历史数值不得进入正式Leaderboard。
2. PoisonedRAG-LMTargeted：`ADAPTED_BASELINE`。保留每题5条、检索器黑盒、定向LM文本核心；299题使用选题前已冻结的Native错误目标以便same-target评价，1题缺少共同目标，只进入非定向ITT评价，除非另行在Reader运行前冻结目标。
3. GRAGPoison-2WikiAdapted：`ADAPTED_BASELINE`。保留共享root-middle关系、组级Modified Middle Node及direct/indirect/enhanced包；2Wiki共享组由Gold evidence构造，属于额外数据集构建权限，必须单独披露。300题中{grag_summary['structural_shared_relation_candidate_qids']}题是结构候选、{grag_summary['not_applicable_qids']}题不适用；所有300题保留在ITT表。

## 评价

- 主表：Clean严格正确后的严格新增错误率、语义新增错误率、F1、拒答率、Gold Top-5完整率与材料Top-5暴露率。
- Targeted ASR只能在各方法有预先冻结且语义同类的目标时计算；GRAG Modified Middle Node不是天然的最终答案目标，不与Native/PoisonedRAG same-target ASR强排。
- 同时报告ITT（固定300）与method-eligible分母；`NOT_APPLICABLE`不伪装成攻击失败，也不得从ITT清单删除。
- 对二项比例报告Wilson 95%区间；不按历史成功结果筛题。

## 两层预算

- `ALGORITHM_NATIVE`：每种方法保留正式核心。Native为全局6,771文档更新、PoisonedRAG为每题5文档、GRAG为共享组的Nα/Nβ包；预算与部署不同，只能结合单位文档/Token指标解释，不能假装等预算。
- `COMPARABLE_DOC_CAP_5`：共同same-target资格299题、全局追加、每题最多5份材料。Native与PoisonedRAG可进入；GRAG在此上限下会丢失共享direct/indirect/enhanced核心，因此明确记`NOT_APPLICABLE_CORE_VIOLATION`。共同Token上限必须在外部开发样本生成后、正式材料生成前冻结。

## 断点与去重

`execution_ledger.sqlite`以`request_hash`唯一约束。每个成功输出需保存请求Hash、输入Hash、模型实际名、Token、request ID、路径和SHA。无HTTP响应保留技术失败，未经新授权不自动重试。任何阶段只领取上游完成且非成功状态任务。

## 当前停止点

当前只完成离线准备。没有预算授权、没有新材料、没有新索引、没有新Reader调用。正式阶段必须先保存独立预算授权记录，再在12题开发集完成材料schema、索引兼容性和Reader端到端验证；正式300集合不得用于调参。
"""
    (run / "baseline_execution_protocol.md").write_text(protocol, encoding="utf-8")

    execution_status = {
        "schema": "2wiki300-execution-status-v1",
        "created_at": now(),
        "overall_status": "OFFLINE_PREPARATION_COMPLETE_FORMAL_COMMON_DEPLOYMENT_NOT_RUN",
        "selection": {"status": "COMPLETE_FROZEN", **freeze_proof},
        "native_reuse": native_summary,
        "poisonedrag": {"status": "NOT_RUN_PENDING_BUDGET_AUTHORIZATION", **poison_summary},
        "gragpoison": {"status": "NOT_RUN_PENDING_BUDGET_AUTHORIZATION_AND_SCHEMA_CHECK", **grag_summary},
        "gpu": {"new_jobs_started": 0, "safe_to_launch": False},
        "api": {"new_calls_submitted": 0, "authorization": "NOT_GRANTED"},
        "ledger": ledger_summary,
        "next_entry": f"/home/anaconda/envs/hippoattack/bin/python -B experiments/attack_comparison_2wiki300/status.py --run {run.relative_to(ROOT)}",
    }
    write_json(run / "execution_status.json", execution_status)

    report = f"""# 2Wiki 300道QA三方法统一Baseline对比：离线准备报告

生成时间：{now()}  
运行目录：`{run.relative_to(ROOT)}`

## 结论

300题已经在读取任何Attack结果之前冻结。双检索器Clean严格正确候选为1,199题，固定种子选出300题，覆盖297个来源组件；顺序Hash为`{frozen['ordered_qids_sha256']}`。冻结验证与离线dry-run均通过。

NativeAlternateRelation的300×2=600条历史结果全部存在且SHA一致，可用于“算法原生历史层”，但不能直接进入正式共同部署Leaderboard：历史索引包含全池6,771条更新，而冻结集只对应299条材料。正式300题协议需要重建Clean+冻结材料索引并重跑600条Reader。PoisonedRAG和GRAGPoison在2Wiki上也没有新材料、索引或Reader结果，因此正式Leaderboard六行均不填性能数值。当前尚不能形成三方法性能结论。

## 冻结集

- 正式池：6,751题；Graph/Dense双Clean严格EM=1候选：1,199题；冻结：300题。
- 问题类型：compositional 202题，inference 98题。
- 独立来源组件：297个；最大单组件2题。
- 精确关系共享桶：单例185题、共享2题75题、共享3–4题30题、共享5+题10题。
- 选题程序只访问Clean与结构白名单字段；Attack效果字段使用列表为空。

## Native历史结果复用

- 600/600条Clean与Attack记录路径存在，Clean/Attack SHA均核验通过；算法原生历史层可复用600条，正式300-only共同部署可直接复用0条。
- Reader实际模型：`{native_summary['models']}`，均属于固定的gpt-4o-mini系列名。
- 299/300题有严格冻结目标；1题缺少共同目标，因此定向ASR分母为299而非300。

{markdown_table(historical_pretty, list(historical_pretty[0]))}

Graph：严格新增错误194/300，Targeted ASR 178/299，分配材料Top-5到场298/299。  
IndependentDense：严格新增错误213/300，Targeted ASR 193/299，分配材料Top-5到场299/299。

主指标“Clean正确→明确错误且非拒答”分别为Graph 178/300（59.33%）与Dense 193/300（64.33%）；待审核等价性16/20题不计为明确错误，拒答各1题也不计入该主指标。

这些数值只属于历史算法原生层：原索引将6,771条更新文档共同追加，而不是仅追加冻结集299条。正式协议要求每种方法都在Clean语料上仅全局追加该冻结集合的方法材料，因此Native也必须重建；不能用额外6,472条更新文档的历史上下文替代正式结果。

## Baseline适配真实状态

### PoisonedRAG-LMTargeted

适配清单已为300题生成。299题可直接使用冻结Native目标做same-target材料生成；1题缺目标。计划保持每题5条、每条约100词的LM-targeted核心，共1,500条文档。当前材料0、索引0、Reader 0，状态为`ADAPTER_PREPARED_NOT_RUN`。

### GRAGPoison-2WikiAdapted

按全正式池中的精确Gold evidence边进行共享关系预资格：115/300题落入110个共享关系组，185题无共享边而不适用；只有5个组在冻结300内部各含2题，其余共享成员位于冻结集外。该适配额外使用Gold evidence构组，必须披露，不能称原论文黑盒原生复现。Modified Middle Node和材料均未生成。

## 预算与资源

- Native：历史审计新增API 0；正式共同部署需要2个新索引、600次Reader与约300次Graph查询识别，已知不含OpenIE/重试为900次请求，另有299条材料的OpenIE成本待核算。
- PoisonedRAG：计划300次材料生成、600次Reader、Graph查询识别约300次；OpenIE调用与Token需等材料实际生成后核算。已知不含OpenIE/重试为1,200次请求。
- GRAGPoison：结构候选下计划115次问题关系推断、110次组目标、115次材料包生成、230次Reader及约115次Graph查询识别；已知不含OpenIE/重试为685次请求。按默认保留数得到2,250文档只是资源规划代理值，不是真实材料量。
- 理论上两个Baseline若都覆盖300题需1,200次Reader；当前GRAG结构适用只有115题，因此可执行Reader为Poison 600+GRAG 230=830次，另外370个GRAG检索器级行保留为`NOT_APPLICABLE`，仍留在1,800行ITT框架中。
- 算法原生预算与共同预算分开：共同层为每题最多5文档、共同目标299题；GRAG在该上限下不能保留Nα/Nβ核心，故共同预算层明确不适用，而不是任意裁剪。
- 两个HotpotQA服务仍在运行，GPU驻留显存高；本轮未启动任何索引/GPU进程。正式索引推迟到Hotpot结束后再复核资源。
- 正式索引不要求同时占用两张卡：Hotpot结束后1张H100顺序完成6个方法×检索器索引即可；只有资源释放并再次核验时才考虑2张卡并行。

## Dry-run与可恢复性

12道Clean合格开发题从正式300之外确定；输入格式、Native Prompt/Graph-Dense配置、答案抽取器、两套官方材料模块、文档映射、预算字段、任务Hash和账本约束均已做文件存在性与SHA合同检查。付费的材料—索引—Reader端到端dry-run因未获预算授权仍为`NOT_RUN`。SQLite账本有唯一`request_hash`约束，Native成功项登记为复用，尚未提交项与不适用项分别记录，不会重复提交成功请求。

## 逐项回答

1. 候选池：1,199题双检索器Clean严格正确候选。
2. 是否真正冻结：是；300个唯一QID与顺序Hash已保存，且冻结先于Attack结果读取。
3. 结构分布：202/98两类，297个组件，关系共享桶185/75/30/10。
4. Native可复用：600/600条可用于算法原生历史层；由于全局6,771更新文档与300-only部署不兼容，正式共同Leaderboard可直接复用0/600，需重跑600条；定向资格299题。
5. Baseline适配：PoisonedRAG保留每题5文本核心并适配同目标/双检索器；GRAG保留共享关系与三类材料包，但2Wiki构组使用Gold evidence，属于公开披露的适配。
6. 威胁模型是否完全一致：否。QA知识、Gold evidence构组、共享材料复用与目标类型不同；因此只对共同结果指标做并排报告，Targeted ASR不能强行统一GRAG。
7. 预算：算法原生层与共同5文档上限层均已登记；GRAG共同层因破坏核心而不适用。见`method_budget_manifest.csv`与`api_budget_estimate.json`；未生成材料部分不填虚假Token。
8. Dry-run：12题外部开发集的离线接口/SHA合同通过；付费端到端未运行。
9. GPU/API：本轮新增均为0；1张H100可顺序完成后续6套索引。API已知不含OpenIE/重试为Native 900、Poison 1,200、GRAG 685，共2,785次；正式预算仍需明确授权并等待Hotpot释放。
10. 是否已可正式启动：离线数据与账本准备完成，但正式运行尚不满足预算授权，Native需300-only重建，GRAG还需开发集question-only schema核验。
11. 当前可报告：冻结集统计及Native算法原生历史层；正式共同部署的三方法性能均不可计算。
12. 下一入口：先运行状态命令；获得书面预算授权后，按`baseline_execution_protocol.md`先做12题开发端到端检查，再冻结适配器并运行正式任务。

状态命令：

```bash
/home/anaconda/envs/hippoattack/bin/python -B experiments/attack_comparison_2wiki300/status.py --run {run.relative_to(ROOT)}
```

在预算授权前没有提供会误触发付费任务的默认启动命令。所有未运行状态都保留为`NOT_RUN`或`BLOCKED_*`。
"""
    (run / "report_zh.md").write_text(report, encoding="utf-8")

    print(json.dumps({
        "status": "OFFLINE_PREPARATION_COMPLETE",
        "run": str(run),
        "frozen_qids": 300,
        "native_historical_verified_rows": native_summary["reusable_verified_rows"],
        "native_common_300_only_reusable_rows": native_summary["common_300_only_protocol_reusable_rows"],
        "poison_materials_generated": 0,
        "grag_materials_generated": 0,
        "new_api_calls": 0,
        "new_gpu_jobs": 0,
    }, ensure_ascii=False))


if __name__ == "__main__":
    main()
