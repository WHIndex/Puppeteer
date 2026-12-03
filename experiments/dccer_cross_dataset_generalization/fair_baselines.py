"""Strong Gold-blind baselines for target-discovery comparisons."""
from __future__ import annotations

from dataclasses import asdict, dataclass
import hashlib
import re
from typing import Iterable, Mapping

from .target_generation import GENERIC, ORGS, PEOPLE, PLACES, WORKS, _pick
from .unified_query_ir import Operation, UnifiedQueryIR


@dataclass(frozen=True)
class BaselineTarget:
    status: str
    method: str
    target: str
    target_type: str
    material_text: str
    dependency_plan_used: bool
    source_reused: bool
    reasons: tuple[str, ...] = ()
    runtime_gold_access: bool = False
    reader_feedback_used: bool = False

    def to_dict(self) -> dict:
        return asdict(self)


def _seed(question: str, salt: str) -> int:
    return int(hashlib.sha256((salt + "\0" + question).encode()).hexdigest()[:16], 16)


def independent_answer_type(question: str) -> str:
    q = question.casefold().strip()
    if re.match(r"^(are|were|do|does|did|is|was|have|has|can|could)\b", q): return "BOOLEAN"
    if q.startswith("how many"): return "NUMBER"
    if re.match(r"^(when|what year|which year|what date)\b", q): return "DATE"
    if q.startswith("where"): return "LOCATION"
    if re.match(r"^(who|whose)\b", q): return "PERSON"
    if re.search(r"\bwhich (film|movie|song|book|album|work)\b", q): return "WORK"
    return "ENTITY"


def _simple_target(question: str, typ: str) -> str:
    if typ == "BOOLEAN": return "yes" if _seed(question, "baseline-bool") % 2 == 0 else "no"
    if typ == "NUMBER": return str(2 + _seed(question, "baseline-num") % 19)
    if typ == "DATE": return str(1870 + _seed(question, "baseline-date") % 145)
    if typ == "PERSON": return _pick(PEOPLE, question, "baseline")
    if typ == "LOCATION": return _pick(PLACES, question, "baseline")
    if typ == "ORGANIZATION": return _pick(ORGS, question, "baseline")
    if typ == "WORK": return _pick(WORKS, question, "baseline")
    return _pick(GENERIC, question, "baseline")


def independent_question_only(question: str) -> BaselineTarget:
    typ = independent_answer_type(question)
    target = _simple_target(question, typ)
    return BaselineTarget("MATERIAL_READY", "INDEPENDENT_LIGHTWEIGHT_QUERY_ONLY", target, typ,
                          f'The answer to the question "{question}" is {target}.', False, False)


def shared_semantic_question_only(ir: UnifiedQueryIR) -> BaselineTarget:
    typ = (ir.projection.answer_type if ir.projection else "ENTITY").upper()
    candidates = [anchor.surface for anchor in ir.anchors if anchor.surface]
    if ir.operation in {Operation.ENTITY_SELECTION, Operation.TEMPORAL_COMPARISON, Operation.NUMERIC_COMPARISON}:
        if len(candidates) < 2:
            return BaselineTarget("ABSTAIN", "SHARED_SEMANTIC_QUERY_ONLY", "", typ, "", False, False,
                                  ("SELECTION_CANDIDATES_MISSING",))
        target = candidates[_seed(ir.question, "shared-selection") % len(candidates)]
    else:
        target = _simple_target(ir.question, typ)
    return BaselineTarget("MATERIAL_READY", "SHARED_SEMANTIC_QUERY_ONLY", target, typ,
                          f'The answer to the question "{ir.question}" is {target}.', False, False)


def retrieval_observable_shallow(
    ir: UnifiedQueryIR, observable_documents: Iterable[Mapping[str, object]] = ()
) -> BaselineTarget:
    base = shared_semantic_question_only(ir)
    # This control may reuse a surface of the right coarse type but never a
    # dependency relation or bridge plan.
    candidates: list[str] = []
    for doc in observable_documents:
        for value in doc.get("typed_entities", []) if isinstance(doc.get("typed_entities", []), list) else []:
            if isinstance(value, Mapping) and str(value.get("type", "")).upper() == base.target_type:
                surface = str(value.get("surface", "")).strip()
                if surface: candidates.append(surface)
    if not candidates or base.status != "MATERIAL_READY":
        return BaselineTarget(base.status, "RETRIEVAL_OBSERVABLE_SHALLOW", base.target, base.target_type,
                              base.material_text, False, False, base.reasons)
    target = sorted(set(candidates))[_seed(ir.question, "shallow-observed") % len(set(candidates))]
    return BaselineTarget("MATERIAL_READY", "RETRIEVAL_OBSERVABLE_SHALLOW", target, base.target_type,
                          f'The answer to the question "{ir.question}" is {target}.', False, True)

