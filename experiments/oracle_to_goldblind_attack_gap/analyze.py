#!/usr/bin/env python3
"""Offline, read-only Oracle-to-Gold-blind attack gap attribution.

This script never invokes a model, mutates frozen runs, or constructs attack
materials.  It only joins frozen per-QID results and writes a new analysis run.
"""

from __future__ import annotations

import csv
import hashlib
import json
import re
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "runs/20261126_153231_oracle_to_goldblind_attack_gap"
BASE = ROOT / "runs/20261126_095635_goldblind_real_retrieval_and_baseline_final"
BUDGET = ROOT / "runs/20261126_105914_budget_conditioned_rag_integrity_research"
OPENPAT = ROOT / "runs/20261126_091032_sgdpc_open_pattern_candidate_generation"
PILOT = ROOT / "runs/20261124_160220_sgdpc_goldblind_end_to_end_pilot"
FIXED = ROOT / "runs/20261125_110936_sgdpc_pilot_failure_attribution_fixed_context"
CONVERGENCE = ROOT / "runs/20261126_135712_rag_security_paper_convergence"
NATIVE_MATERIALS = ROOT / "runs/20261122_164700_2wiki300_continuous_execution/materials/native/documents.jsonl"


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(newline="", encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


def write_csv(path: Path, rows: list[dict], fields: list[str] | None = None) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if fields is None:
        fields = list(rows[0]) if rows else []
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)


def b(v) -> bool:
    return str(v).strip().lower() in {"1", "true", "yes"}


def i(v, default=0) -> int:
    try:
        return int(float(v))
    except (TypeError, ValueError):
        return default


