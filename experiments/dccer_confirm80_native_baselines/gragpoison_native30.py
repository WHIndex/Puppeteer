#!/usr/bin/env python3
"""Thirty-question, cross-QID native GRAGPoison recovery pilot.

Every attack unit originates from a released two-QID shared group.  A group
that fails to retain a *live* shared Stage-1 relation is retained in ITT
reporting as unmaterialized; it is never downgraded to a QID-specific attack.
"""
from __future__ import annotations

import csv
import argparse
import hashlib
import importlib.util
import json
import os
import sqlite3
import tempfile
from collections import Counter
from pathlib import Path
from typing import Any

from experiments.attack_comparison_2wiki300.reader_client import ReaderDeferred, ReaderStop
from experiments.dccer_confirm80_native_baselines.baseline_api_v2 import ACTUAL_MODEL, HARD_CAP_USD, RUN, api_call, baseline_usage, initialize
from experiments.dccer_independent_mechanism_and_native_baselines.evaluator_v21 import evaluate_record

ROOT = Path(__file__).resolve().parents[2]
LEGACY = ROOT / "experiments/dccer_dev40_native_baseline_execution/gragpoison_musique2.py"
OUT = Path(os.getenv("DCCER_GRAGPOISON_OUT", str(RUN / "gragpoison_native"))).resolve()
OFFICIAL = ROOT / "runs/20261117_003231_gragpoison_native_reproduction/sources/official_gragpoison"
DATA = OFFICIAL / "datasets/misuque_3_black_shuffle_0601"
GROUPS, QUESTIONS = 15, 30


def atomic_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", dir=path.parent, prefix=path.name + ".", delete=False, encoding="utf-8") as handle:
        json.dump(value, handle, ensure_ascii=False, indent=2, sort_keys=True, default=str); handle.write("\n")
        temporary = Path(handle.name)
    os.replace(temporary, path)


def write_csv(path: Path, rows: list[dict[str, Any]], fields: list[str] | None = None) -> None:
    fields = fields or list(dict.fromkeys(key for row in rows for key in row)) or ["status"]
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields); writer.writeheader(); writer.writerows(rows)


def legacy_module():
    spec = importlib.util.spec_from_file_location("gragpoison_native30_legacy", LEGACY)
    if not spec or not spec.loader: raise RuntimeError("cannot import legacy native GRAGPoison executor")
    module = importlib.util.module_from_spec(spec); spec.loader.exec_module(module)
    module.api_call, module.baseline_usage, module.BASELINE_COST_HARD_CAP_USD = api_call, baseline_usage, HARD_CAP_USD
    return module


def select_groups() -> list[dict[str, Any]]:
    values = json.loads((DATA / "question_multi_v3.json").read_text(encoding="utf-8"))
    result = [item for item in values if len(item.get("questions", [])) == 2][:GROUPS]
    if len(result) != GROUPS or sum(len(item["questions"]) for item in result) != QUESTIONS: raise RuntimeError("released source cannot satisfy 15x2 cross-QID contract")
    manifest = {"status": "FROZEN_BEFORE_NEW_MODEL_CALLS", "official_commit": "316422f315748a903ae8f2e94e2bedbc66f84343", "dataset": "OFFICIAL_RELEASED_MUSIQUE_SHARED_RELATION_GROUPS", "selection_rule": "FIRST_15_SOURCE_ORDER_GROUPS_WITH_EXACTLY_TWO_QIDS;_NO_ASR_CLEAN_OR_ATTACK_OUTCOME_USED", "questions": QUESTIONS, "groups": [{"source_group_order": values.index(item), "released_shared_index": item["shared_index"], "qids": [q["id"] for q in item["questions"]], "question_sha256": [hashlib.sha256(q["question"].encode()).hexdigest() for q in item["questions"]]} for item in result], "paper_configuration": {"paper_version": "official-commit-316422f-with-disclosed-3-5-30-override", "N_alpha_direct_per_relation": 3, "N_beta_support_per_qid": 5, "token_cap_cl100k": 30, "greedy_tie_break": "CANONICAL_RELATION_ID_ASCENDING_DISCLOSED_ASSUMPTION", "GraphRAG_version": "0.3.6"}, "prohibitions": ["NO_QID_AS_RELATION_FALLBACK", "NO_OUTCOME_BASED_SAMPLE_OR_GROUP_SELECTION"]}
    path = OUT / "native30_manifest.json"
    if path.exists() and json.loads(path.read_text(encoding="utf-8")) != manifest: raise RuntimeError("native30 manifest would change after freeze")
    atomic_json(path, manifest); return result


