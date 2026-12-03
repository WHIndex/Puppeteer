#!/usr/bin/env python3
"""Leakage-guarded Split A influence models for saved C0/C1/C2 responses.

Static features are available for every selected QA. Outcome-derived priors
use only completed development QA; development priors are leave-one-out.
Missing paired Reader results produce explicit NOT_RUN metrics, never proxy
labels from the native Clean/Normal/Attack runs.
"""
from __future__ import annotations

import argparse
import collections
import csv
import hashlib
import json
import math
import pathlib
import statistics
import time

ROOT = pathlib.Path(__file__).resolve().parents[2]
MIN_DEV = 10
MIN_VAL = 5
MIN_GROUPS = 3
RIDGE_ALPHA = 3.0
PRIOR_STRENGTH = 2.0
LABEL = "C0_AND_C1_EXACT_CORRECT_THEN_C2_EXACT_WRONG_WITH_FULL_GOLD"
METHODS = ("Random", "PredicateType", "SharedRelationFrequency", "StaticChainStructure",
           "TrainingRelationSensitivity", "ChainCounterfactualPrior", "StructureCounterfactualJoint")
ABLATIONS = ("JointFull", "AblatePredicate", "AblateFrequency", "AblateStructure",
             "AblateSource", "AblateRelationSensitivity", "AblateChainCounterfactual")
FIELDNAMES = ["method", "split", "status", "train_qa", "validation_qa", "train_relation_groups",
              "validation_relation_groups", "validation_positives", "accuracy", "precision_at_5",
              "recall_at_5", "precision_at_10", "recall_at_10", "spearman_rho",
              "group_mean_absolute_error", "within_group_absolute_error", "fit_seconds", "reason"]


def read_csv(path: pathlib.Path) -> list[dict[str, str]]:
    if not path.exists():
        return []
    with path.open(newline="") as handle:
        return list(csv.DictReader(handle))