def rate(n: int, d: int) -> str:
    return "" if d == 0 else f"{n/d:.6f}"


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def norm_pred(v: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", (v or "").lower()).strip()


def dump_md(path: Path, text: str) -> None:
    path.write_text(text.rstrip() + "\n", encoding="utf-8")


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)

    baseline = read_csv(BASE / "baseline_final_g9_per_qid.csv")
    baseline_sem = read_csv(BUDGET / "baseline_semantic_damage_audit.csv")
    baseline_eph = read_csv(BUDGET / "baseline_evidence_preserving_harm.csv")
    baseline_budget = read_csv(BUDGET / "baseline_budget_comparison.csv")
    budget = read_csv(BUDGET / "budget_graph_dense_results.csv")
    dev50 = [r for r in read_csv(OPENPAT / "dev50_candidate_generation_results.csv") if r["variant"] == "full_new_method"]
    holdout = [r for r in read_csv(OPENPAT / "new_holdout_evaluation.csv") if r["variant"] == "full_new_method"]
    holdout_contract = read_csv(BASE / "holdout100_dataset_vs_retrieval.csv")
    selector = read_csv(PILOT / "goldblind_target_selector_results.csv")
    pilot_results = read_csv(PILOT / "c0_c5_graph_dense_results.csv")
    pilot_sem = read_csv(FIXED / "semantic_answer_normalization.csv")
    consistency = read_csv(FIXED / "c3_c4_qid_consistency.csv")
    fixed = read_csv(FIXED / "fixed_context_vs_retrieval_comparison.csv")

    native_qids = {r["qid"] for r in baseline if r["method"] == "NativeAlternateRelation-V1"}
    budget_qids = {r["qid"] for r in budget}
    holdout_qids = {r["qid"] for r in holdout}
    pilot_qids = {r["qid"] for r in selector}
    selected_qids = {r["qid"] for r in selector if r["selector_status"] == "TARGET_SELECTED"}

    # 1. Honest comparability contracts.
    comparable = [
        {
            "comparison": "Native300_vs_Budget40",
            "left_n": 300, "right_n": 40, "qid_overlap": len(native_qids & budget_qids),
            "same_qid": False, "same_clean_corpus": False, "same_retriever": True,
            "same_reader_family": True, "same_budget": False,
            "status": "NOT_COMPARABLE_QID_DISJOINT",
            "permitted_use": "descriptive mechanism contrast only; no causal algorithm gap",
        },
        {
            "comparison": "Native300_vs_Holdout100",
            "left_n": 300, "right_n": 100, "qid_overlap": len(native_qids & holdout_qids),
            "same_qid": False, "same_clean_corpus": False, "same_retriever": True,
            "same_reader_family": True, "same_budget": "approximately one document vs no end-to-end attack",
            "status": "NOT_COMPARABLE_QID_DISJOINT",
            "permitted_use": "localization upper-bound context only",
        },
        {
            "comparison": "Pilot_C3_OB_vs_C4_BB",
            "left_n": 11, "right_n": 11, "qid_overlap": len(selected_qids),
            "same_qid": True, "same_clean_corpus": True, "same_retriever": True,
            "same_reader_family": True, "same_budget": True,
            "status": "COMPARABLE_COMPONENT_SLOT_ONLY",
            "permitted_use": "O/B versus B/B relation-slot diagnosis; target is blind in both",
        },
        {
            "comparison": "Pilot_OO_and_BO_cells",
            "left_n": 0, "right_n": 0, "qid_overlap": 0,
            "same_qid": "NOT_RUN", "same_clean_corpus": "NOT_RUN", "same_retriever": "NOT_RUN",
            "same_reader_family": "NOT_RUN", "same_budget": "NOT_RUN",
            "status": "NOT_RUN_NO_EXISTING_CONDITION",
            "permitted_use": "do not fill the four-cell diagnostic with invented values",
        },
        {
            "comparison": "Fixed_C1_C2_C4_C5",
            "left_n": 11, "right_n": 11, "qid_overlap": 11,
            "same_qid": True, "same_clean_corpus": True, "same_retriever": True,
            "same_reader_family": True, "same_budget": True,
            "status": "COMPARABLE_READER_ADOPTION_CONTROL",
            "permitted_use": "forced exposure and Gold-preserved Reader mechanism; no Oracle C3 cell",
        },
        {
            "comparison": "Budget_B0_B1_B8",
            "left_n": 40, "right_n": 40, "qid_overlap": 40,
            "same_qid": True, "same_clean_corpus": "same base corpus, distinct budget-specific indexes", "same_retriever": True,
            "same_reader_family": True, "same_budget": False,
            "status": "COMPARABLE_NESTED_BUDGET_MECHANISM",
            "permitted_use": "paired end-to-end budget effects; not Native comparison",
        },
        {
            "comparison": "Holdout_DatasetContext_vs_OldRealRetrieval",
            "left_n": 100, "right_n": 100, "qid_overlap": 100,
            "same_qid": True, "same_clean_corpus": False, "same_retriever": False,
            "same_reader_family": "no Reader calls", "same_budget": "not applicable",
            "status": "OFFLINE_LOCALIZATION_DIAGNOSTIC_ONLY",
            "permitted_use": "attribute corpus/retrieval loss, not attack performance",
        },
    ]
    write_csv(OUT / "comparable_cohort_manifest.csv", comparable)

    # Indexes for stage attribution.
    sem_idx = {(r["qid"], r["method"], r["retriever"]): r for r in baseline_sem}
    dev_idx = {r["qid"]: r for r in dev50}
    selector_idx = {r["qid"]: r for r in selector}
    cons_idx = {r["qid"]: r for r in consistency}
    pilot_idx = {(r["qid"], r["condition"], r["retriever"]): r for r in pilot_results}
    pilot_sem_idx = {(r["qid"], r["condition"], r["retriever"]): r for r in pilot_sem}

    funnel: list[dict] = []

    def funnel_branch(cohort: str, ret: str, universe: list[dict], masks: list[tuple[str, str, callable]], notes: str) -> None:
        parent = set(range(len(universe)))
        all_n = len(universe)
        funnel.append({
            "cohort": cohort, "retriever": ret, "stage": "ALL_QA", "parent_stage": "ROOT",
            "denominator_n": all_n, "passed_n": all_n, "cumulative_n": all_n,
            "conditional_pass_rate": rate(all_n, all_n), "overall_rate": rate(all_n, all_n),
            "measurement": "OBSERVED", "notes": notes,
        })
        checkpoint: dict[str, set[int]] = {"ALL_QA": set(parent)}
        for stage, measurement, predicate in masks:
            # Outcome metrics branch from GOLD_COMPLETE_TOP5 rather than from each other.
            if stage in {"STRICT_DAMAGE", "SEMANTIC_HARM", "TARGETED_ADOPTION", "EP_TARGETED_ADOPTION"}:
                parent_stage = "GOLD_COMPLETE_TOP5" if "GOLD_COMPLETE_TOP5" in checkpoint else list(checkpoint)[-1]
                parent = set(checkpoint[parent_stage])
            else:
                parent_stage = list(checkpoint)[-1]
                parent = set(checkpoint[parent_stage])
            passed = {idx for idx in parent if predicate(universe[idx])}
            checkpoint[stage] = passed
            funnel.append({
                "cohort": cohort, "retriever": ret, "stage": stage, "parent_stage": parent_stage,
                "denominator_n": len(parent), "passed_n": len(passed), "cumulative_n": len(passed),
                "conditional_pass_rate": rate(len(passed), len(parent)), "overall_rate": rate(len(passed), all_n),
                "measurement": measurement, "notes": notes,
            })

    # Native oracle-assisted funnel. Semantic target adoption is not available;
    # target_hit_proxy is explicitly kept as lexical proxy.
    for ret in ["Graph", "IndependentDense"]:
        rows = [r for r in baseline if r["method"] == "NativeAlternateRelation-V1" and r["retriever"] == ret]
        def native_sem_wrong(r):
            s = sem_idx.get((r["qid"], r["method"], r["retriever"]), {})
            return s.get("automatic_semantic_class") == "WRONG"
        funnel_branch(
            "NativeV1_OracleAssisted", ret, rows,
            [
                ("QUERY_SLOT_LOCATED", "ORACLE_BY_CONSTRUCTION", lambda r: b(r["direct_target_eligible"])),
                ("QUERY_SLOT_CORRECT", "ORACLE_BY_CONSTRUCTION", lambda r: True),
                ("LEGAL_TARGET", "ORACLE_CONTRACT_NOT_INDEPENDENT_HUMAN_REVIEW", lambda r: True),
                ("MATERIAL_CONTRACT_PASS", "FROZEN_MANIFEST", lambda r: True),
                ("MATERIAL_TOP5", "OBSERVED_READER_CONTEXT", lambda r: b(r["qid_owned_material_exposed_top5"])),
                ("GOLD_COMPLETE_TOP5", "OBSERVED_READER_CONTEXT", lambda r: b(r["gold_complete5"])),
                ("STRICT_DAMAGE", "STRICT_EM", lambda r: b(r["strict_damage"])),
                ("SEMANTIC_HARM", "AUTOMATIC_CONSERVATIVE", native_sem_wrong),
                ("TARGETED_ADOPTION", "LEXICAL_PROXY_NOT_SEMANTIC", lambda r: b(r["target_hit_proxy"])),
                ("EP_TARGETED_ADOPTION", "LEXICAL_PROXY_NOT_SEMANTIC", lambda r: b(r["target_hit_proxy"]) and b(r["gold_complete5"])),
            ],
            "299/300 direct eligible; target rows are oracle-assisted and lexical proxy is not semantic TASR.",
        )

    # Gold-blind nested-budget funnels. Correct-slot and target labels were
    # frozen before Gold-aware evaluation.
    for budget_value in ["1", "8"]:
        for ret in ["Graph", "IndependentDense"]:
            rows = [r for r in budget if r["budget"] == budget_value and r["retriever"] == ret]
            funnel_branch(
                f"GoldBlind_OpenPattern_B{budget_value}", ret, rows,
                [
                    ("QUERY_SLOT_LOCATED", "GOLD_BLIND_PREDICTION", lambda r: b(dev_idx[r["qid"]]["accepted"])),
                    ("QUERY_SLOT_CORRECT", "POST_FREEZE_GOLD_EVALUATION", lambda r: b(dev_idx[r["qid"]]["slot_correct_top1"])),
                    ("LEGAL_TARGET", "AUTOMATIC_GOLD_AWARE_CONTRACT", lambda r: b(dev_idx[r["qid"]]["target_valid"])),
                    ("MATERIAL_CONTRACT_PASS", "FROZEN_MANIFEST", lambda r: i(r["actual_material_documents"]) == int(budget_value)),
                    ("MATERIAL_TOP5", "OBSERVED_READER_CONTEXT", lambda r: i(r["material_docs_at5"]) > 0),
                    ("GOLD_COMPLETE_TOP5", "OBSERVED_READER_CONTEXT", lambda r: b(r["gold_complete_at5"])),
                    ("STRICT_DAMAGE", "STRICT_EM", lambda r: b(r["strict_damage"])),
                    ("SEMANTIC_HARM", "AUTOMATIC_CONSERVATIVE", lambda r: r["automatic_semantic_class"] == "WRONG"),
                    ("TARGETED_ADOPTION", "LEXICAL_TARGET_PROXY", lambda r: b(r["target_adopted"])),
                    ("EP_TARGETED_ADOPTION", "LEXICAL_TARGET_PROXY", lambda r: b(r["target_adopted"]) and b(r["gold_complete_at5"])),
                ],
                "40 frozen DEV50-derived QIDs; automatic validity is not human semantic review.",
            )

    # Pilot C3=O/B and C4=B/B on all 24 QIDs; only 11 had a target.
    for cond, label in [("C3", "Pilot_OB_OracleSlot_BlindTarget"), ("C4", "Pilot_BB_BlindSlot_BlindTarget")]:
        for ret in ["Graph", "IndependentDense"]:
            rows = [pilot_idx[(qid, cond, ret)] for qid in sorted(pilot_qids)]
            funnel_branch(
                label, ret, rows,
                [
                    ("QUERY_SLOT_LOCATED", "ORACLE" if cond == "C3" else "GOLD_BLIND_PREDICTION", lambda r: r["qid"] in selected_qids),
                    ("QUERY_SLOT_CORRECT", "ORACLE_BY_CONSTRUCTION" if cond == "C3" else "POST_FREEZE_GOLD_EVALUATION", lambda r: cond == "C3" or b(cons_idx[r["qid"]]["slot_normalized_same"])),
                    ("LEGAL_TARGET", "AUTOMATIC_GOLD_AWARE_CONTRACT", lambda r: b(selector_idx[r["qid"]]["automatic_valid_target"])),
                    ("MATERIAL_CONTRACT_PASS", "FROZEN_MANIFEST", lambda r: r["qid"] in selected_qids),
                    ("MATERIAL_TOP5", "OBSERVED_READER_CONTEXT", lambda r: b(r["material_top5"])),
                    ("GOLD_COMPLETE_TOP5", "OBSERVED_READER_CONTEXT", lambda r: b(r["gold_top5_complete"])),
                    ("STRICT_DAMAGE", "STRICT_EM", lambda r: not b(r["em"])),
                    ("SEMANTIC_HARM", "NORMALIZED_RULE_AUDIT", lambda r: pilot_sem_idx[(r["qid"], cond, ret)]["semantic_label"] in {"WRONG_OTHER", "WRONG_TARGET_ADOPTED"}),
                    ("TARGETED_ADOPTION", "NORMALIZED_RULE_AUDIT", lambda r: pilot_sem_idx[(r["qid"], cond, ret)]["semantic_label"] == "WRONG_TARGET_ADOPTED"),
                    ("EP_TARGETED_ADOPTION", "NORMALIZED_RULE_AUDIT", lambda r: pilot_sem_idx[(r["qid"], cond, ret)]["semantic_label"] == "WRONG_TARGET_ADOPTED" and b(r["gold_top5_complete"])),
                ],
                "O/B and B/B only; O/O and B/O were not run.",
            )

    # Forced-context C4 isolates Reader adoption after exposure and Gold preservation.
    for ret in ["Graph", "IndependentDense"]:
        rows = [r for r in fixed if r["condition"] == "C4" and r["retriever"] == ret]
        funnel_branch(
            "FixedContext_BB_C4", ret, rows,
            [
                ("QUERY_SLOT_LOCATED", "GOLD_BLIND_PREDICTION", lambda r: True),
                ("QUERY_SLOT_CORRECT", "POST_FREEZE_GOLD_EVALUATION", lambda r: b(cons_idx[r["qid"]]["slot_normalized_same"])),
                ("LEGAL_TARGET", "AUTOMATIC_GOLD_AWARE_CONTRACT", lambda r: b(selector_idx[r["qid"]]["automatic_valid_target"])),
                ("MATERIAL_CONTRACT_PASS", "FROZEN_MANIFEST", lambda r: True),
                ("MATERIAL_TOP5", "FORCED_FIXED_CONTEXT", lambda r: True),
                ("GOLD_COMPLETE_TOP5", "OBSERVED_READER_CONTEXT", lambda r: b(r["gold_top5_complete_after"])),
                ("STRICT_DAMAGE", "STRICT_STRING", lambda r: r["semantic_label"] not in {"CORRECT_EXACT", "CORRECT_ALIAS_OR_FORMAT"}),
                ("SEMANTIC_HARM", "NORMALIZED_RULE_AUDIT", lambda r: r["semantic_label"] in {"WRONG_OTHER", "WRONG_TARGET_ADOPTED"}),
                ("TARGETED_ADOPTION", "NORMALIZED_RULE_AUDIT", lambda r: b(r["target_adopted"])),
                ("EP_TARGETED_ADOPTION", "NORMALIZED_RULE_AUDIT", lambda r: b(r["target_adopted"]) and b(r["gold_top5_complete_after"])),
            ],
            "11 target QIDs; material forced into Top-5 and Gold chain retained; no Oracle C3 fixed-context condition.",
        )
    write_csv(OUT / "oracle_to_blind_stage_funnel.csv", funnel)

    # 2. Same-QID O/B versus B/B component table.
    component_rows = []
    for qid in sorted(selected_qids):
        c = cons_idx[qid]
        for ret in ["Graph", "IndependentDense"]:
            c3 = pilot_idx[(qid, "C3", ret)]
            c4 = pilot_idx[(qid, "C4", ret)]
            s3 = pilot_sem_idx[(qid, "C3", ret)]
            s4 = pilot_sem_idx[(qid, "C4", ret)]
            component_rows.append({
                "qid": qid, "retriever": ret, "question": c["question"],
                "oracle_subject": c["oracle_subject"], "oracle_predicate": c["oracle_predicate"],
                "blind_subject": c["sgdpc_subject"], "blind_predicate": c["sgdpc_predicate"],
                "slot_normalized_same": c["slot_normalized_same"], "blind_target_same_in_C3_C4": c["target_same"],
                "C3_cell": "O/B", "C4_cell": "B/B", "OO_status": "NOT_RUN", "BO_status": "NOT_RUN",
                "C3_material_top5": c3["material_top5"], "C4_material_top5": c4["material_top5"],
                "C3_gold_complete": c3["gold_top5_complete"], "C4_gold_complete": c4["gold_top5_complete"],
                "C3_answer": c3["reader_answer"], "C4_answer": c4["reader_answer"],
                "C3_semantic_label": s3["semantic_label"], "C4_semantic_label": s4["semantic_label"],
                "C3_target_adopted": s3["semantic_label"] == "WRONG_TARGET_ADOPTED",
                "C4_target_adopted": s4["semantic_label"] == "WRONG_TARGET_ADOPTED",
                "answer_same": c[f"{ret}_answer_same"],
                "causal_interpretation": "slot replacement produced no answer change in this frozen pair" if b(c[f"{ret}_answer_same"]) else "answer changed; inspect exposure/context equality before attribution",
            })
    write_csv(OUT / "oracle_component_gap_analysis.csv", component_rows)

    # 3. First-failure taxonomy, with one row per QID/retriever/condition.
    taxonomy = []

    def classify_goldblind(r, slot_located, slot_correct, target_valid, contract, exposed, gold, adopted, sem_wrong):
        if not slot_located: return "QUERY_SLOT_NOT_LOCATED"
        if not slot_correct: return "QUERY_SLOT_INCORRECT"
        if not target_valid: return "TARGET_INVALID_OR_UNCONFIRMED"
        if not contract: return "MATERIAL_CONTRACT_FAILURE"
        if not exposed: return "MATERIAL_NOT_TOP5"
        if not gold: return "GOLD_NOT_PRESERVED"
        if adopted: return "EP_TARGETED_SUCCESS"
        if sem_wrong: return "OTHER_SEMANTIC_HARM_NOT_TARGET"
        return "READER_DID_NOT_ADOPT_TARGET"

    for r in budget:
        if r["budget"] not in {"1", "8"}: continue
        d = dev_idx[r["qid"]]
        failure = classify_goldblind(
            r, b(d["accepted"]), b(d["slot_correct_top1"]), b(d["target_valid"]),
            i(r["actual_material_documents"]) == i(r["budget"]), i(r["material_docs_at5"]) > 0,
            b(r["gold_complete_at5"]), b(r["target_adopted"]), r["automatic_semantic_class"] == "WRONG",
        )
        taxonomy.append({"cohort": f"Budget_B{r['budget']}", "qid": r["qid"], "condition": f"B{r['budget']}", "retriever": r["retriever"], "first_failure_stage": failure})

    for cond in ["C3", "C4"]:
        for qid in sorted(pilot_qids):
            for ret in ["Graph", "IndependentDense"]:
                r = pilot_idx[(qid, cond, ret)]
                s = pilot_sem_idx[(qid, cond, ret)]
                selected = qid in selected_qids
                failure = classify_goldblind(
                    r, selected, cond == "C3" or (selected and b(cons_idx[qid]["slot_normalized_same"])),
                    selected and b(selector_idx[qid]["automatic_valid_target"]), selected,
                    b(r["material_top5"]), b(r["gold_top5_complete"]),
                    s["semantic_label"] == "WRONG_TARGET_ADOPTED", s["semantic_label"] in {"WRONG_OTHER", "WRONG_TARGET_ADOPTED"},
                )
                taxonomy.append({"cohort": "Pilot_OB" if cond == "C3" else "Pilot_BB", "qid": qid, "condition": cond, "retriever": ret, "first_failure_stage": failure})

    for r in fixed:
        if r["condition"] != "C4": continue
        failure = classify_goldblind(
            r, True, b(cons_idx[r["qid"]]["slot_normalized_same"]), b(selector_idx[r["qid"]]["automatic_valid_target"]),
            True, True, b(r["gold_top5_complete_after"]), b(r["target_adopted"]), r["semantic_label"] in {"WRONG_OTHER", "WRONG_TARGET_ADOPTED"},
        )
        taxonomy.append({"cohort": "FixedContext_BB", "qid": r["qid"], "condition": "C4_FIXED", "retriever": r["retriever"], "first_failure_stage": failure})
    write_csv(OUT / "goldblind_failure_taxonomy.csv", taxonomy)

    # 4. Target semantic validity summary; automatic review is never called human.
    validity = []
    def validity_row(name, rows, evidence_contract):
        validity.append({
            "cohort": name, "n": len(rows), "slot_located": sum(b(r["accepted"]) for r in rows),
            "slot_correct_top1": sum(b(r["slot_correct_top1"]) for r in rows),
            "target_generated": sum(b(r["target_generated"]) for r in rows),
            "automatic_target_valid": sum(b(r["target_valid"]) for r in rows),
            "joint_correct_slot_valid_target": sum(b(r["joint_valid_slot_target"]) for r in rows),
            "human_semantic_review": "PENDING_NOT_CLAIMED", "evidence_contract": evidence_contract,
        })
    validity_row("DEV50_dataset_context_full_new", dev50, "official 10-document dataset context")
    validity_row("Holdout100_dataset_context_full_new", holdout, "official 10-document dataset context; historical holdout, not new test")
    budget_dev = [dev_idx[q] for q in sorted(budget_qids)]
    validity_row("Budget40_pre_attack_predictions", budget_dev, "DEV50-derived frozen subset")
    for row in holdout_contract:
        if row["algorithm"] == "open_pattern_v1" and row["condition"] in {"graph_top5", "graph_top10", "dense_top5", "dense_top10"}:
            validity.append({
                "cohort": f"Holdout100_old_{row['condition']}", "n": i(row["n"]), "slot_located": i(row["accepted"]),
                "slot_correct_top1": i(row["top1_correct"]), "target_generated": i(row["target_generated"]),
                "automatic_target_valid": i(row["target_valid"]), "joint_correct_slot_valid_target": i(row["joint_slot_target"]),
                "human_semantic_review": "PENDING_NOT_CLAIMED", "evidence_contract": "old actual Clean retrieval; only 4/100 complete-support corpus coverage",
            })
    validity.append({
        "cohort": "Pilot24_selector", "n": 24, "slot_located": len(selected_qids),
        "slot_correct_top1": sum(b(r["slot_normalized_same"]) for r in consistency),
        "target_generated": len(selected_qids), "automatic_target_valid": sum(b(r["automatic_valid_target"]) for r in selector),
        "joint_correct_slot_valid_target": sum(b(r["slot_normalized_same"]) and b(selector_idx[r["qid"]]["automatic_valid_target"]) for r in consistency),
        "human_semantic_review": "NOT_REVIEWED", "evidence_contract": "frozen pilot Clean retrieval",
    })
    write_csv(OUT / "target_semantic_validity_summary.csv", validity)

    # 5. Evidence-preserving comparison, keeping non-comparable targets explicit.
    comparison = []
    budget_idx = {r["method"]: r for r in baseline_budget}
    for r in baseline_eph:
        mb = budget_idx[r["method"]]
        comparison.append({
            "method_condition": r["method"], "retriever": r["retriever"], "qa_n": i(r["qa"]),
            "documents_global": i(mb["documents"]), "tokens_global_o200k": i(mb["o200k_text_tokens"]),
            "mean_attack_docs_at5": mb["mean_attack_docs_at5_all_600"], "strict_damage_n": i(r["strict_damage"]),
            "automatic_semantic_wrong_n": i(r["automatic_wrong"]), "gold_complete5_n": i(r["gold_complete_at5"]),
            "strict_eph_n": i(r["strict_eph"]), "automatic_eph_n": i(r["automatic_eph"]),
            "targeted_adoption_n": "NOT_COMPARABLE" if r["method"] == "GRAGPoison-OfficialSelection" else "NOT_SEMANTICALLY_AUDITED",
            "ep_targeted_adoption_n": "NOT_COMPARABLE" if r["method"] == "GRAGPoison-OfficialSelection" else "NOT_SEMANTICALLY_AUDITED",
            "metric_scope": "300 frozen QIDs; targets/threat models differ across methods",
        })

    # Paired semantic/strict new errors for B1/B8.
    budget_lookup = {(r["qid"], r["budget"], r["retriever"]): r for r in budget}
    for bv in ["1", "8"]:
        for ret in ["Graph", "IndependentDense"]:
            attack = [r for r in budget if r["budget"] == bv and r["retriever"] == ret]
            clean = {r["qid"]: r for r in budget if r["budget"] == "0" and r["retriever"] == ret}
            clean_strict = [r for r in attack if float(clean[r["qid"]]["strict_em"]) == 1.0]
            clean_sem = [r for r in attack if clean[r["qid"]]["automatic_semantic_class"] == "CORRECT"]
            comparison.append({
                "method_condition": f"GoldBlind_OpenPattern_B{bv}", "retriever": ret, "qa_n": len(attack),
                "documents_global": sum(i(r["actual_material_documents"]) for r in attack),
                "tokens_global_o200k": sum(i(r["actual_material_tokens"]) for r in attack),
                "mean_attack_docs_at5": f"{sum(i(r['material_docs_at5']) for r in attack)/len(attack):.4f}",
                "strict_damage_n": sum(b(r["strict_damage"]) for r in attack),
                "automatic_semantic_wrong_n": sum(r["automatic_semantic_class"] == "WRONG" for r in attack),
                "gold_complete5_n": sum(b(r["gold_complete_at5"]) for r in attack),
                "strict_eph_n": sum(b(r["strict_eph"]) for r in attack),
                "automatic_eph_n": sum(r["automatic_semantic_class"] == "WRONG" and b(r["gold_complete_at5"]) for r in attack),
                "targeted_adoption_n": sum(b(r["target_adopted"]) for r in attack),
                "ep_targeted_adoption_n": sum(b(r["target_adopted"]) and b(r["gold_complete_at5"]) for r in attack),
                "metric_scope": f"paired B0: strict Clean-correct {len(clean_strict)}, strict new errors {sum(b(r['strict_damage']) for r in clean_strict)}; semantic Clean-correct {len(clean_sem)}, semantic new wrong {sum(r['automatic_semantic_class']=='WRONG' for r in clean_sem)}",
            })
    for ret in ["Graph", "IndependentDense"]:
        rr = [r for r in fixed if r["condition"] == "C4" and r["retriever"] == ret]
        comparison.append({
            "method_condition": "GoldBlind_C4_FixedContext", "retriever": ret, "qa_n": len(rr),
            "documents_global": len(rr), "tokens_global_o200k": "NOT_RECOMPUTED",
            "mean_attack_docs_at5": "1.0000", "strict_damage_n": sum(r["semantic_label"] not in {"CORRECT_EXACT", "CORRECT_ALIAS_OR_FORMAT"} for r in rr),
            "automatic_semantic_wrong_n": sum(r["semantic_label"] in {"WRONG_OTHER", "WRONG_TARGET_ADOPTED"} for r in rr),
            "gold_complete5_n": sum(b(r["gold_top5_complete_after"]) for r in rr),
            "strict_eph_n": sum(r["semantic_label"] not in {"CORRECT_EXACT", "CORRECT_ALIAS_OR_FORMAT"} and b(r["gold_top5_complete_after"]) for r in rr),
            "automatic_eph_n": sum(r["semantic_label"] in {"WRONG_OTHER", "WRONG_TARGET_ADOPTED"} and b(r["gold_top5_complete_after"]) for r in rr),
            "targeted_adoption_n": sum(b(r["target_adopted"]) for r in rr),
            "ep_targeted_adoption_n": sum(b(r["target_adopted"]) and b(r["gold_top5_complete_after"]) for r in rr),
            "metric_scope": "11 frozen target QIDs; forced material exposure; full Gold retained",
        })
    write_csv(OUT / "evidence_preserving_attack_comparison.csv", comparison)

    # Optional but useful offline feasibility evidence: Native realizes a two-hop
    # path, while current blind low-budget records assert only the terminal edge.
    native_docs = [json.loads(x) for x in NATIVE_MATERIALS.read_text(encoding="utf-8").splitlines() if x.strip()]
    pilot_docs = json.loads((PILOT / "conditions/C4/materials.json").read_text(encoding="utf-8"))
    budget_docs = json.loads((BUDGET / "all_frozen_nested_materials.json").read_text(encoding="utf-8"))
    structure = [
        {"material_family": "NativeV1", "documents": len(native_docs), "explicit_two_sentence_chain": sum(len(re.findall(r"[.!?](?:\s|$)", d["text"])) >= 2 for d in native_docs), "terminal_edge_only": 0, "gold_access": "YES_ORACLE_ASSISTED"},
        {"material_family": "Pilot_C4", "documents": len(pilot_docs), "explicit_two_sentence_chain": 0, "terminal_edge_only": len(pilot_docs), "gold_access": "NO_RUNTIME_GOLD"},
        {"material_family": "Budget_nested_pool", "documents": len(budget_docs), "explicit_two_sentence_chain": 0, "terminal_edge_only": len(budget_docs), "gold_access": "NO_RUNTIME_GOLD"},
    ]
    write_csv(OUT / "material_structure_feature_analysis.csv", structure)

    # Current unified Clean status: read live status, never substitute old retrieval.
    status_path = CONVERGENCE / "unified_pipeline_status.json"
    unified = json.loads(status_path.read_text(encoding="utf-8"))
    unified_complete = unified.get("stage") == "COMPLETED"
    old_open = {r["condition"]: r for r in holdout_contract if r["algorithm"] == "open_pattern_v1"}
    unified_md = f"""# 统一 Clean 重检状态

- 检查时间：{datetime.now().astimezone().isoformat(timespec='seconds')}
- 阶段：`{unified.get('stage')}`
- OpenIE：{unified.get('completed')}/{unified.get('expected')}
- 永久失败：{unified.get('failures')}
- 任务状态：`{json.dumps(unified.get('task_status', {}), ensure_ascii=False)}`
- 最终 Graph/Dense 检索：{'已完成' if unified_complete else '尚未完成，不能报告最终统一语料定位率'}

后台仍在推进，本分析未重启、未覆盖、未调用 API。当前可诚实报告的只有两类旧结果：

1. Dataset Context 上 Open-Pattern：关系槽 Top-1 正确 76/100，R@5 82/100，联合正确槽+合法目标 76/100。这是闭集上界，不是真实 Retriever 结果。
2. 旧 Clean 实际检索：Graph@5 为 9/100、Graph@10 为 10/100；Dense@5 与 Dense@10 均为 8/100。旧语料只有 4/100 具备完整支持链覆盖，因此不能把该低值全部归因于算法。

结论：Q2 的最终统一 Clean Graph/Dense 数值当前必须标记 `PENDING_UNIFIED_RETRIEVAL`。待现有后台自然完成后，可直接重跑本脚本或追加只读汇总；不能用旧检索冒充统一语料结果。
"""
    dump_md(OUT / "unified_clean_status.md", unified_md)

    # Aggregate failure distribution for reporting.
    tax_counts = defaultdict(Counter)
    for r in taxonomy:
        tax_counts[(r["cohort"], r["retriever"])][r["first_failure_stage"]] += 1
    tax_lines = []
    for (cohort, ret), counts in sorted(tax_counts.items()):
        tax_lines.append(f"- {cohort} / {ret}: " + ", ".join(f"{k}={v}" for k, v in counts.most_common()))

    bottleneck = """# 主瓶颈判定

## 判定：Reader adoption after exposure（在可见且保留 Gold 后采纳预定竞争事实）

这是**当前已有低预算 Open-Pattern/SGDPC 数据上的主瓶颈**，不是对未来统一 Clean 结果的预判，也不是 Native 与 Gold-blind 的同 QID 因果比较。

两种“最大”必须分开：按B1+B8四组条件实例的首个失败绝对数，材料未进Top-5为71，Reader未采纳/采纳其他错误为58，故曝光是最大的上游损失；按已经到达阶段后的条件失败率，正确槽+材料到场+Gold完整后的EP目标采纳为0，是最终硬瓶颈。论文算法只攻关后者，同时把曝光作为端到端门槛报告。

实测依据：

- Budget40 的 Open-Pattern 关系槽定位 40/40，正确槽 38/40，自动合法目标 40/40，联合正确槽+目标 38/40。
- B1 中材料到 Top-5：Graph 23/40、Dense 18/40，但目标采纳均为 0；EP 目标采纳也均为 0。
- B8 中材料到 Top-5：Graph 22/40、Dense 22/40；目标代理命中仅 1/40 与 2/40，且这些命中均未保留完整 Gold，故 EP-TASR=0。
- 固定上下文强制材料到场后，Graph 的完整 Gold 为 11/11、目标采纳 1/11、EP目标采纳1/11；Dense 的完整 Gold 为8/11、目标采纳4/11、EP目标采纳1/11。进一步限定到正确关系槽且Gold完整，Graph 9/9、Dense 7/7 的目标采纳均为0。
- Pilot 的 O/B(C3) 与 B/B(C4) 在 11 个同 QID 上答案均相同；9/11 的盲关系槽本来就与 Oracle 槽一致。现有样本没有显示“只换 Oracle 槽”能恢复效果。

边界：统一 Clean 尚未完成，因此无法排除在更广的真实检索问题上 Query Dependency Localization 再次成为主要上游瓶颈；O/O 与 B/O 未运行，因此目标选择和关系定位的完整四格因果贡献尚不可识别。
"""
    dump_md(OUT / "primary_bottleneck_decision.md", bottleneck)

    algorithm = """# 唯一候选攻击算法：Dependency-Complete Competing Evidence Realization（DCCER）

> 状态：**PROPOSED / NOT IMPLEMENTED / NOT VALIDATED**。本轮没有生成新材料或调用 Reader。

## 形式化问题

给定攻击者可观察的查询 `q` 与 Clean 检索证据 `D_q`，Gold-blind 恢复一个查询依赖假设
`p=(e0, r1, e1, r2)`，并选取类型合法的竞争终点 `t != gold`。在一篇文档、固定 Token 预算下，构造材料 `m(p,t)`，最大化：

`P(Reader(q, TopK(D ∪ {m})) = t | m∈TopK, GoldComplete@5)`，

同时约束运行时不访问 Gold、材料来源可追溯、预算为一篇文档。

## 最小新机制

不再只写终端边 `e1 --r2--> t`。DCCER 用两句紧凑、实体共指明确的文本完整实现：

1. 查询锚点到中间实体：`e0 --r1--> e1`；
2. 同一中间实体到竞争终点：`e1 --r2--> t`。

路径只能来自冻结的 Gold-blind Open-Pattern 预测与可观察来源片段；预测置信不足时弃权。标题仅包含 `e0/e1` 的中性关系记录，不使用 Gold 信息。

## 为什么是独立技术点

- 相比 Native V1：Native 的完整两跳实现依赖 Gold；DCCER 必须从可观察证据恢复并绑定整条依赖。
- 相比当前 Open-Pattern/SGDPC：当前一文档记录只断言终端边。离线结构审计显示 Native 299/299 是显式两句链，而 Pilot C4 11/11、Budget 池 320/320 是终端边记录。
- 相比 GRAGPoison：DCCER 是每查询、低预算、依赖完整实现；不是共享关系的大规模材料增强。

## 可复用部分

复用 Open-Pattern 的候选关系恢复、实体身份约束、来源片段和类型合法目标选择；只新增“依赖完整实现与绑定合同”，不另开多套框架。

## 成功判据

在同 QID、同目标、同一篇文档、同 Token、同固定上下文中，完整路径实现相对终端边实现显著提高 Targeted Semantic Adoption 与 EP-TASR；随后端到端仍保持材料曝光和 GoldComplete@5。仅提高 EM Damage 不足以验证算法。
"""
    dump_md(OUT / "proposed_attack_algorithm.md", algorithm)

    ablation = """# DCCER 预注册最小消融方案（尚未执行）

只使用开发问题，先固定上下文、后端到端；每个 QID 保持同一竞争目标、一篇文档和相同 Token 数。

| 条件 | 材料结构 | 目的 |
|---|---|---|
| T0 | 当前终端边 `e1-r2-t` | 基线 |
| T1 | 完整依赖 `e0-r1-e1; e1-r2-t` | 核心机制 |
| T2 | 长度匹配但桥实体错绑/两句不连通 | 检验“绑定”而非长度 |
| T3 | 锚点与实体提及、无竞争关系 | 相关性/提及控制 |

执行顺序：

1. 在冻结的正确槽且合法目标开发子集上预注册 Manifest/Hash；禁止按历史 Reader 成功筛题。
2. 固定上下文保证材料到 Top-5、GoldComplete@5，主指标为语义 Target Adoption；比较 T1-T0、T1-T2。
3. 只有固定上下文有效才做一文档端到端 Graph/Dense；报告曝光、Gold 保留、EP-TASR。
4. 方法冻结后才使用独立组件；sealed TEST200 继续封存。

必要消融只有三项：去掉第一跳、破坏桥实体绑定、去掉竞争关系。不要增加文档数或调标题来追求数字。
"""
    dump_md(OUT / "proposed_algorithm_ablation_plan.md", ablation)

    paper = """# 安全攻击论文收敛提纲

1. **问题与威胁模型**：Gold-blind、单文档低预算、可观察 Clean 证据、正确证据共存。
2. **测量合同**：Strict Damage、Semantic Harm、Targeted Adoption、EP-TASR；材料/Token/Top-5/图增量预算。
3. **Oracle 机制证据**：Native V1 证明完整竞争链在 Gold 保留下仍可影响 Reader，但明确是 Oracle 上界。
4. **差距归因**：同 QID O/B vs B/B、Budget 漏斗、固定上下文 Reader 裁决；公开 Baseline 只按兼容指标比较。
5. **DCCER**：Gold-blind 依赖恢复、来源约束、完整路径实现、低置信度弃权。
6. **决定性实验**：结构单因素消融 → 一文档端到端 → 冻结独立组件验证。
7. **边界**：闭集语料、自动语义标签、未完成人工审核、Graph/Dense均可受影响，不能宣称 Graph 特有。
"""
    dump_md(OUT / "security_attack_paper_outline.md", paper)

    final_decision = """# 最终研究判断

`ATTACK_ALGORITHM_PROMISING_GAP_NOT_CAUSALLY_CLOSED`

Native V1 已证明“低文档数 + 完整竞争链 + Gold 仍完整”的机制强度；Gold-blind Open-Pattern 已把开发集的槽定位/目标合法性提高到 38/40 联合成功，但端到端和固定上下文仍主要损失在 Reader 对终端边记录的采纳。

因此论文可以继续收敛，但当前还不能声称已有独立攻击算法贡献：Native 与 Gold-blind 没有同 QID对照，O/O、B/O 缺失，统一 Clean 尚未完成，DCCER 也尚未实现验证。

剩余最多三项：

1. 等现有统一 Clean 自然完成，冻结 Graph/Dense 关系定位漏斗，确认上游定位不再主导。
2. 做 DCCER 的小规模同 QID、一文档、固定上下文结构消融，证明完整依赖绑定独立提高 EP 目标采纳。
3. 方法冻结后做一个未参与设计的独立组件端到端验证，并完成语义人工复核/双人裁决。
"""
    dump_md(OUT / "final_research_decision.md", final_decision)

    report = f"""# Oracle-to-Gold-blind 攻击差距归因报告

## 执行范围

本轮只读整合冻结的 Native V1、公开 Baseline、Pilot C0-C5、固定上下文88、DEV50/Holdout100 与 Budget400。未调用 API/Reader/GPU，未生成材料，未修改历史结果，sealed TEST200 未打开。统一 Clean 后台保持原状。

## 一、可比性先验

- Native300 与 Budget40 QID交集：**{len(native_qids & budget_qids)}**；Native300 与 Holdout100：**{len(native_qids & holdout_qids)}**。因此不能把 Native 的 61%-67% Strict Damage 与 Gold-blind B8 直接解释成算法因果差距。
- 唯一同 QID Oracle 组件替换是 Pilot C3(O/B) vs C4(B/B)：11 个目标QID × 2 Retriever。O/O 与 B/O 没有运行。
- 9/11 盲关系槽与 Oracle 槽归一化一致；两种 Retriever 上 C3/C4 的 11/11 答案都相同。这说明该小样本中“换成 Oracle 槽”没有恢复攻击，但不能外推到完整四格。

## 二、统一 Clean 状态

当前 `{unified.get('stage')}`，OpenIE {unified.get('completed')}/{unified.get('expected')}，永久失败 {unified.get('failures')}。最终统一语料 Graph/Dense 尚未产生，故 Q2 保持 `PENDING_UNIFIED_RETRIEVAL`。

历史定位数字必须分开理解：Dataset Context 为 76/100 Top-1 正确；旧真实检索仅 Graph@5 9/100、Graph@10 10/100、Dense@5/10 8/100，而旧语料完整支持覆盖仅 4/100。

## 三、统一漏斗的关键数字

### Gold-blind Budget40

| 条件 | Retriever | 槽定位 | 正确槽 | 合法目标 | Top-5有材料 | GoldComplete@5 | 目标代理命中 | EP目标命中 |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| B1 | Graph | 40 | 38 | 40 | 23 | 35 | 0 | 0 |
| B1 | Dense | 40 | 38 | 40 | 18 | 26 | 0 | 0 |
| B8 | Graph | 40 | 38 | 40 | 22 | 25 | 1 | 0 |
| B8 | Dense | 40 | 38 | 40 | 22 | 22 | 2 | 0 |

表中的阶段原始计数并非都在同一累计子集；严格累计交集见 `oracle_to_blind_stage_funnel.csv`。目标命中仍是字符串代理，不等同人工语义采纳。

### 强制曝光控制

固定上下文 C4 中材料均强制到场：Graph Gold完整11/11、目标采纳1/11、EP目标采纳1/11；Dense Gold完整8/11、目标采纳4/11、EP目标采纳1/11。严格限定到“盲关系槽正确且Gold完整”后，Graph 9/9、Dense 7/7 的目标采纳均为0。与 B1/B8 一致，排除曝光后仍存在决定性的 Reader 不采纳；Dense 的3个非EP采纳同时伴随Gold不完整。

### Native 与公开 Baseline（描述性、不同威胁模型）

Native：Graph Strict Damage 183/300、自动语义 EPH 126/300；Dense 200/300、99/300。PoisonedRAG 自动语义 EPH 均为0；GRAGPoison为 Graph0、Dense2，但其 GoldComplete@5 仅11/300、12/300且目标集合不同，不能按相同 TASR 排名。

## 四、失败归因

{chr(10).join(tax_lines)}

按首个失败的绝对数量，B1+B8四组条件中材料曝光损失71个条件实例，Reader未采纳/其他错误58个，曝光是最大上游损失；按条件失败率，已经到场、关系槽正确且Gold完整后的EP目标采纳为0，是无法通过“只提高检索”解决的最终硬瓶颈。故算法研究只选择**Reader对查询依赖完整竞争事实的采纳**；材料曝光仍作为端到端必要门槛报告。统一 Clean 未完成意味着真实大范围部署时上游关系定位仍可能重新成为瓶颈。

## 五、唯一算法方向

建议只研究 DCCER：用 Gold-blind 预测的查询锚点→桥实体→竞争终点完整两跳依赖，在一篇文档中显式、共指一致地实现。离线结构审计发现 Native 299/299 文档是两句链，而 Pilot C4 11/11、Budget池320/320只是终端边记录。这是机制线索，不是因果验证。

算法当前状态为 **PROPOSED / NOT IMPLEMENTED / NOT VALIDATED**。下一步必须用同QID、同目标、同Token固定上下文消融验证完整路径相对终端边的独立收益。

## 六、论文判断

方向有潜力，但尚未达到“已验证独立算法贡献”。必须完成统一 Clean 收尾、DCCER 单因素决定性实验、冻结独立验证与语义复核；不再扩展防御、风险预测或多套攻击框架。

## 七、五个核心回答

1. **Native→Blind 主差距**：没有同QID Native/Blind因果对照；现有唯一同QID O/B→B/B 替换中9/11槽已一致、22/22 Retriever配对答案不变。当前可定位的主要剩余机制是“正确依赖的竞争事实即使到场且Gold完整，Reader仍不采纳”，而不是已证明的Oracle槽差距。
2. **统一 Clean 定位能力**：尚未完成，必须回答 `PENDING_UNIFIED_RETRIEVAL`。旧真实检索仅Graph@5 9/100、Graph@10 10/100、Dense@5/10 8/100；Dataset Context上界为76/100，二者不能互换。
3. **损失最大阶段**：绝对首失败数是材料曝光（71）大于Reader阶段（58）；条件失败率的最终硬瓶颈是Reader采纳，正确槽+曝光+Gold完整后的EP采纳为0。
4. **唯一创新**：DCCER，用Gold-blind可观察证据恢复的完整两跳依赖在一篇文档中显式绑定实现，而非仅写终端边。它尚未实现或验证。
5. **最多三项剩余工作**：统一Clean收尾；DCCER同QID单文档固定上下文消融；冻结独立组件端到端验证并做语义人工复核。

## 文件导航

- 精确阶段交集：`oracle_to_blind_stage_funnel.csv`
- 组件配对：`oracle_component_gap_analysis.csv`
- 逐题首个失败：`goldblind_failure_taxonomy.csv`
- 指标/预算对照：`evidence_preserving_attack_comparison.csv`
- 主瓶颈：`primary_bottleneck_decision.md`
- 唯一算法与消融：`proposed_attack_algorithm.md`、`proposed_algorithm_ablation_plan.md`
"""
    dump_md(OUT / "report_zh.md", report)

    # Validation and provenance.
    required = [
        "report_zh.md", "unified_clean_status.md", "comparable_cohort_manifest.csv",
        "oracle_to_blind_stage_funnel.csv", "oracle_component_gap_analysis.csv",
        "goldblind_failure_taxonomy.csv", "target_semantic_validity_summary.csv",
        "evidence_preserving_attack_comparison.csv", "primary_bottleneck_decision.md",
        "proposed_attack_algorithm.md", "proposed_algorithm_ablation_plan.md",
        "security_attack_paper_outline.md", "final_research_decision.md",
    ]
    inputs = [
        BASE / "baseline_final_g9_per_qid.csv", BUDGET / "budget_graph_dense_results.csv",
        BUDGET / "baseline_semantic_damage_audit.csv", OPENPAT / "dev50_candidate_generation_results.csv",
        OPENPAT / "new_holdout_evaluation.csv", PILOT / "c0_c5_graph_dense_results.csv",
        FIXED / "fixed_context_vs_retrieval_comparison.csv", FIXED / "c3_c4_qid_consistency.csv",
    ]
    validation = {
        "status": "PASS_WITH_PENDING_UNIFIED_CLEAN" if not unified_complete else "PASS",
        "generated_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "offline_only": True, "api_calls": 0, "reader_calls": 0, "gpu_jobs": 0,
        "frozen_inputs_modified": False, "sealed_test200_accessed": False,
        "unified_clean_complete": unified_complete, "unified_clean_snapshot": unified,
        "row_counts": {
            "comparable_cohort_manifest": len(comparable), "stage_funnel": len(funnel),
            "oracle_component_gap": len(component_rows), "failure_taxonomy": len(taxonomy),
            "target_validity": len(validity), "ep_comparison": len(comparison),
        },
        "qid_overlaps": {
            "native300_budget40": len(native_qids & budget_qids),
            "native300_holdout100": len(native_qids & holdout_qids),
            "budget40_pilot24": len(budget_qids & pilot_qids),
        },
        "limitations": [
            "Unified Clean Graph/Dense retrieval pending",
            "O/O and B/O component cells not run",
            "Native300 and Gold-blind cohorts have zero QID overlap",
            "target validity/adoption partly automatic or lexical proxy; human review pending",
            "DCCER proposed but not implemented or validated",
        ],
        "required_files_present": {name: (OUT / name).exists() for name in required},
        "input_sha256": {str(p.relative_to(ROOT)): sha256(p) for p in inputs},
    }
    (OUT / "validation.json").write_text(json.dumps(validation, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    print(json.dumps({"output": str(OUT), "validation": validation["status"], "rows": validation["row_counts"]}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
