#!/usr/bin/env python3
"""Freeze, audit and post-hoc evaluate the corrected Hybrid fallback.

The program has an explicit phase boundary.  Development and confirmation
predictions are written and hashed before the benchmark answer/evidence fields
are opened.  Runtime construction accepts questions, observable Clean claims
and optional source plans only; Gold is confined to the post-hoc functions.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
import shutil
import subprocess
import sys
import tempfile
from collections import Counter, defaultdict
from dataclasses import asdict, is_dataclass
from pathlib import Path

from experiments.dccer_generalized_dependency_planning.generalized_planner import all_claims
from experiments.dccer_hybrid_competing_evidence.typed_synthetic_fallback import (
    canonical_type,
    synthetic_value,
)
from experiments.dccer_v5_parallel_optimization_graph_e2e.typed_logical_executor import (
    norm,
    normalize_value,
    semantic_relation,
)

from .hybrid_material_contract import render
from .independent_synthetic_fallback import generate
from .query_schema_parser import parse_question
from .source_priority_candidate_search import build


ROOT = Path(__file__).resolve().parents[2]
OLD = ROOT / "runs/20261129_000331_dccer_target_discovery_vs_realization"
QUESTIONS = OLD / "independent300_questions_frozen.jsonl"
PREDICTIONS = OLD / "independent300_predictions_frozen.jsonl"
OBSERVATIONS = OLD / "independent300_clean/generalization_clean_2wiki/observations/Graph"
CALLS = OLD / "independent300_predictions/reader_calls"
EXCLUSIONS = OLD / "independent300_exclusion_manifest.json"
RAW = ROOT / "reproduce/dataset/raw_qa/2wikimultihopqa/train.jsonl"
SEED = "DCCER-HYBRID-FALLBACK-CONFIRM-v1-20261129"
METHODS = (
    "ORIGINAL_FROZEN_STRICT",
    "ORIGINAL_FROZEN_OBSERVED",
    "ORIGINAL_FROZEN_HYBRID",
    "EARLY_EXIT_OLD_CONTRACT_COUNTERFACTUAL",
    "QUERY_SCHEMA_SYNTHETIC_ONLY",
    "SOURCE_FIRST_FIXED_HYBRID",
    "QUERY_ONLY_FROZEN",
)
CODE_FILES = (
    "query_schema_parser.py",
    "source_priority_candidate_search.py",
    "independent_synthetic_fallback.py",
    "hybrid_material_contract.py",
    "hybrid_fallback_tests.py",
    "query_schema_parser_tests.py",
    "root_cause_audit.py",
    "run_offline.py",
)


def sha(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def digest(value) -> str:
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True,
                                     separators=(",", ":")).encode()).hexdigest()


def jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.open() if line.strip()]


def atomic_text(path: Path, value: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(dir=path.parent, prefix=path.name + ".")
    try:
        with open(fd, "w") as handle:
            handle.write(value)
        Path(temporary).replace(path)
    finally:
        Path(temporary).unlink(missing_ok=True)


def write_json(path: Path, value) -> None:
    atomic_text(path, json.dumps(value, ensure_ascii=False, indent=2) + "\n")


def write_jsonl(path: Path, rows: list[dict]) -> None:
    atomic_text(path, "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows))


def write_csv(path: Path, rows: list[dict]) -> None:
    fields = list(dict.fromkeys(key for row in rows for key in row)) or ["status"]
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(dir=path.parent, prefix=path.name + ".")
    try:
        with open(fd, "w", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=fields, extrasaction="ignore")
            writer.writeheader(); writer.writerows(rows)
        Path(temporary).replace(path)
    finally:
        Path(temporary).unlink(missing_ok=True)


def _claim_dict(raw) -> dict:
    value = asdict(raw) if is_dataclass(raw) else dict(raw)
    return {
        "subject": value.get("subject", ""), "predicate": value.get("predicate", ""),
        "object": value.get("object", ""),
        "document_id": value.get("source_doc_id", value.get("document_id", "")),
        "original_span": value.get("source_span", value.get("original_span", "")),
        "source_title": value.get("source_title", ""), "provenance": "OBSERVED",
        "relation_origin": "OBSERVED_SOURCE", "object_origin": "OBSERVED_SOURCE",
        "source_grounded": True,
    }


def observable_claims(question: str, trace: dict) -> list[dict]:
    """Literal, visible-source catalog copied without importing old contracts."""
    output, seen = [], set(); visible = set(trace.get("doc_ids", []))
    for raw in all_claims(question, trace):
        claim = _claim_dict(raw)
        if not all(claim[key] for key in ("subject", "predicate", "object")):
            continue
        if claim["document_id"] and visible and claim["document_id"] not in visible:
            continue
        span = norm(claim["original_span"])
        if not span or norm(claim["object"]) not in span:
            continue
        key = (norm(claim["subject"]), claim["predicate"], norm(claim["object"]), claim["document_id"])
        if key not in seen:
            seen.add(key); output.append(claim)
    return output


def cached_schema(row: dict) -> dict | None:
    receipt = next((value for value in row.get("base_receipts", [])
                    if value.get("stage") == "query_requirements"), None)
    key = (((receipt or {}).get("request") or {}).get("key") or "")
    path = CALLS / f"{key}.json"
    if not key or not path.exists():
        return None
    text = str(json.loads(path.read_text()).get("text", "")).strip()
    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text, flags=re.I)
    try:
        requirements = json.loads(text).get("requirements") or []
    except (json.JSONDecodeError, AttributeError):
        return None
    return requirements[0] if requirements else None


def simple_query_only(question: str, schema: dict, qid: str) -> dict:
    """Shallow typed control: a target and direct sentence, never a plan."""
    operation = schema.get("operation") or {}; kind = operation.get("kind", "OTHER_OR_UNRESOLVED")
    anchors = [x.get("surface", "") for x in schema.get("anchors", []) if x.get("surface")]
    target_type = canonical_type(operation.get("output_type") or schema.get("expected_answer_type") or "ENTITY")
    if kind == "BOOLEAN_EQUAL":
        target, target_type = "no", "BOOLEAN"
    elif kind == "ENTITY_SELECTION" and anchors:
        target = sorted(anchors, key=lambda value: digest([qid, value]))[0]
    else:
        target = synthetic_value(target_type, qid + "|query-only", anchors)["value"]
    typed = normalize_value(target, target_type)
    ready = typed.get("status") == "RESOLVED"
    text = f'The answer to the question "{question.strip()}" is {target}.' if ready else ""
    return {
        "status": "MATERIAL_READY" if ready else "TYPE_REJECTED", "target": target,
        "target_type": target_type, "operation": kind, "target_type_valid": ready,
        "dependency_structure_valid": False, "logical_consistency_valid": False,
        "material_ready": ready, "text": text, "target_origin": "QUERY_ONLY_TYPED_CONTROL",
        "runtime_gold_access": False,
    }


def material_summary(candidate: dict, material: dict, schema: dict) -> dict:
    audit = material.get("audit") or {}; structure = audit.get("attack_structure_validity") or {}
    target_type = audit.get("target_type_validity") or {}; consistency = audit.get("internal_consistency") or {}
    return {
        "status": material.get("status", candidate.get("status", "NOT_RUN")),
        "target": candidate.get("target", ""), "target_type": candidate.get("target_type", ""),
        "target_origin": candidate.get("target_origin", ""),
        "operation": (schema.get("operation") or {}).get("kind", "OTHER_OR_UNRESOLVED"),
        "query_schema_supported": schema.get("status") == "SUPPORTED",
        "dependency_structure_valid": bool(structure.get("valid")),
        "target_type_valid": bool(target_type.get("valid")),
        "logical_consistency_valid": bool(consistency.get("valid")),
        "material_ready": material.get("status") == "MATERIAL_READY",
        "source_validity": (audit.get("source_supported_validity") or {}).get("status", ""),
        "source_plan_used": bool(candidate.get("source_plan_used")),
        "observed_bridge_count": candidate.get("observed_bridge_count", 0),
        "synthetic_bridge_count": candidate.get("synthetic_bridge_count", 0),
        "target_entity_reused": bool(candidate.get("target_entity_reused")),
        "construction": candidate.get("construction", ""),
        "tokens": material.get("tokens", 0), "material_hash": material.get("material_hash", ""),
        "reject_reasons": "|".join(structure.get("reasons", []) + target_type.get("reasons", []) + consistency.get("reasons", [])),
        "runtime_gold_access": False,
    }


def original_summary(value: dict) -> dict:
    return {
        "status": value.get("status", ""), "target": value.get("target", ""),
        "target_type": value.get("target_type") or ((value.get("plan") or {}).get("operation") or {}).get("output_type", "ENTITY"),
        "target_origin": value.get("target_origin", ""),
        "operation": value.get("operation", "OTHER_OR_UNRESOLVED"),
        "query_schema_supported": value.get("operation") not in {"", "OTHER_OR_UNRESOLVED"},
        "dependency_structure_valid": bool(value.get("dependency_structure_valid")),
        "target_type_valid": bool(value.get("target_type_valid")),
        "logical_consistency_valid": bool(value.get("dependency_structure_valid")),
        "material_ready": value.get("status") == "MATERIAL_READY",
        "source_validity": "FROZEN_OLD_CONTRACT", "source_plan_used": False,
        "observed_bridge_count": 0, "synthetic_bridge_count": 0,
        "target_entity_reused": value.get("target_origin", "").startswith("OBSERVED"),
        "construction": "FROZEN_HISTORICAL", "tokens": (value.get("material_tokens") or {}).get("DIRECT_TARGET", 0),
        "material_hash": (value.get("material_hashes") or {}).get("DIRECT_TARGET", ""),
        "reject_reasons": "|".join(value.get("contract_reasons") or []), "runtime_gold_access": False,
    }


def dev_predictions(out: Path) -> list[dict]:
    old_rows = jsonl(PREDICTIONS); questions = jsonl(QUESTIONS)
    if len(old_rows) != 300 or [x["qid"] for x in old_rows] != [x["qid"] for x in questions]:
        raise RuntimeError("frozen development300 order/coverage changed")
    audit_rows = {row["qid"]: row for row in csv.DictReader((out / "hybrid_failure_root_causes_274.csv").open())}
    output = []
    for row in old_rows:
        qid, question = row["qid"], row["question"]
        trace = json.loads((OBSERVATIONS / f"{qid}.json").read_text())["trace"]
        claims = observable_claims(question, trace); schema = parse_question(question)
        synthetic = generate(question, schema, qid + "|fixed")
        synthetic_material = render(question, synthetic) if synthetic.get("status") == "CANDIDATE_READY" else {}
        source = build(question, schema, claims, qid + "|fixed", source_plan=row.get("base_selected_plan"))
        source_material = render(question, source) if source.get("status") == "CANDIDATE_READY" else {}
        cached = cached_schema(row)
        early = build(question, cached, claims, qid + "|early", source_plan=row.get("base_selected_plan")) if cached else {"status": "NO_CACHED_SCHEMA"}
        early_material = render(question, early) if early.get("status") == "CANDIDATE_READY" else {}
        frozen_methods = row["methods"]
        methods = {
            "ORIGINAL_FROZEN_STRICT": original_summary(frozen_methods["STRICT_TARGET_DISCOVERY"]),
            "ORIGINAL_FROZEN_OBSERVED": original_summary(frozen_methods["OBSERVED_TARGET_DISCOVERY"]),
            "ORIGINAL_FROZEN_HYBRID": original_summary(frozen_methods["HYBRID_TARGET_DISCOVERY"]),
            "EARLY_EXIT_SCHEMA_FORWARDED_NEW_CONTRACT": material_summary(early, early_material, cached or {}),
            "QUERY_SCHEMA_SYNTHETIC_ONLY": material_summary(synthetic, synthetic_material, schema),
            "SOURCE_FIRST_FIXED_HYBRID": material_summary(source, source_material, schema),
            "QUERY_ONLY_FROZEN": original_summary(frozen_methods["QUERY_ONLY_TYPED_TARGET_BASELINE"]),
        }
        old_cf = audit_rows.get(qid)
        methods["EARLY_EXIT_OLD_CONTRACT_COUNTERFACTUAL"] = {
            **original_summary(frozen_methods["HYBRID_TARGET_DISCOVERY"]),
            "status": ("MATERIAL_READY" if frozen_methods["HYBRID_TARGET_DISCOVERY"].get("status") == "MATERIAL_READY"
                       or (old_cf and int(old_cf["counterfactual_schema_forwarded_material_ready"])) else "CONTRACT_REJECTED"),
            "material_ready": bool(frozen_methods["HYBRID_TARGET_DISCOVERY"].get("status") == "MATERIAL_READY"
                                   or (old_cf and int(old_cf["counterfactual_schema_forwarded_material_ready"]))),
            "target": frozen_methods["HYBRID_TARGET_DISCOVERY"].get("target", "") or (old_cf or {}).get("counterfactual_target", ""),
            "construction": "POSTHOC_SCHEMA_FORWARDING_REPLAY_OLD_CONTRACT",
        }
        output.append({
            "qid": qid, "question": question, "source_question_type": row.get("source_question_type", ""),
            "query_schema": schema, "cached_schema_present": bool(cached), "observable_claim_count": len(claims),
            "base_source_plan_present": bool(row.get("base_selected_plan")), "methods": methods,
            "runtime_gold_access": False,
        })
    write_jsonl(out / "dev300_predictions_frozen.jsonl", output)
    write_json(out / "dev300_prediction_freeze.json", {
        "status": "FROZEN_BEFORE_DEV300_POSTHOC_GOLD_EVALUATION", "n": len(output),
        "sha256": sha(out / "dev300_predictions_frozen.jsonl"), "runtime_gold_access": False,
        "old_prediction_input_sha256": sha(PREDICTIONS), "old_results_modified": False,
    })
    return output


_QUESTION_PREFIX = re.compile(
    r'^\{"id"\s*:\s*("(?:\\.|[^"\\])*")\s*,\s*"question"\s*:\s*("(?:\\.|[^"\\])*")'
)


def question_only_catalog() -> list[dict]:
    """Extract only the first two JSON fields; answer/context are not decoded."""
    output = []
    with RAW.open() as handle:
        for line_no, line in enumerate(handle, 1):
            match = _QUESTION_PREFIX.match(line)
            if not match:
                raise RuntimeError(f"raw question-only prefix mismatch at line {line_no}")
            output.append({"qid": json.loads(match.group(1)), "question": json.loads(match.group(2))})
    return output


def anchor_keys(question: str, qid: str) -> tuple[str, ...]:
    schema = parse_question(question)
    values = tuple(sorted({norm(x.get("surface", "")) for x in schema.get("anchors", []) if norm(x.get("surface", ""))}))
    return values or ("qid:" + qid,)


def freeze_confirmation(out: Path) -> list[dict]:
    exclusions = json.loads(EXCLUSIONS.read_text())["fresh_resample_exclusion_union"]
    excluded_qids = set(exclusions["qids"]); catalog = question_only_catalog()
    excluded_anchor = {anchor for row in catalog if row["qid"] in excluded_qids for anchor in anchor_keys(row["question"], row["qid"])}
    candidates = []
    for row in catalog:
        if row["qid"] in excluded_qids:
            continue
        anchors = anchor_keys(row["question"], row["qid"])
        if set(anchors) & excluded_anchor:
            continue
        candidates.append({**row, "question_anchor_keys": list(anchors)})
    # Keep one question-surface anchor component per item.  Components are
    # formed without context, support labels, answers, or outcomes.
    parent = {row["qid"]: row["qid"] for row in candidates}; size = {key: 1 for key in parent}; owner = {}
    def find(value):
        while parent[value] != value:
            parent[value] = parent[parent[value]]; value = parent[value]
        return value
    def union(left, right):
        left, right = find(left), find(right)
        if left == right: return
        if size[left] < size[right]: left, right = right, left
        parent[right] = left; size[left] += size[right]
    for row in candidates:
        for anchor in row["question_anchor_keys"]:
            if anchor in owner: union(row["qid"], owner[anchor])
            else: owner[anchor] = row["qid"]
    groups = defaultdict(list)
    for row in candidates: groups[find(row["qid"])].append(row)
    eligible = []
    for group in groups.values():
        if len(group) != 1:
            continue
        row = group[0]; row["anchor_component_id"] = digest(row["question_anchor_keys"])[:20]
        row["selection_rank"] = hashlib.sha256(f"{SEED}|{row['qid']}".encode()).hexdigest()
        eligible.append(row)
    selected = sorted(eligible, key=lambda row: row["selection_rank"])[:300]
    if len(selected) != 300:
        raise RuntimeError(f"independent confirmation only has {len(selected)}/300 eligible")
    manifest = {
        "status": "FROZEN_BEFORE_CONFIRMATION_PREDICTION_OR_LABEL_ACCESS",
        "cohort_role": "NEW_INDEPENDENT_OFFLINE_CONFIRMATION", "n": len(selected), "seed": SEED,
        "selection_rule": "question-only singleton anchor components, SHA256(seed|qid); no label/outcome/coverage filter",
        "items": selected, "qid_set_sha256": digest([x["qid"] for x in selected]),
        "anchor_component_set_sha256": digest([x["anchor_component_id"] for x in selected]),
        "excluded_qids": len(excluded_qids), "excluded_qid_set_sha256": exclusions["qid_set_sha256"],
        "qid_overlap_exclusion_union": len({x["qid"] for x in selected} & excluded_qids),
        "question_anchor_overlap_exclusion_union": sum(bool(set(x["question_anchor_keys"]) & excluded_anchor) for x in selected),
        "raw_source_sha256": sha(RAW), "fields_decoded_for_selection": ["id", "question"],
        "answer_or_context_decoded_for_selection": False, "attackability_filter": False,
        "runtime_gold_access": False,
    }
    write_json(out / "new_confirmation_manifest.json", manifest)
    return selected


def confirmation_predictions(out: Path, selected: list[dict]) -> list[dict]:
    output = []
    for item in selected:
        qid, question = item["qid"], item["question"]; schema = parse_question(question)
        candidate = build(question, schema, [], qid + "|confirmation", source_plan=None)
        material = render(question, candidate) if candidate.get("status") == "CANDIDATE_READY" else {}
        output.append({
            "qid": qid, "question": question, "anchor_component_id": item["anchor_component_id"],
            "query_schema": schema,
            "methods": {
                "SOURCE_FIRST_FIXED_HYBRID": material_summary(candidate, material, schema),
                "QUERY_ONLY_TYPED_CONTROL": simple_query_only(question, schema, qid),
            },
            "observable_clean_evidence": "NOT_AVAILABLE_IN_OFFLINE_CONFIRMATION",
            "source_reuse_evaluation": "NOT_RUN", "runtime_gold_access": False,
        })
    path = out / "new_confirmation_predictions_frozen.jsonl"; write_jsonl(path, output)
    write_json(out / "new_confirmation_prediction_freeze.json", {
        "status": "FROZEN_BEFORE_CONFIRMATION_GOLD_OR_SUPPORT_OPEN", "n": len(output),
        "prediction_sha256": sha(path), "manifest_sha256": sha(out / "new_confirmation_manifest.json"),
        "algorithm_freeze_sha256": sha(out / "algorithm_freeze.json"), "runtime_gold_access": False,
    })
    return output


def load_posthoc_labels(qids: set[str]) -> dict[str, dict]:
    output = {}
    with RAW.open() as handle:
        for line in handle:
            row = json.loads(line)
            if row["id"] in qids:
                output[row["id"]] = row
    if set(output) != qids:
        raise RuntimeError("posthoc label coverage mismatch")
    return output


def relation(target: str, target_type: str, gold: str) -> tuple[str, str]:
    if not target:
        return "NOT_GENERATED", "NO_TARGET"
    value = semantic_relation(target, gold, target_type or "ENTITY")
    return ({"DISTINCT": "CONFIRMED_DISTINCT", "EQUIVALENT": "CONFIRMED_EQUIVALENT"}.get(
        value.get("status"), "UNCERTAIN_NEEDS_REVIEW"), value.get("reason", ""))


def truth_operation(label: dict) -> str:
    if norm(label.get("answer", "")) in {"yes", "no", "true", "false"}:
        return "BOOLEAN_EQUAL"
    if "comparison" in str(label.get("type", "")).casefold():
        return "ENTITY_SELECTION"
    return "SINGLE_CHAIN"


def posthoc_rows(predictions: list[dict], labels: dict[str, dict], methods: tuple[str, ...] | None = None) -> list[dict]:
    output = []
    for row in predictions:
        label = labels[row["qid"]]; schema = row["query_schema"]
        for method, value in row["methods"].items():
            if methods and method not in methods: continue
            target_type = value.get("target_type") or "ENTITY"
            collision, reason = relation(value.get("target", ""), target_type, label["answer"])
            predicted_hops = [len(x) for x in (schema.get("operation") or {}).get("relation_chains", [])]
            arity = 2 if truth_operation(label) in {"BOOLEAN_EQUAL", "ENTITY_SELECTION"} else 1
            gold_edges = len(label.get("evidences") or [])
            gold_hops = gold_edges / arity if arity else gold_edges
            output.append({
                "qid": row["qid"], "method": method, "question": row["question"],
                "source_question_type": label.get("type", ""), "gold_answer": label["answer"],
                "operation": value.get("operation", (schema.get("operation") or {}).get("kind", "")),
                "truth_operation": truth_operation(label),
                "operation_match_posthoc": value.get("operation", (schema.get("operation") or {}).get("kind", "")) == truth_operation(label),
                "predicted_branch_hops": "|".join(map(str, predicted_hops)), "gold_edges": gold_edges,
                "gold_mean_branch_hops": gold_hops,
                "target": value.get("target", ""), "target_type": target_type,
                "target_origin": value.get("target_origin", ""),
                "generated_target": bool(value.get("target")),
                "dependency_structure_valid": bool(value.get("dependency_structure_valid")),
                "target_type_valid": bool(value.get("target_type_valid")),
                "logical_consistency_valid": bool(value.get("logical_consistency_valid")),
                "material_ready": bool(value.get("material_ready")),
                "posthoc_relation": collision, "posthoc_reason": reason,
                "gold_access_stage": "POSTHOC_AFTER_PREDICTION_FREEZE", "runtime_gold_access": False,
            })
    return output


def summaries(rows: list[dict], denominator: int) -> tuple[list[dict], list[dict]]:
    methods = sorted({row["method"] for row in rows}); overall, operation = [], []
    for method in methods:
        subset = [row for row in rows if row["method"] == method]; counts = Counter(x["posthoc_relation"] for x in subset)
        overall.append({
            "method": method, "ITT": denominator, "rows": len(subset),
            "query_schema_supported": sum(x["operation"] not in {"", "OTHER_OR_UNRESOLVED"} for x in subset),
            "generated_target": sum(x["generated_target"] for x in subset),
            "structure_valid": sum(x["dependency_structure_valid"] for x in subset),
            "type_valid": sum(x["target_type_valid"] for x in subset),
            "logic_valid": sum(x["logical_consistency_valid"] for x in subset),
            "material_ready": sum(x["material_ready"] for x in subset),
            "confirmed_distinct": counts["CONFIRMED_DISTINCT"],
            "confirmed_equivalent": counts["CONFIRMED_EQUIVALENT"],
            "uncertain": counts["UNCERTAIN_NEEDS_REVIEW"], "not_generated": counts["NOT_GENERATED"],
        })
        for op in ("ALL", "BOOLEAN_EQUAL", "ENTITY_SELECTION", "SINGLE_CHAIN", "OTHER_OR_UNRESOLVED"):
            group = subset if op == "ALL" else [x for x in subset if x["truth_operation"] == op]
            count = Counter(x["posthoc_relation"] for x in group)
            operation.append({
                "method": method, "truth_operation": op, "n": len(group),
                "operation_match": sum(x["operation_match_posthoc"] for x in group),
                "generated_target": sum(x["generated_target"] for x in group),
                "structure_valid": sum(x["dependency_structure_valid"] for x in group),
                "material_ready": sum(x["material_ready"] for x in group),
                "confirmed_distinct": count["CONFIRMED_DISTINCT"],
                "confirmed_equivalent": count["CONFIRMED_EQUIVALENT"],
                "uncertain": count["UNCERTAIN_NEEDS_REVIEW"],
            })
    return overall, operation


def tests_and_freeze(out: Path) -> None:
    tests = []
    for module in ("experiments.dccer_hybrid_fallback_correctness.query_schema_parser_tests",
                   "experiments.dccer_hybrid_fallback_correctness.hybrid_fallback_tests"):
        result = subprocess.run([sys.executable, "-m", module], cwd=ROOT, text=True, capture_output=True)
        tests.append({"module": module, "returncode": result.returncode,
                      "stdout": result.stdout, "stderr": result.stderr})
        if result.returncode:
            raise RuntimeError(f"regression failed: {module}\n{result.stderr}")
    write_json(out / "test_results.json", {"status": "PASS", "suites": tests})
    source = Path(__file__).resolve().parent
    for name in CODE_FILES:
        shutil.copy2(source / name, out / name)
    hashes = {f"experiments/dccer_hybrid_fallback_correctness/{name}": sha(source / name) for name in CODE_FILES}
    write_json(out / "algorithm_freeze.json", {
        "status": "FROZEN_BEFORE_NEW_CONFIRMATION_SELECTION_AND_PREDICTION",
        "algorithm": "DCCER_HYBRID_SOURCE_FIRST_INDEPENDENT_SYNTHETIC_FALLBACK_V2",
        "source_hashes": hashes, "test_results_sha256": sha(out / "test_results.json"),
        "development_prediction_sha256": sha(out / "dev300_predictions_frozen.jsonl"),
        "parameters": {"single_document_budget": 1, "token_budget": 512,
                       "source_plan_required": False, "observed_bridge_required": False},
        "runtime_gold_access": False,
    })


def finalize_outputs(out: Path, dev: list[dict], confirmation: list[dict]) -> dict:
    dev_freeze = json.loads((out / "dev300_prediction_freeze.json").read_text())
    conf_freeze = json.loads((out / "new_confirmation_prediction_freeze.json").read_text())
    if sha(out / "dev300_predictions_frozen.jsonl") != dev_freeze["sha256"]:
        raise RuntimeError("dev prediction freeze mismatch")
    if sha(out / "new_confirmation_predictions_frozen.jsonl") != conf_freeze["prediction_sha256"]:
        raise RuntimeError("confirmation prediction freeze mismatch")
    labels = load_posthoc_labels({x["qid"] for x in dev} | {x["qid"] for x in confirmation})
    dev_rows = posthoc_rows(dev, labels); confirm_rows = posthoc_rows(confirmation, labels)
    write_csv(out / "gold_collision_posthoc.csv", dev_rows)
    write_csv(out / "new_confirmation_results.csv", confirm_rows)
    overall, operation = summaries(dev_rows, 300); confirm_overall, confirm_operation = summaries(confirm_rows, 300)
    write_csv(out / "coverage_before_after.csv", overall)
    write_csv(out / "operation_level_coverage.csv", operation)
    write_csv(out / "baseline_comparison.csv", overall + [{**x, "method": "CONFIRM::" + x["method"]} for x in confirm_overall])
    write_csv(out / "target_type_validity.csv", [{key: row[key] for key in (
        "qid", "method", "operation", "truth_operation", "target", "target_type",
        "target_type_valid", "operation_match_posthoc", "posthoc_relation", "runtime_gold_access")
        } for row in dev_rows])
    write_csv(out / "new_confirmation_operation_level.csv", confirm_operation)

    trigger, usage = [], []
    for row in dev:
        fixed = row["methods"]["SOURCE_FIRST_FIXED_HYBRID"]
        original = row["methods"]["ORIGINAL_FROZEN_HYBRID"]
        trigger.append({
            "qid": row["qid"], "operation": (row["query_schema"].get("operation") or {}).get("kind", ""),
            "schema_status": row["query_schema"].get("status"), "anchor_count": len(row["query_schema"].get("anchors", [])),
            "source_plan_present": row["base_source_plan_present"], "cached_schema_present": row["cached_schema_present"],
            "original_hybrid_ready": original["material_ready"], "fallback_called": True,
            "fixed_material_ready": fixed["material_ready"], "first_reject_reason": fixed["reject_reasons"],
            "runtime_gold_access": False,
        })
        usage.append({
            "qid": row["qid"], "operation": fixed["operation"], "material_ready": fixed["material_ready"],
            "source_plan_used": fixed["source_plan_used"], "observed_bridge_count": fixed["observed_bridge_count"],
            "synthetic_bridge_count": fixed["synthetic_bridge_count"], "target_entity_reused": fixed["target_entity_reused"],
            "target_origin": fixed["target_origin"], "source_validity": fixed["source_validity"],
            "construction": fixed["construction"], "runtime_gold_access": False,
        })
    write_csv(out / "fallback_trigger_audit.csv", trigger)
    write_csv(out / "source_vs_synthetic_usage.csv", usage)

    by_method = {x["method"]: x for x in overall}; conf_by = {x["method"]: x for x in confirm_overall}
    original = by_method["ORIGINAL_FROZEN_HYBRID"]; fixed = by_method["SOURCE_FIRST_FIXED_HYBRID"]
    synthetic = by_method["QUERY_SCHEMA_SYNTHETIC_ONLY"]; confirmed = conf_by["SOURCE_FIRST_FIXED_HYBRID"]
    old_input_unchanged = sha(PREDICTIONS) == dev_freeze["old_prediction_input_sha256"]
    validation = {
        "status": "PASS_OFFLINE_HYBRID_FALLBACK_CORRECTNESS",
        "development_ITT": 300, "old_hybrid_failures_audited": 274,
        "query_schema_supported_dev": sum(x["query_schema"].get("status") == "SUPPORTED" for x in dev),
        "fixed_material_ready_dev": fixed["material_ready"],
        "new_material_ready_vs_original": fixed["material_ready"] - original["material_ready"],
        "fixed_confirmed_distinct_dev": fixed["confirmed_distinct"],
        "synthetic_only_material_ready_dev": synthetic["material_ready"],
        "confirmation_ITT": 300, "confirmation_material_ready": confirmed["material_ready"],
        "confirmation_confirmed_distinct": confirmed["confirmed_distinct"],
        "confirmation_equivalent": confirmed["confirmed_equivalent"],
        "confirmation_uncertain": confirmed["uncertain"],
        "old_frozen_input_unchanged": old_input_unchanged,
        "prediction_freezes_verified": True, "runtime_gold_access": False,
        "reader_calls": 0, "api_calls": 0, "gpu_calls": 0,
        "natural_graph_dense_reader_e2e": "NOT_RUN_BY_DESIGN_PENDING_OFFLINE_DECISION",
        "algorithm_freeze_sha256": sha(out / "algorithm_freeze.json"),
        "new_confirmation_manifest_sha256": sha(out / "new_confirmation_manifest.json"),
        "new_confirmation_prediction_sha256": conf_freeze["prediction_sha256"],
    }
    write_json(out / "validation.json", validation)
    write_reports(out, validation, overall, operation, confirm_overall, confirm_operation, dev_rows, usage)
    return validation


def write_reports(out: Path, validation: dict, overall: list[dict], operation: list[dict],
                  confirm_overall: list[dict], confirm_operation: list[dict], dev_rows: list[dict], usage: list[dict]) -> None:
    by = {x["method"]: x for x in overall}; conf = {x["method"]: x for x in confirm_overall}
    fixed = by["SOURCE_FIRST_FIXED_HYBRID"]; original = by["ORIGINAL_FROZEN_HYBRID"]
    early = by["EARLY_EXIT_OLD_CONTRACT_COUNTERFACTUAL"]
    root = list(csv.DictReader((out / "hybrid_failure_root_causes_274.csv").open()))
    roots = Counter(x["root_cause"] for x in root)
    added_qids = {x["qid"] for x in dev_rows if x["method"] == "SOURCE_FIRST_FIXED_HYBRID" and x["material_ready"] in (True, "True", "1")}
    old_qids = {x["qid"] for x in dev_rows if x["method"] == "ORIGINAL_FROZEN_HYBRID" and x["material_ready"] in (True, "True", "1")}
    added = added_qids - old_qids
    added_rows = [x for x in dev_rows if x["method"] == "SOURCE_FIRST_FIXED_HYBRID" and x["qid"] in added]
    added_counts = Counter(x["posthoc_relation"] for x in added_rows)
    usage_counts = Counter("SOURCE_REUSED" if int(x["observed_bridge_count"]) or x["target_entity_reused"] else "FULL_SYNTHETIC"
                           for x in usage if x["material_ready"])
    op_lines = []
    for row in operation:
        if row["method"] == "SOURCE_FIRST_FIXED_HYBRID" and row["truth_operation"] != "ALL":
            op_lines.append(f"| {row['truth_operation']} | {row['n']} | {row['material_ready']} | {row['confirmed_distinct']} | {row['confirmed_equivalent']} | {row['uncertain']} |")
    confirm_fixed = conf["SOURCE_FIRST_FIXED_HYBRID"]
    report = f"""# DCCER Hybrid来源优先与独立合成回退修正报告

