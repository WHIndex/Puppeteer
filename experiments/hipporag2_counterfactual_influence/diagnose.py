#!/usr/bin/env python3
"""Post-freeze diagnostics; never feeds validation labels back into models."""
from __future__ import annotations

import argparse
import collections
import csv
import hashlib
import json
import math
import pathlib
import random
import warnings

from scipy.stats import ConstantInputWarning, pearsonr, spearmanr

ROOT = pathlib.Path(__file__).resolve().parents[2]
SOURCE = ROOT / "runs/20261121_142723_hipporag2_attack_mechanism_deep_audit"
SPLIT_SALT = "hipporag2_chain_influence_20261121_frozen_v1"


def read(path):
    with path.open(newline="") as handle:
        return list(csv.DictReader(handle))


def write(path, rows):
    with path.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def rho(a, b):
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", ConstantInputWarning)
        result = spearmanr(a, b).statistic
    return float(result) if math.isfinite(result) else None


def hash_int(value):
    return int(hashlib.sha256((SPLIT_SALT + ":" + value).encode()).hexdigest()[:16], 16)


def main(out):
    split = {r["qid"]: r for r in read(out / "split_manifest.csv")}
    predictions = collections.defaultdict(dict)
    observed = {}
    for r in read(out / "component_level_results.csv"):
        predictions[r["method"]][r["qid"]] = float(r["score"])
        observed[r["qid"]] = dict(label=float(r["observed_normal_correct_to_target_rate"]),
                                  target=float(r["observed_competing_target_rate"]))
    qids = sorted(r["qid"] for r in split.values() if r["split"] == "VALIDATION")
    priors = {r["qid"]: r for r in read(out / "counterfactual_influence.csv") if r["split"] == "VALIDATION"}
    y = [observed[q]["label"] for q in qids]
    influence = [predictions["CounterfactualInfluence"][q] for q in qids]
    frequency = [predictions["PredicateFrequency"][q] for q in qids]
    relation = [float(priors[q]["relation_level_delta_estimate"]) for q in qids]
    chain = [float(priors[q]["chain_level_delta_estimate"]) for q in qids]
    rng = random.Random(20261121)
    differences = []
    for _ in range(10000):
        sample = [rng.randrange(len(qids)) for _ in qids]
        a = rho([influence[i] for i in sample], [y[i] for i in sample])
        b = rho([frequency[i] for i in sample], [y[i] for i in sample])
        if a is not None and b is not None:
            differences.append(a - b)
    differences.sort()
    by_pred = collections.defaultdict(list)
    for q in qids:
        by_pred[split[q]["second_predicate"]].append(q)
    breakdown = []
    residual_x, residual_y = [], []
    for predicate, group in sorted(by_pred.items()):
        pred_mean = sum(predictions["CounterfactualInfluence"][q] for q in group) / len(group)
        label_mean = sum(observed[q]["label"] for q in group) / len(group)
        breakdown.append(dict(second_predicate=predicate, heldout_components=len(group),
                              majority_change_components=sum(observed[q]["label"] >= 2 / 3 for q in group),
                              mean_observed_change=round(label_mean, 6),
                              mean_influence_score=round(pred_mean, 6),
                              mean_predicate_frequency=round(sum(predictions["PredicateFrequency"][q] for q in group) / len(group), 6)))
        if len(group) >= 2:
            residual_x.extend(predictions["CounterfactualInfluence"][q] - pred_mean for q in group)
            residual_y.extend(observed[q]["label"] - label_mean for q in group)
    write(out / "predicate_holdout_breakdown.csv", breakdown)
    within_pred_pearson = pearsonr(residual_x, residual_y) if len(residual_x) >= 3 else None
    orders = {name: sorted(qids, key=lambda q: (-scores[q], q)) for name, scores in predictions.items()}
    selected = ("JointFull", "ChainStructure", "AblateShared", "AblateInfluence")
    order_equal = all(orders[selected[0]] == orders[name] for name in selected[1:])

    condition = collections.defaultdict(lambda: [0, 0, 0])
    for r in read(SOURCE / "controlled_attack_metrics.csv"):
        if r["qid"] in split:
            key = split[r["qid"]]["split"], r["condition"]
            z = condition[key]
            z[0] += int(r["target_adopted_requests"])
            z[1] += int(r["correct_requests"])
            z[2] += int(r["completed_requests"])
    conditions = [dict(split=s, condition=c, target_adopted_requests=z[0], correct_requests=z[1], completed_requests=z[2],
                       target_rate=round(z[0] / z[2], 6), correct_rate=round(z[1] / z[2], 6))
                  for (s, c), z in sorted(condition.items())]
    write(out / "saved_condition_summary.csv", conditions)
    sensitivity = [dict(method=method, spearman_vs_competing_target_rate=rho([scores[q] for q in qids],
                        [observed[q]["target"] for q in qids])) for method, scores in sorted(predictions.items())]
    write(out / "secondary_target_sensitivity.csv", sensitivity)
    # Post-freeze robustness check: each development prior excludes its own
    # outcome in pipeline.py. No value here is fed back to the model.
    development = [r for r in read(out / "counterfactual_influence.csv") if r["split"] == "DEVELOPMENT"]
    dev_ids = {r["qid"] for r in development}
    dev_label = {r["qid"]: int(r["normal_correct_to_target"]) / 3
                 for r in read(SOURCE / "normal_poison_paired_analysis.csv") if r["qid"] in dev_ids}
    dev_scores = {
        "CounterfactualInfluence": {r["qid"]: .5 * (float(r["relation_level_delta_estimate"]) + float(r["chain_level_delta_estimate"])) for r in development},
        "PredicateFrequency": {r["qid"]: float(r["shared_predicate_count_in_development"]) for r in development},
    }
    loo = []
    for method, scores in dev_scores.items():
        order = sorted(development, key=lambda r: (-scores[r["qid"]], hash_int(r["qid"])))
        loo.append(dict(method=method, development_components=len(order),
                        majority_positive_components=sum(dev_label[q] >= 2 / 3 for q in dev_ids),
                        precision_at_5=sum(dev_label[r["qid"]] >= 2 / 3 for r in order[:5]) / 5,
                        precision_at_10=sum(dev_label[r["qid"]] >= 2 / 3 for r in order[:10]) / 10,
                        spearman_rho=rho([scores[r["qid"]] for r in development],
                                         [dev_label[r["qid"]] for r in development]),
                        check="LEAVE_ONE_COMPONENT_OUT_PRIORS_POST_FREEZE_DIAGNOSTIC"))
    write(out / "development_loo_diagnostics.csv", loo)
    result = dict(heldout_components=len(qids), heldout_majority_positive=sum(value >= 2 / 3 for value in y),
                  spearman_influence_vs_change=rho(influence, y), spearman_frequency_vs_change=rho(frequency, y),
                  spearman_relation_prior_vs_change=rho(relation, y), spearman_chain_prior_vs_change=rho(chain, y),
                  influence_minus_frequency_spearman=round(rho(influence, y) - rho(frequency, y), 6),
                  paired_component_bootstrap_95_low=round(differences[int(.025 * len(differences))], 6),
                  paired_component_bootstrap_95_high=round(differences[int(.975 * len(differences)) - 1], 6),
                  bootstrap_valid_draws=len(differences),
                  within_predicate_pearson=round(float(within_pred_pearson.statistic), 6) if within_pred_pearson else None,
                  within_predicate_p_exploratory=round(float(within_pred_pearson.pvalue), 6) if within_pred_pearson else None,
                  full_structure_no_shared_no_influence_same_order=order_equal,
                  development_loo={r["method"]: {"precision_at_5": r["precision_at_5"],
                                                 "precision_at_10": r["precision_at_10"],
                                                 "spearman_rho": r["spearman_rho"]} for r in loo},
                  note="Diagnostics computed after frozen validation ranking; no model or hyperparameter updates")
    (out / "diagnostics.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("out", type=pathlib.Path)
    main(parser.parse_args().out.resolve())
