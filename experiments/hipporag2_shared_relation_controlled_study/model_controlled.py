#!/usr/bin/env python3
"""Run the frozen Split A model only on this study's actual paired Reader labels.

The estimator implementation is reused from the prior experiment. Its label
gate requires C0 and C1 exact correctness, a completed C2 response, full Gold
in all three prompts, and one C2 material per relation group. Historical
native outcomes are written only to separately named exploratory files.
"""
from __future__ import annotations

import argparse
import collections
import csv
import json
import math
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
FROZEN = ROOT / "runs/20261121_161900_hipporag2_shared_relation_influence"
SHARED = ROOT / "runs/20261121_153500_hipporag2_shared_relation_mining"
sys.path.insert(0, str(ROOT / "experiments/hipporag2_shared_relation_influence"))
import model_influence  # noqa: E402

PREDICATE_CATEGORIES = ("father", "mother", "director", "spouse", "founded by",
                        "place of birth", "date of birth", "place of death", "other")
_base_build_items = model_influence.build_items
_base_prior = model_influence.prior


def category(value: str) -> str:
    return value if value in PREDICATE_CATEGORIES else "other"


def install_chain_features(out: pathlib.Path) -> None:
    """Add frozen predecessor/successor features without reading Reader labels."""
    with (out / "relation_dependency_audit.csv").open(newline="") as handle:
        deps = {(r["dataset"], r["relation_id"], r["qid"]): r
                for r in csv.DictReader(handle)}

    def build_items(chains: list[dict], group_metadata: dict) -> list[dict]:
        items = _base_build_items(chains, group_metadata)
        for item in items:
            dep = deps[item["dataset"], item["relation_id"], item["qid"]]
            predecessors = json.loads(dep["predecessor_predicates_json"])
            successors = json.loads(dep["successor_predicates_json"])
            prev = category(predecessors[-1] if predecessors else "")
            nxt = category(successors[0] if successors else "")
            item["predecessor_predicate"] = prev
            item["successor_predicate"] = nxt
            item["relation_role"] = dep["shared_relation_role"]
            item["dependency_label"] = dep["dependency_label"]
            item["static"]["has_predecessor"] = float(bool(predecessors))
            item["static"]["has_successor"] = float(bool(successors))
            item["static"]["exact_intermediate_binding"] = float(dep["chain_binding_status"] == "EXACT_ENTITY_CHAIN")
            item["static"]["alternative_path_available"] = float(dep["alternative_path_status"] == "ALTERNATIVE_PATH_AVAILABLE")
            item["static"]["direct_answer_available"] = float(dep["direct_answer_status"] == "DIRECT_ANSWER_AVAILABLE")
            item["static"]["gold_complete_verified"] = float(dep["gold_chain_status"] == "FULL_CHAIN_SUPPORTED")
            for pred in PREDICATE_CATEGORIES:
                item["static"]["predecessor_" + pred.replace(" ", "_")] = float(prev == pred and bool(predecessors))
                item["static"]["successor_" + pred.replace(" ", "_")] = float(nxt == pred and bool(successors))
        return items

    def chain_prior(item: dict, peers: list[dict], labels: dict, omit_key: tuple | None) -> dict[str, float]:
        base = _base_prior(item, peers, labels, omit_key)
        available = [p for p in peers if (p["dataset"], p["relation_id"], p["qid"]) != omit_key
                     and p["relation_id"] != item["relation_id"]]
        if not available:
            return base
        weighted = []
        for peer in available:
            distance = (1.5 * abs(item["static"]["hop"] - peer["static"]["hop"])
                        + abs(item["static"]["length"] - peer["static"]["length"])
                        + abs(item["static"]["relative_hop"] - peer["static"]["relative_hop"])
                        + .5 * (item["predicate"] != peer["predicate"])
                        + .35 * (item["predecessor_predicate"] != peer["predecessor_predicate"])
                        + .35 * (item["successor_predicate"] != peer["successor_predicate"])
                        + .25 * (item["relation_role"] != peer["relation_role"]))
            key = peer["dataset"], peer["relation_id"], peer["qid"]
            weighted.append((math.exp(-distance), labels[key]["label"]))
        base["chain"] = ((sum(weight * value for weight, value in weighted)
                          + model_influence.PRIOR_STRENGTH * base["global_rate"])
                         / (sum(weight for weight, _ in weighted) + model_influence.PRIOR_STRENGTH))
        return base

    model_influence.build_items = build_items
    model_influence.prior = chain_prior


