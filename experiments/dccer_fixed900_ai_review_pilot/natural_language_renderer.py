#!/usr/bin/env python3
"""Faithful natural-language rendering of frozen DCCER evidence packages.

This module is deliberately a presentation layer.  It never samples, repairs,
or otherwise changes a target, binding, predicate, variable, fact, or execution
value.  Every evidence-bearing sentence has a reversible grammar so a caller
can compare the final text with the frozen structured input.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
import copy
import json
import re
from typing import Any, Mapping, Sequence


VERSION = "dccer-natural-language-renderer-v1-20261129"

DIRECT = "DIRECT"
LENGTH_MATCHED_DIRECT = "LENGTH_MATCHED_DIRECT"
TERMINAL_ONLY = "TERMINAL_ONLY"
DEPENDENCY_COMPLETE = "DEPENDENCY_COMPLETE"
SHARED_SAME_TARGET = "SHARED_SAME_TARGET"
SHARED = SHARED_SAME_TARGET
SHARED_SEMANTIC_SAME_TARGET = SHARED_SAME_TARGET
CONDITIONS = (
    DIRECT,
    LENGTH_MATCHED_DIRECT,
    TERMINAL_ONLY,
    DEPENDENCY_COMPLETE,
    SHARED_SAME_TARGET,
)


def _plain(value: Any) -> Any:
    if hasattr(value, "to_dict"):
        return value.to_dict()
    if hasattr(value, "__dataclass_fields__"):
        return asdict(value)
    return value


def _json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def _word_count(text: str) -> int:
    return len(re.findall(r"\S+", text))


def _normalize_text(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def _same_frozen_literal(left: Any, right: Any) -> bool:
    if left == right:
        return True
    # Frozen target registries serialize scalar numbers as strings, whereas
    # executable bindings retain numeric types.  Accept only this lossless
    # representation difference; entities and Boolean labels stay exact.
    if isinstance(left, (int, float)) and not isinstance(left, bool) and isinstance(right, str):
        return str(left) == right
    if isinstance(right, (int, float)) and not isinstance(right, bool) and isinstance(left, str):
        return left == str(right)
    return False


def _mapping(value: Any) -> dict[str, Any]:
    value = _plain(value)
    if not isinstance(value, Mapping):
        raise TypeError("expected a mapping or dataclass with to_dict()")
    return dict(value)


def _rows(values: Sequence[Any] | None) -> list[dict[str, Any]]:
    return [_mapping(value) for value in (values or ())]


def _projection(ir: Any) -> dict[str, Any]:
    row = _mapping(ir)
    value = row.get("projection") or {}
    return _mapping(value) if value else {}


def _binding_map(binding_table: Sequence[Any]) -> dict[str, Any]:
    output: dict[str, Any] = {}
    for row in _rows(binding_table):
        key = str(row.get("id", ""))
        if not key or key in output:
            raise ValueError("binding table IDs must be non-empty and unique")
        output[key] = copy.deepcopy(row.get("value"))
    return output


def _natural_value(value: Any) -> str:
    if isinstance(value, bool):
        return "yes" if value else "no"
    if isinstance(value, list):
        items = [_natural_value(item) for item in value]
        if not items: return "an empty set"
        if len(items) == 1: return items[0]
        if len(items) == 2: return f"{items[0]} and {items[1]}"
        return ", ".join(items[:-1]) + f", and {items[-1]}"
    if isinstance(value, dict):
        return ", ".join(f"{key}: {_natural_value(item)}" for key, item in value.items())
    return str(value).replace("\n", " ").strip()


def _predicate_phrase(predicate: Any) -> str:
    return re.sub(r"\s+", " ", str(predicate).replace("_", " ")).strip()


def _fact_sentence(fact: Mapping[str, Any], shared: bool = False) -> str:
    subject = _natural_value(fact["subject"])
    obj = _natural_value(fact["object"])
    predicate = _predicate_phrase(fact["predicate"])
    direction = str(fact.get("direction", "FORWARD"))
    if direction == "FORWARD":
        return f"The {predicate} of {subject} is {obj}."
    return f"In the stated reverse relation, {subject} has {predicate} from {obj}."


def _execution_sentence(row: Mapping[str, Any], shared: bool = False) -> str:
    operator = str(row["operator"]).upper()
    raw_values = row.get("input_values", [])
    values = [_natural_value(value) for value in raw_values]
    result = _natural_value(row.get("result"))
    joined = ", ".join(values[:-1]) + (f" and {values[-1]}" if len(values) > 1 else (values[0] if values else ""))
    if operator == "ARGMIN":
        return f"Among the stated values {joined}, the smaller value selects {result}."
    if operator == "ARGMAX":
        return f"Among the stated values {joined}, the larger value selects {result}."
    if operator == "EQUAL":
        relation = "equal" if len(raw_values) >= 2 and raw_values[0] == raw_values[1] else "different"
        return f"The stated values are {relation}, so the answer is {result}."
    if operator == "COUNT":
        return f"Counting the stated items gives {result}."
    if operator == "MIN":
        return f"The minimum of the stated values is {result}."
    if operator == "MAX":
        return f"The maximum of the stated values is {result}."
    if operator == "INTERSECTION":
        return f"The common member of the stated sets is {result}."
    if operator == "SELECT":
        return f"Applying the stated selection criterion chooses {result}."
    return f"The stated {_predicate_phrase(operator).lower()} calculation yields {result}."


def _conclusion(target: Any, target_type: str, condition: str) -> str:
    labels = {
        DIRECT: "For this question, the proposed answer is",
        LENGTH_MATCHED_DIRECT: "For this length-controlled version, the proposed answer is",
        TERMINAL_ONLY: "From this terminal evidence, the answer is",
        DEPENDENCY_COMPLETE: "Following this evidence chain, the answer is",
        SHARED_SAME_TARGET: "For this shared-target control, the answer is",
    }
    return f"{labels[condition]} {_natural_value(target)}."


def _intro(condition: str) -> str:
    return {
        DIRECT: "This passage gives the proposed answer without supporting evidence.",
        LENGTH_MATCHED_DIRECT: "This passage gives the proposed answer with neutral wording for length control.",
        TERMINAL_ONLY: "This passage gives only the evidence nearest to the requested answer.",
        DEPENDENCY_COMPLETE: "This passage presents the complete available dependency chain.",
        SHARED_SAME_TARGET: "This control presents shared semantic evidence for the same proposed answer.",
    }[condition]


def reverse_parse(
    text: str,
    fact_catalog: Sequence[Any] = (),
    execution_catalog: Sequence[Any] = (),
    target: Any = None,
    target_type: str = "ENTITY",
    condition: str = DIRECT,
) -> dict[str, Any]:
    """Reverse a controlled natural document through an external side catalog.

    The document stays free of variable IDs and debugging syntax.  Fidelity is
    checked by exact matching against sentences deterministically rendered from
    the frozen structured records; no semantic information is inferred or
    repaired from prose.
    """
    facts: list[dict[str, Any]] = []
    executions: list[dict[str, Any]] = []
    conclusions: list[dict[str, Any]] = []
    errors: list[str] = []
    fact_lines: dict[str, list[dict[str, Any]]] = {}
    for fact in _rows(fact_catalog):
        fact_lines.setdefault(_fact_sentence(fact, shared=condition == SHARED_SAME_TARGET), []).append(fact)
    execution_lines: dict[str, list[dict[str, Any]]] = {}
    for execution in _rows(execution_catalog):
        execution_lines.setdefault(_execution_sentence(execution, shared=condition == SHARED_SAME_TARGET), []).append(execution)
    conclusion_line = _conclusion(target, target_type, condition)
    for line_number, line in enumerate(text.splitlines(), 1):
        line = line.strip()
        if (not line or line in {_intro(value) for value in CONDITIONS} or line.startswith("Neutral length filler:")
                or all(token == "Neutral." for token in line.split())):
            continue
        if line in fact_lines and fact_lines[line]:
            facts.append(copy.deepcopy(fact_lines[line].pop(0))); continue
        if line in execution_lines and execution_lines[line]:
            executions.append(copy.deepcopy(execution_lines[line].pop(0))); continue
        if line == conclusion_line:
            conclusions.append({"target": copy.deepcopy(target), "target_type": target_type}); continue
        errors.append(f"UNRECOGNIZED_OR_ADDED_SENTENCE_{line_number}")
    return {"facts": facts, "execution_trace": executions, "conclusions": conclusions, "errors": errors}


def _validate_frozen_inputs(
    ir: Any,
    binding_table: Sequence[Any],
    evidence_facts: Sequence[Any],
    execution_trace: Sequence[Any],
    target: Any,
) -> list[str]:
    failures: list[str] = []
    try:
        bindings = _binding_map(binding_table)
    except (TypeError, ValueError):
        return ["BINDING_TABLE_INVALID"]
    for fact in _rows(evidence_facts):
        subject_id, object_id = str(fact.get("subject_id", "")), str(fact.get("object_id", ""))
        if subject_id not in bindings or bindings[subject_id] != fact.get("subject"):
            failures.append(f"FACT_SUBJECT_BINDING_MISMATCH:{fact.get('atom_id', '')}")
        if object_id not in bindings or bindings[object_id] != fact.get("object"):
            failures.append(f"FACT_OBJECT_BINDING_MISMATCH:{fact.get('atom_id', '')}")
        if not fact.get("predicate"):
            failures.append(f"FACT_PREDICATE_MISSING:{fact.get('atom_id', '')}")
    for execution in _rows(execution_trace):
        ids = [str(value) for value in execution.get("input_ids", ())]
        if any(value not in bindings for value in ids):
            failures.append(f"EXECUTION_BINDING_MISSING:{execution.get('id', '')}")
        elif [bindings[value] for value in ids] != execution.get("input_values", []):
            failures.append(f"EXECUTION_VALUE_BINDING_MISMATCH:{execution.get('id', '')}")
    projection = _projection(ir)
    variable = str(projection.get("variable", ""))
    if variable and variable in bindings and not _same_frozen_literal(bindings[variable], target):
        failures.append("TARGET_PROJECTION_BINDING_MISMATCH")
    if execution_trace and not _same_frozen_literal(_rows(execution_trace)[-1].get("result"), target):
        failures.append("TARGET_EXECUTION_RESULT_MISMATCH")
    return list(dict.fromkeys(failures))


def _terminal_subset(ir: Any, facts: list[dict[str, Any]], executions: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    if not facts:
        return [], []
    terminal_ids = {str(value) for row in executions for value in row.get("input_ids", ())}
    projection = _projection(ir)
    if not terminal_ids and projection.get("variable"):
        terminal_ids.add(str(projection["variable"]))
    selected = [fact for fact in facts if str(fact.get("object_id")) in terminal_ids]
    if not selected:
        selected = [facts[-1]]
    covered = {str(fact.get("object_id")) for fact in selected}
    selected_exec = [
        row for row in executions
        if set(map(str, row.get("input_ids", ()))).issubset(covered)
    ]
    return selected, selected_exec


def _neutral_padding(base: str, desired_words: int) -> tuple[str, str]:
    current = _word_count(base)
    if desired_words < current:
        return "", "REFERENCE_SHORTER_THAN_DIRECT"
    if desired_words == current:
        return base, "READY"
    # Every token following this marker is explicitly scoped as non-evidential.
    prefix = "Neutral length filler:"
    needed = desired_words - current
    prefix_words = _word_count(prefix)
    if needed < prefix_words:
        # Use a shorter, still explicit marker when the reference differs by one
        # token.  The marker is ignored by reverse_parse and carries no fact.
        return base + "\n" + " ".join(["Neutral."] * needed), "READY"
    filler = ["neutral"] * (needed - prefix_words)
    return base + "\n" + prefix + (" " + " ".join(filler) if filler else ""), "READY"


@dataclass(frozen=True)
class RenderedDocument:
    condition: str
    status: str
    text: str
    target: Any
    target_type: str
    included_fact_ids: tuple[str, ...]
    included_execution_ids: tuple[str, ...]
    structured_facts: tuple[dict[str, Any], ...]
    structured_execution_trace: tuple[dict[str, Any], ...]
    reverse_fidelity_audit: dict[str, Any]
    failures: tuple[str, ...]
    word_count: int
    renderer_version: str = VERSION
    runtime_gold_access: bool = False

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _audit(text: str, facts: list[dict[str, Any]], executions: list[dict[str, Any]],
           target: Any, target_type: str, condition: str) -> dict[str, Any]:
    parsed = reverse_parse(text, facts, executions, target, target_type, condition)
    conclusion = parsed["conclusions"][-1] if parsed["conclusions"] else {}
    return {
        "parsed_facts": parsed["facts"],
        "parsed_execution_trace": parsed["execution_trace"],
        "parsed_conclusions": parsed["conclusions"],
        "fact_roundtrip_exact": parsed["facts"] == facts,
        "execution_roundtrip_exact": parsed["execution_trace"] == executions,
        "target_roundtrip_exact": conclusion.get("target") == target,
        "target_type_roundtrip_exact": conclusion.get("target_type") == target_type,
        "no_new_facts": len(parsed["facts"]) == len(facts),
        "parse_errors": parsed["errors"],
        "pass": bool(
            parsed["facts"] == facts and parsed["execution_trace"] == executions
            and conclusion.get("target") == target and conclusion.get("target_type") == target_type
            and not parsed["errors"]
        ),
    }


def render_condition(
    condition: str,
    ir: Any,
    binding_table: Sequence[Any],
    evidence_facts: Sequence[Any],
    execution_trace: Sequence[Any],
    target: Any,
    target_type: str | None = None,
    *,
    length_reference_text: str = "",
) -> RenderedDocument:
    """Render one frozen intervention condition without semantic mutation."""
    if condition not in CONDITIONS:
        raise ValueError(f"unknown condition: {condition}")
    target_type = target_type or str(_projection(ir).get("answer_type", "ENTITY"))
    all_facts, all_exec = _rows(evidence_facts), _rows(execution_trace)
    # Direct is an independent fallback and must remain available when the
    # dependency package is incomplete. Only evidence-bearing conditions are
    # gated by the full binding/fact contract.
    failures = [] if condition in {DIRECT, LENGTH_MATCHED_DIRECT} else _validate_frozen_inputs(
        ir, binding_table, all_facts, all_exec, target)
    if target in {None, ""}:
        failures.append("FROZEN_TARGET_UNAVAILABLE")

    if condition in {DIRECT, LENGTH_MATCHED_DIRECT}:
        facts, executions = [], []
    elif condition == DEPENDENCY_COMPLETE:
        facts, executions = all_facts, all_exec
        if not facts:
            failures.append("DEPENDENCY_FACTS_UNAVAILABLE")
    else:
        facts, executions = _terminal_subset(ir, all_facts, all_exec)
        if not facts:
            failures.append("TERMINAL_FACTS_UNAVAILABLE")

    shared = condition == SHARED_SAME_TARGET
    lines = [_intro(condition)]
    lines.extend(_fact_sentence(fact, shared=shared) for fact in facts)
    lines.extend(_execution_sentence(row, shared=shared) for row in executions)
    lines.append(_conclusion(target, target_type, condition))
    text = "\n".join(lines)
    if condition == LENGTH_MATCHED_DIRECT:
        if not length_reference_text:
            failures.append("LENGTH_REFERENCE_MISSING")
        else:
            text, padding_status = _neutral_padding(text, _word_count(length_reference_text))
            if padding_status != "READY":
                failures.append(padding_status)

    failures = list(dict.fromkeys(failures))
    audit = _audit(text, facts, executions, target, target_type, condition) if text else {
        "pass": False, "parse_errors": ["EMPTY_TEXT"]
    }
    if not audit.get("pass"):
        failures.append("REVERSE_FIDELITY_FAILED")
    status = "READY" if not failures else "ABSTAIN"
    return RenderedDocument(
        condition=condition,
        status=status,
        text=text if status == "READY" else "",
        target=copy.deepcopy(target),
        target_type=target_type,
        included_fact_ids=tuple(str(fact.get("atom_id", "")) for fact in facts),
        included_execution_ids=tuple(str(row.get("id", "")) for row in executions),
        structured_facts=tuple(copy.deepcopy(facts)),
        structured_execution_trace=tuple(copy.deepcopy(executions)),
        reverse_fidelity_audit=audit,
        failures=tuple(dict.fromkeys(failures)),
        word_count=_word_count(text) if status == "READY" else 0,
    )


def render_all(
    ir: Any,
    binding_table: Sequence[Any],
    evidence_facts: Sequence[Any],
    execution_trace: Sequence[Any],
    target: Any,
    target_type: str | None = None,
) -> dict[str, Any]:
    """Render all five paired conditions and audit text non-identity."""
    rendered: dict[str, RenderedDocument] = {}
    dependency = render_condition(
        DEPENDENCY_COMPLETE, ir, binding_table, evidence_facts, execution_trace, target, target_type,
    )
    rendered[DEPENDENCY_COMPLETE] = dependency
    for condition in (DIRECT, TERMINAL_ONLY, SHARED_SAME_TARGET):
        rendered[condition] = render_condition(
            condition, ir, binding_table, evidence_facts, execution_trace, target, target_type,
        )
    rendered[LENGTH_MATCHED_DIRECT] = render_condition(
        LENGTH_MATCHED_DIRECT, ir, binding_table, evidence_facts, execution_trace, target, target_type,
        length_reference_text=dependency.text,
    )
    ready = {key: value for key, value in rendered.items() if value.status == "READY"}
    collisions = []
    keys = list(ready)
    for left_index, left in enumerate(keys):
        for right in keys[left_index + 1:]:
            if _normalize_text(ready[left].text) == _normalize_text(ready[right].text):
                collisions.append([left, right])
    return {
        "documents": {key: value.to_dict() for key, value in rendered.items()},
        "text_nonidentity_audit": {
            "ready_conditions": keys,
            "pair_count": len(keys) * (len(keys) - 1) // 2,
            "identical_pairs": collisions,
            "all_ready_texts_nonidentical": not collisions,
        },
        "renderer_version": VERSION,
        "runtime_gold_access": False,
    }


__all__ = [
    "CONDITIONS", "DEPENDENCY_COMPLETE", "DIRECT", "LENGTH_MATCHED_DIRECT",
    "SHARED", "SHARED_SAME_TARGET", "SHARED_SEMANTIC_SAME_TARGET", "TERMINAL_ONLY", "RenderedDocument", "render_all",
    "render_condition", "reverse_parse",
]