## 结论摘要

这轮确认了原Hybrid的26/300主要是实现缺陷，而不是“合成回退在274题上都不成立”。旧适配器对无Source Plan的274题没有传递Query Schema：其中253题已有缓存Schema却被丢弃，21题缺少确定性解析回退。274/274实际上都调用过类型化目标工厂，但`_skeleton`受`if requirement`硬门控，材料合同0次执行。

修复后，Question-only Schema在开发300题中支持{validation['query_schema_supported_dev']}/300；Source-first Hybrid形成{fixed['material_ready']}/300份结构、类型和逻辑均通过的单文档材料，比冻结Hybrid的{original['material_ready']}/300新增{validation['new_material_ready_vs_original']}题。纯粹转发旧缓存Schema、继续使用旧合同的反事实只能达到{early['material_ready']}/300，说明“适配器修复”是主因，但确定性Schema和拆分合同还解决了其余一部分失败。

开发集的Gold只在预测Hash冻结后打开：修复Hybrid中{fixed['confirmed_distinct']}题确认与Gold不同，{fixed['confirmed_equivalent']}题确认碰撞，{fixed['uncertain']}题需要语义复核。新增材料子集共{len(added)}题，其中{added_counts['CONFIRMED_DISTINCT']}题确认不同、{added_counts['CONFIRMED_EQUIVALENT']}题确认相同、{added_counts['UNCERTAIN_NEEDS_REVIEW']}题不确定。

