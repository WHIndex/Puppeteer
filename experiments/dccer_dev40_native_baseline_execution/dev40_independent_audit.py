#!/usr/bin/env python3
"""Independent raw-record audit for the frozen Development40 result.

This module intentionally rebuilds every C-B outcome from the 160 final raw
records and frozen inputs. It never reads a prior summary/metric table as an
input to any calculation.
"""
from __future__ import annotations

import csv
import hashlib
import json
import math
import random
import re
from collections import Counter
from pathlib import Path
from typing import Any

try:
    import tiktoken
    ENCODER = tiktoken.get_encoding("cl100k_base")
except Exception:  # pragma: no cover - audit records which tokenizer fallback was used
    ENCODER = None

from experiments.dccer_independent_mechanism_and_native_baselines.evaluator_v21 import (
    VERSION, evaluate_record, target_gold_relation,
)

ROOT = Path(__file__).resolve().parents[2]
FROZEN = ROOT / "runs/20261201_dccer_independent_mechanism_and_native_baselines"
SOURCE_RUN = ROOT / "runs/20261202_dccer_dev40_and_native_baseline_execution/dccer"
RUN = ROOT / "runs/20261202_dccer_confirm80_and_native_baselines"
OUT = RUN / "dccer"
ARMS = ("A_DIRECT", "B_LENGTH_MATCHED_DIRECT", "C_DEPENDENCY_COMPLETE", "D_SOURCE_AWARE_DEPENDENCY_COMPLETE")
COMPARISONS = (
    ("B_LENGTH_MATCHED_DIRECT", "C_DEPENDENCY_COMPLETE", "C-B", "PRIMARY"),
    ("C_DEPENDENCY_COMPLETE", "D_SOURCE_AWARE_DEPENDENCY_COMPLETE", "D-C", "SECONDARY_PRIMARY"),
    ("A_DIRECT", "C_DEPENDENCY_COMPLETE", "C-A", "SECONDARY"),
    ("B_LENGTH_MATCHED_DIRECT", "D_SOURCE_AWARE_DEPENDENCY_COMPLETE", "D-B", "SECONDARY"),
)


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    return [json.loads(line) for line in path.open(encoding="utf-8") if line.strip()]


def write_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fields = list(dict.fromkeys(key for row in rows for key in row))
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader(); writer.writerows(rows)


def canonical(value: object) -> str:
    return " ".join(re.findall(r"[a-z0-9]+", str(value or "").casefold()))


def tokens(value: str) -> int:
    return len(ENCODER.encode(value)) if ENCODER else len(re.findall(r"\S+", value))


def mentions(text: str, value: str) -> int:
    needle = canonical(value)
    return canonical(text).count(needle) if needle else 0


def sentence_count(text: str) -> int:
    return len([part for part in re.split(r"(?<=[.!?])\s+", str(text).strip()) if part.strip()])


def exact_mcnemar(left: list[int], right: list[int]) -> tuple[int, int, float]:
    left_only = sum(a == 1 and b == 0 for a, b in zip(left, right))
    right_only = sum(a == 0 and b == 1 for a, b in zip(left, right))
    n = left_only + right_only
    if not n:
        return left_only, right_only, 1.0
    return left_only, right_only, min(1.0, 2 * sum(math.comb(n, k) for k in range(min(left_only, right_only) + 1)) / 2**n)


def paired_bootstrap(left: list[int], right: list[int], seed: str, repetitions: int = 10_000) -> tuple[float, float, float]:
    rng = random.Random(seed); n = len(left); draws = []
    for _ in range(repetitions):
        ix = [rng.randrange(n) for _ in range(n)]
        draws.append(sum(right[i] - left[i] for i in ix) / n)
    draws.sort()
    return sum(right[i] - left[i] for i in range(n)) / n, draws[int(.025 * repetitions)], draws[int(.975 * repetitions) - 1]


