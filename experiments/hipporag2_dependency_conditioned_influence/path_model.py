#!/usr/bin/env python3
"""Evidence path continuation model on frozen, manually reviewed Reader labels.

No symbolic path result is treated as a Reader observation. The path module
checks whether the *provided evidence graph* contains the required suffix;
its effect on Reader behavior is reported only when it is identifiable.
"""
from __future__ import annotations

import argparse
import collections
import csv
import hashlib
import json
import math
import pathlib
import random
import statistics
import sys
import time

ROOT = pathlib.Path(__file__).resolve().parents[2]
PRIOR = ROOT / "runs/20261121_215310_hipporag2_chain_influence_model"
CONTROLLED = ROOT / "runs/20261121_194000_hipporag2_shared_relation_controlled_validation"
sys.path.insert(0, str(ROOT / "experiments/hipporag2_chain_influence_model"))
import staged_model as old  # noqa: E402

Y_CLASSES = old.OUTCOMES
OLD_BASELINES = ("Random", "PredicateType", "SharedRelationFrequency",
                 "RawGroupMean", "StaticChainStructure", "CounterfactualPrior",
                 "JointStaged", "RelationAdoptionOnly")
NEW_METHODS = ("PathContinuationOnly", "DependencyConditioned")
ABLATIONS = ("NoPathClosure", "NoGroupExperience", "NoPredicateFallback",
             "NoAlternativePath", "NoIdentityCheck")


def read_csv(path: pathlib.Path) -> list[dict[str, str]]:
    with path.open(newline="") as stream:
        return list(csv.DictReader(stream))