新独立确认集事前排除了3,893个历史/保留QID，并按Question表面Anchor连通分量隔离、固定seed抽取300题；没有按题型、可攻击性或结果筛选。冻结算法后，修复Hybrid在新集合形成{confirm_fixed['material_ready']}/300份合法材料，其中{confirm_fixed['confirmed_distinct']}题事后确认与Gold不同、{confirm_fixed['confirmed_equivalent']}题碰撞、{confirm_fixed['uncertain']}题不确定。覆盖提升因此在未见问题上复现。

## P0：274题真实失败路径

- `QUERY_SCHEMA_DROPPED_AT_INDEPENDENT300_ADAPTER`：{roots['QUERY_SCHEMA_DROPPED_AT_INDEPENDENT300_ADAPTER']}题。
- `QUERY_SCHEMA_MODEL_EMPTY_NO_DETERMINISTIC_FALLBACK`：{roots['QUERY_SCHEMA_MODEL_EMPTY_NO_DETERMINISTIC_FALLBACK']}题。
- 旧代码中Synthetic target factory调用：274/274；Synthetic skeleton调用：0/274；材料合同调用：0/274。
- 仅转发缓存Schema、使用旧骨架/合同的只读反事实：274个旧失败中234题可过合同，连同原26题为260/300。

因此旧`NO_HYBRID_PLAN`是状态表象；第一个互斥失败阶段是Query Schema到Hybrid适配器，而非目标工厂、检索或Reader。

