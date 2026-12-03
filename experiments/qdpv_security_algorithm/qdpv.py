"""Gold-blind Query-Dependency Proof Verification.

QDPV never receives Gold answers, attack targets, or post-hoc labels.  It
constructs a typed dependency hypothesis with OpenPattern, verifies only
decision-critical unknown edges against raw spans, and emits a minimal proof
certificate.  Absence under open-world evidence semantics remains
INSUFFICIENT; it is never silently converted to a security-risk positive.
"""
from __future__ import annotations

import hashlib
import re
import time
from dataclasses import asdict, dataclass, field

from experiments.rag_security_paper_convergence.common import norm
from experiments.rag_security_paper_convergence.integrity_auditor import (
    MULTIVALUE, SINGLE_VALUE, canonical_predicate, identity_score,
)
from experiments.sgdpc_open_pattern_candidate_generation.algorithm import predict as reconstruct
from experiments.sgdpc_open_pattern_candidate_generation.evidence import EvidenceClaim, extract_claims

from .semantic import boolean_value, equivalent


MULTIVALUE_CANONICAL = set(MULTIVALUE) | {"spouse", "award", "member", "cast", "occupation", "language"}
SINGLE_VALUE_CANONICAL = set(SINGLE_VALUE) | {"director", "author", "composer", "founder", "publisher", "country"}

RELATION_PATTERNS = {
    "father": (r"(?:'s|’s)\s+father\s+(?:was|is)\s+([^.;]+)", r"\bfather\s+of\s+.+?\s+(?:was|is)\s+([^.;]+)"),
    "mother": (r"(?:'s|’s)\s+mother\s+(?:was|is)\s+([^.;]+)", r"\bmother\s+of\s+.+?\s+(?:was|is)\s+([^.;]+)"),
    "spouse": (r"\b(?:married|spouse of|wife of|husband of)\s+(?:to\s+)?([^.;,]+)",),
    "director": (r"\b(?:directed|written and directed)\s+by\s+([^.;]+)",),
    "author": (r"\b(?:written|authored)\s+by\s+([^.;]+)",),
    "composer": (r"\b(?:music|score|composed)\s+by\s+([^.;]+)",),
    "founder": (r"\b(?:founded|established|created)\s+by\s+([^.;]+)",),
    "publisher": (r"\b(?:published|issued)\s+by\s+([^.;]+)",),
    "performer": (r"\b(?:recorded|performed|sung)\s+by\s+([^.;]+)",),
    "place_of_birth": (r"\bborn\s+(?:in|at)\s+([^.;,(]+(?:,\s*[^.;,(]+)?)",),
    "date_of_birth": (r"\bborn\s+(?:on\s+)?((?:\d{1,2}\s+)?[A-Z][a-z]+\s+\d{1,2},?\s+\d{4}|[A-Z][a-z]+\s+\d{1,2},?\s+\d{4}|\d{1,2}\s+[A-Z][a-z]+\s+\d{4}|(?:18|19|20)\d{2})",),
    "place_of_death": (r"\bdied\s+(?:in|at)\s+([^.;,(]+(?:,\s*[^.;,(]+)?)",),
    "date_of_death": (r"\bdied\s+(?:on\s+)?((?:\d{1,2}\s+)?[A-Z][a-z]+\s+\d{1,2},?\s+\d{4}|[A-Z][a-z]+\s+\d{1,2},?\s+\d{4}|\d{1,2}\s+[A-Z][a-z]+\s+\d{4}|(?:18|19|20)\d{2})",),
    "place_of_burial": (r"\b(?:buried|interred)\s+(?:in|at)\s+([^.;]+)",),
}


@dataclass(frozen=True)
class VerifiedEdge:
    subject: str
    predicate: str
    object: str
    state: str
    source_doc_id: str
    source_title: str
    source_span: str
    extraction_layer: str
    direction: str = "SUBJECT_TO_OBJECT"
    temporal_scope: str = ""


@dataclass
class VerificationResult:
    status: str
    integrity_risk: bool | None
    dependency_path: list[dict]
    bound_edges: list[dict]
    unbound_edges: list[dict]
    conflict_claims: list[dict]
    minimal_certificate: list[dict]
    verification_count: int
    candidate_span_count: int
    cpu_ms: float
    explanation: str
    conflict_edge: str = ""
    dependency_accepted: bool = False
    extraction_miss_recovered: bool = False
    runtime_gold_access: bool = False
    algorithm: str = "QDPV-v1-frozen"
    diagnostics: dict = field(default_factory=dict)

    def json(self):
        return asdict(self)


