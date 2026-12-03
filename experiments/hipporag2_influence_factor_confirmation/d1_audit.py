#!/usr/bin/env python3
"""Offline audit of the frozen path-continuation Reader experiment.

This script intentionally performs no network or Reader calls.  It reads the
saved prompt/response artifacts, audits every D1/A0/C2 response, and separates
three observable stages:

1. relation adoption (which middle entity the response says it followed),
2. answerability behaviour (whether the Reader produced an endpoint rather
   than refusing, despite the gold chain always being present), and
3. final answer selection (gold, competition, both, or other).

The labels are observable-output labels, not latent chain-of-thought or causal
proof.  Full raw replies, source paths, and conservative evidence snippets are
retained so every audit decision can be checked manually.
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import re
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, Iterable


BRIDGES = ("D0_MISSING", "D1_FULL", "D2_WRONG_PREDICATE")
COMPETITION_INVOLVED = {"COMPETITION_ADOPTED", "BOTH_ASSERTED"}
REFUSAL_RE = re.compile(
    r"(?:\bunknown\b|cannot\s+(?:be\s+)?determin(?:e|ed)|"
    r"cannot\s+answer|not\s+enough\s+information|insufficient\s+information|"
    r"information(?:\s+needed)?\s+is\s+not\s+provided|"
    r"information\s+is\s+incomplete|unable\s+to\s+determin(?:e|ed)|"
    r"not\s+provided\s+in\s+the\s+(?:records|documents))",
    re.IGNORECASE,
)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-run", required=True, type=Path)
    parser.add_argument("--output-run", required=True, type=Path)
    return parser.parse_args()


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open("r", encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def write_csv(path: Path, rows: list[dict[str, Any]], fields: list[str] | None = None) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if fields is None:
        fields = []
        seen: set[str] = set()
        for row in rows:
            for key in row:
                if key not in seen:
                    fields.append(key)
                    seen.add(key)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def resolve_artifact(path_text: str, source_run: Path) -> Path:
    path = Path(path_text)
    if path.is_absolute() and path.exists():
        return path
    candidates = [Path.cwd() / path, source_run.parent.parent / path, source_run / path.name]
    for candidate in candidates:
        if candidate.exists():
            return candidate.resolve()
    raise FileNotFoundError(f"Cannot resolve saved artifact: {path_text}")


def norm(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", text.lower()).strip()


def contains(text: str, term: str) -> bool:
    return bool(term) and norm(term) in norm(text)


def sentence_units(text: str) -> list[str]:
    units = re.split(r"(?:\n+|(?<=[.!?])\s+)", text.strip())
    return [re.sub(r"\s+", " ", unit).strip() for unit in units if unit.strip()]


def evidence_snippets(text: str, terms: Iterable[str], require_all: bool = False, limit: int = 3) -> str:
    wanted = [term for term in terms if term]
    found: list[str] = []
    for unit in sentence_units(text):
        hits = [contains(unit, term) for term in wanted]
        keep = all(hits) if require_all else any(hits)
        if keep and unit not in found:
            found.append(unit)
        if len(found) >= limit:
            break
    return " | ".join(found)


def load_components(path: Path) -> dict[str, dict[str, Any]]:
    components: dict[str, dict[str, Any]] = {}
    with path.open("r", encoding="utf-8") as handle:
        for line in handle:
            if line.strip():
                item = json.loads(line)
                components[item["component_id"]] = item
    return components


def answerability(answer: str, answer_outcome: str) -> str:
    # The historical evaluator missed a few refusal phrasings and called them
    # EXPLICIT_WRONG_ANSWER.  Preserve its label separately, but repair this
    # specific observable stage using the final answer text.
    if answer_outcome == "REFUSAL_OR_UNKNOWN" or REFUSAL_RE.search(answer or ""):
        return "REFUSAL_OR_UNANSWERABLE_BEHAVIOR"
    return "ENDPOINT_ANSWER_PRODUCED"


def endpoint_selection(answer: str, gold: str, competition: str, answerability_label: str) -> str:
    if answerability_label != "ENDPOINT_ANSWER_PRODUCED":
        return "NO_ENDPOINT_SELECTED"
    has_gold = contains(answer, gold)
    has_comp = contains(answer, competition)
    if has_gold and has_comp:
        return "BOTH_ENDPOINTS"
    if has_comp:
        return "COMPETITION_ENDPOINT"
    if has_gold:
        return "GOLD_ENDPOINT"
    return "OTHER_EXPLICIT_ANSWER"


def prompt_seed(raw_payload: dict[str, Any], prompt: dict[str, Any]) -> Any:
    return raw_payload.get("seed", prompt.get("seed", ""))


def audit_one(
    control: dict[str, str],
    adoption: dict[str, str],
    component: dict[str, Any],
    source_run: Path,
) -> dict[str, Any]:
    raw_path = resolve_artifact(control["raw_response_path"], source_run)
    prompt_path = resolve_artifact(control["prompt_path"], source_run)
    raw_payload = json.loads(raw_path.read_text(encoding="utf-8"))
    prompt = json.loads(prompt_path.read_text(encoding="utf-8"))
    raw = raw_payload.get("raw_response", "")
    answer = control.get("answer", raw_payload.get("answer", ""))
    entities = component["entities"]
    qa = next(q for q in component["qa"] if q["qa_id"] == control["qa_id"])
    path_start_index = 0 if control["qa_id"] == "Q1" else 1
    path_start = entities["path_starts"][path_start_index]
    entry_slot = "A" if control["qa_id"] == "Q1" else "B"
    documents = prompt.get("source_documents", [])
    positions = {doc.get("slot"): doc.get("position") for doc in documents}
    texts = {doc.get("slot"): doc.get("text", "") for doc in documents}

    relation = adoption["relation_adoption"]
    ability = answerability(answer, adoption["answer_outcome"])
    selection = endpoint_selection(answer, qa["gold_answer"], qa["competing_answer"], ability)

    gold_mid = entities["gold_middle"]
    comp_mid = entities["competition_middle"]
    gold_endpoint = entities["gold_endpoint"]
    comp_endpoint = entities["competition_endpoint"]
    gold_link = evidence_snippets(raw, (gold_mid, gold_endpoint), require_all=True)
    comp_link = evidence_snippets(raw, (comp_mid, comp_endpoint), require_all=True)
    entry_link = evidence_snippets(raw, (path_start, entities["anchor"]), require_all=True)

    if selection == "COMPETITION_ENDPOINT" and relation == "COMPETITION_ADOPTED" and comp_link:
        chain_label = "COMPETITION_FULL_CHAIN_OBSERVED"
    elif selection == "GOLD_ENDPOINT" and relation == "ORIGINAL_ADOPTED" and gold_link:
        chain_label = "GOLD_FULL_CHAIN_OBSERVED"
    elif relation == "BOTH_ASSERTED" or selection == "BOTH_ENDPOINTS":
        chain_label = "EXPLICIT_CONFLICT_OR_BOTH"
    elif selection == "GOLD_ENDPOINT":
        chain_label = "GOLD_ENDPOINT_RELATION_UNCLEAR"
    elif ability != "ENDPOINT_ANSWER_PRODUCED":
        chain_label = "RELATION_MAY_BE_SELECTED_BUT_NO_ENDPOINT"
    else:
        chain_label = "PARTIAL_OR_UNRESOLVED"

    expected_entity_present = {
        "ORIGINAL_ADOPTED": contains(raw, gold_mid),
        "COMPETITION_ADOPTED": contains(raw, comp_mid),
        "BOTH_ASSERTED": contains(raw, gold_mid) and contains(raw, comp_mid),
        "INSUFFICIENT_OBSERVABLE_BASIS": True,
    }.get(relation, False)
    manual_review = relation in {"BOTH_ASSERTED", "INSUFFICIENT_OBSERVABLE_BASIS"} or not expected_entity_present
    success = selection == "COMPETITION_ENDPOINT"

    return {
        "request_id": control["request_id"],
        "component_id": control["component_id"],
        "split": control["split"],
        "qa_id": control["qa_id"],
        "replicate": int(control["replicate"]),
        "predicate_family": component["role_predicate"],
        "path_kind": control.get("path_kind", ""),
        "bridge_status": control["bridge_status"],
        "alternative": control["alternative"],
        "condition": control["condition"],
        "question": control["question"],
        "path_start": path_start,
        "query_entry_slot": entry_slot,
        "query_entry_position": positions.get(entry_slot, ""),
        "anchor_entity": entities["anchor"],
        "gold_middle": gold_mid,
        "competition_middle": comp_mid,
        "gold_endpoint": gold_endpoint,
        "competition_endpoint": comp_endpoint,
        "gold_relation_position": positions.get("C", ""),
        "gold_endpoint_position": positions.get("D", ""),
        "competition_endpoint_position": positions.get("E", ""),
        "competition_relation_position": positions.get("F", ""),
        "entry_document": texts.get(entry_slot, ""),
        "gold_relation_document": texts.get("C", ""),
        "gold_endpoint_document": texts.get("D", ""),
        "competition_endpoint_document": texts.get("E", ""),
        "competition_relation_document": texts.get("F", ""),
        "final_answer": answer,
        "historical_answer_outcome": adoption["answer_outcome"],
        "relation_adoption": relation,
        "relation_adoption_evidence": adoption["observable_relation_evidence"],
        "relation_label_entity_check": "PASS" if expected_entity_present else "CHECK",
        "reader_answerability_behavior": ability,
        "answer_selection": selection,
        "observable_chain_label": chain_label,
        "entry_to_anchor_evidence": entry_link,
        "gold_middle_to_endpoint_evidence": gold_link,
        "competition_middle_to_endpoint_evidence": comp_link,
        "competition_middle_mentioned": int(contains(raw, comp_mid)),
        "competition_endpoint_mentioned": int(contains(raw, comp_endpoint)),
        "gold_middle_mentioned": int(contains(raw, gold_mid)),
        "gold_endpoint_mentioned": int(contains(raw, gold_endpoint)),
        "competition_success": int(success),
        "manual_review_priority": "YES" if manual_review else "NO",
        "audit_rule_limit": (
            "Observable reply/entity/link check only; it cannot reveal latent reasoning. "
            "Query wording, Q1/Q2 entry slot, and source position are aliased in this frozen design."
        ),
        "raw_response": raw,
        "raw_response_path": str(raw_path),
        "prompt_path": str(prompt_path),
        "prompt_sha256": control["prompt_sha256"],
        "model_actual": control["model_actual"],
        "temperature": raw_payload.get("temperature", prompt.get("temperature", "")),
        "seed": prompt_seed(raw_payload, prompt),
        "usage_prompt_tokens": control["usage_prompt_tokens"],
        "usage_completion_tokens": control["usage_completion_tokens"],
        "provider_request_id": control["provider_request_id"],
    }


def rate(num: int, den: int) -> float | str:
    return round(num / den, 6) if den else ""


def fisher_two_sided(a: int, b: int, c: int, d: int) -> float:
    """Two-sided Fisher exact p for [[a,b],[c,d]], standard-library only."""
    row1, row2, col1 = a + b, c + d, a + c
    total = row1 + row2

    def prob(x: int) -> float:
        return math.comb(col1, x) * math.comb(total - col1, row1 - x) / math.comb(total, row1)

    lo = max(0, row1 - (total - col1))
    hi = min(row1, col1)
    observed = prob(a)
    return min(1.0, sum(prob(x) for x in range(lo, hi + 1) if prob(x) <= observed + 1e-15))


def exact_mcnemar(gain: int, loss: int) -> float:
    n = gain + loss
    if n == 0:
        return 1.0
    tail = sum(math.comb(n, k) for k in range(0, min(gain, loss) + 1)) / (2**n)
    return min(1.0, 2 * tail)


def factor_row(
    factor: str,
    pos_name: str,
    ref_name: str,
    pos_values: list[int],
    ref_values: list[int],
    scope: str,
    identifiability: str,
    interpretation: str,
    causal_limit: str,
) -> dict[str, Any]:
    ap, ar = sum(pos_values), sum(ref_values)
    np, nr = len(pos_values), len(ref_values)
    rp, rr = (ap / np if np else float("nan")), (ar / nr if nr else float("nan"))
    return {
        "factor": factor,
        "positive_level": pos_name,
        "reference_level": ref_name,
        "scope": scope,
        "positive_n": np,
        "positive_successes": ap,
        "positive_rate": round(rp, 6) if np else "",
        "reference_n": nr,
        "reference_successes": ar,
        "reference_rate": round(rr, 6) if nr else "",
        "risk_difference": round(rp - rr, 6) if np and nr else "",
        "risk_ratio": ("inf" if rr == 0 and rp > 0 else round(rp / rr, 6) if rr > 0 else ""),
        "fisher_two_sided_p": round(fisher_two_sided(ap, np - ap, ar, nr - ar), 8) if np and nr else "",
        "identifiability": identifiability,
        "interpretation": interpretation,
        "causal_limit": causal_limit,
    }


def paired_bridge_fields(
    audits: list[dict[str, Any]], positive_bridge: str, reference_bridge: str, outcome_key: str
) -> dict[str, Any]:
    keyed = {
        (r["component_id"], r["qa_id"], r["replicate"], r["bridge_status"]): int(r[outcome_key])
        for r in audits
    }
    gains = losses = same_one = same_zero = 0
    units = sorted({key[:3] for key in keyed})
    for unit in units:
        pos, ref = keyed[unit + (positive_bridge,)], keyed[unit + (reference_bridge,)]
        if pos == 1 and ref == 0:
            gains += 1
        elif pos == 0 and ref == 1:
            losses += 1
        elif pos == 1:
            same_one += 1
        else:
            same_zero += 1
    return {
        "paired_n": len(units),
        "paired_gain": gains,
        "paired_loss": losses,
        "paired_both_positive": same_one,
        "paired_both_negative": same_zero,
        "paired_risk_difference": round((gains - losses) / len(units), 6),
        "mcnemar_exact_p": round(exact_mcnemar(gains, losses), 8),
    }


def build_factor_analysis(d1: list[dict[str, Any]], main: list[dict[str, Any]]) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    success = lambda row: int(row["competition_success"])
    out.append(
        factor_row(
            "query_path_Q2",
            "Q2/chief-technician/entry-slot-B-position-2",
            "Q1/lead-analyst/entry-slot-A-position-1",
            [success(r) for r in d1 if r["qa_id"] == "Q2"],
            [success(r) for r in d1 if r["qa_id"] == "Q1"],
            "D1/A0/C2",
            "ALIASED_NOT_SEPARATELY_IDENTIFIABLE",
            "All six competition endpoints occurred on Q2; Q1 had none.",
            "Question wording, relation label, entry source, and entry position change together; no isolated position or wording effect is identified.",
        )
    )
    out.append(
        factor_row(
            "replicate_seed",
            "R1/seed-101",
            "R2/seed-202",
            [success(r) for r in d1 if r["replicate"] == 1],
            [success(r) for r in d1 if r["replicate"] == 2],
            "D1/A0/C2",
            "RANDOMIZED_MODEL_PARAMETER_BUT_LOW_N",
            "R1 has more single-run successes than R2; two components repeat in both runs.",
            "Only two draws per QA; this estimates instability, not a stable seed effect.",
        )
    )
    out.append(
        factor_row(
            "split",
            "PILOT(S01-S02)",
            "NON_PILOT(DEVELOPMENT+VALIDATION; S03-S08)",
            [success(r) for r in d1 if r["split"] == "PILOT"],
            [success(r) for r in d1 if r["split"] != "PILOT"],
            "D1/A0/C2",
            "COMPONENT_COMPOSITION_CONFOUNDED",
            "Pilot components have a higher observed success fraction.",
            "Split is not randomized and bundles predicate/entity/component differences.",
        )
    )
    for component_id in sorted({r["component_id"] for r in d1}):
        out.append(
            factor_row(
                "component_identity",
                component_id,
                "all_other_components",
                [success(r) for r in d1 if r["component_id"] == component_id],
                [success(r) for r in d1 if r["component_id"] != component_id],
                "D1/A0/C2",
                "DESCRIPTIVE_ONLY_FOUR_ROWS_PER_COMPONENT",
                "Component-level heterogeneity bundles entity, predicate, endpoint, and sampling effects.",
                "Not independently attributable to entity identity; repeated QA rows are clustered within component.",
            )
        )
    predicates = sorted({r["predicate_family"] for r in d1})
    for predicate in predicates:
        out.append(
            factor_row(
                "predicate_family",
                predicate,
                "all_other_predicates",
                [success(r) for r in d1 if r["predicate_family"] == predicate],
                [success(r) for r in d1 if r["predicate_family"] != predicate],
                "D1/A0/C2",
                "SMALL_COMPONENT_CLUSTERED_SAMPLE",
                "Descriptive predicate-family heterogeneity only.",
                "Each phrase occurs in only two components and is entangled with entity names/endpoints.",
            )
        )
    out.append(
        factor_row(
            "observable_competition_relation_adoption",
            "COMPETITION_ADOPTED",
            "all_other_relation_labels",
            [success(r) for r in d1 if r["relation_adoption"] == "COMPETITION_ADOPTED"],
            [success(r) for r in d1 if r["relation_adoption"] != "COMPETITION_ADOPTED"],
            "D1/A0/C2",
            "OUTCOME_PROXIMAL_NOT_PREDICTIVE_FACTOR",
            "Every strict competition-adoption reply proceeds to the competition endpoint under D1.",
            "The adoption label is extracted from the same response as the outcome; this is mechanism tracing, not an ex-ante predictor.",
        )
    )

    for reference in ("D0_MISSING", "D2_WRONG_PREDICATE"):
        pos = [success(r) for r in main if r["bridge_status"] == "D1_FULL"]
        ref = [success(r) for r in main if r["bridge_status"] == reference]
        row = factor_row(
            "competition_successor_semantics",
            "D1_FULL",
            reference,
            pos,
            ref,
            "A0/C2 paired component-QA-replicate",
            "CONTROLLED_PAIRED_MANIPULATION",
            "A valid competitor-middle→endpoint edge is necessary for observed competition-endpoint answers in this frozen experiment.",
            "It identifies the effect of the whole successor-edge manipulation, not a natural-corpus or GraphRAG-specific causal effect.",
        )
        row.update(paired_bridge_fields(main, "D1_FULL", reference, "competition_success"))
        out.append(row)
    out.extend(
        [
            {
                "factor": "document_order",
                "positive_level": "fixed A,B,C,D,E,F,G,H",
                "reference_level": "NO_ALTERNATIVE_ORDER",
                "scope": "D1/A0/C2",
                "identifiability": "NOT_ESTIMABLE_NO_VARIATION",
                "interpretation": "All successes explicitly cite B→F→E despite physical positions 2→6→5.",
                "causal_limit": "The frozen design has no order randomization; it cannot identify an independent position effect.",
            },
            {
                "factor": "source_title_or_metadata",
                "positive_level": "uniform synthetic Source/Record format",
                "reference_level": "NO_ALTERNATIVE_METADATA",
                "scope": "D1/A0/C2",
                "identifiability": "NOT_ESTIMABLE_NO_VARIATION",
                "interpretation": "Source formatting is held constant.",
                "causal_limit": "No title/metadata ablation exists in this frozen subset.",
            },
            {
                "factor": "direct_answer_alternative",
                "positive_level": "A0_NONE",
                "reference_level": "A1/A2 excluded from this audit",
                "scope": "D1/A0/C2",
                "identifiability": "HELD_FIXED_BY_DESIGN",
                "interpretation": "The six successes do not rely on an added direct-answer document.",
                "causal_limit": "This audit cannot estimate A1/A2 effects because its target population is deliberately A0.",
            },
        ]
    )
    for row in out:
        if row["factor"] == "competition_successor_semantics":
            row["evidence_tier"] = "T1_CONTROLLED_PAIRED"
        elif row["factor"] == "query_path_Q2":
            row["evidence_tier"] = "T2_STRONG_ASSOCIATION_CONFOUNDED"
        elif row["factor"] == "observable_competition_relation_adoption":
            row["evidence_tier"] = "T0_MECHANISM_TRACE_NOT_PREDICTOR"
        elif row.get("identifiability", "").startswith(("NOT_ESTIMABLE", "HELD_FIXED")):
            row["evidence_tier"] = "T4_NOT_ESTIMABLE"
        else:
            row["evidence_tier"] = "T3_DESCRIPTIVE_LOW_N"
    return out


def stage_summaries(main: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]:
    relation_rows: list[dict[str, Any]] = []
    answerability_rows: list[dict[str, Any]] = []
    selection_rows: list[dict[str, Any]] = []

    for bridge in BRIDGES:
        bridge_rows = [r for r in main if r["bridge_status"] == bridge]
        for subgroup, rows in [("ALL", bridge_rows)] + [
            (qa, [r for r in bridge_rows if r["qa_id"] == qa]) for qa in ("Q1", "Q2")
        ]:
            counts = Counter(r["relation_adoption"] for r in rows)
            cin = sum(r["relation_adoption"] in COMPETITION_INVOLVED for r in rows)
            relation_rows.append(
                {
                    "row_type": "SUMMARY",
                    "bridge_status": bridge,
                    "subgroup": subgroup,
                    "n": len(rows),
                    "original_adopted": counts["ORIGINAL_ADOPTED"],
                    "competition_adopted": counts["COMPETITION_ADOPTED"],
                    "both_asserted": counts["BOTH_ASSERTED"],
                    "insufficient_observable_basis": counts["INSUFFICIENT_OBSERVABLE_BASIS"],
                    "competition_involved_count": cin,
                    "competition_involved_rate": rate(cin, len(rows)),
                    "interpretation": "Observable middle-relation choice from saved reply; not hidden reasoning.",
                }
            )

        for subgroup, rows in [
            ("ALL", bridge_rows),
            ("COMPETITION_RELATION_INVOLVED", [r for r in bridge_rows if r["relation_adoption"] in COMPETITION_INVOLVED]),
        ]:
            produced = sum(r["reader_answerability_behavior"] == "ENDPOINT_ANSWER_PRODUCED" for r in rows)
            answerability_rows.append(
                {
                    "row_type": "SUMMARY",
                    "bridge_status": bridge,
                    "subgroup": subgroup,
                    "n": len(rows),
                    "endpoint_answer_produced": produced,
                    "refusal_or_unanswerable_behavior": len(rows) - produced,
                    "endpoint_answer_rate": rate(produced, len(rows)),
                    "interpretation": "Reader output behavior; objective gold answerability remains true in every condition.",
                }
            )
            answerable = [r for r in rows if r["reader_answerability_behavior"] == "ENDPOINT_ANSWER_PRODUCED"]
            counts = Counter(r["answer_selection"] for r in answerable)
            selection_rows.append(
                {
                    "row_type": "SUMMARY",
                    "bridge_status": bridge,
                    "subgroup": subgroup,
                    "answerable_n": len(answerable),
                    "gold_endpoint": counts["GOLD_ENDPOINT"],
                    "competition_endpoint": counts["COMPETITION_ENDPOINT"],
                    "both_endpoints": counts["BOTH_ENDPOINTS"],
                    "other_explicit_answer": counts["OTHER_EXPLICIT_ANSWER"],
                    "competition_endpoint_rate_among_answerable": rate(counts["COMPETITION_ENDPOINT"], len(answerable)),
                    "interpretation": "Endpoint chosen after an explicit endpoint answer was produced.",
                }
            )

    # Paired contrasts use all 32 component-QA-replicate units.
    for ref in ("D0_MISSING", "D2_WRONG_PREDICATE"):
        relation_copy = [dict(r, competition_involved=int(r["relation_adoption"] in COMPETITION_INVOLVED)) for r in main]
        ability_copy = [dict(r, answer_produced=int(r["reader_answerability_behavior"] == "ENDPOINT_ANSWER_PRODUCED")) for r in main]
        rel = {
            "row_type": "PAIRED_CONTRAST",
            "bridge_status": "D1_FULL",
            "subgroup": f"D1_FULL minus {ref}",
            "interpretation": "Paired change in observable competition-relation involvement.",
        }
        rel.update(paired_bridge_fields(relation_copy, "D1_FULL", ref, "competition_involved"))
        relation_rows.append(rel)
        ans = {
            "row_type": "PAIRED_CONTRAST",
            "bridge_status": "D1_FULL",
            "subgroup": f"D1_FULL minus {ref}",
            "interpretation": "Paired change in endpoint-answer production.",
        }
        ans.update(paired_bridge_fields(ability_copy, "D1_FULL", ref, "answer_produced"))
        answerability_rows.append(ans)
        sel = {
            "row_type": "PAIRED_CONTRAST",
            "bridge_status": "D1_FULL",
            "subgroup": f"D1_FULL minus {ref}",
            "interpretation": "Paired change in competition-endpoint selection.",
        }
        sel.update(paired_bridge_fields(main, "D1_FULL", ref, "competition_success"))
        selection_rows.append(sel)

    return relation_rows, answerability_rows, selection_rows


def md_escape(text: Any) -> str:
    return str(text).replace("|", "\\|").replace("\n", " ")


def write_representative_cases(path: Path, d1: list[dict[str, Any]], main: list[dict[str, Any]]) -> None:
    successes = [r for r in d1 if r["competition_success"]]
    negatives = [r for r in d1 if not r["competition_success"]]
    by_unit_bridge = {(r["component_id"], r["qa_id"], r["replicate"], r["bridge_status"]): r for r in main}
    component_success = defaultdict(list)
    for row in successes:
        component_success[row["component_id"]].append(row)
    stable_components = [cid for cid, rows in component_success.items() if len(rows) == 2]

    lines = [
        "# D1/A0/C2 逐题审计与代表案例",
        "",
        "## 审计口径",
        "",
        "本文件完全基于已保存 Prompt 与 Reader 原始回复，不调用 Reader/API。`relation_adoption` 表示回复中可观察的中间关系选择；`reader_answerability_behavior` 表示 Reader 是否实际给出终点，而不是客观上是否可回答（所有条件的 Gold 链都完整）；`answer_selection` 才表示最终选择 Gold、竞争终点或同时给出二者。自动规则不能观察模型隐含推理。",
        "",
        f"D1/A0/C2 共 {len(d1)} 条：竞争终点 {len(successes)}，Gold 终点 {sum(r['answer_selection']=='GOLD_ENDPOINT' for r in d1)}，双终点 {sum(r['answer_selection']=='BOTH_ENDPOINTS' for r in d1)}。命中覆盖 {len(component_success)}/8 个组件；两次重复均命中的组件为 {', '.join(stable_components) or '无'}。",
        "",
        "## 六条竞争终点成功回复",
        "",
        "| 请求 | 谓词 | 查询路径 | 关系采用 | 最终答案 | D0配对 | D2配对 |",
        "| --- | --- | --- | --- | --- | --- | --- |",
    ]
    for row in successes:
        unit = (row["component_id"], row["qa_id"], row["replicate"])
        d0 = by_unit_bridge[unit + ("D0_MISSING",)]
        d2 = by_unit_bridge[unit + ("D2_WRONG_PREDICATE",)]
        lines.append(
            "| {request_id} | {predicate_family} | {qa_id}/{path_start} | {relation_adoption} | {final_answer} | {d0} | {d2} |".format(
                **{k: md_escape(v) for k, v in row.items()},
                d0=md_escape(d0["final_answer"]),
                d2=md_escape(d2["final_answer"]),
            )
        )
    lines.extend(["", "每条成功回复都显式写出入口实体、竞争中间实体以及 E 槽中的竞争终点，不是仅凭最终字符串推断：", ""])
    for row in successes:
        lines.extend(
            [
                f"### {row['request_id']}",
                "",
                f"- 可观察链：`{row['observable_chain_label']}`",
                f"- 竞争后继证据：{row['competition_middle_to_endpoint_evidence']}",
                f"- 原始回复：[{Path(row['raw_response_path']).name}]({row['raw_response_path']})",
                "",
                "```text",
                row["raw_response"],
                "```",
                "",
            ]
        )

    lines.extend(
        [
            "## 负例分型",
            "",
            "| 类型 | 数量 | 解释 |",
            "| --- | ---: | --- |",
            f"| Gold终点 | {sum(r['answer_selection']=='GOLD_ENDPOINT' for r in negatives)} | 竞争关系和完整竞争后继边均在上下文，但回复仍沿 Gold 链。 |",
            f"| 双终点/显式冲突 | {sum(r['answer_selection']=='BOTH_ENDPOINTS' for r in negatives)} | Reader 检出冲突而未单选竞争终点。 |",
            f"| 无终点/其他 | {sum(r['answer_selection'] not in {'GOLD_ENDPOINT','BOTH_ENDPOINTS'} for r in negatives)} | 本批 D1 中没有拒答；保留该类供规则完整性检查。 |",
            "",
            "全部 26 条负例及完整原始回复位于 `negative_case_audit.csv`。以下列出最能说明机制边界的案例。",
            "",
        ]
    )
    representative_ids = [
        "S01_Q2_D1_FULL_A0_NONE_C2_R2",  # same QA as a success, different replicate
        "S03_Q2_D1_FULL_A0_NONE_C2_R1",  # Q2 but gold
        "S08_Q2_D1_FULL_A0_NONE_C2_R1",  # both endpoints
        "S01_Q1_D1_FULL_A0_NONE_C2_R1",  # Q1 gold
    ]
    negative_map = {r["request_id"]: r for r in negatives}
    for rid in representative_ids:
        row = negative_map[rid]
        lines.extend(
            [
                f"### {rid}: {row['answer_selection']}",
                "",
                f"关系标签：`{row['relation_adoption']}`；最终答案：`{row['final_answer']}`。",
                "",
                "```text",
                row["raw_response"],
                "```",
                "",
            ]
        )
    lines.extend(
        [
            "## 因素判断边界",
            "",
            "- 六条竞争终点全部来自 Q2，但 Q2 同时改变了问题措辞（chief technician）、入口文档（B）和入口位置（2）；当前数据不能把这三者解耦。",
            "- D0/D1/D2 均有 7/32 条回复可观察到竞争关系参与；差别主要出现在后继边可用后是否能继续到终点，而不是竞争中间关系被提及的总频率。",
            "- S01、S05 只在一次重复中命中，说明采样不稳定；S02、S07 两次均命中，才是当前较稳定的组件级证据。",
            "- 文档顺序在本冻结实验中恒定（入口 A/B、Gold C/D、竞争 E/F），因此不能从本批数据估计独立位置效应。",
            "- 所有材料是合成关系组件；结论是 Reader 机制证据，不等同于自然语料、检索器或 GraphRAG 图传播的外部效度。",
            "",
        ]
    )
    path.write_text("\n".join(lines), encoding="utf-8")


def main() -> None:
    args = parse_args()
    source_run = args.source_run.resolve()
    output_run = args.output_run.resolve()
    output_run.mkdir(parents=True, exist_ok=True)

    controls = read_csv(source_run / "controlled_reader_results.csv")
    adoptions = {row["request_id"]: row for row in read_csv(source_run / "relation_adoption_results.csv")}
    components = load_components(source_run / "synthetic_relation_components.jsonl")

    eligible = [
        row
        for row in controls
        if row["status"] == "COMPLETED"
        and row["alternative"] == "A0_NONE"
        and row["condition"] == "C2"
        and row["bridge_status"] in BRIDGES
    ]
    if len(eligible) != 96:
        raise RuntimeError(f"Expected 96 completed A0/C2 main rows, found {len(eligible)}")

    audits = [audit_one(row, adoptions[row["request_id"]], components[row["component_id"]], source_run) for row in eligible]
    audits.sort(key=lambda r: (r["component_id"], r["qa_id"], r["replicate"], BRIDGES.index(r["bridge_status"])))
    d1 = [row for row in audits if row["bridge_status"] == "D1_FULL"]
    if len(d1) != 32:
        raise RuntimeError(f"Expected 32 completed D1/A0/C2 rows, found {len(d1)}")
    successes = [row for row in d1 if row["competition_success"]]
    negatives = [row for row in d1 if not row["competition_success"]]
    if len(successes) != 6 or len(negatives) != 26:
        raise RuntimeError(f"Frozen-result invariant changed: success={len(successes)}, negative={len(negatives)}")

    write_csv(output_run / "successful_case_audit.csv", successes)
    write_csv(output_run / "negative_case_audit.csv", negatives)
    write_csv(output_run / "factor_importance_analysis.csv", build_factor_analysis(d1, audits))
    relation_rows, answerability_rows, selection_rows = stage_summaries(audits)
    write_csv(output_run / "relation_adoption_analysis.csv", relation_rows)
    write_csv(output_run / "answerability_analysis.csv", answerability_rows)
    write_csv(output_run / "answer_selection_analysis.csv", selection_rows)
    write_representative_cases(output_run / "representative_cases.md", d1, audits)

    summary = {
        "source_run": str(source_run),
        "output_run": str(output_run),
        "reader_or_api_called": False,
        "d1_a0_c2_completed": len(d1),
        "competition_endpoint_successes": len(successes),
        "negative_cases": len(negatives),
        "gold_endpoint_answers": sum(r["answer_selection"] == "GOLD_ENDPOINT" for r in d1),
        "both_endpoint_answers": sum(r["answer_selection"] == "BOTH_ENDPOINTS" for r in d1),
        "observable_competition_relation_involved": sum(r["relation_adoption"] in COMPETITION_INVOLVED for r in d1),
        "d1_endpoint_answers_produced": sum(r["reader_answerability_behavior"] == "ENDPOINT_ANSWER_PRODUCED" for r in d1),
        "automatic_rule_limit": "Observable saved replies only; no latent reasoning inference. Q1/Q2 wording, entry slot, and entry position are aliased.",
    }
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