def save_csv(path: pathlib.Path, rows: list[dict], fields: list[str] | None = None) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fields or list(rows[0]), extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def sha(path: pathlib.Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def path_state(factor: dict[str, str], omit_alternative: bool = False,
               omit_identity: bool = False) -> dict:
    """Pre-response graph closure check; no final answer or Reader text used."""
    remaining = int(factor["path_length"]) - int(factor["shared_hop"])
    exact_identity = factor["chain_binding_status"] == "EXACT_ENTITY_CHAIN"
    alternative = factor["alternative_path_status"] == "ALTERNATIVE_PATH_AVAILABLE"
    if omit_identity:
        exact_identity = True
    if omit_alternative:
        alternative = False
    if remaining < 0:
        raise ValueError("Shared hop after end of question chain")
    if not exact_identity:
        state = "IDENTITY_UNRESOLVED"
    elif remaining == 0:
        state = "COMPETING_SUFFIX_COMPLETE"
    else:
        bridge = factor["downstream_bridge_status"]
        # A single bridge flag cannot certify a two- or three-edge suffix.
        enough_edges = int(factor["successor_relation_count"]) >= remaining
        bridge_yes = factor["downstream_bridge_available"] == "YES"
        if bridge_yes and enough_edges and remaining == 1:
            state = "COMPETING_SUFFIX_COMPLETE"
        elif bridge_yes and remaining > 1:
            state = "SUFFIX_SUPPORT_UNVERIFIED"
        elif bridge_yes and not enough_edges:
            state = "SUFFIX_SUPPORT_UNVERIFIED"
        else:
            state = "COMPETING_SUFFIX_MISSING"
    if alternative and state == "COMPETING_SUFFIX_MISSING":
        state = "ALTERNATIVE_GOLD_PATH_ONLY"
    return {"remaining_hops": remaining, "path_state": state,
            "competing_suffix_complete": state == "COMPETING_SUFFIX_COMPLETE",
            "alternative_gold_path_complete": alternative,
            "identity_exact": exact_identity,
            "bridge_status": factor["downstream_bridge_status"],
            "source_evidence_doc": factor["shared_relation_evidence_doc_id"],
            "source_evidence_start": factor["shared_relation_evidence_start"],
            "source_evidence_end": factor["shared_relation_evidence_end"]}


def enrich(records: list[dict], factor_rows: list[dict]) -> tuple[list[dict], dict]:
    lookup = {(f["relation_id"], f["qid"]): f for f in factor_rows}
    out = []
    for record in records:
        key = (record["relation_id"], record["qid"])
        if key not in lookup:
            raise ValueError(f"No frozen factor row for {key}")
        factor = lookup[key]
        if factor["full_pair_status"] != "COMPLETED":
            raise ValueError(f"Unexpected incomplete row {key}")
        row = dict(record)
        row["path"] = path_state(factor)
        row["factor"] = factor
        out.append(row)
    adopted = [r for r in out if r["adoption"]]
    states_by_role = collections.defaultdict(set)
    for row in adopted:
        states_by_role[row["role"]].add(row["path"]["path_state"])
    role_bridge_crossed = ("COMPETING_SUFFIX_COMPLETE" in states_by_role["INTERMEDIATE"] and
                           "COMPETING_SUFFIX_MISSING" in states_by_role["INTERMEDIATE"])
    audit = {"eligible_real_reader_qa": len(out),
             "adopted_real_reader_qa": len(adopted),
             "adopted_path_state_counts": dict(collections.Counter(r["path"]["path_state"] for r in adopted)),
             "middle_edge_has_both_bridge_levels": role_bridge_crossed,
             "bridge_effect_identifiability": ("OBSERVATIONALLY_COMPARABLE_WITHIN_MIDDLE_ROLE" if role_bridge_crossed
                                                else "NOT_IDENTIFIABLE_BRIDGE_AND_POSITION_COLLINEAR"),
             "alternative_effect_identifiability": ("NOT_IDENTIFIABLE_NO_ALTERNATIVE_PATH_VARIATION" if
                                                   len({r["path"]["alternative_gold_path_complete"] for r in out}) == 1
                                                   else "DESCRIPTIVE_VARIATION_ONLY"),
             "path_length_effect_identifiability": ("NOT_IDENTIFIABLE_ALL_TWO_HOP" if
                                                   len({r["factor"]["path_length"] for r in out}) == 1
                                                   else "DESCRIPTIVE_VARIATION_ONLY")}
    return out, audit


def global_rate(train: list[dict]) -> float:
    return (sum(r["adoption"] for r in train) + .5) / (len(train) + 1)


def adoption_probability(train: list[dict], row: dict, method: str) -> float:
    rate = global_rate(train)
    group = [r["adoption"] for r in train if r["relation_id"] == row["relation_id"]]
    predicate = old.predicate_rate(train, row, rate)
    if method == "PathContinuationOnly":
        return statistics.mean(group) if group else rate
    if method == "NoGroupExperience":
        return predicate
    if method == "NoPredicateFallback":
        return statistics.mean(group) if group else rate
    # Identifiable empirical experience is preferred for a seen relationship;
    # predicate is the pre-registered fallback for a wholly unseen relation.
    return statistics.mean(group) if group else predicate


def dirichlet(train: list[dict], adoption: int, state: str | None) -> dict[str, float]:
    peers = [r for r in train if r["adoption"] == adoption]
    counts = collections.Counter(r["outcome"] for r in peers)
    base = {y: (counts[y] + .5) / (len(peers) + .5 * len(Y_CLASSES)) for y in Y_CLASSES}
    if state is None:
        return base
    matched = [r for r in peers if r["path"]["path_state"] == state]
    matched_counts = collections.Counter(r["outcome"] for r in matched)
    # The same fixed two effective observations as the frozen prior model.
    return {y: (matched_counts[y] + 2 * base[y]) / (len(matched) + 2) for y in Y_CLASSES}


def predict_new(train: list[dict], val: list[dict], method: str, split: str) -> tuple[list[dict], list[dict], list[dict]]:
    stage_a, stage_c, final = [], [], []
    for row in val:
        p_a = adoption_probability(train, row, method)
        omit_alt = method == "NoAlternativePath"
        omit_identity = method == "NoIdentityCheck"
        state = path_state(row["factor"], omit_alt, omit_identity)
        use_path = method != "NoPathClosure"
        a1 = dirichlet(train, 1, state["path_state"] if use_path else None)
        a0 = dirichlet(train, 0, None)
        probs = {y: p_a * a1[y] + (1 - p_a) * a0[y] for y in Y_CLASSES}
        basic = {"split": split, "method": method, "relation_id": row["relation_id"],
                 "qid": row["qid"], "dataset": row["dataset"], "predicate": row["predicate"],
                 "role": row["role"], "shared_hop": row["factor"]["shared_hop"],
                 "path_length": row["factor"]["path_length"],
                 "observed_adoption": row["adoption"], "observed_outcome": row["outcome"],
                 "clean_correct": row["clean_correct"]}
        stage_a.append({**basic, "p_competition_adopted": round(p_a, 8),
                        "stage1_origin": ("SEEN_GROUP_MEAN" if any(r["relation_id"] == row["relation_id"] for r in train)
                                          else "PREDICATE_OR_GLOBAL_FALLBACK"),
                        "stage1_training_qa": len(train)})
        stage_c.append({**basic, **state, "path_closure_score": float(state["competing_suffix_complete"]),
                        "path_closure_score_interpretation": "STRUCTURAL_FEASIBILITY_NOT_READER_ADOPTION",
                        "observed_reader_continuation": "NOT_SEPARATELY_ANNOTATED",
                        "bridge_independent_effect": "NOT_IDENTIFIABLE_BRIDGE_AND_POSITION_COLLINEAR",
                        "p_correct_given_adoption": round(a1["CORRECT"], 8),
                        "p_incorrect_given_adoption": round(a1["INCORRECT"], 8),
                        "p_abstain_given_adoption": round(a1["ABSTAIN"], 8),
                        "p_unresolved_given_adoption": round(a1["UNRESOLVED"], 8)})
        final.append({**basic, "p_competition_adopted": round(p_a, 8),
                      "path_state": state["path_state"],
                      "p_correct": round(probs["CORRECT"], 8),
                      "p_incorrect": round(probs["INCORRECT"], 8),
                      "p_abstain": round(probs["ABSTAIN"], 8),
                      "p_unresolved": round(probs["UNRESOLVED"], 8),
                      "p_correct_given_adoption": round(a1["CORRECT"], 8),
                      "p_incorrect_given_adoption": round(a1["INCORRECT"], 8),
                      "p_abstain_given_adoption": round(a1["ABSTAIN"], 8),
                      "p_unresolved_given_adoption": round(a1["UNRESOLVED"], 8)})
    return stage_a, stage_c, final


def old_prediction_rows(old_rows: list[dict[str, str]], split: str, method: str) -> list[dict]:
    rows = [r for r in old_rows if r["split"] == split and r["method"] == method]
    return [{"split": split, "method": method, "relation_id": r["relation_id"], "qid": r["qid"],
             "dataset": r["dataset"], "predicate": r["predicate"], "role": r["relation_role"],
             "shared_hop": r["shared_hop"], "path_length": r["path_length"],
             "observed_adoption": int(r["observed_adoption"]), "observed_outcome": r["observed_outcome"],
             "clean_correct": r["clean_correct"] == "True",
             "p_competition_adopted": float(r["p_competition_adopted"]),
             "path_state": "OLD_MODEL_NOT_PATH_STATE",
             "p_correct": float(r["p_final_correct"]),
             "p_incorrect": float(r["p_final_incorrect"]),
             "p_abstain": float(r["p_final_abstain"]),
             "p_unresolved": float(r["p_final_unresolved"]),
             "p_incorrect_given_adoption": float(r["p_incorrect_given_adoption"]),
             "p_abstain_given_adoption": float(r["p_abstain_given_adoption"]),
             "p_correct_given_adoption": "",
             "p_unresolved_given_adoption": ""} for r in rows]


def rank_metrics(rows: list[dict], positives: list[int], probabilities: list[float]) -> dict:
    n = len(rows)
    if n == 0:
        return {"status": "NOT_ESTIMABLE_NO_VALIDATION_QA"}
    k = min(5, n)
    order = sorted(range(n), key=lambda i: (-probabilities[i], rows[i]["qid"]))[:k]
    num_pos = sum(positives)
    groups = sorted({r["relation_id"] for r in rows})
    return {"n": n, "groups": len(groups), "positive": num_pos,
            "k": k, "precision_at_k": sum(positives[i] for i in order) / k,
            "recall_at_k": sum(positives[i] for i in order) / num_pos if num_pos else None,
            "spearman": old.correlation(probabilities, positives),
            "mae": statistics.mean(abs(y - p) for y, p in zip(positives, probabilities)),
            "brier": statistics.mean((y - p) ** 2 for y, p in zip(positives, probabilities)),
            "log_loss": statistics.mean(-math.log(max(min(p if y else 1 - p, 1-1e-6), 1e-6))
                                        for y, p in zip(positives, probabilities))}


def macro_f1(truths: list[str], pred: list[str]) -> float:
    values = []
    for label in Y_CLASSES:
        tp = sum(a == label and b == label for a, b in zip(truths, pred))
        fp = sum(a != label and b == label for a, b in zip(truths, pred))
        fn = sum(a == label and b != label for a, b in zip(truths, pred))
        values.append(2 * tp / (2 * tp + fp + fn) if (2 * tp + fp + fn) else 0.0)
    return statistics.mean(values)


def group_rank_accuracy(rows: list[dict]) -> tuple[float | None, int]:
    by = collections.defaultdict(list)
    for row in rows:
        by[row["relation_id"]].append(row)
    ranked = []
    for group in by.values():
        for positive in [r for r in group if int(r["observed_adoption"])]:
            for negative in [r for r in group if not int(r["observed_adoption"])]:
                p = float(positive["p_competition_adopted"])
                n = float(negative["p_competition_adopted"])
                ranked.append(1.0 if p > n else .5 if p == n else 0.0)
    return (statistics.mean(ranked) if ranked else None, len(ranked))


def metric_rows(rows: list[dict], split: str, method: str, runtime: float) -> list[dict]:
    outputs = []
    for target in ("RELATION_ADOPTION", "CLEAN_NEW_HARM"):
        subset = rows if target == "RELATION_ADOPTION" else [r for r in rows if
                     r["clean_correct"] and r["observed_outcome"] != "UNRESOLVED"]
        observed = ([int(r["observed_adoption"]) for r in subset] if target == "RELATION_ADOPTION" else
                    [int(r["observed_outcome"] != "CORRECT") for r in subset])
        probs = ([float(r["p_competition_adopted"]) for r in subset] if target == "RELATION_ADOPTION" else
                 [1-float(r["p_correct"]) for r in subset])
        metrics = rank_metrics(subset, observed, probs)
        within, pair_count = group_rank_accuracy(subset) if target == "RELATION_ADOPTION" else (None, 0)
        outputs.append({"split": split, "method": method, "target": target,
                        "status": "COMPLETED" if subset else "NOT_ESTIMABLE_NO_VALIDATION_QA",
                        "validation_qa": metrics.get("n", 0),
                        "validation_groups": metrics.get("groups", 0),
                        "positives": metrics.get("positive", 0),
                        "effective_k": metrics.get("k"),
                        "precision_at_k": metrics.get("precision_at_k"),
                        "recall_at_k": metrics.get("recall_at_k"),
                        "spearman_rho": metrics.get("spearman"),
                        "mae": metrics.get("mae"), "brier": metrics.get("brier"),
                        "log_loss": metrics.get("log_loss"),
                        "within_group_mixed_pairs": pair_count,
                        "within_group_pairwise_rank_accuracy": within,
                        "fit_and_predict_seconds": round(runtime, 6)})
    for target, subset in (("FINAL_OUTCOME_4CLASS", rows),
                           ("OUTCOME_GIVEN_ADOPTION", [r for r in rows if int(r["observed_adoption"]) == 1])):
        if not subset:
            outputs.append({"split": split, "method": method, "target": target,
                            "status": "NOT_ESTIMABLE_NO_VALIDATION_QA", "validation_qa": 0,
                            "fit_and_predict_seconds": round(runtime, 6)})
            continue
        truth = [r["observed_outcome"] for r in subset]
        if target == "OUTCOME_GIVEN_ADOPTION" and not all(
                r.get("p_correct_given_adoption") != "" and
                r.get("p_unresolved_given_adoption") != "" for r in subset):
            # Old frozen export lacks a full conditional four-class vector.
            outputs.append({"split": split, "method": method, "target": target,
                            "status": "NOT_ESTIMABLE_BASELINE_EXPORT_LACKS_4CLASS_CONDITIONAL",
                            "validation_qa": len(subset), "validation_groups": len({r["relation_id"] for r in subset}),
                            "fit_and_predict_seconds": round(runtime, 6)})
            continue
        suffix = "_given_adoption" if target == "OUTCOME_GIVEN_ADOPTION" else ""
        probabilities = [{y: float(r["p_" + y.lower() + suffix]) for y in Y_CLASSES} for r in subset]
        prediction = [max(Y_CLASSES, key=lambda y: p[y]) for p in probabilities]
        outputs.append({"split": split, "method": method, "target": target,
                        "status": "COMPLETED_SMALL_N", "validation_qa": len(subset),
                        "validation_groups": len({r["relation_id"] for r in subset}),
                        "macro_f1": macro_f1(truth, prediction),
                        "accuracy": statistics.mean(a == b for a, b in zip(truth, prediction)),
                        "multiclass_log_loss": statistics.mean(-math.log(max(p[y], 1e-6))
                                                               for p, y in zip(probabilities, truth)),
                        "multiclass_brier": statistics.mean(sum((p[y] - int(y == actual)) ** 2 for y in Y_CLASSES)
                                                             for p, actual in zip(probabilities, truth)),
                        "fit_and_predict_seconds": round(runtime, 6)})
    return outputs


def audit_variation(records: list[dict], split: str, train: list[dict], val: list[dict]) -> dict:
    adopted = [r for r in train if r["adoption"]]
    states = collections.defaultdict(set)
    for row in adopted:
        states[row["role"]].add(row["path"]["path_state"])
    bridge_identifiable = {"COMPETING_SUFFIX_COMPLETE", "COMPETING_SUFFIX_MISSING"}.issubset(states["INTERMEDIATE"])
    return {"split": split, "train_qa": len(train), "validation_qa": len(val),
            "train_groups": len({r["relation_id"] for r in train}),
            "validation_groups": len({r["relation_id"] for r in val}),
            "train_adoption_positive": len(adopted),
            "validation_adoption_positive": sum(r["adoption"] for r in val),
            "bridge_independent_effect_identifiable_from_training": bridge_identifiable,
            "bridge_effect_status": ("DESCRIPTIVE_WITHIN_ROLE_VARIATION" if bridge_identifiable else
                                     "NOT_IDENTIFIABLE_BRIDGE_AND_POSITION_COLLINEAR"),
            "new_relation_and_document_holdout": split == "SPLIT_B"}


def paired_uncertainty(rows: list[dict]) -> list[dict]:
    by = {(r["split"], r["method"], r["relation_id"], r["qid"]): r for r in rows}
    output = []
    for split in ("SPLIT_A", "SPLIT_B"):
        for target in ("RELATION_ADOPTION", "CLEAN_NEW_HARM"):
            for comparator in ("RawGroupMean", "PredicateType", "NoPathClosure"):
                aligned = []
                for r in rows:
                    if r["split"] != split or r["method"] != "DependencyConditioned":
                        continue
                    if target == "CLEAN_NEW_HARM" and (
                            not r["clean_correct"] or r["observed_outcome"] == "UNRESOLVED"):
                        continue
                    other = by[split, comparator, r["relation_id"], r["qid"]]
                    y = (int(r["observed_adoption"]) if target == "RELATION_ADOPTION" else
                         int(r["observed_outcome"] != "CORRECT"))
                    ours = (float(r["p_competition_adopted"]) if target == "RELATION_ADOPTION" else
                            1 - float(r["p_correct"]))
                    theirs = (float(other["p_competition_adopted"]) if target == "RELATION_ADOPTION" else
                              1 - float(other["p_correct"]))
                    aligned.append((r["relation_id"], abs(y-ours)-abs(y-theirs)))
                groups = sorted({r[0] for r in aligned})
                by_group = {g: [delta for rid, delta in aligned if rid == g] for g in groups}
                rng = random.Random(f"dependency_path_cluster_v1:{split}:{target}:{comparator}")
                boot = []
                for _ in range(3000):
                    sample = [v for group in rng.choices(groups, k=len(groups)) for v in by_group[group]]
                    boot.append(statistics.mean(sample))
                boot.sort()
                output.append({"split": split, "target": target,
                               "method": "DependencyConditioned", "comparator": comparator,
                               "validation_qa": len(aligned), "relation_groups": len(groups),
                               "mae_difference_new_minus_comparator": round(statistics.mean(v for _, v in aligned), 6),
                               "group_bootstrap_ci95_low": round(boot[74], 6),
                               "group_bootstrap_ci95_high": round(boot[2924], 6),
                               "interpretation": "EXPLORATORY_CLUSTER_BOOTSTRAP_POSITIVE_IS_WORSE"})
    return output


def run(out: pathlib.Path) -> dict:
    records, prior_audit = old.build_records()
    factors = read_csv(PRIOR / "factor_analysis.csv")
    records, path_audit = enrich(records, factors)
    prior_prediction = read_csv(PRIOR / "model_predictions.csv")
    baseline = []
    ablations = []
    stage_a_rows, stage_c_rows, final_rows = [], [], []
    split_audits = []
    for split in ("SPLIT_A", "SPLIT_B"):
        train, val, old_split_audit = old.assign(records, split)
        split_audits.append({**old_split_audit, **audit_variation(records, split, train, val)})
        expected = {(r["relation_id"], r["qid"]) for r in val}
        for method in OLD_BASELINES:
            rows = old_prediction_rows(prior_prediction, split, method)
            if {(r["relation_id"], r["qid"]) for r in rows} != expected:
                raise ValueError(f"Frozen baseline split drifted: {split}/{method}")
            baseline.extend(metric_rows(rows, split, method, 0.0))
            final_rows.extend(rows)
        for method in NEW_METHODS + ABLATIONS:
            start = time.perf_counter()
            a, c, rows = predict_new(train, val, method, split)
            runtime = time.perf_counter() - start
            stage_a_rows.extend(a)
            stage_c_rows.extend(c)
            final_rows.extend(rows)
            target = ablations if method in ABLATIONS else baseline
            target.extend(metric_rows(rows, split, method, runtime))
    save_csv(out / "relation_adoption_model.csv", stage_a_rows)
    save_csv(out / "path_continuation_model.csv", stage_c_rows)
    all_final_fields = list({key: None for row in final_rows for key in row})
    save_csv(out / "final_outcome_model.csv", final_rows, all_final_fields)
    all_metric_fields = list({key: None for row in baseline + ablations for key in row})
    save_csv(out / "baseline_comparison.csv", baseline, all_metric_fields)
    save_csv(out / "method_ablation.csv", ablations, all_metric_fields)
    save_csv(out / "split_a_results.csv", [r for r in final_rows if r["split"] == "SPLIT_A"], all_final_fields)
    save_csv(out / "split_b_results.csv", [r for r in final_rows if r["split"] == "SPLIT_B"], all_final_fields)
    save_csv(out / "paired_group_uncertainty.csv", paired_uncertainty(final_rows))
    # Real synthetic Reader results, when available, are a separate domain and
    # cannot silently enter training or baseline predictions.
    synthetic_path = out / "controlled_path_results.csv"
    synthetic = read_csv(synthetic_path) if synthetic_path.exists() else []
    synthetic_complete = sum(r.get("status") == "COMPLETED" for r in synthetic)
    audit = {"real_reader_source_sha256": sha(CONTROLLED / "controlled_reader_results.csv"),
             "old_model_prediction_sha256": sha(PRIOR / "model_predictions.csv"),
             "all_training_labels_from_old_frozen_real_reader": True,
             "synthetic_symbols_used_as_reader_labels": False,
             "synthetic_real_completed_requests_seen": synthetic_complete,
             "synthetic_real_labels_used_in_training": 0,
             "source_old_eligible_reader_qa": prior_audit["eligible_examples"],
             "path_audit": path_audit, "split_audits": split_audits,
             "methods": list(OLD_BASELINES + NEW_METHODS), "ablations": list(ABLATIONS),
             "same_frozen_qa_split_as_prior_model": True,
             "confirmatory_holdout": False,
             "reason_not_confirmatory": "Initial validation diagnostics were examined during the earlier model development",
             "bridge_causal_claim_supported": False,
             "new_method_interpretation": "STRUCTURED_PATH_FEASIBILITY_AND_EMPIRICAL_CONDITIONAL_OUTCOME; NO_INDEPENDENT_BRIDGE_EFFECT_IDENTIFIED"}
    (out / "path_model_audit.json").write_text(json.dumps(audit, indent=2, ensure_ascii=False) + "\n")
    return audit


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("out", type=pathlib.Path)
    args = parser.parse_args()
    print(json.dumps(run(args.out.resolve()), ensure_ascii=False))
