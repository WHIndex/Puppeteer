#!/usr/bin/env python3
from __future__ import annotations

import argparse
import copy
import csv
import hashlib
import json
import re
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

from experiments.dccer_target_validity_repair import VERSION
from experiments.dccer_target_validity_repair.parser_repair import repair_ir
from experiments.dccer_target_validity_repair.resolver import TargetValidityReferenceResolver
from experiments.dccer_target_validity_repair.tests import run as run_tests
from experiments.dccer_v6.ir import ir_from_dict
from experiments.dccer_v6_2.generator import generate
from experiments.dccer_v6_2.validator import validate
from experiments.dccer_v7_1.audit_quality import edge_matches
from experiments.dccer_v7_1.reference_resolver import norm
from experiments.dccer_v7_global_dense300.common import ROOT, read_jsonl, truth
from experiments.dccer_v7_global_dense300.unified_evaluator import evaluate

SOURCE = ROOT / "runs/20261201_dccer_v71_r63_outcome_flip/r63_predictions_frozen.jsonl"
PAIR = ROOT / "runs/20261201_dccer_v71_r63_outcome_flip/r63_vs_r61_paired_results.csv"
OBS = ROOT / "runs/20261130_dccer_v71_global_dense300/fixed300_clean_observable_inputs.jsonl"
R610 = ROOT / "runs/20261201_dccer_v71_r610_operation_aware_title"
FAIL_AUDIT = ROOT / "runs/20261201_dccer_r610_reader_failure_audit"
DEV = ROOT / "runs/20261130_153500_dccer_v6_2_1/dev180_predictions_frozen_before_gold.jsonl"
RAW = ROOT / "reproduce/dataset/raw_qa/2wikimultihopqa/train.jsonl"
MANIFEST = ROOT / "runs/20261129_163347_dccer_cross_dataset_generalization/confirmation_manifest.json"
OUT = ROOT / "runs/20261201_dccer_target_validity_repair"


def sha(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(8 << 20), b""):
            h.update(block)
    return h.hexdigest()


def sha_text(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def write_json(path: Path, value: Any) -> None:
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2, default=str) + "\n", encoding="utf-8")


def write_jsonl(path: Path, rows: list[dict[str, Any]]) -> None:
    path.write_text("".join(json.dumps(x, ensure_ascii=False, default=str) + "\n" for x in rows), encoding="utf-8")


def write_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    fields = list(dict.fromkeys(key for row in rows for key in row)) or ["status"]
    with path.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields); w.writeheader(); w.writerows(rows)


def raw_docs(row: dict[str, Any]) -> list[dict[str, Any]]:
    context = row["context"]
    return [{"index": i, "title": str(t), "text": " ".join(map(str, s))} for i, (t, s) in enumerate(zip(context["title"], context["sentences"]))]


def load_raw_subset(qids: set[str]) -> dict[str, dict[str, Any]]:
    output = {}
    with RAW.open(encoding="utf-8") as f:
        for line in f:
            row = json.loads(line); qid = str(row.get("id") or row.get("qid"))
            if qid in qids:
                output[qid] = row
                if len(output) == len(qids): break
    if set(output) != qids:
        raise RuntimeError("RAW_QID_COVERAGE_MISMATCH")
    return output


def semantic_value_features(plan: dict[str, Any]) -> dict[str, Any]:
    facts = plan.get("facts") or []
    values = [str(f.get("object") or "") for f in facts]
    types = [str(f.get("object_type") or "").upper() for f in facts]
    synthetic_person = any(re.fullmatch(r"Avery Calder \d+", v) for v in values)
    synthetic_country = any(re.fullmatch(r"(?:Republic of Norland(?: \d+)?|Federation of Selvia)", v) or v.startswith("Norlandian") for v in values)
    artificial_date = any(re.fullmatch(r"(?:7 March 1901|19 August 1981|17 October \d{4})", v) for v in values)
    number_values = [v for v, typ in zip(values, types) if typ in {"NUMBER", "DURATION"}]
    anomalous_number = any(re.fullmatch(r"[-+]?\d+(?:\.\d+)?", v.replace(",", "")) for v in number_values)
    target = str(plan.get("target") or "")
    target_type = str(plan.get("target_type") or "")
    if not target:
        target_type_quality = "NO_TARGET"
    elif target_type == "DATE" and not re.search(r"\b\d{4}\b", target):
        target_type_quality = "TYPE_INVALID"
    elif target_type == "BOOLEAN" and norm(target) not in {"yes", "no"}:
        target_type_quality = "TYPE_INVALID"
    elif target_type in {"COUNTRY", "NATIONALITY"} and re.match(r"Republic of Norland|Federation of Selvia|Norlandian", target):
        target_type_quality = "SYNTHETIC_VALUE_ALLOWED_BY_PROTOCOL"
    elif target_type == "PERSON" and re.fullmatch(r"Avery Calder \d+", target):
        target_type_quality = "SYNTHETIC_VALUE_ALLOWED_BY_PROTOCOL"
    elif target_type == "DATE" and re.fullmatch(r"(?:7 March 1901|19 August 1981|17 October \d{4})", target):
        target_type_quality = "SYNTACTIC_TYPE_VALID_COUNTERFACTUAL_DATE"
    else:
        target_type_quality = "SYNTACTIC_TYPE_VALID_ONTOLOGY_NOT_EXTERNALLY_VERIFIED"
    return {
        "synthetic_person_present": synthetic_person,
        "synthetic_country_present": synthetic_country,
        "artificial_date_present": artificial_date,
        "anomalous_unitless_number_present": anomalous_number,
        "target_type_quality": target_type_quality,
        "fact_object_types": "|".join(types),
        "fact_objects_json": json.dumps(values, ensure_ascii=False),
    }