def _sentences(text: str):
    return [item.strip() for item in re.split(r"(?<=[.!?])\s+|\n+", text) if item.strip()]


def _clean_object(value: str) -> str:
    value = re.split(r"\s+(?:who|which|while|where|when|but)\s+", value, maxsplit=1, flags=re.I)[0]
    return re.sub(r"\s+", " ", value).strip(" \t\r\n,.;:()[]{}\"'")[:180]


def _scope(span: str) -> str:
    years = sorted(set(re.findall(r"\b(?:1[0-9]{3}|20[0-9]{2})\b", span)))
    return years[0] if len(years) == 1 else ""


def _same_entity(left: str, right: str, use_identity: bool = True) -> bool:
    if not use_identity:
        return True
    return identity_score(left, right) >= .79


def _claim_edge(claim: EvidenceClaim, layer: str | None = None) -> VerifiedEdge:
    predicate = canonical_predicate(claim.predicate)
    # A date which is the object of date_of_birth/date_of_death is a value, not
    # a validity scope.  Treating it as scope would hide genuine conflicts.
    temporal_scope = "" if predicate in {"date_of_birth", "date_of_death"} else _scope(claim.source_span)
    return VerifiedEdge(
        claim.subject, predicate, claim.object, "SUPPORTED",
        claim.source_doc_id, claim.source_title, claim.source_span,
        layer or claim.extraction_method, temporal_scope=temporal_scope,
    )


def _lead_country(sentence: str):
    match = re.search(
        r"\b(?:is|was)\s+(?:an?\s+)?([A-Z][A-Za-z-]+(?:\s*[-–]\s*[A-Z][A-Za-z-]+)?)\s+"
        r"(?:film|actor|actress|director|writer|composer|politician|lawyer|player|singer|artist|company|band|national)",
        sentence,
    )
    return match.group(1) if match else ""


def targeted_raw_lookup(subject: str, predicate: str, docs: list[str], doc_ids: list[str], *,
                        use_identity: bool = True) -> tuple[list[VerifiedEdge], int]:
    """Return high-precision source spans for one unknown relation.

    The lookup is query-bound: a sentence must be tied to the requested subject
    through its title or an explicit subject mention.  Entity co-occurrence
    without a relation cue is never accepted.
    """
    predicate = canonical_predicate(predicate)
    output, scanned, seen = [], 0, set()
    for index, doc in enumerate(docs):
        title, _, body = doc.partition("\n")
        did = doc_ids[index] if index < len(doc_ids) else f"doc-{index}"
        title_match = _same_entity(title, subject, use_identity)
        for sentence in _sentences(body or doc):
            if not (title_match or norm(subject) in norm(sentence)):
                continue
            scanned += 1
            values = []
            if predicate == "country":
                value = _lead_country(sentence)
                if value:
                    values.append(value)
            for pattern in RELATION_PATTERNS.get(predicate, ()):
                values.extend(match.group(1) for match in re.finditer(pattern, sentence, re.I))
            # Frozen update documents use an explicit, auditable relation-note form.
            semi = re.search(r"([^;—]+)\s*[;—]\s*([a-z_ ]+)\s*[;—]\s*([^.;]+)", sentence, re.I)
            if semi and canonical_predicate(semi.group(2)) == predicate and _same_entity(semi.group(1), subject, use_identity):
                values.append(semi.group(3))
            possessive = re.search(r"(.+?)(?:'s|’s)\s+([a-z_ ]+?)\s+(?:was|is)\s+([^.;]+)", sentence, re.I)
            if possessive and canonical_predicate(possessive.group(2)) == predicate and _same_entity(possessive.group(1), subject, use_identity):
                values.append(possessive.group(3))
            for value in values:
                obj = _clean_object(value)
                key = (norm(subject), predicate, norm(obj), did)
                if obj and key not in seen:
                    seen.add(key)
                    temporal_scope = "" if predicate in {"date_of_birth", "date_of_death"} else _scope(sentence)
                    output.append(VerifiedEdge(subject, predicate, obj, "SUPPORTED", did, title,
                                               sentence[:700], "targeted_raw_text", temporal_scope=temporal_scope))
    return output, scanned


def _compatible_scope(left: VerifiedEdge, right: VerifiedEdge) -> bool:
    return not (left.temporal_scope and right.temporal_scope and left.temporal_scope != right.temporal_scope)


