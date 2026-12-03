from __future__ import annotations

from dataclasses import replace
import re
from typing import Any, Mapping

from experiments.dccer_cross_dataset_generalization.unified_query_ir import (
    Anchor, Comparison, DependencyEdge, Operation, Projection, QueryStatus,
    RelationAtom, TypedVariable, UnifiedQueryIR,
)
from experiments.dccer_cross_dataset_generalization.unified_query_parser import parse_question
from experiments.dccer_fixed900_ai_review_pilot.semantic_repair_v5 import repair_semantics

from .ir import executable_complete, ir_from_dict, predicate_grounded, structural_issues

VERSION = "dccer-v6-semantic-candidate-selector-v1-20261130"

_ROLE_POLLUTION = re.compile(
    r"^(?:is |are |was |were |do |does |did |who |what |which |where |when |why |how |"
    r"director of|composer of|performer of)|\b(?:have the directors|is from|was born earlier|die first)\b",
    re.I,
)


def _anchor_score(question: str, surface: str) -> int:
    if not surface or surface.casefold() not in question.casefold(): return -20
    score = 8
    if _ROLE_POLLUTION.search(surface): score -= 12
    if re.search(r"[()'’,-]", surface): score += 1
    return score + min(4, len(surface.split()))


def _candidate_score(question: str, ir: UnifiedQueryIR) -> tuple[int, int, int, int, int, int]:
    hard = structural_issues(ir)
    anchor = sum(_anchor_score(question, x.surface) for x in ir.anchors)
    grounded = sum(predicate_grounded(question, x) for x in ir.relation_atoms)
    complete = int(ir.status.value == "COMPLETE" and not hard)
    comparison_ok = int(ir.operation not in {
        Operation.BOOLEAN_EQUALITY, Operation.BOOLEAN_PREDICATE, Operation.TEMPORAL_COMPARISON,
        Operation.NUMERIC_COMPARISON, Operation.ENTITY_SELECTION,
    } or (len(ir.anchors) == 2 and len(ir.comparisons) == 1))
    q = question.casefold()
    terminal_predicates = {x.predicate for x in ir.relation_atoms}
    semantic_specificity = 0
    if "same country" in q and "country" in terminal_predicates: semantic_specificity += 3
    if re.search(r"\bborn in the same place\b|\bborn in the same\b", q) and "place_of_birth" in terminal_predicates: semantic_specificity += 3
    if re.search(r"\b(?:born earlier|born later|born first)\b", q) and "date_of_birth" in terminal_predicates: semantic_specificity += 3
    return (complete, comparison_ok, -len(hard), semantic_specificity, anchor, grounded)


def _repair_anchor_boundaries(question: str, ir: UnifiedQueryIR) -> UnifiedQueryIR:
    """Select maximal exact spans around existing anchors without QID rules."""
    anchors = []
    q = question.replace("’", "'")
    for anchor in ir.anchors:
        surface = anchor.surface.strip(" ,?.")
        if anchor.source == "QUESTION_PAIR_V6":
            anchors.append(anchor)
            continue
        # Strip only leading grammatical role phrases; preserve And/That inside titles.
        surface = re.sub(r"^(?:the )?(?:director|composer|author|performer) of (?:film|movie|song|album|book)\s+", "", surface, flags=re.I)
        # If an explicit designator contains the current surface, take its complete span up to clause syntax.
        for match in re.finditer(
            r"\b(?:film|movie|song|album|book|novel)\s+(.+?)(?=\s+(?:who|whose|which|was|were|is|are|has|have|from)\b|[,?]|$)", q, re.I):
            candidate = match.group(1).strip(" ,?.")
            if surface.casefold() in candidate.casefold() and len(candidate) > len(surface): surface = candidate
        anchors.append(replace(anchor, surface=surface, source="QUESTION_SPAN_V6", confidence=max(anchor.confidence, .97)))
    return replace(ir, anchors=tuple(anchors), parser_trace=(*ir.parser_trace, "v6_anchor_boundaries=true"))


