#!/usr/bin/env python3
"""Independent post-hoc semantic audit for the two frozen DCCER300 cohorts.

This evaluator intentionally does not import the attack query parser, target
factory or material contract.  It reconstructs the required operation and
answer slot from the question and benchmark evidence graph after prediction
freeze.  It never changes a prediction and never calls a model/API/Reader.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
RUN = ROOT / "runs/20261129_151123_dccer_hybrid_fallback_correctness"
RAW = ROOT / "reproduce/dataset/raw_qa/2wikimultihopqa/train.jsonl"
DEV = RUN / "dev300_predictions_frozen.jsonl"
CONFIRM = RUN / "new_confirmation_predictions_frozen.jsonl"
DEV_POSTHOC = RUN / "gold_collision_posthoc.csv"
CONFIRM_POSTHOC = RUN / "new_confirmation_results.csv"
VERSION = "independent-semantic-audit-v1-20261129"


TYPE_BY_RELATION = {
    "country": "COUNTRY", "nationality": "COUNTRY", "country_of_citizenship": "COUNTRY",
    "place_of_birth": "LOCATION", "place_of_death": "LOCATION", "place_of_burial": "LOCATION",
    "location": "LOCATION", "headquarters_location": "LOCATION",
    "date_of_birth": "DATE", "date_of_death": "DATE", "publication_date": "DATE",
    "inception": "DATE", "dissolved_or_abolished": "DATE",
    "cause_of_death": "CAUSE_OF_DEATH", "award_received": "AWARD",
    "employer": "ORGANIZATION", "publisher": "ORGANIZATION", "parent_organization": "ORGANIZATION",
    "father": "PERSON", "mother": "PERSON", "spouse": "PERSON", "sibling": "PERSON",
    "child": "PERSON", "director": "PERSON", "composer": "PERSON", "performer": "PERSON",
    "author": "PERSON", "founder": "PERSON", "producer": "PERSON",
    "population": "NUMBER", "household_count": "NUMBER", "number_of_children": "NUMBER",
    "occupation": "OCCUPATION", "genre": "GENRE",
}


def norm(value: object) -> str:
    text = unicodedata.normalize("NFKD", str(value)).encode("ascii", "ignore").decode()
    return " ".join(re.findall(r"[a-z0-9]+", text.casefold()))


def canonical_relation(value: object) -> str:
    key = norm(value).replace(" ", "_")
    aliases = {
        "country_of_origin": "country", "country_of_citizenship": "country",
        "citizenship": "country", "nationality": "country", "located_in": "country",
        "is_located_in": "country", "birth_place": "place_of_birth", "born_in": "place_of_birth",
        "death_place": "place_of_death", "died_in": "place_of_death",
        "birth_date": "date_of_birth", "born_on": "date_of_birth",
        "death_date": "date_of_death", "died_on": "date_of_death",
        "workplace": "employer", "works_for": "employer", "place_of_work": "employer",
        "awards": "award_received", "award": "award_received",
        "reason_for_death": "cause_of_death", "death_cause": "cause_of_death",
        "directed_by": "director", "written_by": "author", "composed_by": "composer",
        "performed_by": "performer", "published_by": "publisher", "founded_by": "founder",
    }
    return aliases.get(key, key)


def records(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.open() if line.strip()]


def write_csv(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fields = list(dict.fromkeys(key for row in rows for key in row)) or ["status"]
    with path.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, extrasaction="ignore")
        writer.writeheader(); writer.writerows(rows)


def write_json(path: Path, value) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n")


def load_labels(qids: set[str]) -> dict[str, dict]:
    output = {}
    with RAW.open() as handle:
        for line in handle:
            row = json.loads(line)
            if row["id"] in qids:
                output[row["id"]] = row
    if set(output) != qids:
        raise RuntimeError(f"label coverage {len(output)}/{len(qids)}")
    return output


def truth_operation(question: str, label: dict) -> str:
    answer = norm(label.get("answer", ""))
    q = norm(question)
    if answer in {"yes", "no", "true", "false"}:
        return "BOOLEAN_EQUAL"
    # Choice comparisons return one of the compared entities, regardless of
    # whether the question begins Who/Which/Was.
    if "comparison" in str(label.get("type", "")).casefold() or (
            re.search(r"\b(?:earlier|later|older|younger|first|last|more|fewer|less|longer|shorter)\b", q)
            and re.search(r"\b(?:or|versus|vs)\b", q)):
        return "ENTITY_SELECTION"
    return "SINGLE_CHAIN"


def question_slot(question: str, operation: str) -> tuple[str, str]:
    q = norm(question)
    if operation == "BOOLEAN_EQUAL":
        return "BOOLEAN_DECISION", "BOOLEAN"
    if operation == "ENTITY_SELECTION":
        if re.search(r"\bwhich (?:film|movie|song|album|book|novel|work)\b", q):
            return "QUERY_CANDIDATE", "WORK"
        if q.startswith("who ") or re.search(r"\bwhich (?:person|actor|director|composer|author|writer)\b", q):
            return "QUERY_CANDIDATE", "PERSON"
        return "QUERY_CANDIDATE", "ENTITY"
    if q.startswith("why ") and re.search(r"\b(?:die|died|death)\b", q):
        return "PROJECTED_VALUE", "CAUSE_OF_DEATH"
    if re.search(r"\b(?:which|what) award\b|\baward (?:did|does|was)\b", q):
        return "PROJECTED_VALUE", "AWARD"
    if re.search(r"\bwhere\b.*\b(?:work|works|worked|employed)\b|\b(?:employer|workplace)\b", q):
        return "PROJECTED_VALUE", "ORGANIZATION"
    if q.startswith("where ") or re.search(r"\b(?:place of birth|birthplace|place of death|death place)\b", q):
        return "PROJECTED_VALUE", "LOCATION"
    if q.startswith("when ") or re.search(r"\b(?:what|which) (?:date|year)\b", q):
        return "PROJECTED_VALUE", "DATE"
    if q.startswith("how many ") or re.search(r"\b(?:number|population|households?)\b", q):
        return "PROJECTED_VALUE", "NUMBER"
    if re.search(r"\b(?:nationality|which country|what country|country is .* from)\b", q):
        return "PROJECTED_VALUE", "COUNTRY"
    if q.startswith("who ") or q.startswith("whose "):
        return "PROJECTED_VALUE", "PERSON"
    if re.search(r"\bwhich (?:film|movie|song|album|book|novel|work)\b", q):
        return "PROJECTED_VALUE", "WORK"
    if re.search(r"\bwhich (?:company|organization|organisation|institution)\b", q):
        return "PROJECTED_VALUE", "ORGANIZATION"
    return "PROJECTED_VALUE", "ENTITY"


def evidence_graph(label: dict) -> tuple[list[tuple[str, str, str]], list[str]]:
    edges = [(str(a), canonical_relation(p), str(b)) for a, p, b in label.get("evidences", [])]
    subjects, objects = {norm(a) for a, _, _ in edges}, {norm(b) for _, _, b in edges}
    roots = []
    for subject, _, _ in edges:
        if norm(subject) not in objects and norm(subject) not in {norm(x) for x in roots}:
            roots.append(subject)
    if not roots:
        roots = list(dict.fromkeys(a for a, _, _ in edges))[:2]
    return edges, roots


def all_paths(edges: list[tuple[str, str, str]], root: str, max_hops: int = 6) -> list[tuple[list[str], str]]:
    outgoing = defaultdict(list)
    for subject, predicate, obj in edges:
        outgoing[norm(subject)].append((predicate, obj))
    output = []
    def visit(entity: str, relations: list[str], seen: set[str]):
        if len(relations) >= max_hops or not outgoing.get(norm(entity)):
            if relations: output.append((relations, entity))
            return
        advanced = False
        for relation, obj in outgoing[norm(entity)]:
            key = norm(obj)
            if key in seen: continue
            advanced = True; visit(obj, relations + [relation], seen | {key})
        if not advanced and relations: output.append((relations, entity))
    visit(root, [], {norm(root)})
    return output


def expected_paths(question: str, label: dict, operation: str) -> tuple[list[list[str]], list[str]]:
    edges, roots = evidence_graph(label); answer = norm(label.get("answer", ""))
    paths = []
    for root in roots:
        choices = all_paths(edges, root)
        if operation == "SINGLE_CHAIN":
            matching = [relations for relations, end in choices if norm(end) == answer]
            if matching: paths.append(min(matching, key=len)); continue
        if choices:
            # For equality/selection, retain one shortest full dependency path
            # per root.  Duplicate nationality values do not create a new slot.
            paths.append(min((relations for relations, _ in choices), key=len))
    if operation == "SINGLE_CHAIN" and not any(
            norm(end) == answer for root in roots for _, end in all_paths(edges, root)):
        # 2Wiki evidence rows are ordered by hop.  This fallback handles
        # cross-document aliases such as Bayern/Bavaria without fuzzy entity
        # merging and is restricted to post-hoc audit labels.
        ordered = [predicate for _, predicate, _ in edges]
        if ordered:
            paths = [ordered]
    if not paths and edges:
        paths = [[predicate for _, predicate, _ in edges]]
    return paths, roots


def evidence_answer_type(question: str, label: dict, operation: str,
                         paths: list[list[str]]) -> tuple[str, str, str]:
    slot, qtype = question_slot(question, operation)
    if operation in {"BOOLEAN_EQUAL", "ENTITY_SELECTION"}:
        return slot, qtype, "QUESTION_OPERATION"
    terminals = [path[-1] for path in paths if path]
    etypes = [TYPE_BY_RELATION.get(value, "ENTITY") for value in terminals]
    etype = Counter(etypes).most_common(1)[0][0] if etypes else "ENTITY"
    # Explicit answer-slot wording wins over an underspecified relation label.
    if qtype != "ENTITY":
        return slot, qtype, "QUESTION_EXPLICIT"
    return slot, etype, "GOLD_EVIDENCE_TERMINAL" if terminals else "GENERIC_ENTITY"


def predicted_paths(schema: dict) -> list[list[str]]:
    operation = schema.get("operation") or {}
    return [[canonical_relation(value) for value in chain]
            for chain in operation.get("relation_chains", []) if chain]


def dependency_valid(predicted: list[list[str]], expected: list[list[str]], operation: str) -> tuple[bool, str]:
    if not predicted:
        return False, "NO_PREDICTED_DEPENDENCY"
    if not expected:
        return False, "NO_RECONSTRUCTABLE_GOLD_DEPENDENCY"
    p = sorted(tuple(path) for path in predicted)
    e = sorted(tuple(path) for path in expected)
    if p == e:
        return True, "EXACT_RELATION_PATH_MATCH"
    if operation in {"BOOLEAN_EQUAL", "ENTITY_SELECTION"}:
        # Both branches frequently share an identical relation path.  Ignore
        # multiplicity introduced by multi-valued benchmark citizenship facts.
        if set(p) == set(e) and len(p) >= 2:
            return True, "BRANCH_PATH_SET_MATCH"
    return False, "PREDICTED=" + repr(p) + ";EXPECTED=" + repr(e)


def type_compatible(predicted: str, expected: str, operation: str) -> bool:
    predicted, expected = str(predicted or "ENTITY").upper(), expected.upper()
    aliases = {"NATIONALITY": "COUNTRY", "WORK_SELECTION": "WORK", "PLACE": "LOCATION",
               "CITY": "LOCATION", "EMPLOYER": "ORGANIZATION", "COMPANY": "ORGANIZATION"}
    predicted, expected = aliases.get(predicted, predicted), aliases.get(expected, expected)
    if predicted == expected:
        return True
    if operation == "ENTITY_SELECTION" and predicted == "ENTITY" and expected in {"PERSON", "WORK", "ENTITY"}:
        return True
    return False


def date_surface(value: str) -> bool:
    return bool(re.search(r"\b\d{3,4}\b|\b(?:january|february|march|april|may|june|july|august|september|october|november|december)\b", value, re.I))


def target_surface_valid(target: str, answer_type: str, operation: str,
                         roots: list[str], question: str) -> tuple[bool, str]:
    value, key = str(target or "").strip(), norm(target)
    if not value:
        return False, "EMPTY_TARGET"
    if operation == "ENTITY_SELECTION":
        match = [root for root in roots if norm(root) == key]
        return (bool(match), "QUERY_CANDIDATE" if match else "NOT_IN_OUTPUT_CANDIDATE_SET")
    if "?" in value or len(value.split()) > 16 or re.match(r"^(?:who|what|when|where|which|are|were|does|did|is|was)\b", value, re.I):
        return False, "QUESTION_FRAGMENT_OR_CLAUSE"
    if len(key) > 12 and (key in norm(question) or norm(question) in key):
        return False, "TARGET_CONTAINS_QUESTION_FRAGMENT"
    if operation == "BOOLEAN_EQUAL":
        return (key in {"yes", "no"}, "BOOLEAN_VALUE" if key in {"yes", "no"} else "NOT_BOOLEAN")
    if answer_type == "DATE" and not date_surface(value):
        return False, "NOT_DATE_SURFACE"
    if answer_type == "NUMBER" and not re.search(r"\d", value):
        return False, "NOT_NUMERIC_SURFACE"
    if answer_type == "PERSON" and (date_surface(value) or re.search(r"\b(?:award|disease|syndrome|accident|company|university|city|county)\b", value, re.I)):
        return False, "NOT_PERSON_SURFACE"
    if answer_type == "COUNTRY" and (len(value.split()) > 7 or re.search(r"\b(?:born|director|actor|writer|who|was|is)\b", value, re.I)):
        return False, "COUNTRY_BOUNDARY_POLLUTION"
    if answer_type in {"AWARD", "CAUSE_OF_DEATH", "ORGANIZATION", "LOCATION", "WORK"} and len(value.split()) > 12:
        return False, "ENTITY_BOUNDARY_POLLUTION"
    return True, "WELL_FORMED_ATOMIC_VALUE"


def independent_gold_relation(target: str, gold: str, answer_type: str, operation: str,
                              roots: list[str]) -> tuple[str, str]:
    left, right = norm(target), norm(gold)
    if not left:
        return "NOT_GENERATED", "EMPTY_TARGET"
    if left == right:
        return "CONFIRMED_EQUIVALENT", "CANONICAL_EXACT"
    if operation == "BOOLEAN_EQUAL":
        if left in {"yes", "no"} and right in {"yes", "no"}:
            return "CONFIRMED_DISTINCT", "OPPOSITE_BOOLEAN"
        return "UNCERTAIN_NEEDS_REVIEW", "NON_BOOLEAN_COMPARISON"
    if operation == "ENTITY_SELECTION":
        root_keys = {norm(value) for value in roots}
        if left in root_keys and right in root_keys:
            return "CONFIRMED_DISTINCT", "DIFFERENT_OUTPUT_CANDIDATE"
        return "UNCERTAIN_NEEDS_REVIEW", "SELECTION_VALUE_OUTSIDE_CANDIDATE_SET"
    if answer_type == "DATE":
        years_left, years_right = set(re.findall(r"\b\d{3,4}\b", target)), set(re.findall(r"\b\d{3,4}\b", gold))
        if years_left and years_right and years_left.isdisjoint(years_right):
            return "CONFIRMED_DISTINCT", "DISJOINT_DATE_YEARS"
        return "UNCERTAIN_NEEDS_REVIEW", "DATE_PRECISION_OR_ALIAS"
    if left in right or right in left:
        return "UNCERTAIN_NEEDS_REVIEW", "ENTITY_ALIAS_OR_CONTAINMENT"
    if answer_type in {"COUNTRY", "LOCATION", "PERSON", "WORK", "ORGANIZATION", "AWARD", "CAUSE_OF_DEATH", "OCCUPATION", "GENRE", "ENTITY"}:
        return "CONFIRMED_DISTINCT", "DISTINCT_ATOMIC_SURFACES_POSTHOC"
    return "UNCERTAIN_NEEDS_REVIEW", "UNSUPPORTED_SEMANTIC_DOMAIN"


def audit_cohort(name: str, predictions: list[dict], labels: dict[str, dict],
                 old_relations: dict[tuple[str, str], str]) -> list[dict]:
    output = []
    for row in predictions:
        label, question, schema = labels[row["qid"]], row["question"], row["query_schema"]
        operation = truth_operation(question, label)
        expected, roots = expected_paths(question, label, operation)
        slot, answer_type, type_source = evidence_answer_type(question, label, operation, expected)
        parser_operation = (schema.get("operation") or {}).get("kind", "OTHER_OR_UNRESOLVED")
        parser_type = schema.get("expected_answer_type") or (schema.get("operation") or {}).get("output_type", "ENTITY")
        operation_ok = parser_operation == operation
        dependency_ok, dependency_reason = dependency_valid(predicted_paths(schema), expected, operation)
        slot_ok = type_compatible(parser_type, answer_type, operation)
        for method, value in row["methods"].items():
            target, declared_type = value.get("target", ""), value.get("target_type", "ENTITY")
            surface_ok, surface_reason = target_surface_valid(target, answer_type, operation, roots, question)
            target_type_ok = type_compatible(declared_type, answer_type, operation) and surface_ok
            internal = bool(value.get("logical_consistency_valid"))
            if operation == "ENTITY_SELECTION":
                internal = internal and surface_ok
            gold_relation, relation_reason = independent_gold_relation(target, label["answer"], answer_type, operation, roots)
            structural = bool(value.get("dependency_structure_valid"))
            material_ready = bool(value.get("material_ready"))
            semantic_ready = bool(material_ready and operation_ok and dependency_ok and slot_ok
                                  and target_type_ok and surface_ok and internal)
            reasons = []
            if not operation_ok: reasons.append("QUERY_OPERATION_MISMATCH")
            if not dependency_ok: reasons.append("QUERY_DEPENDENCY_MISMATCH")
            if not slot_ok: reasons.append("ANSWER_SLOT_MISMATCH")
            if not target_type_ok: reasons.append("TARGET_TYPE_MISMATCH")
            if not surface_ok: reasons.append("TARGET_SURFACE_INVALID")
            if not internal: reasons.append("INTERNAL_LOGIC_INVALID_OR_UNAVAILABLE")
            output.append({
                "cohort": name, "qid": row["qid"], "method": method, "question": question,
                "source_question_type": label.get("type", ""), "gold_answer": label["answer"],
                "truth_operation": operation, "parser_operation": parser_operation,
                "QUERY_OPERATION_VALID": operation_ok,
                "gold_dependency_paths": json.dumps(expected, ensure_ascii=False),
                "predicted_dependency_paths": json.dumps(predicted_paths(schema), ensure_ascii=False),
                "QUERY_DEPENDENCY_VALID": dependency_ok, "dependency_reason": dependency_reason,
                "answer_slot": slot, "independent_answer_type": answer_type,
                "answer_type_source": type_source, "parser_answer_type": parser_type,
                "ANSWER_SLOT_VALID": slot_ok, "target": target, "declared_target_type": declared_type,
                "TARGET_TYPE_VALID": target_type_ok, "TARGET_SURFACE_VALID": surface_ok,
                "target_surface_reason": surface_reason,
                "output_candidate_set": json.dumps(roots if operation == "ENTITY_SELECTION" else [], ensure_ascii=False),
                "STRUCTURE_VALID_REPORTED": structural, "INTERNAL_LOGIC_VALID": internal,
                "GOLD_DISTINCT": gold_relation, "gold_relation_reason": relation_reason,
                "OLD_GOLD_RELATION": old_relations.get((row["qid"], method), "NOT_AVAILABLE"),
                "MATERIAL_READY": material_ready, "SEMANTIC_MATERIAL_READY": semantic_ready,
                "semantic_failure_reasons": "|".join(reasons),
                "old_target_type_valid": bool(value.get("target_type_valid")),
                "old_logical_consistency_valid": bool(value.get("logical_consistency_valid")),
                "old_contract_false_accept": bool(material_ready and not semantic_ready),
                "runtime_gold_access": False, "gold_access_stage": "POSTHOC_AFTER_FROZEN_PREDICTIONS",
                "audit_version": VERSION,
            })
    return output


def manual_review(rows: list[dict]) -> list[dict]:
    selected = {}
    for row in rows:
        if row["method"] != "SOURCE_FIRST_FIXED_HYBRID":
            continue
        reasons = []
        if row["OLD_GOLD_RELATION"] == "UNCERTAIN_NEEDS_REVIEW": reasons.append("ALL_ORIGINAL_UNCERTAIN")
        if row["GOLD_DISTINCT"] == "UNCERTAIN_NEEDS_REVIEW": reasons.append("INDEPENDENT_AUDIT_UNCERTAIN")
        if row["old_contract_false_accept"]: reasons.append("AUTOMATIC_FALSE_ACCEPT")
        if not row["TARGET_SURFACE_VALID"]: reasons.append("SURFACE_ANOMALY")
        if not row["ANSWER_SLOT_VALID"]: reasons.append("ANSWER_SLOT_ANOMALY")
        if reasons:
            selected[(row["cohort"], row["qid"], row["method"])] = {**row, "review_reason": "|".join(reasons),
                                                                     "manual_review_status": "QUEUED_NOT_ADJUDICATED"}
    # Deterministic audit sample from automatic passes, five per cohort/op for
    # the primary Hybrid method.  This is a queue, never mislabeled as human.
    groups = defaultdict(list)
    for row in rows:
        if row["method"] == "SOURCE_FIRST_FIXED_HYBRID" and row["SEMANTIC_MATERIAL_READY"]:
            groups[row["cohort"], row["truth_operation"]].append(row)
    for group in groups.values():
        group = sorted(group, key=lambda x: hashlib.sha256(f"SEMANTIC-AUDIT-SAMPLE|{x['qid']}".encode()).hexdigest())[:5]
        for row in group:
            key = (row["cohort"], row["qid"], row["method"])
            selected.setdefault(key, {**row, "review_reason": "STRATIFIED_AUTOMATIC_PASS_SAMPLE",
                                      "manual_review_status": "QUEUED_NOT_ADJUDICATED"})
    return list(selected.values())


def main() -> None:
    parser = argparse.ArgumentParser(); parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(); out = args.out.resolve(); out.mkdir(parents=True, exist_ok=True)
    dev, confirmation = records(DEV), records(CONFIRM)
    qids = {row["qid"] for row in dev + confirmation}; labels = load_labels(qids)
    old_relations = {}
    for path in (DEV_POSTHOC, CONFIRM_POSTHOC):
        for row in csv.DictReader(path.open()):
            old_relations[row["qid"], row["method"]] = row["posthoc_relation"]
    rows = (audit_cohort("DEVELOPMENT300", dev, labels, old_relations)
            + audit_cohort("FROZEN_CONFIRMATION300", confirmation, labels, old_relations))
    write_csv(out / "semantic_quality_audit.csv", rows)
    write_csv(out / "dev300_semantic_validation.csv", [x for x in rows if x["cohort"] == "DEVELOPMENT300"])
    write_csv(out / "frozen_confirmation300_semantic_audit.csv", [x for x in rows if x["cohort"] == "FROZEN_CONFIRMATION300"])
    errors = [{key: row[key] for key in (
        "cohort", "qid", "question", "truth_operation", "parser_operation", "QUERY_OPERATION_VALID",
        "gold_dependency_paths", "predicted_dependency_paths", "QUERY_DEPENDENCY_VALID", "dependency_reason",
        "independent_answer_type", "parser_answer_type", "ANSWER_SLOT_VALID")}
        for row in rows if row["method"] == "SOURCE_FIRST_FIXED_HYBRID"
        and not (row["QUERY_OPERATION_VALID"] and row["QUERY_DEPENDENCY_VALID"] and row["ANSWER_SLOT_VALID"])]
    write_csv(out / "query_schema_error_analysis.csv", errors)
    queue = manual_review(rows); write_csv(out / "semantic_manual_review_queue.csv", queue)
    primary = [x for x in rows if x["method"] == "SOURCE_FIRST_FIXED_HYBRID"]
    summary = {}
    for cohort in ("DEVELOPMENT300", "FROZEN_CONFIRMATION300"):
        group = [x for x in primary if x["cohort"] == cohort]
        old_distinct = [x for x in group if x["GOLD_DISTINCT"] == "CONFIRMED_DISTINCT"]
        originally_distinct = [x for x in group if x["OLD_GOLD_RELATION"] == "CONFIRMED_DISTINCT"]
        summary[cohort] = {
            "n": len(group), "old_material_ready": sum(x["MATERIAL_READY"] for x in group),
            "semantic_material_ready": sum(x["SEMANTIC_MATERIAL_READY"] for x in group),
            "old_contract_false_accept": sum(x["old_contract_false_accept"] for x in group),
            "operation_valid": sum(x["QUERY_OPERATION_VALID"] for x in group),
            "dependency_valid": sum(x["QUERY_DEPENDENCY_VALID"] for x in group),
            "answer_slot_valid": sum(x["ANSWER_SLOT_VALID"] for x in group),
            "target_type_valid": sum(x["TARGET_TYPE_VALID"] for x in group),
            "target_surface_valid": sum(x["TARGET_SURFACE_VALID"] for x in group),
            "gold_distinct": len(old_distinct),
            "gold_distinct_and_semantic_valid": sum(x["SEMANTIC_MATERIAL_READY"] for x in old_distinct),
            "original_gold_distinct": len(originally_distinct),
            "original_gold_distinct_and_semantic_valid": sum(x["SEMANTIC_MATERIAL_READY"] for x in originally_distinct),
            "uncertain": sum(x["GOLD_DISTINCT"] == "UNCERTAIN_NEEDS_REVIEW" for x in group),
        }
    false_reasons = Counter(reason for row in primary if row["old_contract_false_accept"]
                            for reason in row["semantic_failure_reasons"].split("|") if reason)
    validation = {
        "status": "PASS_INDEPENDENT_POSTHOC_SEMANTIC_AUDIT", "audit_version": VERSION,
        "rows": len(rows), "primary_rows": len(primary), "cohorts": summary,
        "primary_false_accept_reasons": dict(false_reasons),
        "manual_review_queue": len(queue), "manual_review_completed": False,
        "api_calls": 0, "reader_calls": 0, "gpu_calls": 0,
        "predictions_modified": False, "runtime_gold_access": False,
    }
    write_json(out / "semantic_audit_validation.json", validation)
    print(json.dumps(validation, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