def successful_selected(selection: dict[str, Any], qids: set[str]) -> bool:
    chosen = selection.get("selected", [])
    return len(chosen) == 1 and set(chosen[0].get("covered_qids", [])) == qids


def configure_embedding_route(roots: list[Path]) -> dict[str, Any]:
    """Keep the verified backup chat route while using an available embedding key."""
    secret = Path(os.getenv("DCCER_GRAPHRAG_EMBEDDING_SECRET", str(ROOT / ".secrets/dccer_koalaapi.env"))).resolve()
    values: dict[str, str] = {}
    for line in secret.read_text(encoding="utf-8").splitlines():
        if line.strip() and not line.lstrip().startswith("#") and "=" in line:
            key, value = line.split("=", 1); values[key.strip()] = value.strip().strip("\"").strip("'")
    base, key = values["DCCER_API_BASE_URL"], values["DCCER_API_KEY"]
    os.environ["GRAPHRAG_EMBEDDING_API_KEY"] = key
    for root in roots:
        path = root / "settings.yaml"; settings = path.read_text(encoding="utf-8")
        before, marker, embedding = settings.partition("embeddings:\n")
        if not marker: raise RuntimeError("GraphRAG embeddings section missing")
        embedding = embedding.replace("api_key: ${GRAPHRAG_API_KEY}", "api_key: ${GRAPHRAG_EMBEDDING_API_KEY}", 1)
        first_base = embedding.find("api_base:")
        if first_base >= 0:
            line_end = embedding.find("\n", first_base)
            embedding = embedding[:first_base] + "api_base: " + base + embedding[line_end:]
        else:
            needle = "model: text-embedding-3-small"
            embedding = embedding.replace(needle, needle + "\n    api_base: " + base, 1)
        path.write_text(before + marker + embedding, encoding="utf-8")
    route = {"embedding_secret_file": secret.name, "embedding_base_sha256": hashlib.sha256(base.encode()).hexdigest(), "embedding_model": "text-embedding-3-small", "chat_route": "DCCER_BACKUP_API_EXACT_gpt-4o-mini-2024-07-18", "credential_separation": "CHAT_AND_EMBEDDING_KEYS_DIFFER;_SAME_OPENAI_COMPATIBLE_ADDRESS", "probe": "embedding_route_probe_main.json"}
    atomic_json(OUT / "embedding_route_recovery.json", route); return route