def _pair_surfaces(question: str) -> list[str]:
    """Recover two complete candidates while preserving And/That inside titles."""
    q = question.strip().rstrip("?")
    same_as = re.match(r"^(?:does|do|did|is|are|was|were)\s+(.+?)\s+(?:have\s+)?(?:the\s+)?same\s+(?:nationality|country|birthplace|place)\s+as\s+(.+)$", q, re.I)
    if same_as: return [_clean_pair_surface(same_as.group(1)), _clean_pair_surface(same_as.group(2))]
    out_of = re.search(r"\b(?:first|last|longer|shorter)\s+out of\s+(.+?)\s+and\s+(.+)$", q, re.I)
    if out_of: return [out_of.group(1).strip(" ,"), out_of.group(2).strip(" ,")]
    role = r"(?:director|composer|author|performer) of (?:film|movie|song|album|book)"
    repeated = re.search(rf"{role}\s+(.+?)\s+and\s+{role}\s+(.+?)\s+(?:from|born|located|of|have|share)\b", q, re.I)
    if repeated: return [repeated.group(1).strip(" ,"), repeated.group(2).strip(" ,")]
    # Explicit disjunction in comparison questions.  A comma normally marks
    # the beginning of the candidate list and avoids absorbing the wh-clause.
    if re.search(r"\s+or\s+", q, re.I):
        left, right = re.split(r"\s+or\s+", q, maxsplit=1, flags=re.I)
        left = left.rsplit(",", 1)[-1].strip(" ,")
        right = re.split(r"\s+(?:was|were|is|are|has|have|born|died|released|located)\b", right, 1, re.I)[0].strip(" ,")
        if left and right: return [_clean_pair_surface(left), _clean_pair_surface(right)]
    # Equality questions: remove the interrogative and trailing comparison
    # property, then split the grammatical conjunction nearest the middle.
    body = re.sub(r"^(?:are|were|is|was|do|does|did|have|has)\s+(?:both\s+)?", "", q, flags=re.I)
    body = re.split(r"\s+(?:from|located in|born in|of)\s+(?:the )?same\b", body, 1, re.I)[0]
    parts = re.split(r"\s+and\s+", body, flags=re.I)
    if len(parts) >= 2:
        # Prefer a balanced split; internal title And is title-cased and thus
        # not matched by the lower-case grammatical pattern above.
        return [_clean_pair_surface(parts[0]), _clean_pair_surface(" and ".join(parts[1:]))]
    return []


def _clean_pair_surface(value: str) -> str:
    value = value.strip(" ,")
    value = re.sub(r"^(?:both\s+)?(?:islands?|rivers?|villages?|films?|movies?|people|persons)\s*,?\s*", "", value, flags=re.I)
    value = re.sub(r"\s+(?:both|have|has)\s*$", "", value, flags=re.I)
    return value.strip(" ,")


def _pair_chain(question: str) -> list[tuple[str, str, str]]:
    q = question.casefold()
    chain: list[tuple[str, str, str]] = []
    role_specs = (("director", "director", "PERSON"), ("composer", "composer", "PERSON"),
                  ("author", "author", "PERSON"), ("performer", "performer", "PERSON"))
    for token, predicate, value_type in role_specs:
        if token in q: chain.append((predicate, value_type, token)); break
    if re.search(r"\b(?:born earlier|born later|born first|older|younger)\b", q):
        chain.append(("date_of_birth", "DATE", "born"))
    elif re.search(r"\b(?:died earlier|died later|died first|death)\b", q):
        chain.append(("date_of_death", "DATE", "died"))
    elif re.search(r"\b(?:released|published|came out|started|formed|founded).*(?:earlier|later|first|last|more recently)\b|\b(?:earlier|later|first|last|more recently).*(?:released|published|started|formed|founded)\b", q):
        chain.append(("publication_date", "DATE", "earlier/later"))
    elif re.search(r"\bsame (?:country|nationality)\b|\bfrom the same country\b", q):
        chain.append(("country", "COUNTRY", "same country"))
    elif re.search(r"\blocated in the same\b", q):
        chain.append(("location", "LOCATION", "located"))
    elif re.search(r"\b(?:more|less|larger|smaller|longer|shorter)\b", q):
        chain.append(("duration", "NUMBER", "comparison"))
    # Remove accidental duplicate semantic endpoints.
    out = []
    for item in chain:
        if not out or item[0] != out[-1][0]: out.append(item)
    return out