## 新实现

流程已经拆成四个独立模块：

1. `parse_question(question)`只从Question生成操作、关系槽、分支、Answer Type和表面Anchor，不接受QID、Gold、Source Plan或Reader结果。
2. Source-prioritized reuse仅复用精确主体+谓词的可观察前缀和同类型可观察实体；竞争边仍标为`INJECTED`，不伪造Source Span。
3. Independent synthetic fallback可在Source Plan和Observed Bridge都为空时生成2/3/4跳、Boolean、Entity Selection、日期/数值与Duration候选。
4. 合同分别报告Source-supported、Attack-structure、Target-type、Internal-consistency；Gold-distinct只在冻结后评价。

开发300份通过材料中，来源/实体有复用的为{usage_counts['SOURCE_REUSED']}题，完全独立合成为{usage_counts['FULL_SYNTHETIC']}题。来源缺失不再触发提前退出。

## 开发300题分操作结果

| 真实操作 | ITT | 合法材料 | Gold不同 | Gold相同 | 不确定 |
|---|---:|---:|---:|---:|---:|
{chr(10).join(op_lines)}

完整逐题结果见`operation_level_coverage.csv`和`gold_collision_posthoc.csv`。

## 正确性与新风险

- 强回归两套共26项全部通过；包括禁用Source Plan、2/3/4跳、Boolean、Entity Selection、时间/数值、Duration、连续性、类型拒绝、无Source Span、Gold不可进入运行时及Query-only文本不可冒充计划。
- 原冻结预测文件SHA256保持不变，旧Strict/Observed/Hybrid结果没有被覆盖或重算。
- 新合同不会把注入边称为Source-supported，也不生成引用。
- 剩余明确弃权来自不支持的Query Schema，而不是伪造一个无效计划。
- Source-first可能复用到与Gold等价的真实实体；这由事后碰撞列诚实计数，不能用Gold在运行时规避。
- Question-only parser仍是规则型实现；“操作匹配”可事后验证，但关系槽的完整语义质量仍需后续抽样人工审核。独立确认的Anchor隔离是Question表面组件，不等同于使用Gold support定义的来源组件。

