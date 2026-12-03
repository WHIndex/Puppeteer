"""Gold-blind evidence-aware identity binding for adjacent dependency edges."""
from __future__ import annotations

import re
import unicodedata
from dataclasses import asdict, dataclass
from difflib import SequenceMatcher

ROLE_PREFIXES = {"actor", "actress", "author", "composer", "director", "filmmaker",
                 "founder", "performer", "producer", "singer", "writer"}
ARTICLES = {"a", "an", "the"}
CONNECTORS = {"of", "de", "da", "del", "di", "du", "la", "le", "van", "von"}
GENERIC_IDENTITIES = {"king", "queen", "prince", "princess", "the king", "the queen"}
PRIMITIVE_OBJECT_PREDICATES = {"date_of_birth", "date_of_death", "publication_date", "inception",
                               "place_of_birth", "place_of_death", "place_of_burial", "country"}


@dataclass(frozen=True)
class IdentityBinding:
    left: str
    right: str
    normalized_left: str
    normalized_right: str
    decision: str
    confidence: float
    rule: str
    alias_evidence: str = ""
    conflict_evidence: str = ""

    def json(self) -> dict:
        return asdict(self)


def normalize(value: str) -> str:
    value = unicodedata.normalize("NFKD", str(value)).encode("ascii", "ignore").decode().lower()
    value = re.sub(r"\([^)]*\)", " ", value)
    return " ".join(re.findall(r"[a-z0-9]+", value))


def tokens(value: str) -> list[str]:
    result = normalize(value).split()
    while result and result[0] in ARTICLES | ROLE_PREFIXES:
        result.pop(0)
    return result


def core_tokens(value: str) -> list[str]:
    return [token for token in tokens(value) if token not in ARTICLES | CONNECTORS | ROLE_PREFIXES]


def numeric_markers(value: str) -> set[str]:
    return set(re.findall(r"\b(?:[ivxlcdm]+|\d+(?:st|nd|rd|th)?)\b", normalize(value)))


def _source_titles(edge: dict | None) -> list[str]:
    if not edge:
        return []
    return [str(edge.get(key, "")) for key in ("source_title", "evidence_title", "title") if edge.get(key)]


def _alias_title(left: str, right: str, left_edge: dict | None, right_edge: dict | None) -> str:
    lt, rt = set(core_tokens(left)), set(core_tokens(right))
    if not lt or not rt:
        return ""
    # The next document title is a canonical identity for the prior edge's
    # object even when a body extractor expands/corrupts the subject surface.
    for title in _source_titles(right_edge):
        if normalize(title) == normalize(left):
            return title
        title_core = set(core_tokens(title))
        if normalize(title) == normalize(right) and title_core and title_core.issubset(lt):
            left_words = set(normalize(left).split())
            verbose_extraction = len(lt) >= 5 or bool(left_words & ROLE_PREFIXES)
            if len(title_core) >= 2 or verbose_extraction:
                return title
    for title in _source_titles(left_edge):
        if normalize(title) == normalize(right):
            return title
    for title in _source_titles(left_edge) + _source_titles(right_edge):
        tt = set(core_tokens(title))
        if len(lt & tt) >= min(2, len(lt)) and len(rt & tt) >= min(2, len(rt)):
            return title
    return ""


