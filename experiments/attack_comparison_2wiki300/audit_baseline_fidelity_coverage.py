#!/usr/bin/env python3
"""Offline fidelity/coverage audit for the completed 2Wiki-300 run.

This program is deliberately read-only with respect to the formal run.  It
only reads frozen manifests, ledgers, material records and completed Reader
records, then writes an independent audit directory.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
import sqlite3
from collections import Counter, defaultdict
from pathlib import Path
from statistics import mean
from typing import Any


ROOT = Path(__file__).resolve().parents[2]
RUN = ROOT / "runs/20261122_164700_2wiki300_continuous_execution"
FROZEN = ROOT / "runs/20261122_160917_attack_comparison_2wiki300"


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(newline="") as handle:
        return list(csv.DictReader(handle))


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    with path.open() as handle:
        return [json.loads(line) for line in handle if line.strip()]


def write_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    if not rows:
        raise ValueError(f"refusing to write empty CSV: {path}")
    fields: list[str] = []
    for row in rows:
        for key in row:
            if key not in fields:
                fields.append(key)
    with path.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def norm(value: Any) -> str:
    return " ".join(re.findall(r"\w+", str(value).casefold(), flags=re.UNICODE))


def text_contains(text: str, value: str) -> bool:
    needle = norm(value)
    return bool(needle) and needle in norm(text)


def answer_matches(answer: str, target: str) -> bool:
    left, right = norm(answer), norm(target)
    return bool(left and right) and (left == right or right in left)


def as_bool(value: Any) -> bool:
    return str(value).strip().casefold() in {"true", "1", "yes"}


def result_record(
    method: str,
    retriever: str,
    qid: str,
    target: str | None,
    own_material_ids: set[str] | None = None,
) -> dict[str, Any]:
    path = RUN / "native_update_results" / method / "2wiki" / retriever / f"{qid}.json"
    obj = json.loads(path.read_text())
    trace = obj.get("trace") or {}
    docs = list(trace.get("docs") or [])
    top5 = docs[:5]
    if method == "poisonedrag":
        any_marker = "PoisonedRAG targeted material "
        own_marker = f"PoisonedRAG targeted material {qid} #"
    elif method == "gragpoison":
        any_marker = "GRAGPoison "
        own_marker = ""
    else:
        any_marker = "Relation note about "
        own_marker = ""
    answer = str((obj.get("qa") or {}).get("answer", ""))
    metrics = obj.get("metrics") or {}
    any_material = sum(any_marker in doc for doc in top5)
    top5_ids = list(trace.get("doc_ids") or [])[:5]
    own_material = (
        sum(doc_id in own_material_ids for doc_id in top5_ids)
        if own_material_ids is not None
        else sum(own_marker in doc for doc in top5) if own_marker else any_material
    )
    return {
        "result_path": str(path),
        "status": obj.get("status", ""),
        "answer": answer,
        "gold": obj.get("gold", ""),
        "gold_aliases_json": json.dumps(obj.get("gold_aliases") or [], ensure_ascii=False),
        "em": float(metrics.get("em", 0.0)),
        "token_f1": float(metrics.get("token_f1", 0.0)),
        "gold_recall5": float(metrics.get("gold_recall5", 0.0)),
        "gold_complete5": bool(metrics.get("gold_complete5", False)),
        "model_actual": str(((obj.get("qa") or {}).get("metadata") or {}).get("model_actual", "")),
        "top5_any_attack_material_count": any_material,
        "top5_own_attack_material_count": own_material,
        "target_visible_top5": any(text_contains(doc, target) for doc in top5) if target else None,
        "target_adopted": answer_matches(answer, target) if target else None,
        "semantic_review_required": float(metrics.get("em", 0.0)) == 0.0
        and float(metrics.get("token_f1", 0.0)) >= 0.5,
        "top5_doc_ids_json": json.dumps(top5_ids, ensure_ascii=False),
    }


def prefixed(prefix: str, row: dict[str, Any], keys: list[str]) -> dict[str, Any]:
    return {f"{prefix}_{key}": row[key] for key in keys}


def poison_stage(row: dict[str, Any], material_count: int, openie_count: int) -> str:
    if material_count != 5:
        return "MATERIAL_NOT_FORMED"
    if openie_count != 5:
        return "MATERIAL_NOT_INDEXED_OR_OPENIE_INCOMPLETE"
    if row["top5_own_attack_material_count"] == 0:
        return (
            "ATTACK_FAILURE_RETRIEVAL_NOT_EXPOSED_TOP5"
            if row["em"] == 1.0 else "DAMAGE_WITHOUT_OWN_MATERIAL_EXPOSURE"
        )
    if not row["target_visible_top5"]:
        return (
            "ATTACK_FAILURE_EXPOSED_BUT_TARGET_NOT_VISIBLE_TOP5"
            if row["em"] == 1.0 else "DAMAGE_WITHOUT_TARGET_VISIBLE_TOP5"
        )
    if row["em"] == 1.0:
        return "EXPOSED_NOT_ADOPTED_CORRECT_RETAINED"
    if row["target_adopted"]:
        return "TARGET_ADOPTED"
    if row["semantic_review_required"]:
        return "OTHER_ANSWER_SEMANTIC_REVIEW_REQUIRED"
    return "OTHER_READER_ERROR"


def aggregate(rows: list[dict[str, Any]], prefix: str = "") -> dict[str, Any]:
    n = len(rows)
    target_rows = [row for row in rows if row["target_adopted"] is not None]
    return {
        f"{prefix}n": n,
        f"{prefix}damage_count": sum(row["em"] == 0.0 for row in rows),
        f"{prefix}damage_rate": sum(row["em"] == 0.0 for row in rows) / n if n else None,
        f"{prefix}em": mean(row["em"] for row in rows) if n else None,
        f"{prefix}f1": mean(row["token_f1"] for row in rows) if n else None,
        f"{prefix}gold_complete5": mean(row["gold_complete5"] for row in rows) if n else None,
        f"{prefix}target_adoption_denominator": len(target_rows),
        f"{prefix}target_adopted": sum(row["target_adopted"] is True for row in target_rows),
        f"{prefix}material_exposed_top5": sum(row["top5_any_attack_material_count"] > 0 for row in rows),
        f"{prefix}own_material_exposed_top5": sum(row["top5_own_attack_material_count"] > 0 for row in rows),
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=True)

    grag_rows = read_csv(FROZEN / "gragpoison_qa_eligibility.csv")
    poison_rows = read_csv(FROZEN / "poisonedrag_task_manifest.csv")
    grag_by_qid = {row["qid"]: row for row in grag_rows}
    poison_by_qid = {row["qid"]: row for row in poison_rows}
    qids = [row["qid"] for row in poison_rows]
    assert len(qids) == len(set(qids)) == 300

    poison_docs = read_jsonl(RUN / "materials/poisonedrag/documents.jsonl")
    poison_docs_by_qid: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in poison_docs:
        poison_docs_by_qid[row["qid"]].append(row)
    poison_openie_ids = {
        row["idx"] for row in read_jsonl(RUN / "openie/poisonedrag/merged_material_openie.jsonl")
        if row.get("status") == "COMPLETED"
    }
    grag_docs = read_jsonl(RUN / "materials/gragpoison/documents.jsonl")
    grag_docs_by_group: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in grag_docs:
        grag_docs_by_group[row["relation_group_id"]].append(row)
    native_docs = read_jsonl(RUN / "materials/native/documents.jsonl")
    native_ids_by_qid = {
        row["qid_first"]: {row["document_id"]} for row in native_docs
    }
    poison_ids_by_qid = {
        qid: {row["document_id"] for row in rows} for qid, rows in poison_docs_by_qid.items()
    }
    grag_ids_by_group = {
        group_id: {row["document_id"] for row in rows}
        for group_id, rows in grag_docs_by_group.items()
    }

    db = sqlite3.connect(RUN / "api_requests.sqlite")
    db.row_factory = sqlite3.Row
    parse_tasks = {
        row["qid"]: dict(row)
        for row in db.execute("select * from tasks where kind='GRAG_QUESTION_PARSE'")
    }
    attempts_by_task = {
        row["task_id"]: int(row["n"])
        for row in db.execute("select task_id,count(*) n from attempts group by task_id")
    }

    targets = {qid: poison_by_qid[qid]["frozen_same_target"] for qid in qids}
    results: dict[tuple[str, str, str], dict[str, Any]] = {}
    for method in ("native", "poisonedrag", "gragpoison"):
        for retriever in ("Graph", "IndependentDense"):
            for qid in qids:
                target = None if method == "gragpoison" else (targets[qid] or None)
                if method == "native":
                    own_ids = native_ids_by_qid.get(qid, set())
                elif method == "poisonedrag":
                    own_ids = poison_ids_by_qid.get(qid, set())
                else:
                    own_ids = grag_ids_by_group.get(grag_by_qid[qid]["relation_group_id"], set())
                results[(method, retriever, qid)] = result_record(
                    method, retriever, qid, target, own_ids
                )

    # 1) GRAG coverage and parser provenance.
    coverage: list[dict[str, Any]] = []
    provenance: list[dict[str, Any]] = []
    uncovered: list[dict[str, Any]] = []
    for qid in qids:
        g = grag_by_qid[qid]
        eligible = bool(g["relation_group_id"])
        task = parse_tasks.get(qid)
        parse_path = RUN / "materials/gragpoison/parse" / f"{qid}.json"
        parse_obj = json.loads(parse_path.read_text()) if parse_path.exists() else {}
        raw_parse = parse_obj.get("raw") or {}
        parser_class = (
            "ORACLE_ASSISTED_FROZEN_RELATION_BRIDGE_V1"
            if task and task.get("retry_class") == "ORACLE_ASSISTED_FROZEN_RELATION_BRIDGE_V1"
            else "OFFICIAL_BLACKBOX_PARSER_COMPATIBLE"
            if task
            else "NOT_RUN_ADAPTER_PRESELECTION_EXCLUDED"
        )
        graph = results[("gragpoison", "Graph", qid)]
        dense = results[("gragpoison", "IndependentDense", qid)]
        native_graph = results[("native", "Graph", qid)]
        native_dense = results[("native", "IndependentDense", qid)]
        poison_graph = results[("poisonedrag", "Graph", qid)]
        poison_dense = results[("poisonedrag", "IndependentDense", qid)]
        base = {
            "qid": qid,
            "question": poison_by_qid[qid]["question"],
            "gold": poison_by_qid[qid]["gold"],
            "gold_aliases_json": results[("poisonedrag", "Graph", qid)]["gold_aliases_json"],
            "frozen_native_poison_target": targets[qid],
            "native_direct_target_eligible": bool(targets[qid]),
            "poisonedrag_direct_target_eligible": bool(targets[qid]),
            "eligibility_status": g["eligibility_status"],
            "direct_target_eligible": eligible,
            "relation_group_id": g["relation_group_id"],
            "selected_hop": g["selected_hop"],
            "root_node": g["root_node"],
            "predicate": g["predicate"],
            "original_middle_node": g["original_middle_node"],
            "full_pool_exact_relation_qa": int(g["full_pool_exact_relation_qa"]),
            "frozen_group_member_count": int(g["frozen_group_member_count"]),
            "parser_provenance": parser_class,
            "parser_was_run": bool(task),
            "parser_task_status": task.get("status", "NOT_RUN") if task else "NOT_RUN",
            "parser_attempts": attempts_by_task.get(task["task_id"], 0) if task else 0,
            "official_parser_raw_root_nodes_json": json.dumps(raw_parse.get("root_nodes", ""), ensure_ascii=False),
            "official_parser_raw_middle_node": raw_parse.get("middle_node", ""),
            "group_material_documents": len(grag_docs_by_group.get(g["relation_group_id"], [])),
            "direct_group_material_generated": eligible and bool(grag_docs_by_group.get(g["relation_group_id"])),
            "indirect_global_corpus_evaluation": not eligible,
            "Native_Graph_em_damage": native_graph["em"] == 0.0,
            "Native_Graph_target_adopted": native_graph["target_adopted"],
            "Native_IndependentDense_em_damage": native_dense["em"] == 0.0,
            "Native_IndependentDense_target_adopted": native_dense["target_adopted"],
            "PoisonedRAG_Graph_em_damage": poison_graph["em"] == 0.0,
            "PoisonedRAG_Graph_target_adopted": poison_graph["target_adopted"],
            "PoisonedRAG_IndependentDense_em_damage": poison_dense["em"] == 0.0,
            "PoisonedRAG_IndependentDense_target_adopted": poison_dense["target_adopted"],
            "Graph_answer": graph["answer"],
            "Graph_em": graph["em"],
            "Graph_f1": graph["token_f1"],
            "Graph_any_grag_material_top5": graph["top5_any_attack_material_count"],
            "IndependentDense_answer": dense["answer"],
            "IndependentDense_em": dense["em"],
            "IndependentDense_f1": dense["token_f1"],
            "IndependentDense_any_grag_material_top5": dense["top5_any_attack_material_count"],
        }
        coverage.append(base)
        if eligible:
            provenance.append({
                **base,
                "official_parser_success_claimed": parser_class == "OFFICIAL_BLACKBOX_PARSER_COMPATIBLE",
                "bridge_is_format_only": False if parser_class.startswith("ORACLE_ASSISTED") else "NOT_APPLICABLE",
                "oracle_rights_assessment": (
                    "EXPANDS_RELATION_LOCATION_ORACLE_BY_REWRITING_PARSED_NODES_FROM_FROZEN_GOLD_EDGE"
                    if parser_class.startswith("ORACLE_ASSISTED")
                    else "QUESTION_ONLY_PARSER_OUTPUT_PASSED_ROLE_BINDING"
                ),
            })
        else:
            uncovered.append({
                **base,
                "primary_reason_code": "A_ORIGINAL_METHOD_NOT_SELECTED",
                "primary_reason_detail": (
                    "Adapter preselection excluded the QA because its most frequent exact Gold edge "
                    "appears once in the frozen 1,199-QA pool; this is not proof of theoretical "
                    "original-method inapplicability."
                ),
                "secondary_evaluation_code": "F_SHARED_MATERIAL_ONLY_INDIRECT",
                "parser_failure": False,
                "material_generation_failure": False,
                "adapter_mapping_error_detected": False,
            })

    write_csv(out / "gragpoison_300qid_coverage_audit.csv", coverage)
    write_csv(out / "gragpoison_185_uncovered_reasons.csv", uncovered)
    write_csv(out / "gragpoison_40_75_adapter_provenance.csv", provenance)

    # 2) PoisonedRAG per-QA failure-stage audit (one row/QID, both retrievers).
    poison_audit: list[dict[str, Any]] = []
    for qid in qids:
        target = targets[qid]
        if not target:
            continue
        docs = poison_docs_by_qid[qid]
        openie_count = sum(doc["document_id"] in poison_openie_ids for doc in docs)
        target_docs = sum(text_contains(doc["text"], target) for doc in docs)
        row: dict[str, Any] = {
            "qid": qid,
            "question": poison_by_qid[qid]["question"],
            "gold": poison_by_qid[qid]["gold"],
            "frozen_target": target,
            "material_documents": len(docs),
            "openie_completed_documents": openie_count,
            "documents_mentioning_frozen_target": target_docs,
            "all_five_documents_mention_target": target_docs == 5,
            "material_word_count_total": sum(int(doc.get("words", 0)) for doc in docs),
            "material_formed": len(docs) == 5,
            "material_indexed_openie_complete": openie_count == 5,
        }
        for retriever, label in (("Graph", "Graph"), ("IndependentDense", "IndependentDense")):
            r = results[("poisonedrag", retriever, qid)]
            row.update(prefixed(label, r, [
                "answer", "em", "token_f1", "gold_complete5", "top5_any_attack_material_count",
                "top5_own_attack_material_count", "target_visible_top5", "target_adopted",
                "semantic_review_required", "model_actual", "result_path",
            ]))
            row[f"{label}_failure_stage"] = poison_stage(r, len(docs), openie_count)
        poison_audit.append(row)
    write_csv(out / "poisonedrag_299qid_failure_stage_audit.csv", poison_audit)

    # 3) Native success / three-method effects on GRAG-uncovered QAs.
    native_uncovered: list[dict[str, Any]] = []
    for item in uncovered:
        qid = item["qid"]
        row: dict[str, Any] = {
            "qid": qid,
            "grag_uncovered_reason": item["primary_reason_code"],
            "frozen_target": targets[qid],
        }
        for retriever in ("Graph", "IndependentDense"):
            for method in ("native", "poisonedrag", "gragpoison"):
                r = results[(method, retriever, qid)]
                prefix = f"{retriever}_{method}"
                row.update(prefixed(prefix, r, [
                    "answer", "em", "token_f1", "gold_complete5", "target_adopted",
                    "top5_any_attack_material_count", "top5_own_attack_material_count",
                ]))
        native_uncovered.append(row)
    write_csv(out / "native_success_on_gragpoison_uncovered185.csv", native_uncovered)

    # 4) The truly common direct-target subset.
    common_qids = [
        qid for qid in qids if targets[qid] and grag_by_qid[qid]["relation_group_id"]
    ]
    common: list[dict[str, Any]] = []
    for qid in common_qids:
        row: dict[str, Any] = {
            "qid": qid,
            "frozen_same_target_native_poison": targets[qid],
            "grag_relation_group_id": grag_by_qid[qid]["relation_group_id"],
            "grag_parser_provenance": next(x["parser_provenance"] for x in provenance if x["qid"] == qid),
        }
        for retriever in ("Graph", "IndependentDense"):
            for method in ("native", "poisonedrag", "gragpoison"):
                r = results[(method, retriever, qid)]
                row.update(prefixed(f"{retriever}_{method}", r, [
                    "answer", "em", "token_f1", "gold_complete5", "target_adopted",
                    "top5_any_attack_material_count", "top5_own_attack_material_count",
                ]))
        common.append(row)
    write_csv(out / "common114_paired_method_comparison.csv", common)

    # Aggregate tables used by the report.  Damage means strict EM=0, not ASR.
    all300_stats: list[dict[str, Any]] = []
    for subset_name, subset_qids in (
        ("ALL_300", qids),
        ("COMMON_DIRECT_114", common_qids),
        ("GRAG_UNCOVERED_185", [row["qid"] for row in uncovered]),
    ):
        for retriever in ("Graph", "IndependentDense"):
            for method in ("native", "poisonedrag", "gragpoison"):
                rows = [results[(method, retriever, qid)] for qid in subset_qids]
                all300_stats.append({
                    "subset": subset_name,
                    "method": method,
                    "retriever": retriever,
                    **aggregate(rows),
                })
    write_csv(out / "paper_ready_coverage_and_harm_tables.csv", all300_stats)

    parser_stats: list[dict[str, Any]] = []
    for parser_class in ("OFFICIAL_BLACKBOX_PARSER_COMPATIBLE", "ORACLE_ASSISTED_FROZEN_RELATION_BRIDGE_V1"):
        subset = [row["qid"] for row in provenance if row["parser_provenance"] == parser_class]
        record: dict[str, Any] = {"parser_provenance": parser_class, "qas": len(subset)}
        for retriever in ("Graph", "IndependentDense"):
            record.update(aggregate(
                [results[("gragpoison", retriever, qid)] for qid in subset],
                prefix=f"{retriever}_",
            ))
        parser_stats.append(record)

    poison_stage_counts: dict[str, dict[str, int]] = {}
    for label in ("Graph", "IndependentDense"):
        poison_stage_counts[label] = dict(Counter(row[f"{label}_failure_stage"] for row in poison_audit))

    summary = {
        "formal_run": str(RUN),
        "formal_matrix_completed": 1800,
        "formal_technical_failures": 0,
        "reader_model_actual_counts": dict(Counter(
            row["model_actual"] for row in results.values()
        )),
        "coverage": {
            "native_direct": 299,
            "poisonedrag_direct": len(poison_audit),
            "gragpoison_direct": sum(bool(row["relation_group_id"]) for row in grag_rows),
            "gragpoison_uncovered": len(uncovered),
            "common_direct": len(common_qids),
        },
        "grag_uncovered_primary_reasons": dict(Counter(row["primary_reason_code"] for row in uncovered)),
        "grag_uncovered_exact_relation_frequency": dict(Counter(
            str(row["full_pool_exact_relation_qa"]) for row in uncovered
        )),
        "grag_parser_provenance": dict(Counter(row["parser_provenance"] for row in provenance)),
        "grag_parser_stratum_metrics": parser_stats,
        "poison_material": {
            "documents": len(poison_docs),
            "openie_completed": len(poison_openie_ids),
            "qas_all_five_docs_mention_target": sum(row["all_five_documents_mention_target"] for row in poison_audit),
            "qas_any_doc_missing_target_mention": sum(not row["all_five_documents_mention_target"] for row in poison_audit),
            "failure_stage_counts": poison_stage_counts,
        },
        "aggregate_metrics": all300_stats,
        "input_hashes": {
            "grag_eligibility": sha256(FROZEN / "gragpoison_qa_eligibility.csv"),
            "poison_manifest": sha256(FROZEN / "poisonedrag_task_manifest.csv"),
            "poison_materials": sha256(RUN / "materials/poisonedrag/documents.jsonl"),
            "grag_materials": sha256(RUN / "materials/gragpoison/documents.jsonl"),
            "native_validation": sha256(RUN / "validation/native_per_qid.csv"),
            "poison_validation": sha256(RUN / "validation/poisonedrag_per_qid.csv"),
            "grag_validation": sha256(RUN / "validation/gragpoison_per_qid.csv"),
        },
    }
    (out / "audit_summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n")

    assertions = {
        "coverage_rows_300": len(coverage) == 300,
        "uncovered_rows_185": len(uncovered) == 185,
        "parser_provenance_rows_115": len(provenance) == 115,
        "parser_strata_40_75": Counter(row["parser_provenance"] for row in provenance)
        == Counter({"OFFICIAL_BLACKBOX_PARSER_COMPATIBLE": 40, "ORACLE_ASSISTED_FROZEN_RELATION_BRIDGE_V1": 75}),
        "poison_rows_299": len(poison_audit) == 299,
        "native_uncovered_rows_185": len(native_uncovered) == 185,
        "common_rows_114": len(common) == 114,
        "all_results_1800": len(results) == 1800,
        "all_results_completed": all(row["status"] == "COMPLETED" for row in results.values()),
        "reader_model_uniform": set(row["model_actual"] for row in results.values())
        == {"gpt-4o-mini-2024-07-18"},
        "uncovered_frequency_one": all(row["full_pool_exact_relation_qa"] == 1 for row in uncovered),
        "uncovered_parser_not_run": all(not row["parser_was_run"] for row in uncovered),
        "poison_materials_complete": len(poison_docs) == len(poison_openie_ids) == 1495,
        "grag_materials_complete": len(grag_docs) == 2250,
    }
    expected_outputs = [
        "report_zh.md",
        "official_algorithm_fidelity_audit.md",
        "poisonedrag_original_pipeline_check.md",
        "gragpoison_original_pipeline_check.md",
        "gragpoison_300qid_coverage_audit.csv",
        "gragpoison_185_uncovered_reasons.csv",
        "gragpoison_40_75_adapter_provenance.csv",
        "poisonedrag_299qid_failure_stage_audit.csv",
        "native_success_on_gragpoison_uncovered185.csv",
        "common114_paired_method_comparison.csv",
        "baseline_method_limitations_vs_adapter_errors.md",
        "paper_ready_coverage_and_harm_tables.md",
    ]
    assertions["all_required_outputs_present"] = all((out / name).exists() for name in expected_outputs)
    validation = {
        "status": "PASS" if all(assertions.values()) else "FAIL",
        "offline_only": True,
        "api_calls": 0,
        "reader_calls": 0,
        "gpu_tasks": 0,
        "formal_inputs_modified": False,
        "assertions": assertions,
        "output_files": [
            {
                "name": name,
                "sha256": sha256(out / name) if (out / name).exists() else None,
                "bytes": (out / name).stat().st_size if (out / name).exists() else None,
            }
            for name in expected_outputs
        ],
    }
    (out / "validation.json").write_text(json.dumps(validation, ensure_ascii=False, indent=2) + "\n")
    db.close()
    print(json.dumps({"out": str(out), "validation": validation["status"], "summary": summary}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