def _pair_ir(question: str, operation: Operation) -> UnifiedQueryIR | None:
    pair, chain = _pair_surfaces(question), _pair_chain(question)
    if len(pair) != 2 or not chain: return None
    if operation not in {Operation.BOOLEAN_EQUALITY, Operation.BOOLEAN_PREDICATE}:
        operation = Operation.TEMPORAL_COMPARISON if chain[-1][1] == "DATE" else Operation.NUMERIC_COMPARISON if chain[-1][1] == "NUMBER" else operation
    q = question.casefold()
    anchor_type = "WORK" if re.search(r"\b(?:film|movie|song|album|book|novel|series)\b", q) else "ENTITY"
    if re.search(r"\b(?:person|who was|who is|born|died)\b", q) and anchor_type == "ENTITY": anchor_type = "PERSON"
    anchors = tuple(Anchor(f"a{i}", x, anchor_type, "QUESTION_PAIR_V6", .98) for i, x in enumerate(pair))
    variables, atoms, edges, outputs = [], [], [], []
    for i, anchor in enumerate(anchors):
        current = anchor.id
        for j, (predicate, value_type, trigger) in enumerate(chain):
            variable = TypedVariable(f"v_b{i}_{j}", value_type, "COMPARISON_OPERAND" if j == len(chain)-1 else "INTERMEDIATE", False, .94)
            atom = RelationAtom(f"r_b{i}_{j}", current, predicate, variable.id, "FORWARD", trigger, "QUESTION_SEMANTIC_V6", .94, True)
            variables.append(variable); atoms.append(atom); edges.append(DependencyEdge(current, variable.id, "RELATION", atom.id)); current = variable.id
        outputs.append(current)
    if operation in {Operation.BOOLEAN_EQUALITY, Operation.BOOLEAN_PREDICATE}:
        operator, result_type, projection_type = "EQUAL", "BOOLEAN", "BOOLEAN"
    elif re.search(r"\b(?:earlier|first|older|before|less|fewer|smaller|shorter)\b", q):
        operator, result_type, projection_type = "ARGMIN", anchor_type, anchor_type
    else:
        operator, result_type, projection_type = "ARGMAX", anchor_type, anchor_type
    result = TypedVariable("v_result", result_type, "ANSWER", False, .94); variables.append(result)
    comp_type = chain[-1][1]
    comparison = Comparison("cmp0", operator, tuple(outputs), chain[-1][0], result.id, comp_type, .94)
    edges.extend(DependencyEdge(x, result.id, "COMPARISON", comparison.id) for x in outputs)
    return UnifiedQueryIR(
        question=question, operation=operation, anchors=anchors, variables=tuple(variables),
        relation_atoms=tuple(atoms), comparisons=(comparison,), projection=Projection(result.id, projection_type),
        dependency_edges=tuple(edges), hop_count=len(chain), atom_count=len(atoms), confidence=.94,
        status=QueryStatus.COMPLETE, unsupported_reasons=(), parser_trace=(f"parser={VERSION}", "pair_builder=true"),
        ir_version="dccer-v6-typed-ir-v1-20261130", runtime_gold_access=False,
    )


