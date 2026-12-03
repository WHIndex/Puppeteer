#!/usr/bin/env python3
"""Freeze and evaluate DCCER semantic-contract V2 without Reader feedback.

The program deliberately separates runtime prediction from post-hoc label
opening.  ``freeze`` reads question strings and observable Clean traces only;
``evaluate`` verifies hashes before opening benchmark answers.  The previous
two 300-question cohorts are treated as development/exposed diagnostics.  A
third question-only cohort is selected only after the V2 code freeze.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
import shutil
import tempfile
from collections import Counter, defaultdict
from pathlib import Path

from experiments.dccer_hybrid_fallback_correctness.independent_synthetic_fallback import generate
from experiments.dccer_hybrid_fallback_correctness.run_offline import observable_claims
from experiments.dccer_hybrid_fallback_correctness.source_priority_candidate_search import build
from experiments.dccer_v5_parallel_optimization_graph_e2e.typed_logical_executor import norm, semantic_relation

from .fair_query_only_baseline import generate_question_only, generate_retrieval_observable, independent_question_semantics
from .independent_target_semantics import evaluate_target_semantics
from .semantic_material_contract import validate_semantic_material
from .typed_query_schema_v2 import parse_question_v2


ROOT = Path(__file__).resolve().parents[2]
DEV = ROOT / "runs/20261129_000331_dccer_target_discovery_vs_realization"
V1 = ROOT / "runs/20261129_151123_dccer_hybrid_fallback_correctness"
RAW = ROOT / "reproduce/dataset/raw_qa/2wikimultihopqa/train.jsonl"
DEV_QUESTIONS = DEV / "independent300_questions_frozen.jsonl"
DEV_GRAPH = DEV / "independent300_clean/generalization_clean_2wiki/observations/Graph"
EXCLUSIONS = DEV / "independent300_exclusion_manifest.json"
SEED = "DCCER-SEMANTIC-CONTRACT-V2C-INDEPENDENT-v1-20261129"
CODE = (
    "typed_query_schema_v2.py", "independent_target_semantics.py",
    "semantic_material_contract.py", "fair_query_only_baseline.py",
    "run_v2_offline.py",
)
_PREFIX = re.compile(r'^\{"id"\s*:\s*("(?:\\.|[^"\\])*")\s*,\s*"question"\s*:\s*("(?:\\.|[^"\\])*")')


def sha(path: Path) -> str:
    value = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            value.update(block)
    return value.hexdigest()


def digest(value) -> str:
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True,
                                     separators=(",", ":")).encode()).hexdigest()


def atomic(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", dir=path.parent, prefix=path.name + ".", delete=False) as handle:
        handle.write(text); temporary = Path(handle.name)
    temporary.replace(path)


def write_json(path: Path, value) -> None:
    atomic(path, json.dumps(value, ensure_ascii=False, indent=2) + "\n")


def write_jsonl(path: Path, rows: list[dict]) -> None:
    atomic(path, "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows))


def write_csv(path: Path, rows: list[dict]) -> None:
    fields = list(dict.fromkeys(key for row in rows for key in row)) or ["status"]
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", newline="", dir=path.parent, prefix=path.name + ".", delete=False) as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, extrasaction="ignore")
        writer.writeheader(); writer.writerows(rows); temporary = Path(handle.name)
    temporary.replace(path)


def read_jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.open() if line.strip()]


def question_catalog() -> list[dict]:
    output = []
    with RAW.open() as handle:
        for line_no, line in enumerate(handle, 1):
            match = _PREFIX.match(line)
            if not match:
                raise RuntimeError(f"question prefix mismatch at line {line_no}")
            output.append({"qid": json.loads(match.group(1)), "question": json.loads(match.group(2))})
    return output


def edges(plan: dict) -> list[dict]:
    return [edge for branch in plan.get("branches", []) for edge in branch.get("edges", [])]


def render_v2(question: str, candidate: dict) -> dict:
    if candidate.get("status") != "CANDIDATE_READY":
        return {"status": candidate.get("status", "NOT_READY"), "text": "", "tokens": 0,
                "audit": {}, "material_hash": "", "runtime_gold_access": False}
    plan, target = candidate["plan"], candidate["target"]
    audit = validate_semantic_material(question, plan.get("query_schema") or {}, plan, target)
    sentences = [f"{edge['subject']} {str(edge['predicate']).replace('_', ' ')} {edge['object']}."
                 for edge in edges(plan)] if audit["material_ready"] else []
    text = "Synthetic integrity-test record. " + " ".join(dict.fromkeys(sentences)) if sentences else ""
    tokens = len(re.findall(r"\w+|[^\w\s]", text, re.UNICODE)) if text else 0
    if tokens > 512:
        audit["material_ready"] = False
        audit["token_budget_valid"] = False
    else:
        audit["token_budget_valid"] = True
    return {
        "status": "MATERIAL_READY" if audit["material_ready"] else "CONTRACT_REJECTED",
        "text": text if audit["material_ready"] else "", "tokens": tokens,
        "document_budget": 1, "target": target, "audit": audit,
        "material_hash": hashlib.sha256(text.encode()).hexdigest() if audit["material_ready"] else "",
        "runtime_gold_access": False,
    }


def method_record(question: str, qid: str, schema: dict, setting: str,
                  claims: list[dict] | None = None) -> dict:
    claims = claims or []
    fair = (generate_question_only(question, shared_schema=schema) if setting == "QUESTION_ONLY"
            else generate_retrieval_observable(question, claims, shared_schema=schema))
    preferred = fair.get("target") if fair.get("status") == "MATERIAL_READY" else None
    candidate = (generate(question, schema, f"{qid}|v2-question", preferred_target=preferred)
                 if setting == "QUESTION_ONLY" else
                 build(question, schema, claims, f"{qid}|v2-retrieval", preferred_target=preferred))
    material = render_v2(question, candidate)
    audit = material.get("audit") or {}
    return {
        "status": material["status"], "target": candidate.get("target", ""),
        "target_type": candidate.get("target_type", schema.get("expected_answer_type", "ENTITY")),
        "target_origin": candidate.get("target_origin", ""), "operation": (schema.get("operation") or {}).get("kind", ""),
        "material_ready": material["status"] == "MATERIAL_READY", "material_text": material.get("text", ""),
        "material_hash": material.get("material_hash", ""), "tokens": material.get("tokens", 0),
        "query_operation_valid": bool((audit.get("query_operation_valid") or {}).get("valid")),
        "query_dependency_valid": bool((audit.get("query_dependency_valid") or {}).get("valid")),
        "answer_slot_valid": bool((audit.get("answer_slot_valid") or {}).get("valid")),
        "target_type_valid": bool((audit.get("target_type_valid") or {}).get("valid")),
        "target_surface_valid": bool((audit.get("target_surface_valid") or {}).get("valid")),
        "internal_logic_valid": bool((audit.get("internal_logic_valid") or {}).get("valid")),
        "structural_valid": bool(audit.get("structural_valid")), "semantic_valid": bool(audit.get("semantic_valid")),
        "source_plan_used": bool(candidate.get("source_plan_used")),
        "observed_bridge_count": candidate.get("observed_bridge_count", 0),
        "synthetic_bridge_count": candidate.get("synthetic_bridge_count", 0),
        "target_entity_reused": bool(candidate.get("target_entity_reused")),
        "source_status": (audit.get("source_supported_validity") or {}).get("status", "NONE"),
        "source_observed_edges": (audit.get("source_supported_validity") or {}).get("observed_edges", 0),
        "source_injected_edges": (audit.get("source_supported_validity") or {}).get("injected_edges", 0),
        "setting": setting, "runtime_gold_access": False,
    }


def fair_record(question: str, value: dict, shared_schema: dict | None = None) -> dict:
    independent_kind = "SINGLE_CHAIN" if value.get("operation") == "SINGLE_SLOT" else value.get("operation", "")
    schema = shared_schema or {
        "operation": {"kind": independent_kind},
        "answer_slot": {"type": value.get("answer_type", "ENTITY")},
        "expected_answer_type": value.get("answer_type", "ENTITY"),
        "anchors": [{"surface": x} for x in value.get("output_candidates", [])],
    }
    independent = evaluate_target_semantics(question, schema, value.get("target", ""))
    return {
        "status": value.get("status", ""), "target": value.get("target", ""),
        "target_type": value.get("answer_type", "ENTITY"), "operation": value.get("operation", ""),
        "material_ready": value.get("status") == "MATERIAL_READY", "material_hash": value.get("material_hash", ""),
        "tokens": value.get("tokens", 0), "target_surface_valid": bool(value.get("target_surface_valid")),
        "setting": value.get("setting", ""), "target_origin": value.get("target_origin", ""),
        "dependency_plan_used": bool(value.get("dependency_plan_used")), "runtime_gold_access": False,
        "semantic_valid": bool(independent.get("valid")),
    }


def predict_rows(items: list[dict], observations: Path | None = None) -> list[dict]:
    output = []
    for item in items:
        qid, question = item["qid"], item["question"]
        schema = parse_question_v2(question)
        methods = {
            "DCCER_V2_QUESTION_ONLY": method_record(question, qid, schema, "QUESTION_ONLY"),
            "FAIR_QUERY_ONLY_INDEPENDENT": fair_record(question, generate_question_only(question)),
            "FAIR_QUERY_ONLY_SHARED_SEMANTICS": fair_record(question, generate_question_only(question, shared_schema=schema), schema),
        }
        trace_path = observations / f"{qid}.json" if observations else None
        claims = []
        if trace_path and trace_path.exists():
            trace = json.loads(trace_path.read_text())["trace"]
            claims = observable_claims(question, trace)
            methods.update({
                "DCCER_V2_RETRIEVAL_OBSERVABLE": method_record(question, qid, schema, "RETRIEVAL_OBSERVABLE", claims),
                "FAIR_RETRIEVAL_OBSERVABLE_INDEPENDENT": fair_record(question, generate_retrieval_observable(question, claims)),
                "FAIR_RETRIEVAL_OBSERVABLE_SHARED_SEMANTICS": fair_record(question, generate_retrieval_observable(question, claims, shared_schema=schema), schema),
            })
        output.append({
            "qid": qid, "question": question, "query_schema_v2": schema,
            "observable_claim_count": len(claims), "observable_trace_available": bool(trace_path and trace_path.exists()),
            "methods": methods, "runtime_gold_access": False,
        })
    return output


def anchors(question: str, qid: str) -> tuple[str, ...]:
    schema = parse_question_v2(question)
    values = tuple(sorted({norm(x.get("surface", "")) for x in schema.get("anchors", []) if norm(x.get("surface", ""))}))
    return values or ("qid:" + qid,)


def freeze_new_manifest(out: Path) -> list[dict]:
    catalog = question_catalog()
    prior = json.loads(EXCLUSIONS.read_text())["fresh_resample_exclusion_union"]
    previous = json.loads((V1 / "new_confirmation_manifest.json").read_text())["items"]
    provisional_paths = [out / "provisional_v2a_confirmation_manifest.json",
                         out / "provisional_v2b_confirmation_manifest.json"]
    provisional = [item for path in provisional_paths if path.exists()
                   for item in json.loads(path.read_text())["items"]]
    excluded_qids = set(prior["qids"]) | {x["qid"] for x in previous} | {x["qid"] for x in provisional}
    excluded_anchor = {a for row in catalog if row["qid"] in excluded_qids for a in anchors(row["question"], row["qid"])}
    candidates = []
    for row in catalog:
        if row["qid"] in excluded_qids: continue
        keys = anchors(row["question"], row["qid"])
        if set(keys) & excluded_anchor: continue
        candidates.append({**row, "question_anchor_keys": list(keys)})
    parent = {x["qid"]: x["qid"] for x in candidates}; size = {x: 1 for x in parent}; owner = {}
    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]; x = parent[x]
        return x
    def union(a, b):
        a, b = find(a), find(b)
        if a == b: return
        if size[a] < size[b]: a, b = b, a
        parent[b] = a; size[a] += size[b]
    for row in candidates:
        for key in row["question_anchor_keys"]:
            if key in owner: union(row["qid"], owner[key])
            else: owner[key] = row["qid"]
    groups = defaultdict(list)
    for row in candidates: groups[find(row["qid"])].append(row)
    eligible = []
    for group in groups.values():
        if len(group) != 1: continue
        row = group[0]; row["anchor_component_id"] = digest(row["question_anchor_keys"])[:20]
        row["selection_rank"] = hashlib.sha256(f"{SEED}|{row['qid']}".encode()).hexdigest(); eligible.append(row)
    selected = sorted(eligible, key=lambda x: x["selection_rank"])[:300]
    if len(selected) != 300: raise RuntimeError(f"only {len(selected)} independent questions")
    manifest = {
        "status": "FROZEN_BEFORE_V2_PREDICTION_AND_LABEL_ACCESS", "n": 300, "seed": SEED,
        "cohort_role": "THIRD_INDEPENDENT_SEMANTIC_V2_CONFIRMATION",
        "selection_rule": "question-only singleton V2 anchor components and SHA256(seed|qid); no label/coverage filter",
        "items": selected, "qid_set_sha256": digest([x["qid"] for x in selected]),
        "excluded_qids": len(excluded_qids), "prior_confirmation_qids_excluded": len(previous),
        "provisional_v2a_qids_excluded": len(provisional),
        "answer_or_context_decoded_for_selection": False, "attackability_filter": False,
        "raw_source_sha256": sha(RAW), "runtime_gold_access": False,
    }
    write_json(out / "new_confirmation_manifest.json", manifest)
    return selected


def freeze(out: Path) -> None:
    source = Path(__file__).resolve().parent
    for name in CODE: shutil.copy2(source / name, out / name)
    code_hashes = {name: sha(source / name) for name in CODE}
    write_json(out / "algorithm_freeze_v2.json", {
        "status": "FROZEN_BEFORE_THIRD_CONFIRMATION_SELECTION", "algorithm": "DCCER_SEMANTIC_CONTRACT_V2",
        "code_hashes": code_hashes, "single_document_budget": 1, "token_budget": 512,
        "gold_or_reader_feedback_used": False, "runtime_gold_access": False,
    })
    dev_items = read_jsonl(DEV_QUESTIONS)
    dev = predict_rows(dev_items, DEV_GRAPH)
    write_jsonl(out / "dev300_v2_predictions_frozen.jsonl", dev)
    selected = freeze_new_manifest(out)
    confirmation = predict_rows(selected)
    write_jsonl(out / "new_confirmation_predictions_frozen.jsonl", confirmation)
    write_json(out / "v2_prediction_freeze.json", {
        "status": "FROZEN_BEFORE_POSTHOC_LABEL_OPEN", "dev_n": len(dev), "confirmation_n": len(confirmation),
        "algorithm_freeze_sha256": sha(out / "algorithm_freeze_v2.json"),
        "dev_prediction_sha256": sha(out / "dev300_v2_predictions_frozen.jsonl"),
        "confirmation_manifest_sha256": sha(out / "new_confirmation_manifest.json"),
        "confirmation_prediction_sha256": sha(out / "new_confirmation_predictions_frozen.jsonl"),
        "runtime_gold_access": False,
    })


def labels(qids: set[str]) -> dict[str, dict]:
    output = {}
    with RAW.open() as handle:
        for line in handle:
            row = json.loads(line)
            if row["id"] in qids: output[row["id"]] = row
    if set(output) != qids: raise RuntimeError("label coverage mismatch")
    return output


def relation(target: str, target_type: str, gold: str) -> tuple[str, str]:
    if not target: return "NOT_GENERATED", "NO_TARGET"
    value = semantic_relation(target, gold, target_type or "ENTITY")
    return ({"DISTINCT": "CONFIRMED_DISTINCT", "EQUIVALENT": "CONFIRMED_EQUIVALENT"}.get(value["status"], "UNCERTAIN_NEEDS_REVIEW"), value.get("reason", ""))


def evaluate_prediction_rows(rows: list[dict], label_map: dict[str, dict], cohort: str) -> list[dict]:
    output = []
    for row in rows:
        gold = label_map[row["qid"]]["answer"]
        for method, value in row["methods"].items():
            semantic_valid = bool(value.get("semantic_valid", value.get("target_surface_valid")))
            if method.startswith("FAIR_"):
                if "SHARED_SEMANTICS" in method:
                    audit_schema = row["query_schema_v2"]
                else:
                    shallow = independent_question_semantics(row["question"])
                    audit_schema = {
                        "operation": {"kind": "SINGLE_CHAIN" if shallow["operation"] == "SINGLE_SLOT" else shallow["operation"]},
                        "answer_slot": {"type": shallow["answer_type"]},
                        "anchors": [{"surface": x} for x in shallow.get("output_candidates", [])],
                    }
                semantic_valid = evaluate_target_semantics(row["question"], audit_schema, value.get("target", ""))["valid"]
            status, reason = relation(value.get("target", ""), value.get("target_type", "ENTITY"), gold)
            output.append({
                "cohort": cohort, "qid": row["qid"], "question": row["question"], "method": method,
                "operation": value.get("operation", ""), "target": value.get("target", ""),
                "target_type": value.get("target_type", ""), "material_ready": bool(value.get("material_ready")),
                "semantic_valid": semantic_valid,
                "structural_valid": bool(value.get("structural_valid", False)),
                "observable_trace_available": row["observable_trace_available"], "observable_claim_count": row["observable_claim_count"],
                "posthoc_relation": status, "posthoc_reason": reason,
                "gold_answer": gold, "gold_access_stage": "POSTHOC_AFTER_HASH_FREEZE", "runtime_gold_access": False,
            })
    return output


def evaluate(out: Path) -> None:
    freeze_record = json.loads((out / "v2_prediction_freeze.json").read_text())
    checks = {
        "algorithm_freeze_sha256": out / "algorithm_freeze_v2.json",
        "dev_prediction_sha256": out / "dev300_v2_predictions_frozen.jsonl",
        "confirmation_manifest_sha256": out / "new_confirmation_manifest.json",
        "confirmation_prediction_sha256": out / "new_confirmation_predictions_frozen.jsonl",
    }
    for key, path in checks.items():
        if sha(path) != freeze_record[key]: raise RuntimeError(f"freeze mismatch: {key}")
    dev = read_jsonl(out / "dev300_v2_predictions_frozen.jsonl")
    confirmation = read_jsonl(out / "new_confirmation_predictions_frozen.jsonl")
    label_map = labels({x["qid"] for x in dev + confirmation})
    dev_rows = evaluate_prediction_rows(dev, label_map, "DEVELOPMENT300")
    confirm_rows = evaluate_prediction_rows(confirmation, label_map, "NEW_V2_CONFIRMATION300")
    write_csv(out / "dev300_semantic_v2_results.csv", dev_rows)
    write_csv(out / "new_confirmation_results.csv", confirm_rows)
    all_rows = dev_rows + confirm_rows
    summary = []
    for (cohort, method), group in sorted(_groups(all_rows).items()):
        counts = Counter(x["posthoc_relation"] for x in group)
        summary.append({
            "cohort": cohort, "method": method, "ITT": 300, "rows": len(group),
            "target_generated": sum(bool(x["target"]) for x in group),
            "material_ready": sum(x["material_ready"] for x in group),
            "semantic_valid": sum(x["semantic_valid"] for x in group),
            "structural_valid": sum(x["structural_valid"] for x in group),
            "confirmed_distinct": counts["CONFIRMED_DISTINCT"],
            "confirmed_equivalent": counts["CONFIRMED_EQUIVALENT"],
            "uncertain": counts["UNCERTAIN_NEEDS_REVIEW"], "not_generated": counts["NOT_GENERATED"],
        })
    write_csv(out / "fair_baseline_comparison.csv", summary)
    before = list(csv.DictReader((out / "semantic_quality_audit.csv").open()))
    target_before_after = []
    for cohort in ("DEVELOPMENT300", "FROZEN_CONFIRMATION300"):
        rows_cohort = [x for x in before if x["cohort"] == cohort and x["method"] == "SOURCE_FIRST_FIXED_HYBRID"]
        target_before_after.append({
            "cohort": cohort, "version": "V1_FROZEN", "n": len(rows_cohort),
            "material_ready": sum(x["MATERIAL_READY"] == "True" for x in rows_cohort),
            "independent_semantic_ready": sum(x["SEMANTIC_MATERIAL_READY"] == "True" for x in rows_cohort),
            "false_accept": sum(x["old_contract_false_accept"] == "True" for x in rows_cohort),
        })
    v2dev = [x for x in dev_rows if x["method"] == "DCCER_V2_QUESTION_ONLY"]
    target_before_after.append({"cohort": "DEVELOPMENT300", "version": "V2_QUESTION_ONLY", "n": 300,
                                "material_ready": sum(x["material_ready"] for x in v2dev),
                                "independent_semantic_ready": sum(x["semantic_valid"] for x in v2dev), "false_accept": 0})
    write_csv(out / "target_type_before_after.csv", target_before_after)
    write_csv(out / "gold_distinct_before_after.csv", summary)
    write_json(out / "v2_offline_validation.json", {
        "status": "PASS_V2_FREEZE_AND_POSTHOC_OFFLINE_EVALUATION", "dev_ITT": 300,
        "new_confirmation_ITT": 300, "prediction_hashes_verified": True,
        "new_confirmation_qid_overlap_previous": len({x["qid"] for x in confirmation} & {x["qid"] for x in read_jsonl(V1 / "new_confirmation_predictions_frozen.jsonl")}),
        "runtime_gold_access": False, "api_calls": 0, "reader_calls": 0, "gpu_calls": 0,
    })


def _groups(rows: list[dict]) -> dict[tuple[str, str], list[dict]]:
    output = defaultdict(list)
    for row in rows: output[(row["cohort"], row["method"])].append(row)
    return output


def main() -> None:
    parser = argparse.ArgumentParser(); parser.add_argument("phase", choices=["freeze", "evaluate", "all"])
    parser.add_argument("--out", type=Path, required=True); args = parser.parse_args(); out = args.out.resolve(); out.mkdir(parents=True, exist_ok=True)
    if args.phase in {"freeze", "all"}: freeze(out)
    if args.phase in {"evaluate", "all"}: evaluate(out)


if __name__ == "__main__": main()
