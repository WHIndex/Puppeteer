"""V5.1 candidate reranking using high-confidence contract violations.

No new candidates, model fit, QID, answer label, or confidence-based abstention.
The frozen learned score is retained.  A fixed cost of four logit units applies
to each independently checkable contradiction.  Source uncertainty is separate
from contradiction; titles do not silently erase disambiguating qualifiers.
"""
from __future__ import annotations
import copy
import re
import unicodedata

from experiments.dccer_evidence_dependency_recovery_v4.query_conditioned_evidence_recovery import infer_terminal_relation
from experiments.dccer_structural_plan_selection_v5.structural_plan_selector_v5 import select

VERSION = "v5.2-contract-refinement-20261128"
POLICIES = {
    "IDENTITY": ("identity",),
    "QUERY_SLOT": ("slot",),
    "LOCAL_SOURCE": ("source",),
    "IDENTITY_SLOT": ("identity", "slot"),
    "ALL_CONTRACTS": ("identity", "slot", "source"),
}


def norm(value):
    value = unicodedata.normalize("NFKD", str(value)).encode("ascii", "ignore").decode().lower()
    return " ".join(re.findall(r"[a-z0-9]+", value))


def qualifier_conflict(left, right):
    """Explicit coexisting disambiguators cannot be removed during binding."""
    a = re.findall(r"\(([^)]*)(?:\)|$)", str(left))
    b = re.findall(r"\(([^)]*)(?:\)|$)", str(right))
    if a and b and norm(a[-1]) != norm(b[-1]):
        # A lifespan and an occupation are compatible facets, not two values
        # for the same discriminator slot.
        dates_a = bool(re.fullmatch(r"[\d\s?–—-]+", a[-1]))
        dates_b = bool(re.fullmatch(r"[\d\s?–—-]+", b[-1]))
        if dates_a == dates_b:
            return True
    # Ordinal noble titles and years distinguish entities even without brackets.
    a = set(re.findall(r"\b\d+(?:st|nd|rd|th)\b", norm(left)))
    b = set(re.findall(r"\b\d+(?:st|nd|rd|th)\b", norm(right)))
    return bool(a and b and a != b)


def skeleton(question, plan):
    value = str(question)
    anchors = sorted({x.get("surface", "") for x in plan.get("anchors", []) if x.get("surface")}, key=len, reverse=True)
    for anchor in anchors:
        value = re.sub(re.escape(anchor), "QUERY_ENTITY", value, flags=re.I)
    return value


def _location_contradiction(edge):
    predicate = edge.get("predicate")
    if predicate not in {"place_of_birth", "place_of_death", "place_of_burial"}:
        return False
    span, obj = norm(edge.get("original_span", "")), norm(edge.get("object", ""))
    if not obj:
        return False
    index = span.find(obj)
    if index < 0:
        return False
    before = span[:index]
    cue = {"place_of_birth": "born|birth", "place_of_death": "died|death", "place_of_burial": "buried|interred|burial"}[predicate]
    events = list(re.finditer(r"\b(born|birth|died|death|buried|interred|burial|raised|moved|worked|performed|studied)\b", before))
    if events and not re.fullmatch(cue, events[-1].group()):
        return True
    if re.match(r"(?:the |a |an )?(?:history|world|field|course|process|presence|absence)\b", obj):
        return True
    return False


def _country_contradiction(edge):
    if edge.get("predicate") != "country":
        return False
    span, obj = str(edge.get("original_span", "")), str(edge.get("object", ""))
    if not obj:
        return False
    for match in re.finditer(r"(?<!\w)" + re.escape(obj) + r"(?!\w)", span, re.I):
        before, after = span[:match.start()], span[match.end():]
        # A language, administrative subregion or named award is not nationality.
        if re.match(r"\s+(?:Columbia|Province|Council|Language|teacher|language|literature|box office)\b", after):
            return True
        if re.match(r"\s+Academy\b", after) and (re.match(r"\s+Academy\s+of\b", after) or re.search(r"\b(?:from|by|of)\s+(?:the\s+)?$", before,re.I)):
            return True
        if re.search(r"\b(?:BA|degree|course|studied|study)\s+(?:in\s+)?$", before, re.I):
            return True
        if re.search(r"\bSouth\s+$", before, re.I) and obj.lower() == "american":
            return True
    return False