def bind_entities(left: str, right: str, left_edge: dict | None = None,
                  right_edge: dict | None = None) -> IdentityBinding:
    nl, nr = normalize(left), normalize(right)
    lc, rc = core_tokens(left), core_tokens(right)
    if not nl or not nr:
        return IdentityBinding(left, right, nl, nr, "UNCERTAIN", 0.0, "EMPTY_SURFACE")
    predicate = str((left_edge or {}).get("predicate", ""))
    if predicate in PRIMITIVE_OBJECT_PREDICATES:
        return IdentityBinding(left, right, nl, nr, "CONFLICT", .99,
                               "PRIMITIVE_OBJECT_USED_AS_ENTITY", conflict_evidence=predicate)
    if left_edge and right_edge:
        ls = tuple(normalize(str(left_edge.get(k, ""))) for k in ("subject", "predicate", "object"))
        rs = tuple(normalize(str(right_edge.get(k, ""))) for k in ("subject", "predicate", "object"))
        if ls == rs:
            return IdentityBinding(left, right, nl, nr, "CONFLICT", 1.0,
                                   "DUPLICATED_RELATION_NOT_CHAIN", conflict_evidence="|".join(ls))
    if nl == nr:
        return IdentityBinding(left, right, nl, nr, "MATCH", 1.0, "NORMALIZED_EXACT")
    lm, rm = numeric_markers(left), numeric_markers(right)
    if lm and rm and lm != rm:
        return IdentityBinding(left, right, nl, nr, "CONFLICT", .99,
                               "CONFLICTING_ORDINAL_OR_NUMERIC_IDENTITY",
                               conflict_evidence=f"{sorted(lm)}!={sorted(rm)}")
    title = _alias_title(left, right, left_edge, right_edge)
    if title:
        return IdentityBinding(left, right, nl, nr, "MATCH", .96,
                               "SHARED_SOURCE_TITLE_ALIAS", alias_evidence=title)
    small, large = (lc, rc) if len(lc) <= len(rc) else (rc, lc)
    if len(small) >= 2 and set(small).issubset(set(large)):
        return IdentityBinding(left, right, nl, nr, "MATCH", .94, "MULTITOKEN_ALIAS_SUBSET")
    if nl in nr or nr in nl:
        if min(len(lc), len(rc)) >= 2:
            return IdentityBinding(left, right, nl, nr, "MATCH", .90, "NORMALIZED_PHRASE_CONTAINMENT")
    if nl in GENERIC_IDENTITIES or nr in GENERIC_IDENTITIES or not lc or not rc:
        return IdentityBinding(left, right, nl, nr, "CONFLICT", .90,
                               "GENERIC_IDENTITY_WITHOUT_ALIAS_SUPPORT")
    overlap = set(lc) & set(rc); union = set(lc) | set(rc)
    sequence = SequenceMatcher(None, " ".join(lc), " ".join(rc)).ratio()
    if len(overlap) >= 2 and sequence >= .90:
        return IdentityBinding(left, right, nl, nr, "MATCH", .86,
                               "HIGH_NAME_SIMILARITY_WITH_TOKEN_SUPPORT")
    if len(overlap) == 1 and min(len(lc), len(rc)) == 1:
        one = next(iter(overlap)); longer = lc if len(lc) > len(rc) else rc
        if longer and one == longer[0]:
            return IdentityBinding(left, right, nl, nr, "UNCERTAIN", max(.55, sequence),
                                   "GIVEN_NAME_EXPANSION_WITHOUT_ALIAS_EVIDENCE")
    if not overlap or (len(overlap) == 1 and max(len(lc), len(rc)) >= 3):
        confidence = max(.75, 1 - len(overlap) / max(1, len(union)))
        return IdentityBinding(left, right, nl, nr, "CONFLICT", confidence,
                               "DISJOINT_OR_SURNAME_ONLY_IDENTITY",
                               conflict_evidence=f"overlap={sorted(overlap)}")
    return IdentityBinding(left, right, nl, nr, "UNCERTAIN", max(.45, sequence),
                           "PARTIAL_NAME_OVERLAP_NEEDS_DISAMBIGUATION",
                           conflict_evidence=f"overlap={sorted(overlap)}")


def evaluate_edge_direction(edge: dict) -> dict:
    """Conservatively detect explicit inverse kinship prose.

    The canonical graph uses ``person --father--> person's father``.  A source
    phrase saying that the subject/title is the *father of the object* proves
    the reverse direction and must not be accepted as support for that edge.
    """
    predicate = str(edge.get("predicate", ""))
    if predicate not in {"father", "mother"}:
        return {"valid": True, "decision": "MATCH", "rule": "NO_DIRECTIONAL_CONTRADICTION"}
    span = normalize(edge.get("original_span", "")); obj = set(core_tokens(edge.get("object", "")))
    subject = edge.get("subject", ""); title = edge.get("source_title", "")
    subject_is_title = bind_entities(subject, title).decision == "MATCH" if title else False
    if title and re.match(r"^(?:he|she)\b", span):
        subject_is_title = True
    marker = f"{predicate} of "
    if subject_is_title and marker in span:
        tail = span.split(marker, 1)[1]
        tail_tokens = set(core_tokens(tail))
        if obj and len(obj & tail_tokens) >= min(2, len(obj)):
            return {"valid": False, "decision": "CONFLICT", "rule": "EXPLICIT_INVERSE_KINSHIP_DIRECTION",
                    "evidence": edge.get("original_span", "")}
    return {"valid": True, "decision": "MATCH", "rule": "NO_DIRECTIONAL_CONTRADICTION"}


def evaluate_plan_continuity(plan: dict, trace: dict | None = None) -> dict:
    """Return stable selector schema; trace is reserved for future alias IDs."""
    pairs = []
    operator = (plan.get("operation") or {}).get("operator")
    parallel_attributes = operator in {"ARGMAX_DURATION", "ARGMAX_COUNT"}
    for branch_index, branch in enumerate(plan.get("branches", [])):
        edges = branch.get("edges", [])
        if parallel_attributes:
            continue
        for index in range(len(edges) - 1):
            left, right = edges[index], edges[index + 1]
            binding = bind_entities(left.get("object", ""), right.get("subject", ""), left, right)
            pairs.append({"branch_index": branch_index, "transition_index": index, **binding.json()})
    direction_checks = [evaluate_edge_direction(edge) for branch in plan.get("branches", [])
                        for edge in branch.get("edges", [])]
    direction_conflicts = [row for row in direction_checks if not row["valid"]]
    conflicts = [row for row in pairs if row["decision"] == "CONFLICT"]
    uncertain = [row for row in pairs if row["decision"] == "UNCERTAIN"]
    decision = "CONFLICT" if conflicts or direction_conflicts else "UNCERTAIN" if uncertain else "MATCH"
    score = min((1.0 if row["decision"] == "MATCH" else .5 if row["decision"] == "UNCERTAIN" else 0.0
                 for row in pairs), default=1.0)
    if direction_conflicts:
        score = 0.0
    return {"valid": not conflicts and not direction_conflicts, "score": score, "decision": decision,
            "edge_pairs": pairs, "conflicts": conflicts, "uncertain": uncertain,
            "direction_checks": direction_checks, "direction_conflicts": direction_conflicts}


# Backward-friendly alias used by diagnostic notebooks.
check_plan_continuity = evaluate_plan_continuity