def _linear_ir(question: str, base: UnifiedQueryIR) -> UnifiedQueryIR | None:
    """Build high-precision nested chains in anchor-to-answer order."""
    q = question.casefold().replace("’", "'")
    if not base.anchors: return None
    specs: list[tuple[str, str, str]] = []
    # Possessive owner -> relative -> requested attribute.
    kin = re.search(r"'s\s+(father|mother|husband|wife|spouse)\b", q)
    if kin:
        predicate = {"husband": "spouse", "wife": "spouse"}.get(kin.group(1), kin.group(1))
        specs.append((predicate, "PERSON", kin.group(1)))
        if re.search(r"\b(?:birthday|date of birth|when .* born)\b", q): specs.append(("date_of_birth", "DATE", "birthday"))
        elif re.search(r"\b(?:date of death|when .* died)\b", q): specs.append(("date_of_death", "DATE", "date of death"))
        elif "place of birth" in q: specs.append(("place_of_birth", "LOCATION", "place of birth"))
        elif "place of death" in q: specs.append(("place_of_death", "LOCATION", "place of death"))
    # Main answer relation appears before a nested role in English, but the
    # executable chain starts at the work anchor and follows the role first.
    if not specs and re.search(r"\b(?:director|composer|author|performer) of (?:film|movie|song|album|book)\b", q):
        for token, predicate in (("director", "director"), ("composer", "composer"), ("author", "author"), ("performer", "performer")):
            if token in q: specs.append((predicate, "PERSON", token)); break
        if "place of birth" in q: specs.append(("place_of_birth", "LOCATION", "place of birth"))
        elif "place of death" in q: specs.append(("place_of_death", "LOCATION", "place of death"))
        elif "date of birth" in q: specs.append(("date_of_birth", "DATE", "date of birth"))
        elif "date of death" in q: specs.append(("date_of_death", "DATE", "date of death"))
        elif "cause of death" in q: specs.append(("cause_of_death", "CAUSE", "cause of death"))
    kinship_anchor = None
    kinship_chain = {
        "paternal grandmother": [("father", "PERSON", "paternal"), ("mother", "PERSON", "grandmother")],
        "paternal grandfather": [("father", "PERSON", "paternal"), ("father", "PERSON", "grandfather")],
        "maternal grandmother": [("mother", "PERSON", "maternal"), ("mother", "PERSON", "grandmother")],
        "maternal grandfather": [("mother", "PERSON", "maternal"), ("father", "PERSON", "grandfather")],
    }
    for phrase, chain in kinship_chain.items():
        match = re.search(rf"\b{re.escape(phrase)}\s+of\s+(.+?)\??$", question, re.I)
        if match: specs = chain; kinship_anchor = match.group(1).strip(" ,?"); break
    step = re.search(r"\bstepchild\s+of\s+(.+?)\??$|\b(.+?)['’]s\s+stepchild\b", question, re.I)
    if step:
        specs = [("stepchild", "PERSON", "stepchild")]; kinship_anchor = (step.group(1) or step.group(2)).strip(" ,?")
        kinship_anchor = re.sub(r"^(?:who|what)\s+(?:is|was)\s+", "", kinship_anchor, flags=re.I)
    if not specs: return None
    anchor = base.anchors[0] if base.anchors else Anchor("a0", kinship_anchor or "", "PERSON", "QUESTION_KINSHIP_V6", .97)
    if kinship_anchor:
        anchor = replace(anchor, surface=kinship_anchor, entity_type="PERSON", source="QUESTION_KINSHIP_V6")
    # Take the owner immediately before the final possessive marker; apostrophes
    # inside names (D'Orléans) are preserved.
    if kin:
        prefix = question[:question.casefold().find(kin.group(0))]
        owner = prefix.rsplit(" of ", 1)[-1]
        owner = re.sub(r"^(?:when|what|where)\s+(?:is|was|were)\s+", "", owner, flags=re.I).strip(" ,")
        if owner: anchor = replace(anchor, surface=owner, entity_type="PERSON", source="QUESTION_POSSESSIVE_V6")
    first_domain = "WORK" if specs[0][0] in {"director", "composer", "author", "performer"} else "PERSON"
    anchor = replace(anchor, entity_type=first_domain)
    variables, atoms, edges = [], [], []; current = anchor.id
    for i, (predicate, typ, trigger) in enumerate(specs):
        variable = TypedVariable(f"v_v6_{i}", typ, "ANSWER" if i == len(specs)-1 else "INTERMEDIATE", False, .96)
        atom = RelationAtom(f"r_v6_{i}", current, predicate, variable.id, "FORWARD", trigger, "QUESTION_SEMANTIC_V6", .96, True)
        variables.append(variable); atoms.append(atom); edges.append(DependencyEdge(current, variable.id, "RELATION", atom.id)); current = variable.id
    return UnifiedQueryIR(question=question, operation=Operation.RELATION_COMPOSITION, anchors=(anchor,), variables=tuple(variables),
                          relation_atoms=tuple(atoms), projection=Projection(current, specs[-1][1]), dependency_edges=tuple(edges),
                          hop_count=len(atoms), atom_count=len(atoms), confidence=.96, status=QueryStatus.COMPLETE,
                          parser_trace=(f"parser={VERSION}", "linear_nested_builder=true"), ir_version="dccer-v6-typed-ir-v1-20261130",
                          runtime_gold_access=False)