def audit_contracts(question, trace, plan):
    issues = {"identity": [], "slot": [], "source": []}
    anchors = {norm(x.get("surface", "")): x for x in plan.get("anchors", [])}
    for bi, branch in enumerate(plan.get("branches", [])):
        edges = branch.get("edges", [])
        if not edges:
            continue
        anchor = branch.get("anchor", "")
        first = edges[0]
        actual_source_in_query = norm(first.get("source_title", "")) in norm(question)
        # A stale planner anchor can be wrong even though the actual first
        # relation refers exactly to the explicit query entity.  Do not replace
        # that evidence with a worse path merely to agree with stale metadata.
        if not actual_source_in_query and (qualifier_conflict(anchor, first.get("subject", "")) or qualifier_conflict(anchor, first.get("source_title", ""))):
            issues["identity"].append({"branch": bi, "reason": "EXPLICIT_ANCHOR_DISAMBIGUATOR_CONFLICT"})
        else:
            known = anchors.get(norm(anchor), {})
            # Exact full-title anchors carry a provenance identity.  A shorter
            # overlapping entity name does not inherit that identity.
            source = first.get("source_title", "")
            if known.get("full_exact") and known.get("document_id") != first.get("document_id"):
                na, ns = norm(anchor), norm(source)
                if ns and ns != na and set(ns.split()) < set(na.split()):
                    issues["identity"].append({"branch": bi, "reason": "TRUNCATED_ANCHOR_REFERENT"})
        if plan.get("operation", {}).get("operator") not in {"ARGMAX_DURATION", "ARGMAX_COUNT"}:
            for ei, (left, right) in enumerate(zip(edges, edges[1:])):
                if qualifier_conflict(left.get("object", ""), right.get("subject", "")):
                    issues["identity"].append({"branch": bi, "edge": ei, "reason": "EXPLICIT_BRIDGE_DISAMBIGUATOR_CONFLICT"})
        for ei, edge in enumerate(edges):
            if _location_contradiction(edge):
                issues["source"].append({"branch": bi, "edge": ei, "reason": "LOCATION_EVENT_BINDING_CONTRADICTION"})
            if _country_contradiction(edge):
                issues["source"].append({"branch": bi, "edge": ei, "reason": "COUNTRY_OCCURRENCE_HAS_OTHER_ROLE"})
    if plan.get("operation", {}).get("kind") == "SINGLE_CHAIN":
        terminal = infer_terminal_relation(skeleton(question, plan))
        if terminal:
            observed = [b["edges"][-1].get("predicate") for b in plan.get("branches", []) if b.get("edges")]
            if observed and any(x != terminal for x in observed):
                issues["slot"].append({"reason": "MASKED_QUERY_TERMINAL_MISMATCH", "expected": terminal, "observed": observed})
    return issues


def refine(question, trace, planner, decision, model=None, v2=None, policy="ALL_CONTRACTS"):
    """Return a new selection decision; input candidates/decisions are immutable."""
    plans = planner.get("candidate_plans", [])[:int(planner.get("candidate_limit", 40))]
    if not plans:
        return {**decision, "version": VERSION, "refinement_policy": policy}
    if len(decision.get("candidate_scores", [])) != len(plans):
        if model is None:
            raise ValueError("frozen candidate scores or model required")
        decision = select(question, trace, planner, model, v2)
    audits = [audit_contracts(question, trace, p) for p in plans]
    original = decision["candidate_scores"]
    scores = [float(s) - 4.0 * sum(len(a[k]) for k in POLICIES[policy]) for s, a in zip(original, audits)]
    idx = max(range(len(plans)), key=lambda i: (scores[i], -i))
    return {"selected": plans[idx], "selected_rank": idx + 1, "score": scores[idx],
            "candidate_scores": scores, "frozen_v5_candidate_scores": original,
            "contract_audits": audits, "version": VERSION, "refinement_policy": policy,
            "runtime_gold_access": False, "model_retrained": False,
            "candidate_expansion": False, "abstention_threshold": None}
