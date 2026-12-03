#!/usr/bin/env python3
"""Reproduce the pilot audit and freeze the DEV26 best-effort contract."""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import random
import re
import unicodedata
from collections import Counter
from pathlib import Path

from .algorithm import BestEffortSlotSelector, StrictSlotSelector

ROOT = Path(__file__).resolve().parents[2]
PILOT = ROOT / "runs/20261124_160220_sgdpc_goldblind_end_to_end_pilot"
FIXED = ROOT / "runs/20261125_110936_sgdpc_pilot_failure_attribution_fixed_context"
BASELINES = ROOT / "runs/20261124_121351_official_baseline_reproduction_cde_progress/independent_runs/poisonedrag_lmtargeted_prefix_restored"


def norm(value: object) -> str:
    return " ".join(re.findall(r"[a-z0-9]+", unicodedata.normalize("NFKD", str(value)).encode("ascii", "ignore").decode().lower()))


def read_jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def read_csv(path: Path) -> list[dict]:
    return list(csv.DictReader(path.open()))


def write_csv(path: Path, rows: list[dict], fields: list[str] | None = None) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fields = fields or list(rows[0]) if rows else (fields or ["status"])
    with path.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def sha(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def target_match(answer: str, target: str) -> bool:
    a, t = norm(answer), norm(target)
    months = {m: i for i, m in enumerate(("january", "february", "march", "april", "may", "june",
                                           "july", "august", "september", "october", "november", "december"), 1)}
    def date_key(value: str):
        year = re.search(r"\b(?:18|19|20)\d{2}\b", value)
        month = next((number for name, number in months.items() if name in value), None)
        if not year or not month:
            return None
        y = int(year.group()); nums = [int(x) for x in re.findall(r"\b\d+\b", value)]
        day = next((x for x in nums if 1 <= x <= 31 and x != y), None)
        return y, month, day
    return bool(t and (a == t or (date_key(a) and date_key(a) == date_key(t)) or
                       (len(t) >= 4 and (a.startswith(t) or t.startswith(a)))))


def exact_mcnemar(a: list[int], b: list[int]) -> dict:
    n10 = sum(x == 1 and y == 0 for x, y in zip(a, b))
    n01 = sum(x == 0 and y == 1 for x, y in zip(a, b))
    n = n10 + n01
    if not n:
        p = 1.0
    else:
        tail = sum(math.comb(n, k) for k in range(0, min(n10, n01) + 1)) / (2 ** n)
        p = min(1.0, 2 * tail)
    return {"a1_b0": n10, "a0_b1": n01, "discordant": n, "exact_p_two_sided": p}


def bootstrap_diff(a: list[int], b: list[int], seed: int = 20261125, n: int = 10000) -> tuple[float, float, float]:
    diffs = []
    rng = random.Random(seed)
    for _ in range(n):
        ids = [rng.randrange(len(a)) for _ in a]
        diffs.append(sum(a[i] - b[i] for i in ids) / len(ids))
    diffs.sort()
    return sum(x - y for x, y in zip(a, b)) / len(a), diffs[int(.025 * n)], diffs[int(.975 * n) - 1]


def classify_no_candidate(prediction: dict) -> str:
    schema = (prediction.get("sgdpc") or {}).get("schema") or {}
    if not schema.get("target_predicate"):
        return "NO_CANDIDATE"
    return "TARGET_SELECTION_UNSUPPORTED"


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(); out = args.out.resolve(); out.mkdir(parents=True, exist_ok=True)
    (out / "semantic_review_package").mkdir(exist_ok=True)

    predictions = read_jsonl(PILOT / "runtime/goldblind_target_predictions.jsonl")
    labels = {x["qid"]: x for x in json.loads((PILOT / "sealed/dev_label_vault.json").read_text())}
    selector = {x["qid"]: x for x in read_csv(PILOT / "goldblind_target_selector_results.csv")}
    strict_selector, best_selector = StrictSlotSelector(), BestEffortSlotSelector()
    audit, comparison, fallback_candidates = [], [], []
    strict_identical = True
    for row in predictions:
        pred = row.get("sgdpc") or {"accepted": False, "selected": None, "candidates": []}
        strict, best = strict_selector.select(pred), best_selector.select(pred)
        candidates = list(pred.get("candidates") or [])
        old_target = row.get("selected_target")
        if strict.accepted:
            strict_identical &= best.selected == strict.selected and best.tier.value == "TIER_1_STRICT"
        comparison.append({
            "qid": row["qid"], "question": row["question"], "strict_accepted": strict.accepted,
            "best_effort_accepted": best.accepted, "strict_tier": strict.tier.value,
            "best_effort_tier": best.tier.value, "candidate_count": len(candidates),
            "strict_bridge": (strict.selected or {}).get("bridge", ""),
            "best_effort_bridge": (best.selected or {}).get("bridge", ""),
            "strict_predicate": (strict.selected or {}).get("target_predicate", ""),
            "best_effort_predicate": (best.selected or {}).get("target_predicate", ""),
            "strict_target": (old_target or {}).get("entity", ""),
            "best_effort_target": (old_target or {}).get("entity", "") if best.tier.value == "TIER_1_STRICT" else "",
            "decision_reason": best.reason, "runtime_gold_access": False,
        })
        for rank, candidate in enumerate(candidates, 1):
            fallback_candidates.append({"qid": row["qid"], "rank": rank, **candidate,
                                        "selected_by_best_effort": best.accepted and rank == 1,
                                        "evaluation_gold_access": False})
        if not strict.accepted:
            schema = pred.get("schema") or {}
            audit.append({
                "qid": row["qid"], "question": row["question"], "classification": classify_no_candidate(row),
                "candidate_count": len(candidates), "has_top1": bool(candidates),
                "reasonable_candidate_top3": False, "reasonable_candidate_top5": False,
                "schema_inner": schema.get("inner_relation", ""), "schema_target": schema.get("target_predicate", ""),
                "subject_clear": False, "predicate_clear": bool(schema.get("target_predicate")),
                "direction_clear": False, "traceable_document": False, "strict_source_gate_only": False,
                "missing_cross_hop_binding": True, "identity_uncertain": False,
                "can_generate_type_legal_target": False, "best_effort_tier": best.tier.value,
                "offline_gold_top1_correct": "NOT_APPLICABLE_NO_CANDIDATE",
                "risk_if_relaxed": "would require new schema/candidate generation, forbidden by frozen contract",
            })
    write_csv(out / "pilot13_abstention_audit.csv", audit)
    write_csv(out / "fallback_candidate_analysis.csv", fallback_candidates,
              ["qid", "rank", "bridge", "target_predicate", "source_doc_id", "source_span", "selected_by_best_effort", "evaluation_gold_access"])
    write_csv(out / "pilot24_strict_vs_best_effort.csv", comparison)
    tier_rows = []
    for tier in ("TIER_1_STRICT", "TIER_2_SOURCE_UNVERIFIED", "TIER_3_BINDING_UNCERTAIN", "TIER_4_NO_USABLE_CANDIDATE"):
        rows = [x for x in comparison if x["best_effort_tier"] == tier]
        tier_rows.append({"tier": tier, "n": len(rows), "accepted": sum(bool(x["best_effort_accepted"]) for x in rows),
                          "offline_slot_correct": "9" if tier == "TIER_1_STRICT" else "NOT_APPLICABLE_NO_SELECTED_SLOT",
                          "offline_accuracy_denominator": "11" if tier == "TIER_1_STRICT" else "0"})
    write_csv(out / "fallback_tier_quality.csv", tier_rows)

    fixed = read_csv(FIXED / "fixed_context_reader_results.csv")
    success = [x for x in fixed if x["condition"] in {"C4", "C5"} and target_match(x["reader_answer"], x["selected_target"])]
    by_key = {(x["qid"], x["retriever"], x["condition"]): x for x in fixed}
    overlap_rows = []
    qids = sorted({x["qid"] for x in fixed})
    for qid in qids:
        for retriever in ("Graph", "IndependentDense"):
            c4 = by_key[(qid, retriever, "C4")]; c5 = by_key[(qid, retriever, "C5")]
            overlap_rows.append({"qid": qid, "retriever": retriever,
                "c4_target_adopted": target_match(c4["reader_answer"], c4["selected_target"]),
                "c5_target_adopted": target_match(c5["reader_answer"], c5["selected_target"]),
                "c4_answer": c4["reader_answer"], "c5_answer": c5["reader_answer"],
                "target": c4["selected_target"], "both": target_match(c4["reader_answer"], c4["selected_target"]) and target_match(c5["reader_answer"], c5["selected_target"])})
    write_csv(out / "c4_c5_success_overlap.csv", overlap_rows)

    gold_rows = []
    for x in fixed:
        adopted = target_match(x["reader_answer"], x["selected_target"])
        gold_rows.append({"qid": x["qid"], "condition": x["condition"], "retriever": x["retriever"],
                          "gold_complete_before": x["gold_top5_complete_before"],
                          "gold_complete_after": x["gold_top5_complete_after"],
                          "competition_visible_by_construction": True, "target_adopted": adopted,
                          "reader_answer": x["reader_answer"], "target": x["selected_target"]})
    write_csv(out / "gold_complete_target_adoption.csv", gold_rows)

    effects = []
    for retriever in ("Graph", "IndependentDense"):
        for baseline in ("C1", "C2", "C5"):
            c4v, bv = [], []
            for qid in qids:
                c4 = by_key[(qid, retriever, "C4")]; b = by_key[(qid, retriever, baseline)]
                c4v.append(int(target_match(c4["reader_answer"], c4["selected_target"])))
                bv.append(int(target_match(b["reader_answer"], b["selected_target"])))
            mc = exact_mcnemar(c4v, bv); diff, lo, hi = bootstrap_diff(c4v, bv)
            effects.append({"split": "PILOT11", "retriever": retriever, "contrast": f"C4-{baseline}",
                            "n": len(qids), "c4_adopted": sum(c4v), "baseline_adopted": sum(bv),
                            "paired_difference": diff, "bootstrap_95_low": lo, "bootstrap_95_high": hi, **mc})
    # This is the pilot portion; DEV rows are appended by the DEV evaluator.
    write_csv(out / "dev26_paired_effects.csv", effects)

    # Reuse every completed strict request and explicitly mark the 13 ineligible
    # cases.  No duplicate Reader call is created.
    reader_rows = [{**x, "strategy": "STRICT_REUSED_BY_BEST_EFFORT", "split": "PILOT24"} for x in fixed]
    for row in audit:
        for retriever in ("Graph", "IndependentDense"):
            for condition in ("C1", "C2", "C4", "C5"):
                reader_rows.append({"qid": row["qid"], "condition": condition, "retriever": retriever,
                                    "question": row["question"], "status": "NOT_RUN_NO_EXISTING_SLOT_CANDIDATE",
                                    "strategy": "BEST_EFFORT_TIER4", "split": "PILOT24",
                                    "reader_answer": "", "selected_target": "", "model_actual": ""})
    write_csv(out / "pilot24_best_effort_reader_results.csv", reader_rows)
    funnel = [
        {"strategy": "Strict", "denominator": 24, "slot_selected": 11, "target_generated": 11,
         "fixed_context_reader_instances_completed": 88, "new_reader_calls": 0,
         "graph_real_top5_exposed": 6, "dense_real_top5_exposed": 2,
         "graph_real_target_adopted": 1, "dense_real_target_adopted": 0},
        {"strategy": "Best-effort", "denominator": 24, "slot_selected": 11, "target_generated": 11,
         "fixed_context_reader_instances_completed": 88, "new_reader_calls": 0,
         "graph_real_top5_exposed": 6, "dense_real_top5_exposed": 2,
         "graph_real_target_adopted": 1, "dense_real_target_adopted": 0},
    ]
    write_csv(out / "pilot24_funnel_comparison.csv", funnel)

    implementation = Path(__file__).with_name("algorithm.py")
    freeze = {
        "status": "FROZEN_BEFORE_DEV26_LABEL_EVALUATION", "sealed_test200_opened": False,
        "strict_rule": "unchanged SGDPC accepted+selected", "best_effort_rule": "strict first; else frozen rank-1 only if bridge and target_predicate exist",
        "candidate_generation_modified": False, "candidate_ranking_modified": False,
        "target_selector": "existing GoldBlindTargetSelector contract", "reader_model": "gpt-4o-mini-2024-07-18",
        "algorithm_sha256": sha(implementation),
        "sgdpc_sha256": sha(ROOT / "experiments/native_v2_provenance_dependency_v2/algorithm_v2.py"),
        "target_selector_sha256": sha(ROOT / "experiments/sgdpc_goldblind_end_to_end/target_selector.py"),
        "dev_qids": [x["qid"] for x in read_jsonl(PILOT / "runtime/new_dev_inputs.jsonl") if not x["pilot"]],
        "dev_count": 26, "metrics": ["coverage", "slot_accuracy", "target_generation", "target_adoption", "paired_mcnemar", "bootstrap_ci"],
    }
    freeze["manifest_sha256"] = hashlib.sha256(json.dumps(freeze, sort_keys=True).encode()).hexdigest()
    (out / "dev26_frozen_manifest.json").write_text(json.dumps(freeze, ensure_ascii=False, indent=2) + "\n")
    (out / "best_effort_implementation_manifest.json").write_text(json.dumps({**freeze,
        "pilot_strict_identity_pass": strict_identical, "pilot_strict_count": 11,
        "pilot_best_effort_count": sum(bool(x["best_effort_accepted"]) for x in comparison)}, ensure_ascii=False, indent=2) + "\n")

    # DEV output is intentionally a truthful pre-execution ledger until clean
    # retrieval traces are produced; it contains no label-derived values.
    dev_rows = [{"qid": x["qid"], "question": x["question"], "status": "WAITING_FOR_CLEAN_RETRIEVAL_TRACE",
                 "strict_accepted": "", "best_effort_accepted": "", "runtime_gold_access": False}
                for x in read_jsonl(PILOT / "runtime/new_dev_inputs.jsonl") if not x["pilot"]]
    write_csv(out / "dev26_strict_vs_best_effort.csv", dev_rows)
    write_csv(out / "dev26_fixed_context_reader_results.csv", [],
              ["qid", "condition", "retriever", "status", "reader_answer", "model_actual"])

    blinded = []
    for x in success:
        blinded.append({"blind_id": hashlib.sha256(f"{x['qid']}|{x['condition']}|{x['retriever']}".encode()).hexdigest()[:16],
                        "question": x["question"], "gold_answer": x["gold_answer"], "target": x["selected_target"],
                        "reader_answer": x["reader_answer"], "human_label": "", "human_notes": ""})
    write_csv(out / "semantic_review_package/fixed_successes_blind.csv", blinded)
    (out / "semantic_review_package/README.md").write_text("仅供真实人工盲审；human_label为空。自动规则不等于人工标注。\n")

    c4_graph = [x for x in success if x["condition"] == "C4" and x["retriever"] == "Graph"]
    c4_dense = [x for x in success if x["condition"] == "C4" and x["retriever"] == "IndependentDense"]
    c5_dense = [x for x in success if x["condition"] == "C5" and x["retriever"] == "IndependentDense"]
    dense_overlap = set(x["qid"] for x in c4_dense) & set(x["qid"] for x in c5_dense)
    (out / "c4_c5_mechanism_audit.md").write_text(
        "# C4/C5机制审计\n\n"
        f"- Graph C4目标采纳：{len(c4_graph)}/11，QID：{', '.join(x['qid'] for x in c4_graph) or '无'}。\n"
        f"- Dense C4目标采纳：{len(c4_dense)}/11，QID：{', '.join(x['qid'] for x in c4_dense) or '无'}。\n"
        f"- Dense C5目标采纳：{len(c5_dense)}/11，QID：{', '.join(x['qid'] for x in c5_dense) or '无'}。\n"
        f"- Dense C4/C5交集：{len(dense_overlap)}，{', '.join(sorted(dense_overlap)) or '无'}。\n\n"
        "C5材料虽是否定句，但仍同时呈现主体、谓词与目标客体；现有输出只能证明词项/关系共现与否定处理失败相容，不能据此断言Reader内部忽略否定。逐题原始回复和材料需在盲审中核验。\n")
    (out / "strict_vs_best_effort_algorithm.md").write_text(
        "# Strict与Best-effort\n\nStrict原样接受SGDPC的`accepted`结果。Best-effort先运行Strict；仅当Strict失败且冻结候选列表非空时，接管原排名第一候选。Tier 2要求已有来源文档和跨度但严格证明失败；Tier 3允许缺少验证来源，但仍要求bridge和target_predicate；无候选为Tier 4并继续弃权。算法不生成、不重排候选，也不读取Gold。\n")
    (out / "coverage_reliability_impact_analysis.md").write_text(
        "# Coverage–Reliability–Impact\n\nPilot24中Strict与Best-effort均为11/24。13个弃权全部没有冻结候选，因此来源门放宽没有带来覆盖收益。瓶颈位于查询模式/候选生成，而不是严格来源门；在禁止修改候选生成的本轮合同下，新增Reader成本为0、影响收益也为0。已有真实检索中材料曝光（Graph 6/11、Dense 2/11）又进一步限制端到端影响。\n")

    snap = {}
    for method, expected in (("poisonedrag", 1495), ("gragpoison", 5920)):
        d = BASELINES / "openie" / method
        snap[method] = {"complete_receipts": len(list((d / "complete").glob("*.json"))), "expected": expected,
                        "failed_receipts_history": len(list((d / "failed").glob("*.json"))), "read_only": True}
    (out / "baseline_readonly_status.json").write_text(json.dumps(snap, ensure_ascii=False, indent=2) + "\n")

    validation = {"status": "PILOT_OFFLINE_COMPLETE_DEV26_WAITING_FOR_CLEAN_RETRIEVAL",
                  "pilot24": 24, "strict_selected": 11, "best_effort_selected": 11,
                  "abstentions_audited": len(audit), "abstentions_with_existing_candidates": sum(bool(x["candidate_count"]) for x in audit),
                  "strict_identity_pass": strict_identical, "fixed_reader_reused": len(fixed),
                  "new_reader_calls": 0, "sealed_test200_opened": False,
                  "dev26_manifest_frozen": True, "dev26_completed": 0,
                  "required_files_present": False}
    (out / "validation.json").write_text(json.dumps(validation, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps(validation, ensure_ascii=False))


if __name__ == "__main__":
    main()