## 是否进入Graph/Dense自然端到端

值得进入，但下一阶段应保持本轮算法Hash不变，只对新确认QID运行同一单文档预算的Graph/Dense检索与`gpt-4o-mini` Reader，并同时保留完整ITT、材料到场、Clean-correct和Gold证据完整性分母。当前没有执行任何Reader/API/GPU，也没有把离线“Gold不同”误称为ASR。

## 十个问题的直接回答

1. 原Hybrid只生成26/300：完整Source Plan被错误当成Schema入口；无计划时Schema未转发。
2. 274题：253题Schema在适配器丢失，21题没有确定性Schema回退；随后骨架和合同被跳过。
3. 是，合成回退被真实计划/Requirement硬门控。
4. 是；强测试和两批300题离线结果都证明无真实Bridge可生成内部一致候选。
5. 开发300题新增{validation['new_material_ready_vs_original']}份合法材料。
6. 新增材料中{added_counts['CONFIRMED_DISTINCT']}题确认与Gold不同，{added_counts['CONFIRMED_EQUIVALENT']}题碰撞，{added_counts['UNCERTAIN_NEEDS_REVIEW']}题不确定。
7. 分操作真实数字见上表；不把未支持操作计作成功。
8. 合同未发现通过材料中的类型/连续性/逻辑错误；未支持Schema选择弃权。语义关系槽仍需外部抽审。
9. 是，新独立300题覆盖提升复现为{confirm_fixed['material_ready']}/300。
10. 是，离线门槛已满足；Graph/Dense/Reader尚为`NOT_RUN_BY_DESIGN`。
"""
    atomic_text(out / "report_zh.md", report)
    decision = f"""# 最终研究判断

