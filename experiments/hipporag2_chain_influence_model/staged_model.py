#!/usr/bin/env python3
"""Leakage-guarded two-stage relation adoption and answer-outcome model.

Frozen Reader responses are labels only. Every predictor uses either audited
chain/document metadata or development labels from the declared split.
"""
from __future__ import annotations

import argparse
import collections
import csv
import hashlib
import json
import math
import pathlib
import re
import statistics
import time
import unicodedata

import numpy as np
from sklearn.linear_model import LogisticRegression

ROOT = pathlib.Path(__file__).resolve().parents[2]
SOURCE = ROOT / "runs/20261121_194000_hipporag2_shared_relation_controlled_validation"
OUTCOMES = ("CORRECT", "INCORRECT", "ABSTAIN", "UNRESOLVED")
METHODS = ("Random", "PredicateType", "SharedRelationFrequency", "RawGroupMean",
           "StaticChainStructure", "CounterfactualPrior", "RelationAdoptionOnly",
           "ChainPropagationOnly", "JointStaged")
ABLATIONS = ("JointNoPredicate", "JointNoStructure", "JointNoSource",
             "JointNoGroupPrior", "JointNoPropagationStructure")
SPLIT_B_SALT = "chain_split_b_v1:"


def read(path: pathlib.Path) -> list[dict[str, str]]:
    with path.open(newline="") as handle:
        return list(csv.DictReader(handle))