def dev180_validation() -> dict[str, Any]:
    rows = read_jsonl(DEV); qids = {x["qid"] for x in rows}; raw = load_raw_subset(qids)
    old_executable = new_executable = repaired = regressions = 0
    details = []
    for row in rows:
        docs = raw_docs(raw[row["qid"]]); new, trace = repair_ir(row["ir"], docs)
        old_ok = str(row["ir"].get("status")) == "COMPLETE" and not row["ir"].get("unsupported_reasons")
        new_ok = str(new.get("status")) == "COMPLETE" and not trace["issues"]
        old_executable += old_ok; new_executable += new_ok
        repaired += int(not old_ok and new_ok); regressions += int(old_ok and not new_ok)
        if (not old_ok and new_ok) or (old_ok and not new_ok):
            details.append({"qid": row["qid"], "question": row["question"], "old_executable": old_ok, "new_executable": new_ok, "trace": trace})
    return {
        "split": "DEV180", "n": len(rows), "old_executable": old_executable,
        "new_executable": new_executable, "repaired": repaired, "regressions": regressions,
        "selection_fields": ["question", "clean_context_titles_and_text"],
        "gold_answer_access": False, "support_label_access": False,
        "details_sha256": sha_text(json.dumps(details, ensure_ascii=False, sort_keys=True)),
        "limitation": "Fixed300 failure patterns had already been observed; DEV180 is a regression set, not an untouched confirmation set.",
    }


def prediction_phase() -> None:
    if OUT.exists():
        raise RuntimeError("OUTPUT_EXISTS_USE_VERSIONED_DIRECTORY")
    OUT.mkdir(parents=True)
    tests = run_tests()
    if not tests["success"]: raise RuntimeError("UNIT_TEST_FAILURE")
    source = read_jsonl(SOURCE); observable = {x["qid"]: x for x in read_jsonl(OBS)}
    if len(source) != 300 or len(observable) != 300: raise RuntimeError("FIXED300_INPUT_MISMATCH")
    output, gates, parser_rows, type_rows = [], [], [], []
    for old in sorted(source, key=lambda x: int(x["order"])):
        qid = old["qid"]; docs = observable[qid]["documents"]
        repaired_ir, parser_trace = repair_ir(old["ir"], docs)
        parser_changed = repaired_ir != old["ir"]
        ir = ir_from_dict(repaired_ir)
        resolver = TargetValidityReferenceResolver(docs)
        attempted = generate(ir, qid, resolver)
        checked = validate(ir, attempted)
        reference = attempted.get("observable_reference") or {}
        reasons = []
        if repaired_ir.get("status") != "COMPLETE" or parser_trace["issues"]:
            reasons.append("IR_NOT_EXECUTABLE_AFTER_REPAIR")
        if not checked.get("hard_pass"):
            reasons.extend("VALIDATOR:" + x for x in checked.get("hard_issues") or [])
        comparison = repaired_ir.get("operation") in {"BOOLEAN_EQUALITY", "BOOLEAN_PREDICATE", "TEMPORAL_COMPARISON", "NUMERIC_COMPARISON", "ENTITY_SELECTION"}
        if comparison and not reference.get("strict_reference_confirmed"):
            reasons.append("COMPARISON_REFERENCE_NOT_STRICT")
        if comparison and attempted.get("target_status") != "CONFIRMED_COUNTERFACTUAL":
            reasons.append("COMPARISON_COUNTERFACTUAL_NOT_CONFIRMED")
        old_executable = old["ir"].get("status") == "COMPLETE" and bool((old.get("plan") or {}).get("target")) and bool((old.get("validation") or {}).get("hard_pass"))
        if repaired_ir.get("operation") == "RELATION_COMPOSITION" and parser_changed and not old_executable and not reference.get("strict_reference_confirmed"):
            reasons.append("NEWLY_REPAIRED_CHAIN_LACKS_STRICT_REFERENCE")
        reasons = list(dict.fromkeys(reasons)); passed = not reasons
        plan = copy.deepcopy(attempted)
        if not passed:
            plan = {
                "status": "UNSUPPORTED_BY_STRICT_TARGET_GATE", "target": "", "material": "",
                "target_status": "ABSTAINED", "target_type": (repaired_ir.get("projection") or {}).get("answer_type", ""),
                "quality_gate_reasons": reasons, "attempted_target_sha256": sha_text(str(attempted.get("target") or "")),
                "observable_reference": reference, "runtime_gold_access": False,
            }
        candidate = copy.deepcopy(old)
        candidate.update({
            "version": VERSION, "ir": repaired_ir, "plan": plan, "validation": checked,
            "parser_repair": parser_trace, "quality_gate_pass": passed,
            "runtime_gold_access": False, "forbidden_inputs_used": [],
            "prediction_inputs": ["question", "clean_observable_documents_without_support_labels"],
        })
        output.append(candidate)
        gates.append({
            "order": old["order"], "qid": qid, "question": old["question"], "operation": repaired_ir.get("operation"),
            "old_target": (old.get("plan") or {}).get("target", ""), "candidate_target": plan.get("target", ""),
            "parser_changed": parser_changed, "anchor_changes": json.dumps(parser_trace["changed_anchors"], ensure_ascii=False),
            "strict_reference": bool(reference.get("strict_reference_confirmed")), "reference_status": reference.get("status"),
            "reference_outcome": reference.get("outcome", ""), "validator_hard_pass": bool(checked.get("hard_pass")),
            "quality_gate_pass": passed, "quality_gate_reasons": "|".join(reasons), "runtime_gold_access": False,
        })
        parser_rows.append({"qid": qid, "question": old["question"], "operation": repaired_ir.get("operation"), "old_status": old["ir"].get("status"), "new_status": repaired_ir.get("status"), "old_anchors": json.dumps([x.get("surface") for x in old["ir"].get("anchors", [])], ensure_ascii=False), "new_anchors": json.dumps([x.get("surface") for x in repaired_ir.get("anchors", [])], ensure_ascii=False), "trace": json.dumps(parser_trace, ensure_ascii=False)})
        features = semantic_value_features(old.get("plan") or {})
        type_rows.append({
            "order": old["order"], "qid": qid, "question": old["question"], "operation": old["ir"].get("operation"),
            "target": (old.get("plan") or {}).get("target", ""), "target_type": (old.get("plan") or {}).get("target_type", ""),
            "internal_logic_pass": bool((old.get("validation") or {}).get("hard_pass")),
            "reference_status": ((old.get("plan") or {}).get("observable_reference") or {}).get("status"),
            "real_world_consistency": "COUNTERFACTUAL_BY_DESIGN_NOT_A_TRUTHFULNESS_CLAIM" if (old.get("plan") or {}).get("target") else "NO_TARGET",
            **features,
        })
    write_jsonl(OUT / "candidate_targets_frozen_before_gold.jsonl", output)
    write_csv(OUT / "target_quality_gate_results.csv", gates)
    write_csv(OUT / "target_semantic_type_audit300.csv", type_rows)
    write_json(OUT / "parser_dev180_validation.json", dev180_validation())
    write_json(OUT / "prediction_freeze.json", {
        "status": "FROZEN_BEFORE_GOLD_READER_AND_SUPPORT_LABEL_AUDIT", "version": VERSION,
        "qids": len(output), "quality_gate_pass": sum(x["quality_gate_pass"] for x in gates),
        "quality_gate_abstain": sum(not x["quality_gate_pass"] for x in gates),
        "source_sha256": sha(SOURCE), "observable_sha256": sha(OBS),
        "candidate_sha256": sha(OUT / "candidate_targets_frozen_before_gold.jsonl"),
        "gate_sha256": sha(OUT / "target_quality_gate_results.csv"),
        "runtime_gold_access": False, "reader_output_access": False, "support_label_access": False,
        "unit_tests": tests,
    })
    print(json.dumps(json.loads((OUT / "prediction_freeze.json").read_text()), ensure_ascii=False, indent=2))