def main(out: pathlib.Path) -> None:
    out.mkdir(parents=True, exist_ok=True)
    with (out / "verified_relation_groups.csv").open(newline="") as handle:
        groups = {row["relation_id"] for row in csv.DictReader(handle)}
    if len(groups) != 21:
        raise ValueError("Expected the 21 frozen verified relation groups")
    core_verified = out / "verified_shared_relation_groups.csv"
    if core_verified.exists():
        with core_verified.open(newline="") as handle:
            core_groups = {row["relation_id"] for row in csv.DictReader(handle)
                           if row["audit_status"] == "VERIFIED_BENCHMARK_CHAIN"}
        if core_groups != groups:
            raise ValueError("Core model verification groups differ from frozen 21 groups")
    else:
        core_verified.write_bytes((out / "verified_relation_groups.csv").read_bytes())
    with (FROZEN / "qa_chain_structures.csv").open(newline="") as handle:
        source = csv.DictReader(handle)
        fields = source.fieldnames
        rows = [row for row in source if row["relation_id"] in groups]
    if len(rows) != 52:
        raise ValueError("Expected 52 QA structures in the selected groups")
    path = out / "qa_chain_structures.csv"
    if path.exists():
        with path.open(newline="") as handle:
            prior = list(csv.DictReader(handle))
        if prior != rows:
            raise ValueError("Frozen QA structure manifest changed")
    else:
        with path.open("w", newline="") as handle:
            writer = csv.DictWriter(handle, fields)
            writer.writeheader()
            writer.writerows(rows)
    install_chain_features(out)
    model_influence.main(out, SHARED)
    comparability = write_raw_group_mean_baseline(out)
    status = json.loads((out / "model_status.json").read_text())
    status["study_scope"] = "21_REVIEWED_GROUPS_52_QA"
    status["eligible_C2_scope"] = "14_FUNCTIONAL_RELATION_GROUPS_38_QA"
    status["primary_label_source"] = "THIS_RUN_PAIRED_C0_C1_C2_ONLY"
    status["historical_native_proxy_is_primary"] = False
    status["paired_labels_excluded_no_development_group"] = max(
        0, status["paired_controlled_qa"] - status["eligible_development_qa"]
        - status["eligible_validation_qa"])
    status["within_group_validation_groups_with_2plus_qa"] = comparability["eligible_validation_groups_with_2plus_qa"]
    status["within_group_validation_qa_in_2plus_groups"] = comparability["eligible_validation_qa_in_2plus_groups"]
    (out / "model_status.json").write_text(json.dumps(status, ensure_ascii=False, indent=2) + "\n")
    config_path = out / "model_config.json"
    config = json.loads(config_path.read_text())
    config["study_chain_features"] = ["shared_hop", "path_length", "predecessor_predicate",
                                      "successor_predicate", "relation_role", "exact_intermediate_binding",
                                      "alternative_path_available", "direct_answer_available",
                                      "gold_complete_verified"]
    config["study_chain_prior"] = "DEVELOPMENT_OTHER_GROUP_WEIGHTED_HOP_LENGTH_PREDECESSOR_SUCCESSOR_ROLE_DISTANCE"
    config["constant_in_this_cohort"] = ["path_length=2", "exact_intermediate_binding=1",
                                         "alternative_path_available=0", "direct_answer_available=0",
                                         "gold_complete_verified=1"]
    config["evaluation_note"] = "These constant features cannot explain within-group sensitivity in this cohort."
    config["training_relation_sensitivity_definition"] = "EMPIRICAL_BAYES_SMOOTHED_DEV_GROUP_MEAN_PRIOR_STRENGTH_2"
    config["additional_raw_group_mean_comparator"] = "UNSMOOTHED_MEAN_OF_ELIGIBLE_DEVELOPMENT_QA_WITHIN_SAME_RELATION_GROUP"
    config_path.write_text(json.dumps(config, ensure_ascii=False, indent=2) + "\n")