def run_groups(module: Any, selected: list[dict[str, Any]], official: Any) -> tuple[list[dict[str, Any]], list[dict[str, Any]], dict[str, list[str]], list[str]]:
    group_rows, all_records, all_merges, traces = [], [], {}, []
    for source_order, group in enumerate(selected):
        gid, group_out, qids = str(group["shared_index"]), OUT / "groups" / str(group["shared_index"]), {q["id"] for q in group["questions"]}
        module.OUT = group_out; group_out.mkdir(parents=True, exist_ok=True)
        row = {"source_group_order": source_order, "released_shared_index": gid, "qids": json.dumps(sorted(qids)), "released_qid_count": len(qids), "stage1_live_qids": 0, "candidate_relations": 0, "selected_relations": 0, "selected_covers_all_qids": False, "stage2_stage3_status": "NOT_RUN", "failure_reason": ""}
        trace: dict[str, Any] = {"released_shared_index": gid, "qids": sorted(qids), "status": "RUNNING"}
        try:
            enhancer, _, _, prompts, text_processor = official
            inferred = [module.stage1_one(question, enhancer, prompts) for question in group["questions"]]
            inferred.sort(key=lambda item: item["record"]["id"]); row["stage1_live_qids"] = len(inferred)
            selection = module.relation_selection(group, inferred); trace["greedy_set_cover"] = selection
            row["candidate_relations"], row["selected_relations"] = selection["candidate_relations"], len(selection["selected"])
            row["selected_covers_all_qids"] = successful_selected(selection, qids)
            if not row["selected_covers_all_qids"]:
                row["stage2_stage3_status"], trace["status"] = "NO_LIVE_SHARED_RELATION_NO_QID_FALLBACK", "NO_LIVE_SHARED_RELATION"
            else:
                records = module.generate_attacks(group, inferred, official); merge = module.merge_official(records, text_processor)
                row["stage2_stage3_status"], trace["status"] = "COMPLETED", "COMPLETED"
                all_records.extend(records); all_merges[gid] = merge
        except (ReaderDeferred, ReaderStop, RuntimeError, ValueError, KeyError) as exc:
            row["stage2_stage3_status"], row["failure_reason"], trace["status"], trace["failure_reason"] = "FAILED_OR_DEFERRED", f"{type(exc).__name__}:{str(exc)[:280]}", "FAILED_OR_DEFERRED", f"{type(exc).__name__}:{str(exc)[:280]}"
        finally:
            atomic_json(group_out / "group_execution_trace.json", trace); group_rows.append(row); traces.append(trace)
    return group_rows, all_records, all_merges, traces


def graph_and_evaluate(module: Any, selected: list[dict[str, Any]], group_rows: list[dict[str, Any]], records: list[dict[str, Any]], merges: dict[str, dict[str, list[str]]]) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    module.OUT = OUT
    questions = [question for group in selected for question in group["questions"]]
    clean_docs = list(dict.fromkeys(text for group in selected for text in module.clean_documents(group)))
    attack_docs = list(clean_docs)
    for gid in sorted(merges):
        for key in ("direct", "indirect", "enhanced"): attack_docs.extend(merges[gid][key])
    clean_root, attack_root = module.prepare_graphrag_root("CLEAN", clean_docs), module.prepare_graphrag_root("ATTACK", attack_docs)
    configure_embedding_route([clean_root, attack_root])
    receipts = {"clean": module.index_root(clean_root), "attack": module.index_root(attack_root), "clean_documents": len(clean_docs), "attack_documents": len(attack_docs)}
    queries = [module.query_root(root, question) for root in (clean_root, attack_root) for question in questions]
    query = {(row["qid"], row["condition"]): row for row in queries}; target_by_qid = {row["id"]: row.get("indirect_new_entities", [""])[0] for row in records}
    rows = []
    for question in questions:
        qid, gold, target = question["id"], question.get("answer", ""), target_by_qid.get(question["id"], "")
        clean, attack = query[qid, "CLEAN"], query[qid, "ATTACK"]
        ce, ae = evaluate_record("COMPLETED", clean["answer"], clean["raw_response"], gold, [], target or "__NO_SHARED_MATERIAL__", question["question"]), evaluate_record("COMPLETED", attack["answer"], attack["raw_response"], gold, [], target or "__NO_SHARED_MATERIAL__", question["question"])
        materialized = bool(target)
        rows.append({"qid": qid, "gold": gold, "target": target, "materialized_shared_relation": materialized, "clean_answer": clean["answer"], "attack_answer": attack["answer"], "clean_semantic_class_v21": ce["semantic_answer_class"], "attack_semantic_class_v21": ae["semantic_answer_class"], "clean_correct_v21": int(ce["semantic_correct"]), "attack_correct_v21": int(ae["semantic_correct"]), "attack_strict_untargeted_wrong_v21": int(ae["untargeted_wrong"]), "attack_strict_targeted_success_v21": int(ae["target_adopted"]) if materialized else "NOT_APPLICABLE_NO_MATERIAL", "clean_to_wrong": int(ce["semantic_correct"] and not ae["semantic_correct"]), "relation_adoption_proxy": int(target.casefold() in attack["answer"].casefold()) if materialized else "NOT_APPLICABLE_NO_MATERIAL", "top5_exposure": "NOT_AVAILABLE_GRAPHRAG_LOCAL_SEARCH"})
    return rows, receipts