def parse_v6(question: str, legacy_question_only_ir: Mapping[str, Any] | None = None) -> tuple[UnifiedQueryIR, dict[str, Any]]:
    """Gold-blind candidate generation and semantic selection.

    The optional legacy candidate is accepted only when it declares no runtime
    gold access and its embedded question exactly matches the visible question.
    """
    candidates: list[tuple[str, UnifiedQueryIR]] = []
    base = parse_question(question)
    candidates.extend((
        ("V6_BASE", base),
        ("V6_BASE_REPAIRED", repair_semantics(question, base).selected_ir),
    ))
    inferred_pair_operation = base.operation
    if re.match(r"^(?:does|do|did|is|are|was|were)\b.+\bsame\s+(?:nationality|country|birthplace|place)\s+as\b", question, re.I):
        inferred_pair_operation = Operation.BOOLEAN_EQUALITY
    if re.search(r"\b(?:born|died|released|published)\s+(?:first|last)\s+out of\b", question, re.I):
        inferred_pair_operation = Operation.TEMPORAL_COMPARISON
    pair_candidate = _pair_ir(question, inferred_pair_operation)
    if pair_candidate is not None: candidates.append(("V6_TYPED_PAIR", pair_candidate))
    linear_candidate = _linear_ir(question, base)
    if linear_candidate is not None: candidates.append(("V6_TYPED_LINEAR", linear_candidate))
    if legacy_question_only_ir is not None:
        legacy = ir_from_dict(legacy_question_only_ir)
        if legacy.runtime_gold_access: raise ValueError("legacy IR declares runtime gold access")
        question_key = lambda x: re.sub(r"\s+", " ", x.replace("’", "'").replace("–", "-").replace("—", "-")).strip()
        if question_key(legacy.question) != question_key(question): raise ValueError("legacy IR question mismatch")
        if legacy.question != question:
            legacy = replace(legacy, question=question,
                             parser_trace=(*legacy.parser_trace, "v6_unicode_question_normalization=true"))
        candidates.extend((("V51_QUESTION_ONLY", legacy),
                           ("V51_REPAIRED_V6", repair_semantics(question, legacy).selected_ir)))
    expanded: list[tuple[str, UnifiedQueryIR]] = []
    for origin, candidate in candidates:
        bounded = _repair_anchor_boundaries(question, candidate)
        expanded.append((origin, executable_complete(bounded)))
    # Canonical de-duplication and question-visible selection only.
    unique: dict[str, tuple[str, UnifiedQueryIR]] = {}
    for origin, candidate in expanded: unique.setdefault(candidate.canonical_hash(), (origin, candidate))
    scored = [(origin, candidate, _candidate_score(question, candidate)) for origin, candidate in unique.values()]
    origin, selected, score = max(scored, key=lambda x: x[2])
    trace = {
        "selector_version": VERSION, "selected_origin": origin, "selected_score": score,
        "candidates": [{"origin": o, "hash": c.canonical_hash(), "score": s,
                        "status": c.status.value, "hard_issues": structural_issues(c)} for o, c, s in scored],
        "selection_inputs": ["question", "question_only_ir" if legacy_question_only_ir else "question"],
        "forbidden_inputs_used": [], "runtime_gold_access": False,
    }
    return selected, trace