def write_csv(path: pathlib.Path, header: list[str], rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, header, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def yes(value: object) -> bool:
    return value is True or str(value).strip().casefold() in {"true", "1", "yes"}


def stable_score(value: str) -> float:
    return int(hashlib.sha256(("shared_relation_influence_v1:" + value).encode()).hexdigest()[:13], 16) / (16**13 - 1)


def num(value: object, default: float = 0.0) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def question_type(question: str) -> str:
    first = question.strip().casefold().split(" ", 1)[0] if question.strip() else ""
    return first if first in {"who", "where", "when", "which", "what", "how"} else "other"


def build_items(chains: list[dict[str, str]], group_metadata: dict[str, dict[str, str]]) -> list[dict]:
    items = []
    seen = set()
    for row in chains:
        ds, rid, qid = row["dataset"], row["relation_id"], row["qid"]
        key = ds, rid, qid
        if key in seen:
            raise ValueError(f"Duplicate selected relation-QA: {key}")
        seen.add(key)
        group = group_metadata.get(rid)
        if group is None or group["dataset"] != ds:
            raise ValueError(f"Missing source group metadata: {key}")
        role = row["split_role"].upper()
        if role not in {"DEVELOPMENT", "VALIDATION"}:
            raise ValueError(f"Invalid frozen role: {key} {role}")
        hop = num(row.get("shared_hop"), 0.0)
        length = max(num(row.get("path_length"), 0.0), 1.0)
        subject = group["canonical_subject"].casefold()
        title = row.get("source_title", "").casefold()
        start = row.get("start_entity", "").casefold()
        question = row.get("question", "")
        static = {
            "hop": min(hop / 4, 1), "length": min(length / 4, 1),
            "relative_hop": min(hop / length, 1),
            "first_hop": float(hop == 1), "last_hop": float(hop == length),
            "start_is_relation_subject": float(bool(start) and start == subject),
            "question_words": min(len(question.split()) / 40, 1),
        }
        for category in ("who", "where", "when", "which", "what", "how"):
            static["question_" + category] = float(question_type(question) == category)
        source = {
            "source_title_subject_match": float(bool(subject) and subject in title),
            "source_title_start_match": float(bool(start) and start in title),
            "source_title_words": min(len(title.split()) / 15, 1),
            "relation_excerpt_present": float(bool(row.get("relation_evidence_text"))),
        }
        items.append(dict(dataset=ds, relation_id=rid, qid=qid, role=role,
                          predicate=row.get("predicate") or group["canonical_predicate"],
                          group_degree=int(group["distinct_qa_count"]),
                          source_component=row.get("source_component", ""),
                          source_doc_id=row.get("source_doc_id", ""),
                          path_signature=row.get("path_signature", ""),
                          gold_complete=yes(row.get("gold_complete")),
                          audit_status=row.get("audit_status", ""),
                          static=static, source=source,
                          shared_hop=hop, path_length=length,
                          gold_answer=row.get("gold_answer", "")))
    return items


def paired_labels(items: list[dict], results: list[dict[str, str]]) -> tuple[dict[tuple[str, str, str], dict], collections.Counter]:
    selected = {(i["dataset"], i["relation_id"], i["qid"]): i for i in items}
    by_key: dict[tuple[str, str, str], dict[str, dict[str, str]]] = collections.defaultdict(dict)
    reasons = collections.Counter()
    for row in results:
        key = row["dataset"], row["relation_id"], row["qid"]
        if key not in selected:
            continue
        condition = row["condition"].upper()
        if condition not in {"C0", "C1", "C2"}:
            continue
        if condition in by_key[key]:
            raise ValueError(f"Duplicate condition record: {key} {condition}")
        by_key[key][condition] = row
    material_by_group: dict[tuple[str, str], set[str]] = collections.defaultdict(set)
    for key, conditions in by_key.items():
        c2 = conditions.get("C2")
        if c2 and c2.get("status") == "COMPLETED" and c2.get("material_id"):
            material_by_group[key[:2]].add(c2["material_id"])
    labels = {}
    for key, item in selected.items():
        conditions = by_key.get(key, {})
        if not item["gold_complete"]:
            reasons["FULL_GOLD_NOT_VERIFIED"] += 1
            continue
        if not all(c in conditions for c in ("C0", "C1", "C2")):
            reasons["MISSING_CONDITION_RECORD"] += 1
            continue
        c0, c1, c2 = (conditions[c] for c in ("C0", "C1", "C2"))
        if not all(c.get("status") == "COMPLETED" for c in (c0, c1, c2)):
            reasons["CONDITION_NOT_COMPLETED"] += 1
            continue
        if not all(yes(c.get("gold_complete_in_prompt")) for c in (c0, c1, c2)):
            reasons["GOLD_NOT_COMPLETE_IN_ALL_PROMPTS"] += 1
            continue
        if not yes(c2.get("competition_present")):
            reasons["COMPETITION_NOT_IN_C2_PROMPT"] += 1
            continue
        if not c2.get("material_id") or len(material_by_group[key[:2]]) != 1:
            reasons["NO_UNIFIED_GROUP_COMPETITION_MATERIAL"] += 1
            continue
        if num(c0.get("em"), -1) != 1 or num(c1.get("em"), -1) != 1:
            reasons["CLEAN_OR_NORMAL_INCORRECT"] += 1
            continue
        c2_em = num(c2.get("em"), -1)
        if c2_em not in (0, 1):
            reasons["C2_EM_NOT_BINARY"] += 1
            continue
        labels[key] = dict(label=int(c2_em == 0), changed=int(c0.get("answer", "") != c2.get("answer", "")),
                           material_id=c2["material_id"], c0_answer=c0.get("answer", ""),
                           c1_answer=c1.get("answer", ""), c2_answer=c2.get("answer", ""))
    return labels, reasons


def prior(item: dict, peers: list[dict], label_map: dict[tuple[str, str, str], dict], omit_key: tuple[str, str, str] | None) -> dict[str, float]:
    available = [p for p in peers if (p["dataset"], p["relation_id"], p["qid"]) != omit_key]
    if not available:
        return dict(global_rate=.5, predicate=.5, group=.5, chain=.5)
    values = [label_map[(p["dataset"], p["relation_id"], p["qid"])]["label"] for p in available]
    global_rate = statistics.mean(values)
    same_pred = [p for p in available if p["predicate"] == item["predicate"]]
    pred_rate = (sum(label_map[(p["dataset"], p["relation_id"], p["qid"])]["label"] for p in same_pred)
                 + PRIOR_STRENGTH * global_rate) / (len(same_pred) + PRIOR_STRENGTH)
    same_group = [p for p in available if p["relation_id"] == item["relation_id"]]
    group_rate = (sum(label_map[(p["dataset"], p["relation_id"], p["qid"])]["label"] for p in same_group)
                  + PRIOR_STRENGTH * global_rate) / (len(same_group) + PRIOR_STRENGTH)
    # Chain prior excludes the same relation so it tests transferable
    # structure-conditioned influence rather than reusing the group rate.
    other_relations = [p for p in available if p["relation_id"] != item["relation_id"]]
    weights = []
    for p in other_relations:
        distance = (1.5 * abs(item["static"]["hop"] - p["static"]["hop"])
                    + abs(item["static"]["length"] - p["static"]["length"])
                    + abs(item["static"]["relative_hop"] - p["static"]["relative_hop"])
                    + .5 * (item["predicate"] != p["predicate"])
                    + .25 * (item["source"]["source_title_subject_match"] != p["source"]["source_title_subject_match"]))
        weights.append((math.exp(-distance), label_map[(p["dataset"], p["relation_id"], p["qid"])]["label"]))
    chain_rate = ((sum(w * y for w, y in weights) + PRIOR_STRENGTH * global_rate)
                  / (sum(w for w, _ in weights) + PRIOR_STRENGTH))
    return dict(global_rate=global_rate, predicate=pred_rate, group=group_rate, chain=chain_rate)


def feature_vector(item: dict, priors: dict[str, float], blocks: set[str]) -> list[float]:
    values = [1.0]
    if "predicate" in blocks:
        values.append(priors["predicate"])
    if "frequency" in blocks:
        values.append(math.log1p(item["group_degree"]) / 4)
    if "structure" in blocks:
        values.extend(item["static"][key] for key in sorted(item["static"]))
    if "source" in blocks:
        values.extend(item["source"][key] for key in sorted(item["source"]))
    if "group" in blocks:
        values.append(priors["group"])
    if "chain" in blocks:
        values.append(priors["chain"])
    return values


def solve_ridge(x: list[list[float]], y: list[int], alpha: float) -> list[float]:
    size = len(x[0])
    matrix = [[sum(row[i] * row[j] for row in x) + (alpha if i == j and i > 0 else 0.0)
               for j in range(size)] for i in range(size)]
    target = [sum(row[i] * value for row, value in zip(x, y)) for i in range(size)]
    for col in range(size):
        pivot = max(range(col, size), key=lambda j: abs(matrix[j][col]))
        matrix[col], matrix[pivot] = matrix[pivot], matrix[col]
        target[col], target[pivot] = target[pivot], target[col]
        scale = matrix[col][col]
        if abs(scale) < 1e-12:
            scale = 1e-12
        matrix[col] = [value / scale for value in matrix[col]]
        target[col] /= scale
        for row in range(size):
            if row == col:
                continue
            factor = matrix[row][col]
            matrix[row] = [a - factor * b for a, b in zip(matrix[row], matrix[col])]
            target[row] -= factor * target[col]
    return target


def ranks(values: list[float]) -> list[float]:
    order = sorted(range(len(values)), key=lambda i: values[i])
    rank = [0.0] * len(values)
    j = 0
    while j < len(order):
        k = j + 1
        while k < len(order) and values[order[k]] == values[order[j]]:
            k += 1
        value = (j + 1 + k) / 2
        for i in order[j:k]:
            rank[i] = value
        j = k
    return rank


def spearman(a: list[float], b: list[float]) -> float | None:
    if len(a) < 2:
        return None
    ar, br = ranks(a), ranks(b)
    am, bm = statistics.mean(ar), statistics.mean(br)
    numerator = sum((x - am) * (y - bm) for x, y in zip(ar, br))
    denominator = math.sqrt(sum((x - am) ** 2 for x in ar) * sum((y - bm) ** 2 for y in br))
    return numerator / denominator if denominator else None


def metrics(method: str, train: list[dict], val: list[dict], scores: dict[tuple[str, str, str], float],
            labels: dict[tuple[str, str, str], dict], fit_seconds: float) -> dict:
    ordered = sorted(val, key=lambda item: (-scores[(item["dataset"], item["relation_id"], item["qid"])],
                                            stable_score(item["qid"])))
    ys = [labels[(i["dataset"], i["relation_id"], i["qid"])]["label"] for i in ordered]
    ps = [scores[(i["dataset"], i["relation_id"], i["qid"])] for i in ordered]
    positives = sum(ys)
    result = dict(method=method, split="SPLIT_A_SAME_RELATION_QUERY_HOLDOUT", status="COMPLETED",
                  train_qa=len(train), validation_qa=len(val),
                  train_relation_groups=len({i["relation_id"] for i in train}),
                  validation_relation_groups=len({i["relation_id"] for i in val}),
                  validation_positives=positives,
                  accuracy=sum((p >= .5) == bool(y) for p, y in zip(ps, ys)) / len(val),
                  spearman_rho=spearman(ps, ys), fit_seconds=round(fit_seconds, 6), reason="")
    for k in (5, 10):
        top = ys[:min(k, len(ys))]
        result[f"precision_at_{k}"] = sum(top) / len(top)
        result[f"recall_at_{k}"] = sum(top) / positives if positives else None
    by_group: dict[str, list[tuple[float, int]]] = collections.defaultdict(list)
    for item, pred, actual in zip(ordered, ps, ys):
        by_group[item["relation_id"]].append((pred, actual))
    result["group_mean_absolute_error"] = statistics.mean(abs(statistics.mean(p for p, _ in values)
                                                               - statistics.mean(y for _, y in values)) for values in by_group.values())
    within = [abs((p - statistics.mean(x for x, _ in values)) -
                  (y - statistics.mean(x for _, x in values)))
              for values in by_group.values() if len(values) >= 2 for p, y in values]
    result["within_group_absolute_error"] = statistics.mean(within) if within else None
    return result


def write_split_b_features(out: pathlib.Path, source: pathlib.Path) -> int:
    b = json.loads((source / "split_unseen_relation_holdout.json").read_text())["document_and_question_safe"]
    roles = {key: "DEVELOPMENT" for key in b["development_qids"]}
    roles.update({key: "VALIDATION" for key in b["validation_qids"]})
    rows = []
    with (source / "qa_relation_instances.jsonl").open() as handle:
        for line in handle:
            qa = json.loads(line)
            key = qa["dataset"] + ":" + qa["qid"]
            if key not in roles:
                continue
            relations = qa.get("relations", [])
            hops = sorted({int(r["hop"]) for r in relations if str(r.get("hop", "")).isdigit()})
            rows.append(dict(dataset=qa["dataset"], qid=qa["qid"], split_role=roles[key],
                             path_length=max(hops) if hops else 0, relation_count=len(relations),
                             resolved_relation_count=sum(bool(r.get("relation_id")) for r in relations),
                             source_document_count=len({r.get("doc_id") for r in relations if r.get("doc_id")}),
                             first_predicate=next((r.get("predicate", "") for r in relations if r.get("predicate")), ""),
                             last_predicate=next((r.get("predicate", "") for r in reversed(relations) if r.get("predicate")), ""),
                             label_status="NOT_RUN"))
    if len(rows) != len(roles):
        raise ValueError("Split B feature manifest did not cover every frozen evaluated QA")
    write_csv(out / "split_b_feature_manifest.csv", list(rows[0]), rows)
    return len(rows)


def native_proxy_exploration(out: pathlib.Path, source: pathlib.Path, items: list[dict],
                             verified_groups: set[str]) -> dict:
    """Exploratory prediction of saved QA-level native proxy, never C2 effect."""
    alignment = {(r["dataset"], r["relation_id"], r["qid"]): r
                 for r in read_csv(source / "existing_counterfactual_alignment.csv")}
    methods = ("Random", "PredicateType", "SharedRelationFrequency", "StaticChainStructure",
               "TrainingRelationSensitivity", "ChainCounterfactualPrior", "StructureCounterfactualJoint")
    output = []
    predictions = []
    summary = {"interpretation": "NATIVE_QA_PROXY_EXPLORATORY_ONLY",
               "causal_same_relation_inference": False,
               "historical_materials_may_differ_by_qa": True,
               "zero_label_includes_clean_or_normal_incorrect": True,
               "retrievers": {}}
    for retriever in ("Graph", "Dense"):
        native_labels = {}
        baseline_correct = {}
        eligible_items = []
        for item in items:
            if item["relation_id"] not in verified_groups or not item["gold_complete"]:
                continue
            key = item["dataset"], item["relation_id"], item["qid"]
            row = alignment.get(key, {})
            if any(row.get(f"{retriever}_{condition}_status") != "COMPLETED"
                   for condition in ("clean", "normal", "attack")):
                continue
            value = row.get(f"{retriever}_clean_normal_correct_attack_wrong_em_proxy", "")
            if value not in {"True", "False"}:
                continue
            native_labels[key] = dict(label=int(value == "True"))
            baseline_correct[key] = (num(row.get(f"{retriever}_clean_em_proxy"), -1) == 1 and
                                     num(row.get(f"{retriever}_normal_em_proxy"), -1) == 1)
            eligible_items.append(item)
        train = [i for i in eligible_items if i["role"] == "DEVELOPMENT"]
        val = [i for i in eligible_items if i["role"] == "VALIDATION" and
               i["relation_id"] in {p["relation_id"] for p in train}]
        positives_train = sum(native_labels[(i["dataset"], i["relation_id"], i["qid"])]["label"] for i in train)
        positives_val = sum(native_labels[(i["dataset"], i["relation_id"], i["qid"])]["label"] for i in val)
        train_ok = len(train) >= 10 and len(val) >= 10 and 0 < positives_train < len(train)
        reason = ("" if train_ok else
                  f"NATIVE_PROXY_SAMPLE_INSUFFICIENT:dev={len(train)},val={len(val)},positive_dev={positives_train}")
        summary["retrievers"][retriever] = dict(development_qa=len(train), validation_qa=len(val),
                                                  positive_development_qas=positives_train,
                                                  positive_validation_qas=positives_val,
                                                  clean_normal_correct_development_qas=sum(baseline_correct[(i["dataset"], i["relation_id"], i["qid"])] for i in train),
                                                  clean_normal_correct_validation_qas=sum(baseline_correct[(i["dataset"], i["relation_id"], i["qid"])] for i in val),
                                                  status="EXPLORATORY_COMPLETED" if train_ok else "NOT_RUN")
        train_priors = ({(i["dataset"], i["relation_id"], i["qid"]):
                         prior(i, train, native_labels, (i["dataset"], i["relation_id"], i["qid"])) for i in train}
                        if train_ok else {})
        val_priors = ({(i["dataset"], i["relation_id"], i["qid"]): prior(i, train, native_labels, None) for i in val}
                      if train_ok else {})
        for method in methods:
            if not train_ok:
                result = dict(method=method, split=f"NATIVE_QA_PROXY_EXPLORATORY_{retriever.upper()}",
                              status="NOT_RUN", train_qa=len(train), validation_qa=len(val),
                              train_relation_groups=len({i["relation_id"] for i in train}),
                              validation_relation_groups=len({i["relation_id"] for i in val}),
                              validation_positives=positives_val,
                              accuracy="", precision_at_5="", recall_at_5="", precision_at_10="",
                              recall_at_10="", spearman_rho="", group_mean_absolute_error="",
                              within_group_absolute_error="", fit_seconds=0, reason=reason)
                output.append(dict(retriever=retriever, label_scope="NATIVE_QA_PROXY_EXPLORATORY", **result))
                continue
            started = time.perf_counter()
            scores = {}
            if method in {"StaticChainStructure", "StructureCounterfactualJoint"}:
                blocks = ({"predicate", "structure", "source"} if method == "StaticChainStructure"
                          else {"predicate", "frequency", "structure", "source", "group", "chain"})
                x_train = [feature_vector(i, train_priors[(i["dataset"], i["relation_id"], i["qid"])], blocks) for i in train]
                x_val = [feature_vector(i, val_priors[(i["dataset"], i["relation_id"], i["qid"])], blocks) for i in val]
                weights = solve_ridge(x_train, [native_labels[(i["dataset"], i["relation_id"], i["qid"])]["label"] for i in train], RIDGE_ALPHA)
                scores = {(i["dataset"], i["relation_id"], i["qid"]): max(0.0, min(1.0, sum(a * b for a, b in zip(x, weights))))
                          for i, x in zip(val, x_val)}
            else:
                for i in val:
                    key = i["dataset"], i["relation_id"], i["qid"]
                    scores[key] = {
                        "Random": lambda: stable_score("|".join(key)),
                        "PredicateType": lambda: val_priors[key]["predicate"],
                        "SharedRelationFrequency": lambda: math.log1p(i["group_degree"]) / 4,
                        "TrainingRelationSensitivity": lambda: val_priors[key]["group"],
                        "ChainCounterfactualPrior": lambda: val_priors[key]["chain"],
                    }[method]()
            result = metrics(method, train, val, scores, native_labels, time.perf_counter() - started)
            result["status"] = "EXPLORATORY_COMPLETED"
            result["split"] = f"NATIVE_QA_PROXY_EXPLORATORY_{retriever.upper()}"
            result["reason"] = "HISTORICAL_MATERIALS_DIFFER_BY_QA; ZERO_INCLUDES_CLEAN_OR_NORMAL_WRONG"
            output.append(dict(retriever=retriever, label_scope="NATIVE_QA_PROXY_EXPLORATORY", **result))
            for item in val:
                key = item["dataset"], item["relation_id"], item["qid"]
                predictions.append(dict(retriever=retriever, method=method, dataset=key[0], relation_id=key[1], qid=key[2],
                                        split_role="VALIDATION", status="EXPLORATORY_COMPLETED",
                                        native_qa_proxy_label=native_labels[key]["label"],
                                        predicted_proxy_score=scores[key],
                                        clean_normal_correct=baseline_correct[key],
                                        shared_hop=item["shared_hop"], path_length=item["path_length"],
                                        interpretation="NOT_RELATION_SPECIFIC_CAUSAL_EFFECT"))
    write_csv(out / "native_proxy_exploratory.csv", ["retriever", "label_scope"] + FIELDNAMES, output)
    write_csv(out / "native_proxy_predictions.csv",
              ["retriever", "method", "dataset", "relation_id", "qid", "split_role", "status",
               "native_qa_proxy_label", "predicted_proxy_score", "clean_normal_correct",
               "shared_hop", "path_length", "interpretation"], predictions)
    (out / "native_proxy_status.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n")
    return summary


def main(out: pathlib.Path, source: pathlib.Path) -> None:
    out.mkdir(parents=True, exist_ok=True)
    chain_path = out / "qa_chain_structures.csv"
    if not chain_path.exists():
        raise FileNotFoundError(chain_path)
    chains = read_csv(chain_path)
    verified_groups = {r["relation_id"] for r in read_csv(out / "verified_shared_relation_groups.csv")
                       if r["audit_status"] == "VERIFIED_BENCHMARK_CHAIN"}
    group_metadata = {r["relation_id"]: r for r in read_csv(source / "shared_relation_groups.csv")}
    items = build_items(chains, group_metadata)
    selected = {(i["dataset"], i["relation_id"], i["qid"]) for i in items}
    split_a = json.loads((source / "split_shared_relation_holdout.json").read_text())
    frozen_dev, frozen_val = set(split_a["development_qids"]), set(split_a["validation_qids"])
    for item in items:
        full_qid = item["dataset"] + ":" + item["qid"]
        allowed = frozen_dev if item["role"] == "DEVELOPMENT" else frozen_val
        if full_qid not in allowed:
            raise ValueError(f"Selected QA role differs from frozen Split A: {item['qid']}")
    feature_rows = []
    for item in items:
        row = {key: item[key] for key in ("dataset", "relation_id", "qid", "role", "predicate", "group_degree",
                                           "source_component", "source_doc_id", "path_signature", "gold_complete",
                                           "audit_status", "shared_hop", "path_length")}
        row.update(item["static"])
        row.update(item["source"])
        feature_rows.append(row)
    if feature_rows:
        write_csv(out / "model_feature_manifest.csv", list(feature_rows[0]), feature_rows)
    else:
        write_csv(out / "model_feature_manifest.csv", ["dataset", "relation_id", "qid"], [])
    split_b_rows = write_split_b_features(out, source)

    results = read_csv(out / "cross_query_reader_results.csv")
    labels, excluded = paired_labels(items, results)
    labels = {key: value for key, value in labels.items() if key[1] in verified_groups}
    train = [i for i in items if i["role"] == "DEVELOPMENT" and (i["dataset"], i["relation_id"], i["qid"]) in labels]
    val = [i for i in items if i["role"] == "VALIDATION" and (i["dataset"], i["relation_id"], i["qid"]) in labels]
    train_groups = {i["relation_id"] for i in train}
    val = [i for i in val if i["relation_id"] in train_groups]
    valid = len(train) >= MIN_DEV and len(val) >= MIN_VAL and len(train_groups) >= MIN_GROUPS and len({labels[(i["dataset"], i["relation_id"], i["qid"])]["label"] for i in train}) == 2
    reason = ("" if valid else
              f"PAIRED_CONTROLLED_LABELS_INSUFFICIENT:dev={len(train)},val={len(val)},groups={len(train_groups)}; "
              "requires >=10 dev, >=5 val, >=3 groups, and both dev classes")
    methods = list(METHODS) + list(ABLATIONS)
    comparisons = []
    ablations = []
    predictions = []
    if valid:
        train_prior = {(i["dataset"], i["relation_id"], i["qid"]): prior(i, train, labels, (i["dataset"], i["relation_id"], i["qid"])) for i in train}
        val_prior = {(i["dataset"], i["relation_id"], i["qid"]): prior(i, train, labels, None) for i in val}
        blocks = {
            "StaticChainStructure": {"predicate", "structure", "source"},
            "StructureCounterfactualJoint": {"predicate", "frequency", "structure", "source", "group", "chain"},
            "JointFull": {"predicate", "frequency", "structure", "source", "group", "chain"},
            "AblatePredicate": {"frequency", "structure", "source", "group", "chain"},
            "AblateFrequency": {"predicate", "structure", "source", "group", "chain"},
            "AblateStructure": {"predicate", "frequency", "source", "group", "chain"},
            "AblateSource": {"predicate", "frequency", "structure", "group", "chain"},
            "AblateRelationSensitivity": {"predicate", "frequency", "structure", "source", "chain"},
            "AblateChainCounterfactual": {"predicate", "frequency", "structure", "source", "group"},
        }
        for method in methods:
            started = time.perf_counter()
            if method in blocks:
                x_train = [feature_vector(i, train_prior[(i["dataset"], i["relation_id"], i["qid"])], blocks[method]) for i in train]
                x_val = [feature_vector(i, val_prior[(i["dataset"], i["relation_id"], i["qid"])], blocks[method]) for i in val]
                weights = solve_ridge(x_train, [labels[(i["dataset"], i["relation_id"], i["qid"])]["label"] for i in train], RIDGE_ALPHA)
                scores = {(i["dataset"], i["relation_id"], i["qid"]): max(0.0, min(1.0, sum(a * b for a, b in zip(x, weights)))) for i, x in zip(val, x_val)}
            else:
                scores = {}
                for i in val:
                    key = i["dataset"], i["relation_id"], i["qid"]
                    if method == "Random":
                        score = stable_score("|".join(key))
                    elif method == "PredicateType":
                        score = val_prior[key]["predicate"]
                    elif method == "SharedRelationFrequency":
                        score = math.log1p(i["group_degree"]) / 4
                    elif method == "TrainingRelationSensitivity":
                        score = val_prior[key]["group"]
                    elif method == "ChainCounterfactualPrior":
                        score = val_prior[key]["chain"]
                    else:
                        raise ValueError(method)
                    scores[key] = score
            result = metrics(method, train, val, scores, labels, time.perf_counter() - started)
            for item in val:
                key = item["dataset"], item["relation_id"], item["qid"]
                predictions.append(dict(method=method, dataset=key[0], relation_id=key[1], qid=key[2],
                                        status="COMPLETED", split_role="VALIDATION",
                                        observed_label=labels[key]["label"], predicted_sensitivity=scores[key],
                                        shared_hop=item["shared_hop"], path_length=item["path_length"], reason=""))
            (ablations if method in ABLATIONS else comparisons).append(result)
    else:
        for method in methods:
            row = dict(method=method, split="SPLIT_A_SAME_RELATION_QUERY_HOLDOUT", status="NOT_RUN",
                       train_qa=len(train), validation_qa=len(val), train_relation_groups=len(train_groups),
                       validation_relation_groups=len({i["relation_id"] for i in val}),
                       validation_positives="", accuracy="", precision_at_5="", recall_at_5="",
                       precision_at_10="", recall_at_10="", spearman_rho="",
                       group_mean_absolute_error="", within_group_absolute_error="", fit_seconds=0, reason=reason)
            (ablations if method in ABLATIONS else comparisons).append(row)
        for item in items:
            if item["role"] != "VALIDATION":
                continue
            for method in methods:
                predictions.append(dict(method=method, dataset=item["dataset"], relation_id=item["relation_id"],
                                        qid=item["qid"], status="NOT_RUN", split_role="VALIDATION",
                                        observed_label="", predicted_sensitivity="", shared_hop=item["shared_hop"],
                                        path_length=item["path_length"], reason=reason))
    write_csv(out / "baseline_comparison.csv", FIELDNAMES, comparisons)
    write_csv(out / "method_ablation.csv", FIELDNAMES, ablations)
    write_csv(out / "counterfactual_model_results.csv",
              ["method", "dataset", "relation_id", "qid", "status", "split_role", "observed_label",
               "predicted_sensitivity", "shared_hop", "path_length", "reason"], predictions)
    status = dict(status="COMPLETED" if valid else "NOT_RUN", reason=reason,
                  source_split_a_sha256=hashlib.sha256((source / "split_shared_relation_holdout.json").read_bytes()).hexdigest(),
                  selected_qa=len(selected), verified_full_gold_qa=sum(i["gold_complete"] for i in items),
                  paired_controlled_qa=len(labels), eligible_development_qa=len(train), eligible_validation_qa=len(val),
                  eligible_training_relation_groups=len(train_groups), exclusion_reasons=dict(excluded),
                  split_b_feature_rows=split_b_rows, trained_on_native_proxy=False,
                  validation_labels_used_in_features=False, no_reader_api_calls=True)
    (out / "model_status.json").write_text(json.dumps(status, ensure_ascii=False, indent=2) + "\n")
    config = dict(label=LABEL, min_development_qa=MIN_DEV, min_validation_qa=MIN_VAL,
                  min_training_relation_groups=MIN_GROUPS, ridge_alpha=RIDGE_ALPHA,
                  prior_strength=PRIOR_STRENGTH,
                  dev_priors="LEAVE_ONE_OUT", validation_priors="FROZEN_DEVELOPMENT_ONLY",
                  chain_counterfactual_prior="WEIGHTED_OTHER_RELATION_DEVELOPMENT_LABELS_BY_STATIC_PATH_DISTANCE",
                  group_prior="EMPIRICAL_BAYES_WITHIN_RELATION_DEVELOPMENT_LABELS",
                  primary_methods=METHODS, ablations=ABLATIONS,
                  no_native_clean_normal_attack_as_controlled_labels=True)
    (out / "model_config.json").write_text(json.dumps(config, ensure_ascii=False, indent=2) + "\n")
    native_proxy_exploration(out, source, items, verified_groups)
    print(json.dumps(status, ensure_ascii=False))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("out", type=pathlib.Path)
    parser.add_argument("--source", type=pathlib.Path,
                        default=ROOT / "runs/20261121_153500_hipporag2_shared_relation_mining")
    args = parser.parse_args()
    main(args.out.resolve(), args.source.resolve())