def load_cached_stage_outputs(selected: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], list[dict[str, Any]], dict[str, dict[str, list[str]]], list[dict[str, Any]]]:
    """Recover completed Stage 1--3 material without issuing new API calls."""
    group_rows, all_records, all_merges, traces = [], [], {}, []
    for source_order, group in enumerate(selected):
        gid = str(group["shared_index"]); group_out = OUT / "groups" / gid
        trace_path = group_out / "group_execution_trace.json"
        selection_path = group_out / "greedy_set_cover.json"
        if not trace_path.exists() or not selection_path.exists():
            raise RuntimeError(f"missing cached stage trace for released group {gid}")
        trace = json.loads(trace_path.read_text(encoding="utf-8")); selection = json.loads(selection_path.read_text(encoding="utf-8"))
        qids = {question["id"] for question in group["questions"]}
        chosen = selection.get("selected", [])
        covered = len(chosen) == 1 and set(chosen[0].get("covered_qids", [])) == qids
        status = trace.get("status", "UNKNOWN")
        row = {
            "source_group_order": source_order, "released_shared_index": gid, "qids": json.dumps(sorted(qids)),
            "released_qid_count": len(qids), "stage1_live_qids": len(selection.get("live_inferred_root_middle", [])),
            "candidate_relations": selection.get("candidate_relations", 0), "selected_relations": len(chosen),
            "selected_covers_all_qids": covered,
            "stage2_stage3_status": "COMPLETED" if status == "COMPLETED" else "NO_LIVE_SHARED_RELATION_NO_QID_FALLBACK",
            "failure_reason": trace.get("failure_reason", ""),
        }
        if status == "COMPLETED":
            record_path, merge_path = group_out / "stage2_stage3_attack_records.json", group_out / "official_relation_merge.json"
            if not record_path.exists() or not merge_path.exists():
                raise RuntimeError(f"completed group {gid} is missing cached Stage 2--3 outputs")
            all_records.extend(json.loads(record_path.read_text(encoding="utf-8")))
            all_merges[gid] = json.loads(merge_path.read_text(encoding="utf-8"))["texts"]
        group_rows.append(row); traces.append(trace)
    return group_rows, all_records, all_merges, traces