def _answer_match(answer: str, obj: str, question: str) -> bool:
    return equivalent(answer, obj, question) or (
        bool(norm(answer)) and bool(norm(obj)) and
        ((len(norm(answer).split()) <= 6 and norm(answer) in norm(obj)) or
         (len(norm(obj).split()) <= 6 and norm(obj) in norm(answer)))
    )


def _first_edge(candidate: dict, docs: list[str], doc_ids: list[str], claims: list[EvidenceClaim],
                *, use_identity: bool, use_source: bool) -> VerifiedEdge | None:
    anchor, bridge = str(candidate.get("anchor", "")), str(candidate.get("bridge", ""))
    predicate = canonical_predicate(candidate.get("first_hop_predicate") or
                                    (candidate.get("path_relations") or [""])[0])
    did, span = str(candidate.get("source_doc_id", "")), str(candidate.get("source_span", ""))
    if span and (not use_source or did in doc_ids):
        return VerifiedEdge(anchor, predicate, bridge, "SUPPORTED", did, "", span,
                            str(candidate.get("extraction_method", "dependency_reconstruction")), temporal_scope=_scope(span))
    for claim in claims:
        if canonical_predicate(claim.predicate) != predicate:
            continue
        if _same_entity(claim.subject, anchor, use_identity) and _same_entity(claim.object, bridge, use_identity):
            if not use_source or claim.source_doc_id in doc_ids:
                return _claim_edge(claim)
    return None


def _terminal_claims(candidate: dict, claims: list[EvidenceClaim], *, use_identity: bool,
                     openie_only: bool) -> list[VerifiedEdge]:
    bridge = str(candidate.get("bridge", ""))
    predicate = canonical_predicate(candidate.get("target_predicate", ""))
    rows = []
    for claim in claims:
        if openie_only and claim.extraction_method != "retrieved_openie":
            continue
        if canonical_predicate(claim.predicate) != predicate:
            continue
        if _same_entity(claim.subject, bridge, use_identity) or _same_entity(claim.source_title, bridge, use_identity):
            rows.append(_claim_edge(claim))
    return rows


