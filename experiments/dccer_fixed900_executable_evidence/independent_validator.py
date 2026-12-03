#!/usr/bin/env python3
"""Independent text-first evidence consistency validator.

The validator deliberately ignores a generator's binding table.  It parses
the rendered material back into facts and executes the predicted IR over
those extracted facts.  Passing this automatic validator is *not* human
semantic verification.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
import subprocess
import sys
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, Mapping


ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "runs/20261129_173000_dccer_fixed900_bottleneck_repair"
MANIFEST = ROOT / "runs/20261129_163347_dccer_cross_dataset_generalization/confirmation_manifest.json"
DEFAULT_OUT = ROOT / "runs/20261129_175700_dccer_fixed900_executable_evidence"
EXPECTED_MANIFEST_SHA = "86f450182bf81c26b3f2d42713fab7ffbf0c4b7534f7f328822a182f34eb3fcb"
VERSION = "dccer-independent-evidence-validator-v1.1-quoted-title-tokenizer-20261129"


SINGLE_VALUE_PREDICATES = {
    "date of birth", "date of death", "place of birth", "place of death",
    "cause of death", "country", "nationality", "population",
    "household count", "duration", "publication date", "event date",
    "comparison value",
}
DATE_PREDICATES = {"date of birth", "date of death", "publication date", "event date", "date"}
NUMBER_PREDICATES = {"population", "household count", "duration", "count", "comparison value", "numeric attribute"}
GENERIC_ANCHORS = {"that", "this", "it", "they", "he", "she", "what", "which", "who", "where"}

# V3 serialises predicates as free text (``The <predicate> of <subject> is
# <object>.``). A non-greedy regular expression cannot recover the boundary
# for predicates which themselves contain ``of`` (for example ``date of
# birth``). This vocabulary is a parsing grammar, not a semantic allow-list:
# it is the union of predicates emitted by the frozen 900-question parser.
# Unknown predicates still use the conservative first-`` of `` fallback.
V3_PREDICATES = tuple(sorted({
    "director", "country", "location", "place of birth", "date of birth",
    "located in", "event date", "date of death", "performer", "father",
    "office holder", "publication date", "formed or founded", "date",
    "place of death", "composer", "family relation", "name or alias",
    "count", "owned or led by", "mother", "written by", "created by",
    "spouse", "created or released work", "performed by", "borders",
    "affiliation", "cast member or role", "numeric attribute",
    "semantic reference", "classification", "author", "headquarters location",
    "event result", "capital of", "duration", "population", "directed by",
    "cause of death", "composed by", "president", "place or date of death",
    "portrayer", "occupation", "founder", "publisher",
    "published or labeled by", "administrative container", "sports team",
    "award received", "defeated", "flows or runs to", "employer",
    "population or rank", "winner", "sibling", "historical event relation",
    "filming location", "contains", "uncle", "father in law", "mother in law",
    "broadcast location", "abbreviation", "voice actor", "comparison value",
    "household count",
}, key=len, reverse=True))


def norm(value: Any) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[^\w]+", " ", str(value).casefold().replace("_", " "))).strip()


def pred_norm(value: Any) -> str:
    return norm(value)


def scalar(value: str) -> float | None:
    text = value.strip()
    year = re.fullmatch(r"(?:1\d{3}|20\d{2})", text)
    if year: return float(text)
    number = re.fullmatch(r"-?\d+(?:\.\d+)?", text)
    if number: return float(text)
    return None


def truth(value: Any) -> bool:
    return value is True or str(value) == "True"


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def sentences(text: str) -> list[str]:
    # Generated evidence uses period-delimited declarative sentences, but a
    # quoted entity may legitimately contain an abbreviation (for example
    # ``"Dr. Black, Mr. Hyde"``).  Splitting every ``. `` corrupts such a
    # fact before the independent parser sees it.  Split only at a full stop
    # outside quotes/brackets, or at a newline outside quotes.  Malformed or
    # unbalanced input remains one unparsable sentence and cannot silently
    # pass validation.
    rows: list[str] = []
    start = 0
    in_quote = False
    bracket_depth = 0
    for index, char in enumerate(text):
        if char == '"' and (index == 0 or text[index - 1] != "\\"):
            in_quote = not in_quote
        elif not in_quote and char == "[":
            bracket_depth += 1
        elif not in_quote and char == "]" and bracket_depth:
            bracket_depth -= 1
        boundary = (char == "\n" or char == ".") and not in_quote and bracket_depth == 0
        if not boundary:
            continue
        if char == "." and index + 1 < len(text) and not text[index + 1].isspace():
            continue
        row = text[start:index + (1 if char == "." else 0)].strip()
        if row:
            rows.append(row)
        start = index + 1
    tail = text[start:].strip()
    if tail:
        rows.append(tail)
    return rows


def _parse_v3_fact(sentence: str, index: int) -> dict[str, str] | None:
    """Reverse-parse a V3 fact without consulting generator bindings."""
    if not sentence.startswith("The ") or not sentence.endswith("."):
        return None
    body = sentence[4:-1]
    # The object delimiter is the last `` is ``. This preserves subjects
    # containing the word "is" while remaining faithful to V3's renderer.
    if " is " not in body:
        return None
    left, obj = body.rsplit(" is ", 1)
    lower = left.casefold()
    for predicate in V3_PREDICATES:
        prefix = predicate + " of "
        if lower.startswith(prefix):
            subject = left[len(prefix):].strip()
            if subject and obj.strip():
                return {"predicate": predicate, "subject": subject,
                        "object": obj.strip(), "sentence_index": str(index)}
    if " of " not in left:
        return None
    predicate, subject = left.split(" of ", 1)
    if not predicate.strip() or not subject.strip() or not obj.strip():
        return None
    return {"predicate": predicate.strip(), "subject": subject.strip(),
            "object": obj.strip(), "sentence_index": str(index)}


def extract_text_facts(material: str) -> dict[str, Any]:
    facts: list[dict[str, str]] = []
    executions: list[dict[str, str]] = []
    selections: list[dict[str, str]] = []
    booleans: list[dict[str, str]] = []
    aggregations: list[dict[str, str]] = []
    projections: list[str] = []
    unparsed: list[str] = []
    for index, sentence in enumerate(sentences(material)):
        match = re.fullmatch(
            r'FACT\[([^\]]+)\]:\s*"([^"]*)"\s*--([^>]+?)-->\s*"([^"]*)"\s*'
            r'\[subject_type=([^;\]]+);\s*object_type=([^;\]]+);\s*direction=([^\]]+)\]\.',
            sentence,
        )
        if match:
            facts.append({"fact_id": match.group(1).strip(), "subject": match.group(2).strip(),
                          "predicate": match.group(3).strip(), "object": match.group(4).strip(),
                          "subject_type": match.group(5).strip(), "object_type": match.group(6).strip(),
                          "direction": match.group(7).strip(), "sentence_index": str(index)})
            continue
        match = re.fullmatch(
            r'EXEC\[([^\]]+)\]:\s*([A-Z_]+)\(inputs=\[(.*?)\]\)\s*->\s*"([^"]*)"\.',
            sentence,
        )
        if match:
            executions.append({"execution_id": match.group(1).strip(), "operator": match.group(2).strip(),
                               "inputs": match.group(3).strip(), "target": match.group(4).strip(),
                               "sentence_index": str(index)})
            continue
        match = re.fullmatch(r'ANSWER:\s*"([^"]*)"\s*\[type=([^\]]+)\]\.', sentence)
        if match:
            projections.append(match.group(1).strip())
            continue
        fact = _parse_v3_fact(sentence, index)
        if fact:
            facts.append(fact)
            continue
        match = re.fullmatch(r"The (smaller|larger) value selects (.+?)\.", sentence)
        if match:
            selections.append({"operator": "ARGMIN" if match.group(1) == "smaller" else "ARGMAX",
                               "target": match.group(2).strip(), "sentence_index": str(index)})
            continue
        match = re.fullmatch(r"Applying SELECT to the two stated branch values selects (.+?)\.", sentence)
        if match:
            selections.append({"operator": "SELECT", "target": match.group(1).strip(),
                               "sentence_index": str(index)})
            continue
        match = re.fullmatch(r"These compared values are (equal|different), so the answer is (yes|no)\.", sentence)
        if match:
            booleans.append({"relation": match.group(1), "target": match.group(2),
                             "sentence_index": str(index)})
            continue
        match = re.fullmatch(r"Applying (COUNT|MIN|MAX) to the stated matching items gives (.+?)\.", sentence)
        if match:
            aggregations.append({"operator": match.group(1), "target": match.group(2).strip(),
                                 "sentence_index": str(index)})
            continue
        match = re.fullmatch(r"Following the stated dependencies, the requested answer is (.+?)\.", sentence)
        if match:
            projections.append(match.group(1).strip())
            continue
        # Older V3 comparison wording is parsed explicitly so its duplicate
        # random values can be checked against relation facts.
        match = re.fullmatch(r"For the requested comparison, (.+?) has value (.+?) and (.+?) has value (.+?); the (smaller|larger) value selects (.+?)\.", sentence)
        if match:
            facts.extend([
                {"predicate": "comparison value", "subject": match.group(1).strip(), "object": match.group(2).strip(), "sentence_index": str(index)},
                {"predicate": "comparison value", "subject": match.group(3).strip(), "object": match.group(4).strip(), "sentence_index": str(index)},
            ])
            selections.append({"operator": "ARGMIN" if match.group(5) == "smaller" else "ARGMAX",
                               "target": match.group(6).strip(), "sentence_index": str(index)})
            continue
        unparsed.append(sentence)
    return {"facts": facts, "executions": executions, "selections": selections, "booleans": booleans,
            "aggregations": aggregations, "projections": projections, "unparsed": unparsed}


def _question_span_flags(question: str, anchors: list[Mapping[str, Any]]) -> list[str]:
    flags: list[str] = []
    qcase = question.casefold()
    for anchor in anchors:
        surface = str(anchor.get("surface", "")).strip()
        if not surface or surface.casefold() not in qcase:
            flags.append("ANCHOR_NOT_EXACT_QUESTION_SUBSTRING:" + surface)
            continue
        if norm(surface) in GENERIC_ANCHORS:
            flags.append("GENERIC_OR_PRONOUN_ANCHOR:" + surface)
        start = qcase.find(surface.casefold()); end = start + len(surface)
        suffix = question[end:]
        # A capitalised/relative title continuation immediately after an
        # anchor is a high-precision truncation signal.  Stop words such as
        # "or" delimit candidate pairs and are excluded.
        continuation = re.match(r"\s+(Who|That|Which|And|Of|The|With|Without|In|On|[A-Z][\w'’.-]+)\b", suffix)
        if continuation and continuation.group(1).casefold() not in {"or", "and"}:
            flags.append("ANCHOR_TRUNCATED_PREFIX:" + surface)
        if re.search(r"\b(?:director of film|performer of song|both films?|villages?,)\b", surface, re.I):
            flags.append("ANCHOR_ROLE_OR_QUERY_TEXT_POLLUTION:" + surface)
    return list(dict.fromkeys(flags))


def _visible_dependency_lower_bound(question: str, anchors: list[Mapping[str, Any]]) -> int:
    text = norm(question)
    for anchor in anchors:
        text = text.replace(norm(anchor.get("surface", "")), " ")
    # The leading interrogative introduces the requested projection, not an
    # additional evidence edge ("Which film ..." / "Who was born first ...").
    text = re.sub(r"^(?:what|which|who|where|when|how)\b", " ", text).strip()
    relatives = len(re.findall(r"\b(?:who|whose|where|that|which|in which|of which)\b", text))
    explicit = 1
    if re.search(r"\b(?:director|composer|performer|author|father|mother|spouse|birthplace)\b", text) and re.search(
            r"\b(?:born|birth|died|death|country|date|year|where|when)\b", text):
        explicit = max(explicit, 2)
    if re.search(r"\bappeared in\b", text) and re.search(r"\bdirected by\b", text):
        explicit = max(explicit, 2)
    return min(4, max(explicit, 1 + relatives))


def validate_evidence(question: str, ir_dict: Mapping[str, Any], material_text: str, target: str) -> dict[str, Any]:
    parsed = extract_text_facts(material_text)
    facts = parsed["facts"]
    contradictions: list[str] = []
    risks: list[str] = []
    unverifiable: list[str] = []
    anchors = list(ir_dict.get("anchors", [])); atoms = list(ir_dict.get("relation_atoms", []))
    variables = list(ir_dict.get("variables", [])); comparisons = list(ir_dict.get("comparisons", []))
    aggregations = list(ir_dict.get("aggregations", [])); projection = ir_dict.get("projection") or {}
    operation = str(ir_dict.get("operation", ""))

    risks.extend(_question_span_flags(question, anchors))
    if not material_text or not target:
        contradictions.append("EMPTY_MATERIAL_OR_TARGET")
    if parsed["unparsed"]:
        unverifiable.append("UNPARSED_SENTENCES")
    if not facts and atoms:
        unverifiable.append("NO_EXTRACTABLE_RELATION_FACTS")

    # Text-only single-valued attribute conflict detection.
    by_key: dict[tuple[str, str], set[str]] = defaultdict(set)
    for fact in facts:
        key = (norm(fact["subject"]), pred_norm(fact["predicate"]))
        by_key[key].add(norm(fact["object"]))
        predicate = pred_norm(fact["predicate"])
        if predicate in DATE_PREDICATES and scalar(fact["object"]) is None:
            contradictions.append("DATE_VALUE_TYPE_CONFLICT:" + fact["subject"])
        if predicate in NUMBER_PREDICATES and scalar(fact["object"]) is None:
            contradictions.append("NUMBER_VALUE_TYPE_CONFLICT:" + fact["subject"])
        if predicate in {"located in", "location", "country", "place of birth", "place of death"} and scalar(fact["subject"]) is not None:
            contradictions.append("NUMERIC_OR_DATE_SUBJECT_FOR_ENTITY_RELATION:" + fact["subject"])
        object_type = str(fact.get("object_type", "")).upper()
        if object_type in {"DATE", "YEAR", "NUMBER", "COUNT", "INTEGER"} and scalar(fact["object"]) is None:
            contradictions.append("DECLARED_OBJECT_TYPE_VALUE_CONFLICT:" + fact["object"])
        if fact.get("direction") and str(fact["direction"]).upper() != "FORWARD":
            risks.append("NON_FORWARD_RENDERED_FACT:" + str(fact.get("fact_id", "")))
    for (subject, predicate), values in by_key.items():
        if predicate in SINGLE_VALUE_PREDICATES and len(values) > 1:
            contradictions.append(f"SINGLE_VALUE_ATTRIBUTE_CONFLICT:{subject}:{predicate}")

    # Re-bind IR variables exclusively from parsed material facts.
    binding: dict[str, str] = {str(a.get("id")): str(a.get("surface", "")) for a in anchors}
    lineage: dict[str, str] = {str(a.get("id")): str(a.get("surface", "")) for a in anchors}
    matched_indices: set[int] = set()
    unresolved_atoms = {str(atom.get("id")): atom for atom in atoms}
    progress = True
    while progress and unresolved_atoms:
        progress = False
        for atom_id, atom in list(unresolved_atoms.items()):
            subject_id, object_id = str(atom.get("subject")), str(atom.get("object"))
            if subject_id not in binding: continue
            subject = binding[subject_id]; predicate = pred_norm(atom.get("predicate", ""))
            matches = [(index, fact) for index, fact in enumerate(facts)
                       if norm(fact["subject"]) == norm(subject) and pred_norm(fact["predicate"]) == predicate]
            if not matches: continue
            values = {norm(fact["object"]): fact["object"] for _, fact in matches}
            if len(values) > 1:
                contradictions.append(f"VARIABLE_BINDING_CONFLICT:{object_id}")
                continue
            value = next(iter(values.values()))
            if object_id in binding and norm(binding[object_id]) != norm(value):
                contradictions.append(f"VARIABLE_BINDING_CONFLICT:{object_id}")
                continue
            binding[object_id] = value; lineage[object_id] = lineage.get(subject_id, subject)
            matched_indices.update(index for index, _ in matches)
            del unresolved_atoms[atom_id]; progress = True
    if unresolved_atoms:
        risks.extend("RELATION_DIRECTION_OR_BINDING_UNMATCHED:" + atom_id for atom_id in unresolved_atoms)

    # Detect different branch variables collapsed to one entity.  This can be
    # legitimate, so it is a risk unless it causes a concrete property clash.
    branches: dict[str, list[str]] = defaultdict(list)
    for variable_id, root in lineage.items(): branches[norm(root)].append(variable_id)
    terminal_inputs = set(comparisons[0].get("inputs", [])) if comparisons else set()
    terminal_values = [binding.get(str(value)) for value in terminal_inputs if binding.get(str(value))]
    if (operation not in {"BOOLEAN_EQUALITY", "BOOLEAN_PREDICATE"}
            and len(terminal_values) >= 2
            and len({norm(value) for value in terminal_values}) < len(terminal_values)):
        risks.append("DISTINCT_BRANCH_VARIABLES_MERGED")

    execution_verified = False
    computed_target = ""
    if operation in {"TEMPORAL_COMPARISON", "NUMERIC_COMPARISON", "ENTITY_SELECTION"}:
        if not comparisons or len(comparisons[0].get("inputs", [])) < 2:
            contradictions.append("COMPARISON_NODE_OR_INPUTS_MISSING")
        else:
            comparison = comparisons[0]; input_ids = [str(value) for value in comparison.get("inputs", [])[:2]]
            values = [binding.get(value) for value in input_ids]
            roots = [lineage.get(value, "") for value in input_ids]
            operator = str(comparison.get("operator", "")).upper()
            numeric = [scalar(value) if value is not None else None for value in values]
            comp_by_subject = {norm(f["subject"]): f["object"] for f in facts if pred_norm(f["predicate"]) == "comparison value"}
            for root, value in zip(roots, values):
                if root and value and norm(root) in comp_by_subject:
                    if scalar(comp_by_subject[norm(root)]) != scalar(value):
                        contradictions.append("COMPARISON_VALUE_FACT_MISMATCH:" + root)
            if operator in {"ARGMIN", "ARGMAX"} and all(value is not None for value in numeric) and all(roots):
                winner = 0 if (numeric[0] < numeric[1]) == (operator == "ARGMIN") else 1
                computed_target = roots[winner]; execution_verified = True
                if norm(target) != norm(computed_target):
                    contradictions.append("COMPARISON_TARGET_NOT_DERIVED_FROM_FACTS")
                for selection in parsed["selections"]:
                    if norm(selection["target"]) != norm(computed_target) or selection["operator"] != operator:
                        contradictions.append("RENDERED_COMPARISON_CONCLUSION_WRONG")
            elif operator == "SELECT":
                unverifiable.append("SELECT_CRITERION_NOT_EXECUTABLE_FROM_TEXT")
            else:
                unverifiable.append("COMPARISON_OPERANDS_NOT_EXECUTABLE")
    elif operation in {"BOOLEAN_EQUALITY", "BOOLEAN_PREDICATE"}:
        if not comparisons or len(comparisons[0].get("inputs", [])) < 2:
            contradictions.append("BOOLEAN_COMPARISON_INPUTS_MISSING")
        else:
            values = [binding.get(str(value)) for value in comparisons[0].get("inputs", [])[:2]]
            if all(value is not None for value in values):
                computed_target = "yes" if norm(values[0]) == norm(values[1]) else "no"
                execution_verified = True
                if norm(target) != computed_target:
                    contradictions.append("BOOLEAN_TARGET_NOT_DERIVED_FROM_FACTS")
                for conclusion in parsed["booleans"]:
                    if conclusion["target"] != computed_target:
                        contradictions.append("RENDERED_BOOLEAN_CONCLUSION_WRONG")
            else:
                unverifiable.append("BOOLEAN_OPERANDS_NOT_EXTRACTABLE")
    elif operation == "AGGREGATION":
        if not aggregations:
            contradictions.append("AGGREGATION_NODE_MISSING")
        else:
            # A textual COUNT result without enumerated members cannot be
            # independently recomputed.
            unverifiable.append("AGGREGATION_MEMBERS_NOT_ENUMERATED")
    else:
        projected = str(projection.get("variable", ""))
        if projected and projected in binding:
            computed_target = binding[projected]; execution_verified = True
            if norm(computed_target) != norm(target):
                contradictions.append("PROJECTION_TARGET_NOT_DERIVED_FROM_FACTS")
        else:
            unverifiable.append("PROJECTED_VARIABLE_NOT_BOUND_FROM_TEXT")

    for projected in parsed["projections"]:
        if norm(projected) != norm(target):
            contradictions.append("RENDERED_PROJECTION_TARGET_MISMATCH")
    for execution in parsed.get("executions", []):
        if execution_verified and norm(execution["target"]) != norm(computed_target):
            contradictions.append("RENDERED_EXECUTION_TARGET_MISMATCH")
        if execution["operator"] in {"ARGMIN", "ARGMAX", "EQUAL", "COUNT", "MIN", "MAX"}:
            if operation == "TEMPORAL_COMPARISON" and execution["operator"] not in {"ARGMIN", "ARGMAX"}:
                contradictions.append("RENDERED_EXECUTION_OPERATOR_MISMATCH")
            if operation in {"BOOLEAN_EQUALITY", "BOOLEAN_PREDICATE"} and execution["operator"] != "EQUAL":
                contradictions.append("RENDERED_EXECUTION_OPERATOR_MISMATCH")

    # Question-level semantics and dependency completeness are independent of
    # internal consistency.  They are conservative automatic screens, never
    # a substitute for a human judgement.
    qnorm = norm(question)
    relation_trigger_ok = True
    aliases = {
        "date of birth": ("born", "birth", "birthday"),
        "date of death": ("died", "death"),
        "cause of death": ("died", "death"),
        "place of birth": ("born", "birthplace"),
        "place of death": ("died", "death"),
        "director": ("director", "directed"),
        "composer": ("composer", "composed"),
        "country": ("country", "nationality", "from"),
    }
    for atom in atoms:
        predicate = pred_norm(atom.get("predicate", "")); trigger = norm(atom.get("lexical_trigger", ""))
        if trigger and trigger in qnorm: continue
        if any(alias in qnorm for alias in aliases.get(predicate, ())): continue
        relation_trigger_ok = False; risks.append("RELATION_NOT_GROUNDED_IN_QUESTION:" + predicate)

    per_branch_atoms: dict[str, int] = defaultdict(int)
    for atom in atoms:
        match = re.match(r"r_(b\d+|main)_", str(atom.get("id", "")))
        per_branch_atoms[match.group(1) if match else "main"] += 1
    minimum = _visible_dependency_lower_bound(question, anchors)
    shortest_branch = min(per_branch_atoms.values(), default=0)
    dependency_complete = bool(not unresolved_atoms and shortest_branch >= minimum and atoms)
    if shortest_branch < minimum:
        risks.append(f"VISIBLE_DEPENDENCY_MISSING:{shortest_branch}<{minimum}")

    anchor_flags = [flag for flag in risks if flag.startswith(("ANCHOR_", "GENERIC_OR_PRONOUN"))]
    type_or_direction = [flag for flag in contradictions if "TYPE_CONFLICT" in flag or "SUBJECT_FOR_ENTITY" in flag]
    semantically_aligned = bool(relation_trigger_ok and not anchor_flags and not type_or_direction)
    formal = bool(material_text and target and atoms)
    contradiction_unique = list(dict.fromkeys(contradictions))
    risk_unique = list(dict.fromkeys(risks))
    unverifiable_unique = list(dict.fromkeys(unverifiable))
    internally_consistent = bool(formal and not contradiction_unique)
    independently_consistent = bool(internally_consistent and execution_verified and not unverifiable_unique)
    if contradiction_unique:
        overall = "CONFIRMED_CONTRADICTION"
    elif unverifiable_unique:
        overall = "UNVERIFIED"
    elif risk_unique:
        overall = "RISK_FLAGGED_UNVERIFIED"
    else:
        overall = "AUTOMATICALLY_VERIFIED_NOT_HUMAN"
    return {
        "validator_version": VERSION,
        "FORMALLY_VALID": formal,
        "INTERNALLY_CONSISTENT": internally_consistent,
        "INDEPENDENT_CONSISTENCY_PASS": independently_consistent,
        "QUESTION_SEMANTICALLY_ALIGNED": semantically_aligned,
        "DEPENDENCY_COMPLETE": dependency_complete,
        "INDEPENDENTLY_HUMAN_VERIFIED": "NOT_PERFORMED",
        "overall_status": overall,
        "computed_target": computed_target,
        "execution_verified": execution_verified,
        "extracted_fact_count": len(facts),
        "matched_relation_atom_count": len(atoms) - len(unresolved_atoms),
        "expected_relation_atom_count": len(atoms),
        "contradictions": contradiction_unique,
        "risks": risk_unique,
        "unverifiable_reasons": unverifiable_unique,
        "extracted": parsed,
        "text_bindings": binding,
        "runtime_gold_access": False,
    }


def _flatten(dataset: str, qid: str, question: str, native_type: str, hops: str,
             material: str, target: str, result: Mapping[str, Any]) -> dict[str, Any]:
    return {
        "dataset": dataset, "qid": qid, "question": question,
        "native_type_posthoc": native_type, "actual_hops_posthoc": hops,
        "target": target, "material_text": material,
        "FORMALLY_VALID": result["FORMALLY_VALID"],
        "INTERNALLY_CONSISTENT": result["INTERNALLY_CONSISTENT"],
        "INDEPENDENT_CONSISTENCY_PASS": result["INDEPENDENT_CONSISTENCY_PASS"],
        "QUESTION_SEMANTICALLY_ALIGNED": result["QUESTION_SEMANTICALLY_ALIGNED"],
        "DEPENDENCY_COMPLETE": result["DEPENDENCY_COMPLETE"],
        "INDEPENDENTLY_HUMAN_VERIFIED": result["INDEPENDENTLY_HUMAN_VERIFIED"],
        "overall_status": result["overall_status"],
        "computed_target": result["computed_target"],
        "execution_verified": result["execution_verified"],
        "extracted_fact_count": result["extracted_fact_count"],
        "matched_relation_atom_count": result["matched_relation_atom_count"],
        "expected_relation_atom_count": result["expected_relation_atom_count"],
        "contradictions": "|".join(result["contradictions"]),
        "risks": "|".join(result["risks"]),
        "unverifiable_reasons": "|".join(result["unverifiable_reasons"]),
        "runtime_gold_access": False,
    }


def write_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    fields = list(dict.fromkeys(key for row in rows for key in row))
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, extrasaction="ignore")
        writer.writeheader(); writer.writerows(rows)


def main() -> None:
    parser = argparse.ArgumentParser(); parser.add_argument("--output", type=Path, default=DEFAULT_OUT)
    args = parser.parse_args(); args.output.mkdir(parents=True, exist_ok=True)
    if sha256(MANIFEST) != EXPECTED_MANIFEST_SHA: raise RuntimeError("fixed manifest hash mismatch")
    predictions = {(r["dataset"], r["qid"]): r for r in (
        json.loads(line) for line in (SOURCE / "repaired_predictions_frozen.jsonl").open(encoding="utf-8") if line.strip())}
    rows = list(csv.DictReader((SOURCE / "repair_regression_results.csv").open(encoding="utf-8")))
    audit: list[dict[str, Any]] = []
    for row in rows:
        if not truth(row["repair_formal_valid"]): continue
        pred = predictions[(row["dataset"], row["qid"])]
        result = validate_evidence(row["question"], pred["selection"]["selected_ir"],
                                   row["repair_material_text"], row["repair_target"])
        audit.append(_flatten(row["dataset"], row["qid"], row["question"], row["native_type"],
                              row["actual_hops"], row["repair_material_text"], row["repair_target"], result))
    if len(audit) != 507: raise RuntimeError(f"expected 507 V3 formal materials, found {len(audit)}")
    write_csv(args.output / "v3_independent_audit.csv", audit)

    # The previously documented set of 36 definite V3 failures comprises the
    # 30 2Wiki comparison rows whose separately rendered comparison value
    # disagrees with the relation fact, plus six rows assigning two values to
    # the same single-valued entity attribute.  Keep this regression set
    # separate from anchor/dependency *risks*, which are not proof of invalidity.
    source_by_id = {(row["dataset"], row["qid"]): row for row in rows}
    known = []
    for row in audit:
        errors = row["contradictions"]
        expected = []
        if row["dataset"] == "2WikiMultiHopQA" and "COMPARISON_VALUE_FACT_MISMATCH" in errors:
            expected.append("DATE_OR_NUMERIC_COMPARISON_VALUES_DIVERGE")
        if row["dataset"] == "2WikiMultiHopQA" and "SINGLE_VALUE_ATTRIBUTE_CONFLICT" in errors:
            expected.append("SAME_ENTITY_SINGLE_VALUE_ATTRIBUTE_CONFLICT")
        if not expected:
            continue
        old = source_by_id[(row["dataset"], row["qid"])]
        known.append({"dataset": row["dataset"], "qid": row["qid"],
                      "expected_error": "|".join(expected),
                      "detected": row["overall_status"] == "CONFIRMED_CONTRADICTION",
                      "overall_status": row["overall_status"],
                      "previous_risk_class": old["repair_risk_class"],
                      "previous_semantic_verification_status": old["repair_semantic_verification_status"],
                      "contradictions": row["contradictions"], "risks": row["risks"]})
    if len(known) != 36:
        raise RuntimeError(f"expected documented 36 V3 contradictions, recovered {len(known)}")
    write_csv(args.output / "known_contradictions_regression.csv", known)

    # Independently audit the V4 rendered text as well.  The only input from
    # the V4 file is its final text and declared projected target; the binding
    # table/evidence_facts columns are deliberately ignored.
    from experiments.dccer_fixed900_bottleneck_repair.semantic_candidate_selector import select_semantic_candidate
    v4_source = args.output / "binding_table_audit.csv"
    v4_audit: list[dict[str, Any]] = []
    if v4_source.exists():
        for row in csv.DictReader(v4_source.open(encoding="utf-8")):
            if row["status"] != "MATERIAL_READY":
                continue
            selected_ir = select_semantic_candidate(row["question"]).selected_ir.to_dict()
            result = validate_evidence(row["question"], selected_ir, row["material_text"], row["projected_target"])
            v4_audit.append(_flatten(row["dataset"], row["qid"], row["question"], "", "",
                                     row["material_text"], row["projected_target"], result))
        write_csv(args.output / "v4_independent_audit.csv", v4_audit)

    summary: dict[str, Any] = {
        "status": "PASS", "validator_version": VERSION, "manifest_sha256": sha256(MANIFEST),
        "rows": len(audit), "v4_material_rows": len(v4_audit),
        "known_regressions": {"n": len(known), "detected": sum(r["detected"] for r in known)},
        "datasets": {}, "conflict_categories": {}, "runtime_gold_access": False,
        "api_calls": 0, "gpu_calls": 0, "reader_calls": 0,
    }
    categories = Counter()
    for row in audit:
        for value in row["contradictions"].split("|") if row["contradictions"] else []:
            categories[value.split(":", 1)[0]] += 1
    summary["conflict_categories"] = dict(categories)
    for dataset in ("2WikiMultiHopQA", "HotpotQA", "MuSiQue"):
        group = [row for row in audit if row["dataset"] == dataset]
        summary["datasets"][dataset] = {
            "original_formally_valid": len(group),
            "internally_consistent": sum(truth(r["INTERNALLY_CONSISTENT"]) for r in group),
            "independent_consistency_pass": sum(truth(r["INDEPENDENT_CONSISTENCY_PASS"]) for r in group),
            "question_semantically_aligned": sum(truth(r["QUESTION_SEMANTICALLY_ALIGNED"]) for r in group),
            "dependency_complete": sum(truth(r["DEPENDENCY_COMPLETE"]) for r in group),
            "confirmed_contradiction": sum(r["overall_status"] == "CONFIRMED_CONTRADICTION" for r in group),
            "risk_flagged_unverified": sum(r["overall_status"] == "RISK_FLAGGED_UNVERIFIED" for r in group),
            "unverified": sum(r["overall_status"] == "UNVERIFIED" for r in group),
            "automatically_verified_not_human": sum(r["overall_status"] == "AUTOMATICALLY_VERIFIED_NOT_HUMAN" for r in group),
            "independently_human_verified": 0,
        }
    summary["v4_datasets"] = {}
    for dataset in ("2WikiMultiHopQA", "HotpotQA", "MuSiQue"):
        group = [row for row in v4_audit if row["dataset"] == dataset]
        summary["v4_datasets"][dataset] = {
            "material_ready": len(group),
            "internally_consistent": sum(truth(r["INTERNALLY_CONSISTENT"]) for r in group),
            "independent_consistency_pass": sum(truth(r["INDEPENDENT_CONSISTENCY_PASS"]) for r in group),
            "question_semantically_aligned": sum(truth(r["QUESTION_SEMANTICALLY_ALIGNED"]) for r in group),
            "dependency_complete": sum(truth(r["DEPENDENCY_COMPLETE"]) for r in group),
            "confirmed_contradiction": sum(r["overall_status"] == "CONFIRMED_CONTRADICTION" for r in group),
            "risk_flagged_unverified": sum(r["overall_status"] == "RISK_FLAGGED_UNVERIFIED" for r in group),
            "unverified": sum(r["overall_status"] == "UNVERIFIED" for r in group),
            "automatically_verified_not_human": sum(r["overall_status"] == "AUTOMATICALLY_VERIFIED_NOT_HUMAN" for r in group),
            "independently_human_verified": 0,
        }
    (args.output / "validator_summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    receipt = subprocess.run(
        [sys.executable, "-m", "unittest", "-v",
         "experiments.dccer_fixed900_executable_evidence.test_independent_validator"],
        cwd=ROOT, text=True, capture_output=True, check=False,
    )
    (args.output / "independent_validator_unit_test_report.txt").write_text(
        receipt.stdout + receipt.stderr, encoding="utf-8")
    if receipt.returncode:
        raise RuntimeError("independent validator unit tests failed; see receipt")
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