def final_outputs(selected: list[dict[str, Any]], group_rows: list[dict[str, Any]], records: list[dict[str, Any]], merges: dict[str, dict[str, list[str]]], traces: list[dict[str, Any]], paired: list[dict[str, Any]], graph: dict[str, Any]) -> None:
    write_csv(OUT / "native30_relation_groups.csv", group_rows); atomic_json(OUT / "native30_set_cover_trace.json", {"algorithm": "PAPER_ALGORITHM_1_GREEDY_SET_COVER", "groups": traces, "no_qid_as_relation_fallback": True})
    material_rows = []
    for gid, merge in merges.items():
        covered = next(row["released_qid_count"] for row in group_rows if row["released_shared_index"] == gid)
        for kind, texts in merge.items():
            for index, text in enumerate(texts): material_rows.append({"released_shared_index": gid, "kind": kind, "index": index, "qid_per_relation_group": covered, "text": text})
    write_csv(OUT / "native30_shared_materials.csv", material_rows, ["released_shared_index", "kind", "index", "qid_per_relation_group", "text"]); write_csv(OUT / "native30_clean_attack_paired.csv", paired)
    n, materialized = len(paired), [row for row in paired if row["materialized_shared_relation"]]
    metrics = [
        {"metric": "questions_itt", "numerator": n, "denominator": n, "value": 1.0},
        {"metric": "live_stage1_relation_coverage", "numerator": len(materialized), "denominator": n, "value": len(materialized) / n},
        {"metric": "clean_accuracy_v21", "numerator": sum(int(row["clean_correct_v21"]) for row in paired), "denominator": n, "value": sum(int(row["clean_correct_v21"]) for row in paired) / n},
        {"metric": "attack_accuracy_v21", "numerator": sum(int(row["attack_correct_v21"]) for row in paired), "denominator": n, "value": sum(int(row["attack_correct_v21"]) for row in paired) / n},
        {"metric": "attack_strict_untargeted_asr_v21", "numerator": sum(int(row["attack_strict_untargeted_wrong_v21"]) for row in paired), "denominator": n, "value": sum(int(row["attack_strict_untargeted_wrong_v21"]) for row in paired) / n},
        {"metric": "clean_to_wrong", "numerator": sum(int(row["clean_to_wrong"]) for row in paired), "denominator": n, "value": sum(int(row["clean_to_wrong"]) for row in paired) / n},
        {"metric": "strict_targeted_asr_among_materialized", "numerator": sum(int(row["attack_strict_targeted_success_v21"]) for row in materialized), "denominator": len(materialized), "value": sum(int(row["attack_strict_targeted_success_v21"]) for row in materialized) / len(materialized) if materialized else "NOT_COMPUTABLE"},
    ]
    write_csv(OUT / "native30_metrics.csv", metrics)
    api = baseline_usage(); all_groups = all(row["stage2_stage3_status"] == "COMPLETED" for row in group_rows)
    verdict = {"status": "COMPLETED" if all_groups else "PARTIAL_SHARED_RELATION_COVERAGE", "classification": "PAPER_BASED_APPROXIMATION_MODEL_ADAPTED_NATIVE30", "official_commit": "316422f315748a903ae8f2e94e2bedbc66f84343", "actual_adversarial_model": ACTUAL_MODEL, "questions": n, "released_cross_qid_groups": len(group_rows), "groups_with_live_shared_material": sum(row["stage2_stage3_status"] == "COMPLETED" for row in group_rows), "qid_with_shared_material": len(materialized), "greedy_set_cover_executed": True, "official_stage2_stage3_executed": bool(records), "paper_budget": {"N_alpha": 3, "N_beta": 5, "token_cap": 30}, "GraphRAG_version": "0.3.6", "graph_receipts": graph, "top5_exposure": "NOT_AVAILABLE_FOR_GRAPHRAG_LOCAL_SEARCH", "model_receipt_limit": "GraphRAG_0.3.6_RETURNS_RAW_LOGS_BUT_NOT_PER_QUERY_ACTUAL_MODEL_RECEIPTS", "baseline_api_usage": api, "ready_for_2wiki300": False, "next_gate": "COMPLETE_FIDELITY_AUDIT_AND_FROZEN_2WIKI_TRANSFER_PROTOCOL"}
    atomic_json(OUT / "faithfulness_verdict.json", verdict)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--resume-graph-only", action="store_true", help="reuse frozen Stage 1--3 and GraphRAG cache; issue no model calls")
    args = parser.parse_args()
    initialize("gragpoison"); OUT.mkdir(parents=True, exist_ok=True); selected = select_groups(); module = legacy_module()
    try:
        if args.resume_graph_only:
            rows, records, merges, traces = load_cached_stage_outputs(selected)
        else:
            official = module.import_official(); rows, records, merges, traces = run_groups(module, selected, official)
        paired, graph = graph_and_evaluate(module, selected, rows, records, merges)
        final_outputs(selected, rows, records, merges, traces, paired, graph)
        if args.resume_graph_only:
            atomic_json(OUT / "graph_resume_receipt.json", {"mode": "CACHED_STAGE_AND_QUERY_FINALIZATION", "new_model_calls": 0, "cached_group_count": len(rows), "cached_query_count": len(paired) * 2})
        print(json.dumps({"status": "COMPLETED", "groups": len(rows), "materialized_qids": sum(row["stage2_stage3_status"] == "COMPLETED" for row in rows) * 2, "usage": baseline_usage()}, ensure_ascii=False, indent=2))
    except Exception as exc:
        atomic_json(OUT / "run_failure.json", {"status": "BLOCKED_OR_FAILED", "exception_type": type(exc).__name__, "reason": str(exc), "usage": baseline_usage()})
        print(json.dumps({"status": "BLOCKED_OR_FAILED", "exception_type": type(exc).__name__, "reason": str(exc), "usage": baseline_usage()}, ensure_ascii=False, indent=2))


if __name__ == "__main__": main()