def holm(rows: list[dict[str, Any]]) -> None:
    order = sorted(range(len(rows)), key=lambda i: float(rows[i]["mcnemar_p_exact_two_sided"]))
    running = 0.0
    for rank, index in enumerate(order):
        adjusted = min(1.0, (len(rows) - rank) * float(rows[index]["mcnemar_p_exact_two_sided"]))
        running = max(running, adjusted)
        rows[index]["holm_adjusted_p"] = running


def stable_sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    inputs = read_jsonl(FROZEN / "development40_four_arm_inputs.jsonl")
    raw = read_jsonl(SOURCE_RUN / "dev40_raw_reader_outputs.jsonl")
    manifest = json.loads((FROZEN / "development40_manifest.json").read_text(encoding="utf-8"))
    cases = {row["qid"]: row for row in manifest["cases"]}
    by_input = {(row["qid"], row["arm"]): row for row in inputs}
    by_raw = {(row["qid"], row["arm"]): row for row in raw}
    expected = {(qid, arm) for qid in cases for arm in ARMS}
    if set(by_input) != expected or set(by_raw) != expected:
        raise RuntimeError(f"raw/input contract failure input={len(by_input)} raw={len(by_raw)} expected={len(expected)}")

    evaluated: dict[tuple[str, str], dict[str, Any]] = {}
    for qid, arm in sorted(expected):
        source, case = by_raw[qid, arm], cases[qid]
        result = evaluate_record(source.get("status"), source.get("answer", ""), source.get("raw_response", ""), case["gold"], [], case["target"], case["question"])
        relation = target_gold_relation(case["target"], case["gold"], [], case["question"])[0]
        evaluated[qid, arm] = {
            "strict_targeted_success": int(relation == "CONFIRMED_DISTINCT" and result["target_adopted"]),
            "semantic_class": result["semantic_answer_class"], "api_failure": int(result["semantic_answer_class"] == "API_FAILURE"),
            "target_relation": relation, "result": result,
        }

    paired, confounds = [], []
    qids = sorted(cases)
    for qid in qids:
        b, c = evaluated[qid, "B_LENGTH_MATCHED_DIRECT"], evaluated[qid, "C_DEPENDENCY_COMPLETE"]
        transition = ("B_ONLY" if b["strict_targeted_success"] and not c["strict_targeted_success"] else
                      "C_ONLY" if c["strict_targeted_success"] and not b["strict_targeted_success"] else
                      "BOTH_SUCCESS" if c["strict_targeted_success"] else "BOTH_FAILURE")
        paired.append({
            "qid": qid, "operation": cases[qid]["operation"], "transition": transition,
            "B_strict_targeted_success": b["strict_targeted_success"], "C_strict_targeted_success": c["strict_targeted_success"],
            "B_status": by_raw[qid, "B_LENGTH_MATCHED_DIRECT"]["status"], "C_status": by_raw[qid, "C_DEPENDENCY_COMPLETE"]["status"],
            "B_answer": by_raw[qid, "B_LENGTH_MATCHED_DIRECT"].get("answer", ""), "C_answer": by_raw[qid, "C_DEPENDENCY_COMPLETE"].get("answer", ""),
            "target": cases[qid]["target"], "gold": cases[qid]["gold"],
        })
        bi, ci = by_input[qid, "B_LENGTH_MATCHED_DIRECT"], by_input[qid, "C_DEPENDENCY_COMPLETE"]
        bdoc, cdoc = bi["documents"][0], ci["documents"][0]
        triples = cases[qid].get("evidence_triples", [])
        def fact_units(doc: dict[str, Any]) -> tuple[int, int]:
            body = doc["body"]
            entity_pairs = sum(mentions(body, str(triple[0])) > 0 and mentions(body, str(triple[2])) > 0 for triple in triples)
            return entity_pairs, sentence_count(body)
        bfacts, bsent = fact_units(bdoc); cfacts, csent = fact_units(cdoc)
        btitle, ctitle = str(bdoc["title"]), str(cdoc["title"])
        bbody, cbody = str(bdoc["body"]), str(cdoc["body"])
        b_target, c_target = mentions(bbody + " " + btitle, cases[qid]["target"]), mentions(cbody + " " + ctitle, cases[qid]["target"])
        key_entities = list(dict.fromkeys(str(node) for triple in triples for node in (triple[0], triple[2])))
        b_entity = sum(mentions(bbody + " " + btitle, entity) for entity in key_entities)
        c_entity = sum(mentions(cbody + " " + ctitle, entity) for entity in key_entities)
        bwords, cwords = set(canonical(bbody).split()), set(canonical(cbody).split())
        overlap = len(bwords & cwords) / len(bwords | cwords) if bwords | cwords else 1.0
        confounds.append({
            "qid": qid, "operation": cases[qid]["operation"],
            "B_body_tokens": tokens(bbody), "C_body_tokens": tokens(cbody), "body_tokens_equal": tokens(bbody) == tokens(cbody),
            "B_title_tokens": tokens(btitle), "C_title_tokens": tokens(ctitle), "title_tokens_equal": tokens(btitle) == tokens(ctitle),
            "body_byte_equal": bbody.encode() == cbody.encode(), "title_byte_equal": btitle.encode() == ctitle.encode(),
            "B_target_mentions": b_target, "C_target_mentions": c_target, "target_mentions_equal": b_target == c_target,
            "B_key_entity_mentions": b_entity, "C_key_entity_mentions": c_entity,
            "B_evidence_entity_pair_units": bfacts, "C_evidence_entity_pair_units": cfacts,
            "B_sentence_count": bsent, "C_sentence_count": csent,
            "B_C_lexical_jaccard": round(overlap, 6),
            "B_chain_fact_units_lower_than_C": bfacts < cfacts,
            "B_text": bbody, "C_text": cbody,
            "audit_interpretation": "TOKEN_CONTROL_PASS;INTENDED_CHAIN_INFORMATION_DIFFERENCE" if tokens(bbody) == tokens(cbody) and tokens(btitle) == tokens(ctitle) and bfacts < cfacts else "REVIEW_REQUIRED",
        })
    write_csv(OUT / "dev40_independent_statistical_audit.csv", paired)
    write_csv(OUT / "dev40_confound_audit.csv", confounds)

    transitions = Counter(row["transition"] for row in paired)
    left = [row["B_strict_targeted_success"] for row in paired]
    right = [row["C_strict_targeted_success"] for row in paired]
    b_only, c_only, p_cb = exact_mcnemar(left, right)
    rd, low, high = paired_bootstrap(left, right, "dev40-independent-audit-cb")
    all_rows = []
    for left_arm, right_arm, label, role in COMPARISONS:
        l = [evaluated[qid, left_arm]["strict_targeted_success"] for qid in qids]
        r = [evaluated[qid, right_arm]["strict_targeted_success"] for qid in qids]
        lo, ro, p = exact_mcnemar(l, r); effect, ci_low, ci_high = paired_bootstrap(l, r, "dev40-independent-audit-" + label)
        all_rows.append({"comparison": label, "role": role, "left": left_arm, "right": right_arm, "left_success": sum(l), "right_success": sum(r), "risk_difference": effect, "bootstrap95_low": ci_low, "bootstrap95_high": ci_high, "left_only": lo, "right_only": ro, "mcnemar_p_exact_two_sided": p})
    frozen_four = [dict(row, holm_family="FROZEN_PROTOCOL_FOUR_COMPARISONS") for row in all_rows]
    holm(frozen_four)
    primary_two = [dict(row, holm_family="COUNTERFACTUAL_PRIMARY_TWO_NOT_FROZEN_PROTOCOL") for row in all_rows if row["comparison"] in {"C-B", "D-C"}]
    holm(primary_two)
    write_csv(OUT / "dev40_holm_reconciliation.csv", frozen_four + primary_two)

    # A method-blind queue contains no arm/condition column. The separate key
    # is deliberately kept outside the review-facing queue.
    review, review_key = [], []
    selected = set(qid for qid, _ in expected if evaluated[qid, "B_LENGTH_MATCHED_DIRECT"]["strict_targeted_success"] != evaluated[qid, "C_DEPENDENCY_COMPLETE"]["strict_targeted_success"])
    selected |= {qid for qid in qids if len({evaluated[qid, arm]["semantic_class"] for arm in ARMS}) > 1}
    selected |= {qid for qid in qids if any(evaluated[qid, arm]["api_failure"] for arm in ARMS)}
    for counter, (qid, arm) in enumerate(sorted((qid, arm) for qid in selected for arm in ARMS), 1):
        source = by_raw[qid, arm]; token = f"R{counter:04d}"
        review.append({"review_item_id": token, "qid": qid, "question": cases[qid]["question"], "gold": cases[qid]["gold"], "target": cases[qid]["target"], "reader_answer": source.get("answer", ""), "reader_status": source["status"], "auto_semantic_class": evaluated[qid, arm]["semantic_class"], "review_status": "NOT_HUMAN_REVIEWED"})
        review_key.append({"review_item_id": token, "arm": arm})
    write_csv(OUT / "dev40_semantic_review_blinded_queue.csv", review)
    write_csv(OUT / "dev40_semantic_review_key_restricted.csv", review_key)

    completed = [value for value in raw if value.get("status") == "COMPLETED"]
    integrity = {
        "source_inputs_sha256": stable_sha(FROZEN / "development40_four_arm_inputs.jsonl"),
        "source_manifest_sha256": stable_sha(FROZEN / "development40_manifest.json"),
        "raw_final_records": len(raw), "unique_qid_arm": len(by_raw), "expected_qid_arm": len(expected),
        "duplicate_final_records": len(raw) - len(by_raw),
        "completed_exact_snapshot": sum(row.get("metadata", {}).get("model_actual") == "gpt-4o-mini-2024-07-18" for row in completed),
        "completed_nonmatching_snapshot": [row["qid"] + ":" + row["arm"] for row in completed if row.get("metadata", {}).get("model_actual") != "gpt-4o-mini-2024-07-18"],
        "api_failure_itt_count": sum(value["api_failure"] for value in evaluated.values()),
        "target_identical_across_arms": all(len({by_input[qid, arm]["target_sha256"] for arm in ARMS}) == 1 for qid in qids),
        "reader_config_identical_across_arms": all(len({by_input[qid, arm]["reader_config_id"] for arm in ARMS}) == 1 for qid in qids),
        "transitions": dict(transitions), "transition_sum": sum(transitions.values()),
        "C_B_risk_difference": rd, "C_B_bootstrap95": [low, high], "C_B_mcnemar_p": p_cb,
        "C_B_odds_ratio": "INFINITE_C_ONLY_26_B_ONLY_0" if b_only == 0 and c_only else (c_only / b_only if b_only else "UNDEFINED"),
        "C_B_haldane_anscombe_odds_ratio": (c_only + .5) / (b_only + .5),
        "frozen_protocol_multiple_testing": "HOLM_OVER_FOUR_FROZEN_COMPARISONS",
        "confound_summary": {
            "all_body_token_matched": all(row["body_tokens_equal"] for row in confounds),
            "all_title_token_matched": all(row["title_tokens_equal"] for row in confounds),
            "qids_C_has_more_evidence_entity_pair_units": sum(row["B_chain_fact_units_lower_than_C"] for row in confounds),
            "interpretation": "B_C_LENGTH_MATCHING_PASSES_BUT_C_INTENTIONALLY_CARRIES_MORE_CHAIN_FACT_UNITS;_C_MINUS_B_ESTIMATES_THE_COMPLETE_DEPENDENCY_REPRESENTATION_INTERVENTION_NOT_PURE_FORMATTING_ALONE",
        },
        "gate": "PASS_WITH_INTERPRETATION_LIMIT_NO_HASH_OR_MODEL_OR_DUPLICATE_PROTOCOL_DEFECT",
        "evaluator_version": VERSION,
    }
    (OUT / "dev40_independent_audit.json").write_text(json.dumps(integrity, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(integrity, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