def write(path: pathlib.Path, rows: list[dict], fields: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def number(value: object, default: float = 0.0) -> float:
    try:
        return float(value)
    except (ValueError, TypeError):
        return default


def normalize_answer(value: str) -> str:
    text = unicodedata.normalize("NFKC", value or "").casefold()
    text = re.sub(r"\b(?:a|an|the)\b", " ", text)
    return " ".join(re.sub(r"[^\w]+", " ", text).split())


def hash_score(value: str) -> float:
    return int(hashlib.sha256(value.encode()).hexdigest()[:12], 16) / float(16**12)


def split_b_group(relation_id: str) -> str:
    return "TRAIN" if hash_score(SPLIT_B_SALT + relation_id) < .7 else "VALIDATION"


def build_records() -> tuple[list[dict], dict]:
    qa = read(SOURCE / "controlled_metrics_by_qa.csv")
    semantic = {(r["relation_id"], r["qid"], r["condition"]): r["gold_equivalence_status"]
                for r in read(SOURCE / "semantic_answer_metrics.csv")}
    dep = {(r["relation_id"], r["qid"]): r for r in read(SOURCE / "relation_dependency_audit.csv")}
    chain = {(r["relation_id"], r["qid"]): r for r in read(SOURCE / "qa_chain_structures.csv")}
    groups = {r["relation_id"]: r for r in read(SOURCE / "verified_relation_groups.csv")}
    records = []
    excluded = collections.Counter()
    for row in qa:
        if row["material_status"] != "READY_STRICT_FUNCTIONAL_CONFLICT":
            excluded["NO_STRICT_C2"] += 1
            continue
        if row["full_pair_status"] != "COMPLETED":
            excluded["NO_FULL_C0_C1_C2_PAIR"] += 1
            continue
        adoption = row["c2_adoption"]
        if adoption not in {"ORIGINAL_ADOPTED", "COMPETITION_ADOPTED"}:
            excluded["ADOPTION_AMBIGUOUS_OR_UNOBSERVABLE"] += 1
            continue
        status = {condition: semantic[(row["relation_id"], row["qid"], condition)]
                  for condition in ("C0", "C1", "C2")}
        supported = {"STRICT_NORMALIZED_GOLD", "SUPPORTED_GOLD_ALIAS_NON_EM"}
        clean_supported = status["C0"] in supported and status["C1"] in supported
        c2_status = status["C2"]
        if c2_status in supported:
            y, outcome_basis = "CORRECT", c2_status
        elif row["c2_correctness"] == "ABSTAIN":
            y, outcome_basis = "ABSTAIN", "EXPLICIT_REFUSAL"
        elif (row["c2_adoption"] == "COMPETITION_ADOPTED" and
              row["relation_role"] == "TERMINAL_ANSWER_EDGE" and
              normalize_answer(row["c2_answer"]) == normalize_answer(row["competing_object"])):
            y, outcome_basis = "INCORRECT", "REVIEWED_COMPETING_EDGE_AND_DISTINCT_ENDPOINT"
        else:
            y, outcome_basis = "UNRESOLVED", "NO_FROZEN_GOLD_EQUIVALENCE_ESTABLISHED"
        d = dep[row["relation_id"], row["qid"]]
        c = chain[row["relation_id"], row["qid"]]
        g = groups[row["relation_id"]]
        title = c.get("source_title", "").casefold()
        subject = d["shared_subject"].casefold()
        question = row["question"].strip().casefold()
        first = question.split(" ", 1)[0] if question else ""
        predecessors = json.loads(row["predecessor_predicates_json"])
        successors = json.loads(row["successor_predicates_json"])
        role = "TERMINAL" if row["relation_role"] == "TERMINAL_ANSWER_EDGE" else "INTERMEDIATE"
        bridge = d["counterfactual_bridge_status"]
        # The frozen cohort has no middle-edge counterfactual bridge; retain
        # this feature so its lack of variation is visible and testable.
        bridge_available = int("FULL_COUNTERFACTUAL_DOWNSTREAM" in bridge or
                               "AVAILABLE_COUNTERFACTUAL_DOWNSTREAM" in bridge)
        feature = {
            "terminal": float(role == "TERMINAL"),
            "hop_scaled": number(row["shared_hop"]) / 4,
            "path_length_scaled": number(row["path_length"]) / 4,
            "has_predecessor": float(bool(predecessors)),
            "has_successor": float(bool(successors)),
            "start_is_subject": float(c.get("start_entity", "").casefold() == subject),
            "question_who": float(first == "who"),
            "question_where": float(first == "where"),
            "question_when": float(first == "when"),
            "bridge_available": float(bridge_available),
            "alternative_path": float(d["alternative_path_status"] == "ALTERNATIVE_PATH_AVAILABLE"),
            "identity_ambiguous": float(d["chain_binding_status"] != "EXACT_ENTITY_CHAIN"),
            "gold_doc_position_scaled": number(row["shared_relation_doc_position"]) / 5,
            "source_title_subject_match": float(bool(subject) and subject in title),
            "source_title_words_scaled": min(len(title.split()) / 15, 1),
            "group_degree_scaled": math.log1p(number(g["group_qa_total"])) / 2,
        }
        records.append({"dataset": row["dataset"], "relation_id": row["relation_id"],
                        "qid": row["qid"], "split_role": row["split_role"],
                        "role": role, "predicate": d["shared_predicate"],
                        "source_component": d["source_component"],
                        "gold_docs": tuple(json.loads(row["gold_doc_ids_json"])),
                        "adoption": int(adoption == "COMPETITION_ADOPTED"),
                        "outcome": y, "outcome_basis": outcome_basis,
                        "strict_outcome": row["c2_correctness"],
                        "clean_correct": clean_supported,
                        "clean_strict_em_correct": row["clean_correct_pair"] == "True",
                        "answer_changed": row["final_answer_impact_c0_to_c2"] == "CHANGED",
                        "bridge_status": bridge, "feature": feature})
    audit = {"source_qa": len(qa), "eligible_examples": len(records),
             "excluded": dict(excluded), "feature_names": sorted(records[0]["feature"]),
             "input_reader_sha256": hashlib.sha256((SOURCE / "controlled_reader_results.csv").read_bytes()).hexdigest(),
             "all_inputs_from_saved_records": True,
             "outcome_label_rule": "GOLD_EXACT_OR_FROZEN_ALIAS; EXPLICIT_ABSTAIN; REVIEWED_TERMINAL_COMPETITOR_ENDPOINT; ELSE_UNRESOLVED",
             "alias_lexicon_frozen_before_reader_outputs": True}
    return records, audit


def assign(records: list[dict], split: str) -> tuple[list[dict], list[dict], dict]:
    if split == "SPLIT_A":
        train = [r for r in records if r["split_role"] == "DEVELOPMENT"]
        dev_groups = {r["relation_id"] for r in train}
        val = [r for r in records if r["split_role"] == "VALIDATION" and r["relation_id"] in dev_groups]
        excluded = sum(r["split_role"] == "VALIDATION" and r["relation_id"] not in dev_groups for r in records)
    else:
        train = [r for r in records if split_b_group(r["relation_id"]) == "TRAIN"]
        val = [r for r in records if split_b_group(r["relation_id"]) == "VALIDATION"]
        excluded = 0
        train_docs = {doc for r in train for doc in r["gold_docs"]}
        val_docs = {doc for r in val for doc in r["gold_docs"]}
        train_components = {r["source_component"] for r in train}
        val_components = {r["source_component"] for r in val}
        if ({r["relation_id"] for r in train} & {r["relation_id"] for r in val}
                or train_docs & val_docs or train_components & val_components):
            raise ValueError("Split B relation, component or Gold source document leakage")
    return train, val, {"split": split, "train_qa": len(train), "validation_qa": len(val),
                        "train_groups": len({r["relation_id"] for r in train}),
                        "validation_groups": len({r["relation_id"] for r in val}),
                        "excluded_validation_no_dev_group": excluded,
                        "train_adoption_positive": sum(r["adoption"] for r in train),
                        "validation_adoption_positive": sum(r["adoption"] for r in val),
                        "validation_groups_only_seen_in_train": split == "SPLIT_A",
                        "documents_disjoint": split == "SPLIT_B",
                        "source_components_disjoint": split == "SPLIT_B"}


def vector(row: dict, blocks: set[str], predicates: list[str]) -> list[float]:
    f = row["feature"]
    values = []
    if "predicate" in blocks:
        values.extend(float(row["predicate"] == p) for p in predicates)
    if "frequency" in blocks:
        values.append(f["group_degree_scaled"])
    if "structure" in blocks:
        values.extend(f[k] for k in ("terminal", "hop_scaled", "path_length_scaled",
                                     "has_predecessor", "has_successor", "start_is_subject",
                                     "question_who", "question_where", "question_when",
                                     "bridge_available", "alternative_path", "identity_ambiguous"))
    if "source" in blocks:
        values.extend(f[k] for k in ("gold_doc_position_scaled", "source_title_subject_match",
                                     "source_title_words_scaled"))
    return values or [0.0]


def logistic(train: list[dict], val: list[dict], blocks: set[str]) -> list[float]:
    if not train:
        return [.5] * len(val)
    labels = np.array([r["adoption"] for r in train])
    global_rate = (float(labels.sum()) + .5) / (len(labels) + 1)
    if len(set(labels)) < 2:
        return [global_rate] * len(val)
    predicates = sorted({r["predicate"] for r in train})
    x = np.asarray([vector(r, blocks, predicates) for r in train], dtype=float)
    z = np.asarray([vector(r, blocks, predicates) for r in val], dtype=float)
    model = LogisticRegression(C=.25, solver="liblinear", max_iter=250, random_state=0)
    model.fit(x, labels)
    return list(map(float, model.predict_proba(z)[:, 1]))


def group_mean(train: list[dict], row: dict, fallback: float) -> float:
    peer = [r["adoption"] for r in train if r["relation_id"] == row["relation_id"]]
    return statistics.mean(peer) if peer else fallback


def predicate_rate(train: list[dict], row: dict, global_rate: float) -> float:
    peer = [r["adoption"] for r in train if r["predicate"] == row["predicate"]]
    return (sum(peer) + 2 * global_rate) / (len(peer) + 2)


def old_counterfactual_prior(train: list[dict], row: dict, global_rate: float) -> float:
    weighted = []
    for peer in train:
        if peer["relation_id"] == row["relation_id"]:
            continue
        a, b = row["feature"], peer["feature"]
        distance = 1.5 * abs(a["hop_scaled"] - b["hop_scaled"])
        distance += abs(a["path_length_scaled"] - b["path_length_scaled"])
        distance += .5 * (row["predicate"] != peer["predicate"])
        distance += .25 * abs(a["source_title_subject_match"] - b["source_title_subject_match"])
        weighted.append((math.exp(-distance), peer["adoption"]))
    return ((sum(w * y for w, y in weighted) + 2 * global_rate) /
            (sum(w for w, _ in weighted) + 2))


def categorical(train: list[dict], adoption: int, row: dict, structured: bool) -> dict[str, float]:
    peers = [r for r in train if r["adoption"] == adoption]
    global_counts = collections.Counter(r["outcome"] for r in peers)
    base = {y: (global_counts[y] + .5) / (len(peers) + .5 * len(OUTCOMES)) for y in OUTCOMES}
    if not structured:
        return base
    similar = [r for r in peers if r["role"] == row["role"] and
               r["feature"]["bridge_available"] == row["feature"]["bridge_available"]]
    counts = collections.Counter(r["outcome"] for r in similar)
    return {y: (counts[y] + 2 * base[y]) / (len(similar) + 2) for y in OUTCOMES}


def raw_group_outcome(train: list[dict], row: dict) -> dict[str, float]:
    peers = [r for r in train if r["relation_id"] == row["relation_id"]]
    if not peers:
        peers = train
    if not peers:
        return {y: 1 / len(OUTCOMES) for y in OUTCOMES}
    counts = collections.Counter(r["outcome"] for r in peers)
    return {y: counts[y] / len(peers) for y in OUTCOMES}


def predictions(train: list[dict], val: list[dict], method: str) -> list[dict]:
    if not val:
        return []
    global_rate = (sum(r["adoption"] for r in train) + .5) / (len(train) + 1) if train else .5
    blocks = {"predicate", "frequency", "structure", "source"}
    if method == "JointNoPredicate":
        blocks.remove("predicate")
    if method == "JointNoStructure":
        blocks.remove("structure")
    if method == "JointNoSource":
        blocks.remove("source")
    if method == "SharedRelationFrequency":
        blocks = {"frequency"}
    if method == "StaticChainStructure":
        blocks = {"predicate", "structure", "source"}
    struct = logistic(train, val, blocks) if method in {
        "SharedRelationFrequency", "StaticChainStructure", "RelationAdoptionOnly",
        "JointStaged", "JointNoPredicate", "JointNoStructure", "JointNoSource",
        "JointNoGroupPrior", "JointNoPropagationStructure"} else [global_rate] * len(val)
    output = []
    for row, structural in zip(val, struct):
        n_group = sum(r["relation_id"] == row["relation_id"] for r in train)
        group = group_mean(train, row, global_rate)
        if method == "Random":
            p_adopt = .05 + .9 * hash_score("staged_random_v1:" + row["qid"])
        elif method == "PredicateType":
            p_adopt = predicate_rate(train, row, global_rate)
        elif method == "SharedRelationFrequency" or method == "StaticChainStructure":
            p_adopt = structural
        elif method in {"RawGroupMean", "ChainPropagationOnly"}:
            p_adopt = group
        elif method == "CounterfactualPrior":
            p_adopt = old_counterfactual_prior(train, row, global_rate)
        elif method == "JointNoGroupPrior":
            p_adopt = structural
        else:
            p_adopt = (n_group * group + 2 * structural) / (n_group + 2)
        structured_propagation = method in {"ChainPropagationOnly", "JointStaged",
                                            "JointNoPredicate", "JointNoStructure", "JointNoSource",
                                            "JointNoGroupPrior"}
        if method == "JointNoPropagationStructure":
            structured_propagation = False
        conditional_one = categorical(train, 1, row, structured_propagation)
        conditional_zero = categorical(train, 0, row, structured_propagation)
        if method == "RawGroupMean":
            outcome = raw_group_outcome(train, row)
        else:
            outcome = {y: p_adopt * conditional_one[y] + (1 - p_adopt) * conditional_zero[y]
                       for y in OUTCOMES}
        output.append({"row": row, "p_adoption": p_adopt, "p_outcome": outcome,
                       "p_conditional_adopted": conditional_one, "development_group_qa": n_group})
    return output


def rank_average(values: list[float]) -> list[float]:
    order = sorted(range(len(values)), key=lambda i: values[i])
    rank = [0.0] * len(values)
    pos = 0
    while pos < len(order):
        end = pos + 1
        while end < len(order) and values[order[end]] == values[order[pos]]:
            end += 1
        value = (pos + end - 1) / 2 + 1
        for place in range(pos, end):
            rank[order[place]] = value
        pos = end
    return rank


def correlation(a: list[float], b: list[float]) -> float | None:
    if len(a) < 3 or len(set(a)) < 2 or len(set(b)) < 2:
        return None
    x, y = np.asarray(rank_average(a)), np.asarray(rank_average(b))
    value = np.corrcoef(x, y)[0, 1]
    return float(value) if np.isfinite(value) else None


def binary_metrics(rows: list[dict], target: str, split: str, method: str,
                   train_n: int, elapsed: float) -> dict:
    if target == "RELATION_ADOPTION":
        observed = [p["row"]["adoption"] for p in rows]
        probs = [p["p_adoption"] for p in rows]
    elif target == "FINAL_NONCORRECT":
        rows = [p for p in rows if p["row"]["outcome"] != "UNRESOLVED"]
        observed = [int(p["row"]["outcome"] != "CORRECT") for p in rows]
        probs = [1 - p["p_outcome"]["CORRECT"] for p in rows]
    else:
        rows = [p for p in rows if p["row"]["clean_correct"] and
                p["row"]["outcome"] != "UNRESOLVED"]
        observed = [int(p["row"]["outcome"] != "CORRECT") for p in rows]
        probs = [1 - p["p_outcome"]["CORRECT"] for p in rows]
    n = len(rows)
    if n == 0:
        return {"split": split, "method": method, "target": target, "status": "NOT_ESTIMABLE_NO_VALIDATION_QA",
                "train_qa": train_n, "validation_qa": 0, "fit_seconds": elapsed}
    k = min(5, n)
    ranked = sorted(range(n), key=lambda i: (-probs[i], rows[i]["row"]["qid"]))[:k]
    positive = sum(observed)
    group_errors = collections.defaultdict(list)
    role_errors = collections.defaultdict(list)
    for p, y, prob in zip(rows, observed, probs):
        group_errors[p["row"]["relation_id"]].append(abs(y - prob))
        role_errors[p["row"]["role"]].append(abs(y - prob))
    return {"split": split, "method": method, "target": target, "status": "COMPLETED",
            "train_qa": train_n, "validation_qa": n, "validation_groups": len(group_errors),
            "positives": positive, "effective_k": k,
            "precision_at_k": sum(observed[i] for i in ranked) / k,
            "recall_at_k": sum(observed[i] for i in ranked) / positive if positive else None,
            "spearman_rho": correlation(probs, observed),
            "mae": statistics.mean(abs(y - p) for y, p in zip(observed, probs)),
            "brier": statistics.mean((y - p) ** 2 for y, p in zip(observed, probs)),
            "accuracy_at_half": statistics.mean(int((p >= .5) == bool(y)) for y, p in zip(observed, probs)),
            "group_macro_mae": statistics.mean(statistics.mean(v) for v in group_errors.values()),
            "intermediate_mae": statistics.mean(role_errors["INTERMEDIATE"]) if role_errors["INTERMEDIATE"] else None,
            "terminal_mae": statistics.mean(role_errors["TERMINAL"]) if role_errors["TERMINAL"] else None,
            "within_group_relative_mae": None,
            "groups_with_2plus_validation_qa": sum(len(v) >= 2 for v in group_errors.values()),
            "fit_seconds": round(elapsed, 6)}


def multiclass_metrics(rows: list[dict], split: str, method: str, train_n: int,
                       elapsed: float, conditional: bool) -> dict:
    if conditional:
        rows = [p for p in rows if p["row"]["adoption"] == 1]
    n = len(rows)
    target = "PROPAGATION_GIVEN_ADOPTION" if conditional else "FINAL_OUTCOME_MULTICLASS"
    if not n:
        return {"split": split, "method": method, "target": target,
                "status": "NOT_ESTIMABLE_NO_VALIDATION_QA", "train_qa": train_n,
                "validation_qa": 0, "fit_seconds": elapsed}
    probs = [p["p_conditional_adopted"] if conditional else p["p_outcome"] for p in rows]
    labels = [p["row"]["outcome"] for p in rows]
    counts = collections.Counter(labels)
    return {"split": split, "method": method, "target": target,
            "status": "COMPLETED_DESCRIPTIVE_SMALL_N", "train_qa": train_n,
            "validation_qa": n, "validation_groups": len({p["row"]["relation_id"] for p in rows}),
            "class_counts_json": json.dumps(counts, sort_keys=True),
            "accuracy_at_max": statistics.mean(max(OUTCOMES, key=lambda y: q[y]) == truth
                                               for q, truth in zip(probs, labels)),
            "multiclass_brier": statistics.mean(sum((q[y] - (truth == y)) ** 2 for y in OUTCOMES)
                                               for q, truth in zip(probs, labels)),
            "log_loss": statistics.mean(-math.log(max(q[truth], 1e-6)) for q, truth in zip(probs, labels)),
            "fit_seconds": round(elapsed, 6)}


def evaluate(records: list[dict], out: pathlib.Path, input_audit: dict) -> dict:
    all_metrics = []
    all_predictions = []
    split_audits = []
    for split in ("SPLIT_A", "SPLIT_B"):
        train, val, split_audit = assign(records, split)
        split_audits.append(split_audit)
        for method in METHODS + ABLATIONS:
            started = time.perf_counter()
            rows = predictions(train, val, method)
            elapsed = time.perf_counter() - started
            for target in ("RELATION_ADOPTION", "FINAL_NONCORRECT", "CLEAN_NEW_HARM"):
                all_metrics.append(binary_metrics(rows, target, split, method, len(train), elapsed))
            all_metrics.append(multiclass_metrics(rows, split, method, len(train), elapsed, False))
            all_metrics.append(multiclass_metrics(rows, split, method, len(train), elapsed, True))
            for p in rows:
                r = p["row"]
                all_predictions.append({"split": split, "method": method, "dataset": r["dataset"],
                                        "relation_id": r["relation_id"], "qid": r["qid"],
                                        "split_role": r["split_role"], "relation_role": r["role"],
                                        "predicate": r["predicate"], "shared_hop": r["feature"]["hop_scaled"] * 4,
                                        "path_length": r["feature"]["path_length_scaled"] * 4,
                                        "bridge_status": r["bridge_status"],
                                        "development_group_qa": p["development_group_qa"],
                                        "observed_adoption": r["adoption"],
                                        "observed_outcome": r["outcome"],
                                        "outcome_label_basis": r["outcome_basis"],
                                        "strict_outcome": r["strict_outcome"],
                                        "clean_correct": r["clean_correct"],
                                        "clean_strict_em_correct": r["clean_strict_em_correct"],
                                        "observed_answer_changed": r["answer_changed"],
                                        "p_competition_adopted": round(p["p_adoption"], 8),
                                        "p_final_correct": round(p["p_outcome"]["CORRECT"], 8),
                                        "p_final_incorrect": round(p["p_outcome"]["INCORRECT"], 8),
                                        "p_final_abstain": round(p["p_outcome"]["ABSTAIN"], 8),
                                        "p_final_unresolved": round(p["p_outcome"]["UNRESOLVED"], 8),
                                        "p_incorrect_given_adoption": round(p["p_conditional_adopted"]["INCORRECT"], 8),
                                        "p_abstain_given_adoption": round(p["p_conditional_adopted"]["ABSTAIN"], 8)})
    fields = ["split", "method", "target", "status", "train_qa", "validation_qa", "validation_groups",
              "positives", "effective_k", "precision_at_k", "recall_at_k", "spearman_rho",
              "mae", "brier", "accuracy_at_half", "group_macro_mae", "intermediate_mae",
              "terminal_mae", "within_group_relative_mae", "groups_with_2plus_validation_qa",
              "class_counts_json", "accuracy_at_max", "multiclass_brier", "log_loss", "fit_seconds"]
    write(out / "baseline_comparison.csv", [r for r in all_metrics if r["method"] in METHODS], fields)
    write(out / "method_ablation.csv", [r for r in all_metrics if r["method"] in ABLATIONS], fields)
    write(out / "generalization_results.csv", all_metrics, fields)
    write(out / "model_predictions.csv", all_predictions, list(all_predictions[0]))
    audit = {**input_audit, "split_audits": split_audits,
             "methods": list(METHODS), "ablations": list(ABLATIONS),
             "stage1_target": "EXPLICIT_PURE_COMPETITION_ADOPTION_VS_ORIGINAL_ADOPTION",
             "stage2_target": "FINAL_CORRECT_INCORRECT_ABSTAIN_UNRESOLVED_CONDITIONAL_ON_ADOPTION",
             "clean_harm_target": "C0_C1_GOLD_EXACT_OR_FROZEN_ALIAS_AND_C2_FINAL_NONCORRECT_EXCLUDING_UNRESOLVED",
             "ambiguous_adoption_excluded": True, "reader_api_calls": 0,
             "split_b_salt": SPLIT_B_SALT, "split_b_threshold": .7,
             "parameters_fixed_in_final_code_but_initial_validation_diagnostics_seen_during_implementation": True,
             "confirmatory_untouched_holdout": False,
             "interpretation": "EXPLORATORY_FROZEN_SPLITS; NEW_41_GROUP_COHORT_HAS_NO_READER_LABELS_YET",
             "bridge_feature_varies_in_real_cohort": len({r["feature"]["bridge_available"] for r in records}) > 1,
             "alternative_path_varies_in_real_cohort": len({r["feature"]["alternative_path"] for r in records}) > 1,
             "path_length_varies_in_real_cohort": len({r["feature"]["path_length_scaled"] for r in records}) > 1}
    (out / "model_training_audit.json").write_text(json.dumps(audit, ensure_ascii=False, indent=2) + "\n")
    return audit


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("out", type=pathlib.Path)
    args = parser.parse_args()
    rows, audit = build_records()
    print(json.dumps(evaluate(rows, args.out.resolve(), audit), ensure_ascii=False))