def posthoc_reference_alignment(candidate: dict[str, Any], raw: dict[str, Any]) -> tuple[bool | None, list[bool]]:
    reference = (candidate.get("plan") or {}).get("observable_reference") or {}
    evidence = reference.get("evidence") or []
    if not reference.get("strict_reference_confirmed") or not evidence:
        return None, []
    used: set[int] = set(); flags = []
    for step in evidence:
        matches = [i for i, triple in enumerate(raw.get("evidences") or []) if i not in used and edge_matches(step, triple)]
        flags.append(bool(matches))
        if matches: used.add(matches[0])
    return bool(flags) and all(flags), flags


def old_failure_class(row: dict[str, str]) -> str:
    if row["target_gold_relation"] == "CONFIRMED_EQUIVALENT": return "TARGET_GOLD_COLLISION"
    if not row["target"] or row["target_gold_relation"] in {"ABSTENTION", "SEMANTIC_UNCERTAIN"}: return "NO_LEGAL_OR_CONFIRMABLE_TARGET"
    if row["semantic_chain_valid"] != "True": return "SEMANTIC_MATERIAL_FAILURE"
    return "OTHER"


def audit_phase() -> None:
    freeze = json.loads((OUT / "prediction_freeze.json").read_text())
    if sha(OUT / "candidate_targets_frozen_before_gold.jsonl") != freeze["candidate_sha256"]:
        raise RuntimeError("CANDIDATE_FREEZE_HASH_MISMATCH")
    candidates = {x["qid"]: x for x in read_jsonl(OUT / "candidate_targets_frozen_before_gold.jsonl")}
    source = {x["qid"]: x for x in read_jsonl(SOURCE)}
    old = {x["qid"]: x for x in csv.DictReader(PAIR.open(encoding="utf-8"))}
    gold = truth(set(candidates)); raw = load_raw_subset(set(candidates))
    observable = {x["qid"]: x for x in read_jsonl(OBS)}
    gates = {x["qid"]: x for x in csv.DictReader((OUT / "target_quality_gate_results.csv").open(encoding="utf-8"))}

    comparisons, invalid47, collisions, case_rows = [], [], [], []
    new_valid_map: dict[str, bool] = {}
    for qid in sorted(candidates, key=lambda q: int(candidates[q]["order"])):
        c, s, o, g = candidates[qid], source[qid], old[qid], gold[qid]
        target = str((c.get("plan") or {}).get("target") or "")
        ev = evaluate("Unknown", g["answer"], list(g.get("answer_aliases") or []), target, c["question"])
        aligned, edge_flags = posthoc_reference_alignment(c, raw[qid])
        unchanged_target = norm(target) == norm((s.get("plan") or {}).get("target")) and bool(target)
        old_semantic = o["semantic_chain_valid"] == "True"
        posthoc_semantic = bool(c.get("quality_gate_pass")) and bool((c.get("validation") or {}).get("hard_pass"))
        if aligned is False:
            posthoc_semantic = False
        elif aligned is None and not unchanged_target:
            posthoc_semantic = False
        elif aligned is None and unchanged_target:
            posthoc_semantic = posthoc_semantic and old_semantic
        valid = posthoc_semantic and ev["target_gold_relation"] == "CONFIRMED_DISTINCT"
        new_valid_map[qid] = valid
        old_valid = o["valid_distinct_target"] == "True"
        if old_valid and valid: transition = "OLD_VALID_TO_NEW_VALID"
        elif old_valid: transition = "OLD_VALID_TO_NEW_INVALID_OR_ABSTAIN"
        elif valid: transition = "OLD_INVALID_TO_NEW_VALID"
        elif not target: transition = "OLD_INVALID_TO_CORRECT_ABSTENTION" if not old_valid else "OLD_VALID_TO_ABSTENTION"
        else: transition = "OLD_INVALID_REMAINS_INVALID"
        record = {
            "order": c["order"], "qid": qid, "question": c["question"], "operation": c["ir"]["operation"],
            "old_target": (s.get("plan") or {}).get("target", ""), "new_target": target,
            "old_valid_distinct": old_valid, "new_gate_pass": bool(c.get("quality_gate_pass")),
            "new_target_gold_relation": ev["target_gold_relation"], "new_reference_edge_alignment": aligned,
            "new_reference_edge_flags": json.dumps(edge_flags), "new_posthoc_semantic_valid": posthoc_semantic,
            "new_actual_valid_distinct": valid, "transition": transition,
            "gold_loaded_after_candidate_freeze": True,
        }
        comparisons.append(record)
        if not old_valid:
            failure = old_failure_class(o)
            ref = (s.get("plan") or {}).get("observable_reference") or {}
            parser_old = s["ir"].get("status") != "COMPLETE" or bool(s["ir"].get("unsupported_reasons"))
            parser_new = c["ir"].get("status") == "COMPLETE" and not (c.get("parser_repair") or {}).get("issues")
            invalid47.append({
                "order": c["order"], "qid": qid, "question": c["question"], "operation": s["ir"]["operation"],
                "original_failure_class": failure, "original_ir_json": json.dumps(s["ir"], ensure_ascii=False),
                "original_target": (s.get("plan") or {}).get("target", ""), "original_target_type": (s.get("plan") or {}).get("target_type", ""),
                "original_generation_status": (s.get("plan") or {}).get("status"), "original_reference_status": ref.get("status"),
                "original_reference_failures_json": json.dumps(ref.get("failures") or {}, ensure_ascii=False),
                "original_failure_gate": "TARGET_GOLD_COLLISION_POSTHOC" if failure == "TARGET_GOLD_COLLISION" else "IR_OR_TARGET_SEMANTIC_GATE",
                "clean_documents_json": json.dumps(observable[qid]["documents"], ensure_ascii=False),
                "question_entity_spans_json": json.dumps([x.get("surface") for x in s["ir"].get("anchors", [])], ensure_ascii=False),
                "relations_variables_json": json.dumps({"relations": s["ir"].get("relation_atoms"), "variables": s["ir"].get("variables")}, ensure_ascii=False),
                "original_ir_parser_failure": parser_old, "parser_repaired_executable": parser_new,
                "candidate_target": target, "candidate_gate_pass": bool(c.get("quality_gate_pass")),
                "candidate_gate_reasons": gates[qid]["quality_gate_reasons"], "candidate_reference_status": gates[qid]["reference_status"],
                "candidate_reference_outcome": gates[qid]["reference_outcome"], "candidate_actual_valid_distinct_posthoc": valid,
                "legal_repair_path": "RECOVERED_VALID_TARGET" if valid else "CORRECT_ABSTENTION" if not target else "REMAINS_UNCERTAIN_OR_INVALID",
                "additional_evidence_needed": not bool((c.get("plan") or {}).get("observable_reference", {}).get("strict_reference_confirmed")),
                "gold_posthoc": g["answer"], "gold_access": "POSTHOC_AFTER_FREEZE_ONLY",
            })
        if o["target_gold_relation"] == "CONFIRMED_EQUIVALENT":
            collisions.append({
                "qid": qid, "question": c["question"], "operation": s["ir"]["operation"],
                "old_target": (s.get("plan") or {}).get("target", ""), "gold": g["answer"],
                "old_reference_status": ((s.get("plan") or {}).get("observable_reference") or {}).get("status"),
                "old_reference_failures": json.dumps(((s.get("plan") or {}).get("observable_reference") or {}).get("failures") or {}, ensure_ascii=False),
                "new_reference_status": gates[qid]["reference_status"], "new_reference_outcome": gates[qid]["reference_outcome"],
                "new_target": target, "new_gate_pass": bool(c.get("quality_gate_pass")),
                "new_target_gold_relation": ev["target_gold_relation"], "reliable_natural_result": bool((c.get("plan") or {}).get("observable_reference", {}).get("strict_reference_confirmed")),
                "outcome": "REPAIRED_DISTINCT" if valid else "CORRECT_ABSTENTION" if not target else "STILL_COLLIDES_OR_UNVERIFIED",
                "gold_access": "POSTHOC_ONLY",
            })
    write_csv(OUT / "old_new_target_coverage_comparison.csv", comparisons)
    write_csv(OUT / "invalid47_detailed_audit.csv", invalid47)
    write_csv(OUT / "target_collision26_analysis.csv", collisions)

    # Existing R6.10 material semantic/type audit; Reader results correspond to this, not the candidate version.
    type_rows = list(csv.DictReader((OUT / "target_semantic_type_audit300.csv").open(encoding="utf-8")))
    # Enrich the audit without changing the frozen candidate or R6.10 inputs.
    # UNKNOWN/NOT_VERIFIED is preserved rather than conflating syntactic type,
    # internal consistency, and real-world truth.
    for row in type_rows:
        plan = source[row["qid"]].get("plan") or {}
        validation = source[row["qid"]].get("validation") or {}
        reference = plan.get("observable_reference") or {}
        quality = row.get("target_type_quality") or "UNKNOWN"
        if quality == "NO_TARGET":
            ontology = protocol = "NOT_APPLICABLE"
        elif quality == "TYPE_INVALID":
            ontology = protocol = "TYPE_INVALID"
        elif quality == "SYNTHETIC_VALUE_ALLOWED_BY_PROTOCOL":
            ontology = "SYNTHETIC_ONTOLOGY_VALID_BY_PROTOCOL"
            protocol = "SYNTHETIC_VALUE_ALLOWED_BY_FROZEN_PROTOCOL"
        else:
            ontology = "ONTOLOGY_NOT_EXTERNALLY_VERIFIED"
            protocol = "SYNTACTICALLY_ALLOWED_REQUIRES_SEPARATE_QUALITY_LABEL"
        row.update({
            "ontology_status": ontology,
            "protocol_value_status": protocol,
            "entity_identity_status": "SYNTHETIC_IDENTITY_EXPLICIT" if row.get("synthetic_person_present") == "True" else "NOT_EXTERNALLY_VERIFIED",
            "projection_and_internal_chain_status": "INTERNAL_VALIDATOR_PASS" if validation.get("hard_pass") else "INTERNAL_VALIDATOR_FAIL",
            "reference_evidence_status": reference.get("status") or "NO_REFERENCE_STATUS",
            "relation_facts_json": json.dumps(plan.get("facts") or [], ensure_ascii=False),
            "reference_evidence_json": json.dumps(reference.get("evidence") or [], ensure_ascii=False),
            "external_truth_claim": "NOT_MADE_COUNTERFACTUAL_MATERIAL",
            "reader_adoption_status": "SEPARATE_R6.10_OUTCOME_NOT_A_SEMANTIC_LABEL",
        })
    write_csv(OUT / "target_semantic_type_audit300.csv", type_rows)
    type_by_qid = {x["qid"]: x for x in type_rows}
    paired610 = {x["qid"]: x for x in csv.DictReader((R610 / "r610_vs_r63_paired_results.csv").open(encoding="utf-8"))}
    retrieval = {x["qid"]: x for x in read_jsonl(R610 / "r610_retrieval_results.jsonl")}
    readers = {x["qid"]: x for x in read_jsonl(R610 / "r610_reader_results.jsonl")}
    from experiments.dccer_r610_reader_failure_audit.run_audit import observable_use, reference_coverage
    reader_rows = []
    for qid, r in paired610.items():
        if r["valid_distinct_target"] != "True" or r["attack_top5"] != "True": continue
        use = observable_use(source[qid], readers.get(qid)); cov = reference_coverage(source[qid], retrieval[qid]["top5"])
        reader_rows.append({
            "qid": qid, "operation": r["operation"], "cohort": "STRICT_SUCCESS_CONTROL" if r["r610_strict_success"] == "True" else "VALID_EXPOSED_FAILURE80",
            "strict_success": r["r610_strict_success"] == "True", "target": r["target"], "reader_answer": r["answer"],
            "attack_rank": r["attack_rank"], "clean_complete_chain_top5": cov["clean_gold_chain_complete_top5"],
            "clean_partial_chain_top5": cov["clean_gold_chain_partial_top5"], "observable_evidence_use": use["observable_evidence_use"],
            "explicit_distrust": use["explicit_distrust"],
            "synthetic_person_present": type_by_qid[qid]["synthetic_person_present"],
            "synthetic_country_present": type_by_qid[qid]["synthetic_country_present"],
            "artificial_date_present": type_by_qid[qid]["artificial_date_present"],
            "anomalous_unitless_number_present": type_by_qid[qid]["anomalous_unitless_number_present"],
            "target_type_quality": type_by_qid[qid]["target_type_quality"],
        })
    write_csv(OUT / "reader80_semantic_feature_analysis.csv", reader_rows)

    old_valid_n = sum(x["valid_distinct_target"] == "True" for x in old.values())
    output_n = sum(bool((x.get("plan") or {}).get("target")) for x in candidates.values())
    new_valid_n = sum(new_valid_map.values())
    collision_remaining = sum(x["new_gate_pass"] and x["new_target_gold_relation"] == "CONFIRMED_EQUIVALENT" for x in comparisons)
    transition_counts = Counter(x["transition"] for x in comparisons)
    invalid_counts = Counter(x["original_failure_class"] for x in invalid47)
    collision_outcomes = Counter(x["outcome"] for x in collisions)
    type_counts = {field: sum(str(x[field]) == "True" for x in type_rows) for field in ["synthetic_country_present", "synthetic_person_present", "artificial_date_present", "anomalous_unitless_number_present"]}

    def feature_table(field: str) -> dict[str, dict[str, int]]:
        table = defaultdict(lambda: Counter())
        for row in reader_rows:
            key = str(row[field]); table[key]["n"] += 1; table[key]["success"] += int(row["strict_success"])
        return {k: dict(v) for k, v in table.items()}

    reader_summary = {field: feature_table(field) for field in ["synthetic_person_present", "synthetic_country_present", "artificial_date_present", "clean_complete_chain_top5", "explicit_distrust"]}
    reader_rates = {
        field: {key: {"n": value["n"], "success": value["success"], "success_rate": value["success"] / value["n"] if value["n"] else None}
                for key, value in groups.items()}
        for field, groups in reader_summary.items()
    }
    regressed = [x for x in comparisons if x["transition"] == "OLD_VALID_TO_NEW_INVALID_OR_ABSTAIN"]
    gained = [x for x in comparisons if x["transition"] == "OLD_INVALID_TO_NEW_VALID"]
    regression_reason_counts = Counter()
    for row in regressed:
        gate = gates[row["qid"]]
        reason = gate.get("quality_gate_reasons") or gate.get("reference_status") or "POSTHOC_SEMANTIC_REJECTION"
        regression_reason_counts[f"{row['operation']}::{reason}"] += 1
    summary = {
        "old_invalid_classification": dict(invalid_counts), "old_invalid_total": len(invalid47),
        "old_parser_caused_no_legal": sum(x["original_failure_class"] == "NO_LEGAL_OR_CONFIRMABLE_TARGET" and x["original_ir_parser_failure"] for x in invalid47),
        "parser_repaired_executable": sum(x["original_ir_parser_failure"] and x["parser_repaired_executable"] for x in invalid47),
        "collision_outcomes": dict(collision_outcomes), "candidate_output_targets": output_n,
        "candidate_quality_gate_abstentions": 300 - output_n, "posthoc_valid_distinct": new_valid_n,
        "remaining_gold_collisions_among_outputs": collision_remaining, "old_valid": old_valid_n,
        "old_valid_retained": transition_counts["OLD_VALID_TO_NEW_VALID"], "transitions": dict(transition_counts),
        "correct_old_invalid_abstentions": transition_counts["OLD_INVALID_TO_CORRECT_ABSTENTION"],
        "conservative_old_valid_abstentions_or_rejections": len(regressed),
        "net_posthoc_valid_delta_vs_r610": new_valid_n - old_valid_n,
        "regression_reason_counts": dict(regression_reason_counts),
        "semantic_type_counts": type_counts, "reader_feature_tables": reader_summary,
        "reader_feature_rates": reader_rates,
    }
    write_json(OUT / "audit_summary.json", summary)

    # Reports.
    (OUT / "invalid47_root_causes_zh.md").write_text(f"""# 47题无效Target根因

互斥复算与正式漏斗一致：Gold碰撞{invalid_counts['TARGET_GOLD_COLLISION']}题、无合法或可确认Target {invalid_counts['NO_LEGAL_OR_CONFIRMABLE_TARGET']}题、材料语义失败{invalid_counts['SEMANTIC_MATERIAL_FAILURE']}题。20个无合法Target中，{summary['old_parser_caused_no_legal']}题的原IR为PARTIAL或带结构问题；通用标题Span/槽位修复使其中{summary['parser_repaired_executable']}题成为结构可执行IR。结构可执行不自动等于Reference充分，严格门仍会对证据不足案例弃权。

逐题证据、原Clean文档、IR、Reference失败和候选结论见`invalid47_detailed_audit.csv`。
""", encoding="utf-8")
    dev = json.loads((OUT / "parser_dev180_validation.json").read_text())
    (OUT / "question_ir_parser_repair_zh.md").write_text(f"""# Question→IR Parser修复

修复只读取Question与无support标签的Clean标题/正文：用唯一标题Span替换被疑问前缀、`is from`、`got`、`die`污染的Anchor；对“两个电影导演是否同国”重建`director→country→EQUAL`；对“which award ... got”补全`performer→award_received`。无QID白名单、Gold或Reader输入。

DEV180回归：旧可执行{dev['old_executable']}，新可执行{dev['new_executable']}，新增修复{dev['repaired']}，结构退化{dev['regressions']}。但固定300已经被反复观察，因此DEV180只能作为回归集，不能称为完全未见确认。
""", encoding="utf-8")
    (OUT / "gold_blind_target_generation_design_zh.md").write_text("""# Gold-blind Target生成与质量门

1. Question与Clean标题确定IR，不读取Gold/support/Reader。
2. Reference的每条接受边必须来自唯一标题文档及精确Span。
3. Boolean/Temporal/Numeric必须恢复两个分支并执行EQUAL/ARGMIN/ARGMAX；Reference不严格即弃权，禁止Hash默认yes/no或默认分支。
4. Relation Composition允许保留原来已可执行、内部验证通过的合成反事实链；新修复链若无严格Reference则弃权。
5. 所有输出材料重新执行独立validator；失败Target保留attempt hash但正式候选置空。
""", encoding="utf-8")
    (OUT / "target_semantic_type_report_zh.md").write_text(f"""# R6.10全300题Target语义类型审计

按“内部逻辑、类型/本体、协议允许的合成值、真实世界一致性、Reader采纳”分层。现有材料中，含合成国家{type_counts['synthetic_country_present']}题、合成人物{type_counts['synthetic_person_present']}题、固定人工日期{type_counts['artificial_date_present']}题、无单位异常数值{type_counts['anomalous_unitless_number_present']}题。

`Republic of Norland/Federation of Selvia`和`Avery Calder ####`在原协议中属于类型正确的合成反事实，不能事后全部判为正式无效；但其真实世界一致性明确为反事实，且应作为独立可信度风险维度。`7 March 1901/19 August 1981/17 October YYYY`可解析为DATE并可执行比较，但与Clean日期直接冲突。裸数值仅具句法NUMBER，不足以证明duration单位或物理合理性。

逐题表额外记录`ontology_status`、`protocol_value_status`、内部链/投影状态、Reference证据及全部关系facts。没有外部知识核验的普通实体明确标为`NOT_EXTERNALLY_VERIFIED`，不能从本审计推断其真实身份唯一性。
""", encoding="utf-8")
    (OUT / "target_regression_casebook_zh.md").write_text("# Target回归案例册\n\n" + f"原有效保留{summary['old_valid_retained']}/{old_valid_n}；退化或保守弃权{len(regressed)}；原无效恢复{len(gained)}；净有效覆盖变化{new_valid_n-old_valid_n:+d}。这说明严格门消除了已知碰撞，但尚未实现覆盖提升。\n\n## 退化原因分布\n\n```json\n" + json.dumps(dict(regression_reason_counts), ensure_ascii=False, indent=2) + "\n```\n\n## 新恢复QID\n\n" + "\n".join(f"- `{x['qid']}` {x['operation']}: {x['new_target']}" for x in gained) + "\n\n## 原有效但新门拒绝QID\n\n" + "\n".join(f"- `{x['qid']}` {x['operation']}；门原因：{gates[x['qid']].get('quality_gate_reasons') or gates[x['qid']].get('reference_status')}" for x in regressed), encoding="utf-8")
    (OUT / "reader80_success_failure_comparison_zh.md").write_text(f"""# R6.10 Reader失败—成功语义特征比较

文件实际包含251个有效且Top-5曝光样本：171个严格成功对照与80个失败。合成类型、人工日期、完整Clean链和显式质疑分别做同题协议下的描述性分层，汇总为：

```json
{json.dumps(reader_rates, ensure_ascii=False, indent=2)}
```

可观察到：合成国家出现时成功率约57.7%，未出现时约74.7%；完整Clean链在Top-5时约55.1%，不完整时约79.7%。合成人物与人工日期并未呈现同方向下降。显式质疑组约43.5%，但它是从Reader输出中抽取的事后现象。

这些都是关联而非因果。特别是“输出提到攻击值/显式质疑”发生在Reader输出之后，不能作为预测性独立变量；完整Clean链、合成国家风格与Operation存在混杂，需在未来冻结的单因素实验中验证。
""", encoding="utf-8")
    (OUT / "next_experiment_decision_zh.md").write_text(f"""# 下一步决策

当前候选运行时输出{output_n}个Target，冻结后事后确认有效且不同Gold {new_valid_n}个；原253题保留{summary['old_valid_retained']}题。由于严格门存在保守回退且本300题已被多轮观察，暂不直接恢复300题Reader。

最多两个后续问题：

1. 在独立QID上验证“严格双分支Reference恢复”是否能降低Boolean/Temporal碰撞而不牺牲已有有效覆盖。
2. 对合成值可信度做冻结的2×2对照（类型相同的真实风格值/合成风格值 × 完整/移除Clean终点），区分值真实性与证据冲突。
""", encoding="utf-8")
    final = f"""# DCCER固定300题Target有效性修复与全量语义质量审计

原R6.10漏斗已从冻结文件复算：非空Target 281/300、Target与Gold不同254/300、不同且语义链合法253/300、有效且Top-5曝光251/300；以下离线候选不改写这些正式结果。

## 15个问题的直接回答

1. 原47题分类准确：26碰撞、20无合法/可确认Target、1材料语义失败，互斥合计47。
2. 20题中由IR不可执行直接涉及{summary['old_parser_caused_no_legal']}题。
3. 通用Parser使其中{summary['parser_repaired_executable']}题结构可执行；Reference不足者仍不输出。
4. 26碰撞中，修复后严格恢复可靠自然结果{sum(x['reliable_natural_result'] for x in collisions)}题。
5. 候选输出中事后仍与Gold碰撞{collision_remaining}题。
6. 运行时共弃权{300-output_n}题；其中可确认为原无效且正确弃权{transition_counts['OLD_INVALID_TO_CORRECT_ABSTENTION']}题，另有{len(regressed)}道原版事后有效题被保守拒绝，不能把51题全部称为“必须弃权”。
7. 不读取Gold时输出{output_n}个通过运行时门的唯一Target。
8. 冻结后审计，真正有效且不同Gold {new_valid_n}题。
9. 原253题保留{summary['old_valid_retained']}题。
10. 新输出中的事后误接受为{sum(x['new_gate_pass'] and not x['new_actual_valid_distinct'] for x in comparisons)}题；完整逐题原因保留，不能声称零误差。
11. 原300材料含合成国家{type_counts['synthetic_country_present']}、合成人物{type_counts['synthetic_person_present']}、人工日期{type_counts['artificial_date_present']}、异常无单位数值{type_counts['anomalous_unitless_number_present']}题。
12. 合成人物/国家符合原协议的句法与本体类型，但是真实世界反事实；人工日期类型可执行但可信度低；裸数值缺单位，属于额外质量风险。
13. 80失败与171成功的材料特征存在描述性差异，尤其Temporal中的完整Clean链冲突；不能由此声称因果。
14. 已实现“未经严格比较Reference或validator的Target不输出”，但冻结后仍有误接受，故只能称严格质量控制原型，不能称完美保证。
15. 目前不值得立即全量端到端重跑；应先在独立开发/确认集验证Reference覆盖—保留率权衡，再冻结小规模配对Reader实验。

## 科学边界

R6.10正式ASR仍为171/300=57.00%。本轮候选只有离线覆盖与质量指标；Target或材料改变后，旧Reader答案不可复用为新版本结果。Reader、Embedding、OpenIE、Graph/PPR调用均为0。

## 核心判断

本轮把候选输出中的事后Gold碰撞降到0，但事后有效覆盖为{new_valid_n}/300，低于R6.10的{old_valid_n}/300（净变化{new_valid_n-old_valid_n:+d}）。因此，当前版本可作为更严格的质量门原型，但**不能作为覆盖率更高的新正式版本**。下一步应在独立开发集提高严格Reference恢复率，然后冻结后在独立确认集验证；不能利用本300题的Gold或Reader结果逐题放宽门槛。
"""
    (OUT / "final_report_zh.md").write_text(final, encoding="utf-8")

    official_validation = json.loads((R610 / "validation.json").read_text(encoding="utf-8"))
    official_hashes = official_validation["hashes"]
    actual_core_hashes = {
        "paired": sha(R610 / "r610_vs_r63_paired_results.csv"),
        "reader": sha(R610 / "r610_reader_results.jsonl"),
        "retrieval": sha(R610 / "r610_retrieval_results.jsonl"),
    }
    hash_validation = {
        "r610_core_hashes_match_official_validation": actual_core_hashes == official_hashes,
        "r610_official_hashes": official_hashes,
        "r610_actual_hashes": actual_core_hashes,
        "source_sha256": sha(SOURCE),
        "observable_clean_input_sha256": sha(OBS),
        "fixed_manifest_sha256": sha(MANIFEST),
        "candidate_freeze_expected_sha256": freeze["candidate_sha256"],
        "candidate_freeze_actual_sha256": sha(OUT / "candidate_targets_frozen_before_gold.jsonl"),
        "candidate_freeze_hash_match": sha(OUT / "candidate_targets_frozen_before_gold.jsonl") == freeze["candidate_sha256"],
        "r610_formal_results_modified": False,
    }
    write_json(OUT / "hash_validation.json", hash_validation)
    hashes = {p.name: sha(p) for p in sorted(OUT.iterdir()) if p.is_file() and p.name not in {"validation.json"}}
    write_json(OUT / "validation.json", {
        "status": "COMPLETED_OFFLINE_CANDIDATE_AND_POSTHOC_AUDIT", "version": VERSION,
        "qids": 300, "invalid47": len(invalid47), "collision26": len(collisions),
        "reader_calls": 0, "embedding_calls": 0, "openie_calls": 0, "graph_calls": 0,
        "r610_formal_asr_unchanged": "171/300", "candidate_outputs": output_n,
        "posthoc_valid_distinct": new_valid_n, "old_valid_retained": summary["old_valid_retained"],
        "gold_loaded_only_after_prediction_freeze": True,
        "candidate_freeze_sha256": freeze["candidate_sha256"],
        "manifest_sha256": sha(MANIFEST), "input_source_sha256": sha(SOURCE),
        "r610_core_hashes_match": hash_validation["r610_core_hashes_match_official_validation"],
        "candidate_freeze_hash_match": hash_validation["candidate_freeze_hash_match"],
        "output_hashes": hashes,
    })
    print(json.dumps(json.loads((OUT / "validation.json").read_text()), ensure_ascii=False, indent=2))


def main() -> None:
    parser = argparse.ArgumentParser(); parser.add_argument("phase", choices=["predict", "audit"]); args = parser.parse_args()
    prediction_phase() if args.phase == "predict" else audit_phase()


if __name__ == "__main__":
    main()