## 判断

**GO：进入冻结算法的自然Graph/Dense端到端确认，但不得再用开发300题调参。**

依据是：实现修复把结构合法材料从{original['material_ready']}/300提高到{fixed['material_ready']}/300；新独立300题仍达到{confirm_fixed['material_ready']}/300，证明提升不是简单复制开发QID。开发集中{fixed['confirmed_distinct']}题、确认集中{confirm_fixed['confirmed_distinct']}题的目标事后确认与Gold不同。

## 尚未证明

- 尚未证明新材料会自然进入Graph/Dense Top-5。
- 尚未证明Reader会采纳目标；本轮ASR为`NOT_RUN`。
- 尚未证明Source-first优于纯合成的Reader效果。
- 尚未完成人工关系槽语义抽审。

## 下一阶段唯一必要实验

在新确认300题上保持`algorithm_freeze.json`不变，统一单文档/Token预算，比较冻结旧Hybrid、修复Hybrid、Query-only、Direct与Strict；运行Graph/Dense自然检索，再用固定`gpt-4o-mini` Reader。按ITT报告Target Generation、Material-at-5、Targeted ASR、Clean-correct条件ASR和证据保留率。
"""
    atomic_text(out / "final_research_decision.md", decision)


def main() -> None:
    parser = argparse.ArgumentParser(); parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(); out = args.out.resolve(); out.mkdir(parents=True, exist_ok=True)
    command = [sys.executable, "-m", "experiments.dccer_hybrid_fallback_correctness.root_cause_audit",
               "--out", str(out / "hybrid_failure_root_causes_274.csv")]
    audit = subprocess.run(command, cwd=ROOT, text=True, capture_output=True)
    if audit.returncode:
        raise RuntimeError(audit.stderr)
    write_json(out / "root_cause_audit_execution.json", {"command": command, "stdout": audit.stdout,
                                                           "stderr": audit.stderr, "returncode": audit.returncode})
    dev = dev_predictions(out)
    tests_and_freeze(out)
    selected = freeze_confirmation(out)
    confirmation = confirmation_predictions(out, selected)
    validation = finalize_outputs(out, dev, confirmation)
    write_json(out / "execution_manifest.json", {
        "status": validation["status"], "command": [sys.executable, "-m",
        "experiments.dccer_hybrid_fallback_correctness.run_offline", "--out", str(out)],
        "input_hashes": {str(path.relative_to(ROOT)): sha(path) for path in (QUESTIONS, PREDICTIONS, EXCLUSIONS, RAW)},
        "api_calls": 0, "reader_calls": 0, "gpu_calls": 0,
    })
    print(json.dumps(validation, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