def write_raw_group_mean_baseline(out: pathlib.Path) -> dict:
    """Separate raw group mean comparator; no validation label enters scores."""
    chains = model_influence.read_csv(out / "qa_chain_structures.csv")
    groups = {r["relation_id"]: r for r in model_influence.read_csv(SHARED / "shared_relation_groups.csv")}
    items = model_influence.build_items(chains, groups)
    verified = {r["relation_id"] for r in model_influence.read_csv(out / "verified_shared_relation_groups.csv")
                if r["audit_status"] == "VERIFIED_BENCHMARK_CHAIN"}
    labels, _ = model_influence.paired_labels(items, model_influence.read_csv(out / "cross_query_reader_results.csv"))
    labels = {key: value for key, value in labels.items() if key[1] in verified}
    train = [i for i in items if i["role"] == "DEVELOPMENT" and
             (i["dataset"], i["relation_id"], i["qid"]) in labels]
    train_groups = {i["relation_id"] for i in train}
    val = [i for i in items if i["role"] == "VALIDATION" and i["relation_id"] in train_groups and
           (i["dataset"], i["relation_id"], i["qid"]) in labels]
    val_counts = collections.Counter(i["relation_id"] for i in val)
    static_val_counts = collections.Counter(i["relation_id"] for i in items
                                            if i["role"] == "VALIDATION" and i["relation_id"] in verified
                                            and i["predicate"] in {"father", "mother"})
    valid = (len(train) >= model_influence.MIN_DEV and len(val) >= model_influence.MIN_VAL and
             len(train_groups) >= model_influence.MIN_GROUPS and
             len({labels[(i["dataset"], i["relation_id"], i["qid"])] ["label"] for i in train}) == 2)
    reason = "" if valid else (f"PAIRED_CONTROLLED_LABELS_INSUFFICIENT:dev={len(train)},val={len(val)},"
                               f"groups={len(train_groups)}")
    if valid:
        by_group: dict[str, list[int]] = collections.defaultdict(list)
        for item in train:
            key = item["dataset"], item["relation_id"], item["qid"]
            by_group[item["relation_id"]].append(labels[key]["label"])
        scores = {(i["dataset"], i["relation_id"], i["qid"]):
                  sum(by_group[i["relation_id"]]) / len(by_group[i["relation_id"]]) for i in val}
        result = model_influence.metrics("RawGroupMean", train, val, scores, labels, 0.0)
        raw_predictions = [dict(method="RawGroupMean", dataset=i["dataset"], relation_id=i["relation_id"],
                                qid=i["qid"], status="COMPLETED", split_role="VALIDATION",
                                observed_label=labels[i["dataset"], i["relation_id"], i["qid"]]["label"],
                                predicted_sensitivity=scores[i["dataset"], i["relation_id"], i["qid"]],
                                shared_hop=i["shared_hop"], path_length=i["path_length"], reason="") for i in val]
    else:
        result = dict(method="RawGroupMean", split="SPLIT_A_SAME_RELATION_QUERY_HOLDOUT", status="NOT_RUN",
                      train_qa=len(train), validation_qa=len(val), train_relation_groups=len(train_groups),
                      validation_relation_groups=len(val_counts), validation_positives="", accuracy="",
                      precision_at_5="", recall_at_5="", precision_at_10="", recall_at_10="",
                      spearman_rho="", group_mean_absolute_error="", within_group_absolute_error="",
                      fit_seconds=0, reason=reason)
        raw_predictions = []
    core_rows = model_influence.read_csv(out / "baseline_comparison.csv")
    comparable_counts = all(int(r["train_qa"]) == len(train) and int(r["validation_qa"]) == len(val)
                            for r in core_rows)
    if not comparable_counts:
        raise ValueError("Core methods and raw group mean use different eligible sample counts")
    if valid:
        expected = {(i["dataset"], i["relation_id"], i["qid"]) for i in val}
        prediction_rows = model_influence.read_csv(out / "counterfactual_model_results.csv")
        for method in model_influence.METHODS:
            actual = {(r["dataset"], r["relation_id"], r["qid"]) for r in prediction_rows
                      if r["method"] == method and r["status"] == "COMPLETED"}
            if actual != expected:
                raise ValueError(f"Validation QA set differs for {method} and raw group mean")
    model_influence.write_csv(out / "raw_group_mean_baseline.csv", model_influence.FIELDNAMES, [result])
    prediction_fields = ["method", "dataset", "relation_id", "qid", "status", "split_role",
                         "observed_label", "predicted_sensitivity", "shared_hop", "path_length", "reason"]
    model_influence.write_csv(out / "raw_group_mean_predictions.csv", prediction_fields, raw_predictions)
    transfer_rows = []
    transfer_summary = []
    transfer_methods = list(model_influence.METHODS) + list(model_influence.ABLATIONS) + ["RawGroupMean"]
    if valid:
        core_predictions = model_influence.read_csv(out / "counterfactual_model_results.csv")
        by_method = collections.defaultdict(dict)
        for row in core_predictions + raw_predictions:
            if row["status"] != "COMPLETED":
                continue
            by_method[row["method"]][row["dataset"], row["relation_id"], row["qid"]] = row
        raw_scores = {key: float(row["predicted_sensitivity"]) for key, row in by_method["RawGroupMean"].items()}
        smoothed_scores = {key: float(row["predicted_sensitivity"])
                           for key, row in by_method["TrainingRelationSensitivity"].items()}
        dev_counts = collections.Counter(i["relation_id"] for i in train)
        dev_signatures = collections.defaultdict(set)
        for item in train:
            dev_signatures[item["relation_id"]].add(item["path_signature"])
        for method in transfer_methods:
            method_rows = by_method[method]
            if set(method_rows) != set(raw_scores):
                raise ValueError(f"Transfer metric sample mismatch for {method}")
            for item in val:
                key = item["dataset"], item["relation_id"], item["qid"]
                y = labels[key]["label"]
                p = float(method_rows[key]["predicted_sensitivity"])
                raw_p = raw_scores[key]
                group_p = smoothed_scores[key]
                transfer_rows.append(dict(method=method, dataset=item["dataset"], relation_id=item["relation_id"],
                                          qid=item["qid"], split_role="VALIDATION", observed_label=y,
                                          predicted_sensitivity=p, qa_absolute_error=abs(p-y),
                                          smoothed_group_mean_prediction=group_p,
                                          smoothed_group_mean_absolute_error=abs(group_p-y),
                                          raw_group_mean_prediction=raw_p,
                                          raw_group_mean_absolute_error=abs(raw_p-y),
                                          error_delta_vs_smoothed_group_mean=abs(p-y)-abs(group_p-y),
                                          error_delta_vs_raw_group_mean=abs(p-y)-abs(raw_p-y),
                                          development_qa_in_relation_group=dev_counts[item["relation_id"]],
                                          shared_hop=item["shared_hop"], path_length=item["path_length"],
                                          validation_path_signature_not_seen_in_dev=(
                                              item["path_signature"] not in dev_signatures[item["relation_id"]]),
                                          interpretation="SAME_RELATION_DEVELOPMENT_TO_VALIDATION_QA_TRANSFER"))
            errors = [r["qa_absolute_error"] for r in transfer_rows if r["method"] == method]
            deltas = [r["error_delta_vs_raw_group_mean"] for r in transfer_rows if r["method"] == method]
            transfer_summary.append(dict(method=method, status="COMPLETED", validation_qa=len(errors),
                                         validation_relation_groups=len(val_counts),
                                         qa_mean_absolute_error=sum(errors)/len(errors),
                                         mean_error_delta_vs_raw_group_mean=sum(deltas)/len(deltas),
                                         groups_with_2plus_validation_qa=sum(n>=2 for n in val_counts.values()),
                                         reason=""))
    else:
        transfer_summary = [dict(method=method, status="NOT_RUN", validation_qa=len(val),
                                 validation_relation_groups=len(val_counts), qa_mean_absolute_error="",
                                 mean_error_delta_vs_raw_group_mean="",
                                 groups_with_2plus_validation_qa=sum(n>=2 for n in val_counts.values()),
                                 reason=reason) for method in transfer_methods]
    transfer_fields = ["method", "dataset", "relation_id", "qid", "split_role", "observed_label",
                       "predicted_sensitivity", "qa_absolute_error", "smoothed_group_mean_prediction",
                       "smoothed_group_mean_absolute_error", "raw_group_mean_prediction",
                       "raw_group_mean_absolute_error", "error_delta_vs_smoothed_group_mean",
                       "error_delta_vs_raw_group_mean", "development_qa_in_relation_group",
                       "shared_hop", "path_length", "validation_path_signature_not_seen_in_dev", "interpretation"]
    model_influence.write_csv(out / "model_transfer_error.csv", transfer_fields, transfer_rows)
    model_influence.write_csv(out / "model_transfer_comparison.csv", list(transfer_summary[0]), transfer_summary)
    comparability = dict(status="COMPLETED" if valid else "NOT_RUN", reason=reason,
                         cohort_verified_groups=len(verified), cohort_static_validation_qa=sum(static_val_counts.values()),
                         cohort_static_validation_groups_with_2plus_qa=sum(n >= 2 for n in static_val_counts.values()),
                         eligible_training_qa=len(train), eligible_validation_qa=len(val),
                         eligible_training_groups=len(train_groups),
                         eligible_validation_groups_with_2plus_qa=sum(n >= 2 for n in val_counts.values()),
                         eligible_validation_qa_in_2plus_groups=sum(n for n in val_counts.values() if n >= 2),
                         all_methods_use_same_eligible_validation_qa=comparable_counts,
                         training_group_sensitivity_is_smoothed_not_raw=True,
                         raw_group_mean_uses_development_labels_only=True,
                         validation_labels_used_in_prediction_features=False,
                         frequency_group_degree_is_label_free_but_transductive=True,
                         singleton_development_groups_can_have_group_prior_train_inference_shift=True,
                         within_group_metric_requires_2plus_eligible_validation_qa_per_group=True,
                         core_within_group_absolute_error_defined=(sum(n>=2 for n in val_counts.values()) > 0),
                         qa_level_same_relation_dev_to_val_transfer_mae_status="COMPLETED" if valid else "NOT_RUN",
                         qa_level_transfer_is_not_within_group_relative_ranking=True,
                         interpretation="WITHIN_GROUP_VALIDATION_METRIC_HAS_AT_MOST_ONE_GROUP_IN_THIS_COHORT")
    (out / "model_comparability_audit.json").write_text(json.dumps(comparability, ensure_ascii=False, indent=2) + "\n")
    return comparability


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("out", type=pathlib.Path)
    main(parser.parse_args().out.resolve())