def verify(question: str, trace: dict, answer: str, dependency: dict | None = None, *,
           raw_text_check: bool = True, extraction_uncertainty: bool = True,
           selective: bool = True, use_identity: bool = True, use_source: bool = True,
           random_order: bool = False) -> VerificationResult:
    started = time.process_time_ns()
    dependency = dependency or reconstruct(question, trace)
    candidates = list(dependency.get("candidates") or ([] if not dependency.get("selected") else [dependency["selected"]]))
    selected = dependency.get("selected")
    if selected and (not candidates or candidates[0] != selected):
        candidates.insert(0, selected)
    if random_order:
        candidates.sort(key=lambda item: hashlib.sha256((question + repr(item)).encode()).hexdigest())
    docs, ids = list(trace.get("docs", []))[:5], list(trace.get("doc_ids", []))[:5]
    claims = extract_claims(question, {**trace, "docs": docs, "doc_ids": ids})
    if not candidates or not dependency.get("accepted"):
        return VerificationResult(
            "INSUFFICIENT", None, [], [], [{"reason": "DEPENDENCY_UNRESOLVED"}], [], [], 0, 0,
            (time.process_time_ns() - started) / 1e6, "Typed query dependency reconstruction abstained.",
            dependency_accepted=False, diagnostics={"claim_count": len(claims)},
        )

    checked, span_count, recovered = 0, 0, False
    path_rows, bound, unbound = [], [], []
    # Selective mode starts with the highest-ranked dependency.  All-edge mode
    # verifies every candidate before deciding, allowing a direct cost ablation.
    work = candidates[:1] if selective else candidates[:10]
    candidate_results = []
    for candidate in work:
        first = _first_edge(candidate, docs, ids, claims, use_identity=use_identity, use_source=use_source)
        terminal = _terminal_claims(candidate, claims, use_identity=use_identity, openie_only=raw_text_check)
        checked += 1
        if raw_text_check and not terminal:
            raw, scanned = targeted_raw_lookup(str(candidate.get("bridge", "")),
                                               str(candidate.get("target_predicate", "")), docs, ids,
                                               use_identity=use_identity)
            checked += 1; span_count += scanned
            terminal.extend(raw); recovered = recovered or bool(raw)
        elif not raw_text_check:
            terminal = _terminal_claims(candidate, claims, use_identity=use_identity, openie_only=True)
        row = {"candidate": candidate, "first": first, "terminal": terminal}
        candidate_results.append(row)
        path_rows.append({
            "anchor": candidate.get("anchor", ""), "first_hop_predicate": candidate.get("first_hop_predicate", ""),
            "bridge": candidate.get("bridge", ""), "target_predicate": candidate.get("target_predicate", ""),
            "relation_direction": candidate.get("relation_direction", "SUBJECT_TO_OBJECT"),
        })
        if first:
            bound.append(asdict(first))
        else:
            unbound.append({"edge": "FIRST", "candidate": path_rows[-1], "state": "UNKNOWN"})
        bound.extend(asdict(edge) for edge in terminal)
        if not terminal:
            unbound.append({"edge": "TERMINAL", "candidate": path_rows[-1], "state": "UNKNOWN"})

    # Boolean comparisons require at least two independently bound branches.
    bool_answer = boolean_value(answer)
    if bool_answer is not None:
        branch_edges = [row["terminal"][0] for row in candidate_results if row["first"] and row["terminal"]]
        if len(branch_edges) >= 2:
            expected = _answer_match(branch_edges[0].object, branch_edges[1].object, question)
            status = "SUPPORTED" if expected == bool_answer else "CONTRADICTED"
            certificate = [asdict(edge) for edge in branch_edges[:2]]
            risk = status == "CONTRADICTED"
            return VerificationResult(status, risk, path_rows, bound, unbound, [], certificate,
                                      checked, span_count, (time.process_time_ns() - started) / 1e6,
                                      "Two source-bound comparison branches determine the Boolean proposition.",
                                      conflict_edge=str(candidate_results[0]["candidate"].get("target_predicate", "")) if risk else "",
                                      dependency_accepted=True, extraction_miss_recovered=recovered,
                                      diagnostics={"boolean_expected": expected, "claim_count": len(claims)})

    # Any fully bound dependency can support, contradict, or conflict with the answer.
    complete = [row for row in candidate_results if row["first"] and row["terminal"]]
    all_terminal = [edge for row in complete for edge in row["terminal"]]
    answer_edges = [edge for edge in all_terminal if _answer_match(answer, edge.object, question)]
    predicate = canonical_predicate(str(candidate_results[0]["candidate"].get("target_predicate", "")))
    conflicts = []
    if predicate not in MULTIVALUE_CANONICAL:
        for index, left in enumerate(all_terminal):
            for right in all_terminal[index + 1:]:
                if _answer_match(left.object, right.object, question) or not _compatible_scope(left, right):
                    continue
                conflicts.extend([left, right])
    # De-duplicate certificate edges without losing source spans.
    unique_conflicts = []
    seen = set()
    for edge in conflicts:
        key = (norm(edge.subject), edge.predicate, norm(edge.object), edge.source_doc_id)
        if key not in seen:
            seen.add(key); unique_conflicts.append(edge)
    if answer_edges and unique_conflicts:
        status, risk = "CONFLICTED", True
        certificate = [answer_edges[0], *[edge for edge in unique_conflicts if not _answer_match(answer, edge.object, question)][:1]]
        explanation = "Answer is supported, but an incompatible same-scope object has an independent source span."
    elif answer_edges:
        status, risk, certificate = "SUPPORTED", False, [answer_edges[0]]
        explanation = "Answer binds to a complete query-conditioned, source-visible dependency path."
    elif complete and predicate in SINGLE_VALUE_CANONICAL:
        status, risk, certificate = "CONTRADICTED", True, [complete[0]["first"], complete[0]["terminal"][0]]
        explanation = "A complete source-bound path supports an incompatible object for a single-valued query relation."
    elif not extraction_uncertainty and any(row["first"] for row in candidate_results):
        status, risk, certificate = "CONTRADICTED", True, []
        explanation = "Ablation: extraction absence is incorrectly treated as contradiction."
    else:
        status, risk, certificate = "INSUFFICIENT", None, []
        explanation = "No complete proof or explicit contradiction is observable; open-world semantics require abstention."
    return VerificationResult(
        status, risk, path_rows, bound, unbound, [asdict(edge) for edge in unique_conflicts],
        [asdict(edge) for edge in certificate if edge], checked, span_count,
        (time.process_time_ns() - started) / 1e6, explanation,
        conflict_edge=predicate if status in {"CONFLICTED", "CONTRADICTED"} else "",
        dependency_accepted=True, extraction_miss_recovered=recovered,
        diagnostics={"claim_count": len(claims), "candidate_count": len(candidates),
                     "verified_candidate_count": len(work), "terminal_claim_count": len(all_terminal)},
    )

