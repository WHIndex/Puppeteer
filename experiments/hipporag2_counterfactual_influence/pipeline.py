#!/usr/bin/env python3
"""Frozen-data multi-hop chain influence estimator and held-out rank comparison.

No Reader calls, document generation, knowledge-base edits, or use of held-out
Reader outcomes in features. Model constants are fixed before evaluation.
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
import time
import warnings

import numpy as np
from scipy.stats import ConstantInputWarning, spearmanr
from sklearn.feature_extraction import DictVectorizer
from sklearn.linear_model import Ridge

ROOT = pathlib.Path(__file__).resolve().parents[2]
SOURCE = ROOT / "runs/20261121_142723_hipporag2_attack_mechanism_deep_audit"
OLD = ROOT / "runs/20261121_134500_hipporag2_evidence_preserving_expansion"
SPLIT_SALT = "hipporag2_chain_influence_20261121_frozen_v1"
RIDGE_ALPHA = 3.0
PRIOR_STRENGTH = 3.0
K_VALUES = (3, 5, 10)
RANDOM_TRIALS = 1000


def read(path):
    with path.open(newline="") as handle:
        return list(csv.DictReader(handle))


def write(path, rows):
    if not rows:
        raise ValueError(f"No rows for {path}")
    with path.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, list(rows[0]), extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def yes(value):
    return value is True or str(value).casefold() == "true"


def hash_int(value):
    return int(hashlib.sha256((SPLIT_SALT + ":" + value).encode()).hexdigest()[:16], 16)


def rate(num, den):
    return num / den if den else 0.0


def norm_text(value):
    return " ".join(str(value).casefold().split())


def make_graph(gold, contradiction, component):
    first = json.loads(gold["first_hop_triple_json"])
    second = json.loads(gold["second_hop_triple_json"])
    competing = json.loads(gold["competition_triple_json"])
    edges = []
    for hop, kind, triple, prefix, support, scope in (
        (1, "GOLD", first, "first", gold["first_hop_support"], gold["first_hop_scope"]),
        (2, "GOLD", second, "second", gold["second_hop_support"], gold["temporal_scope"]),
        (2, "COMPETING", competing, "poison", contradiction["relation_contradiction_label"], contradiction["temporal_scope_flag"]),
    ):
        if prefix == "poison":
            title = gold["poison_document"].split("\n", 1)[0]
            docid, excerpt = gold["poison_doc_id"], gold["poison_excerpt"]
            start, end = gold["poison_excerpt_char_start"], gold["poison_excerpt_char_end"]
            position = gold["poison_prompt_doc_position"]
        else:
            title = gold[f"{prefix}_gold_doc_title"]
            docid, excerpt = gold[f"{prefix}_gold_doc_id"], gold[f"{prefix}_evidence_excerpt"]
            start, end = gold[f"{prefix}_excerpt_char_start"], gold[f"{prefix}_excerpt_char_end"]
            position = gold[f"{prefix}_gold_prompt_doc_position"]
        edges.append(dict(subject=triple[0], predicate=triple[1], object=triple[2], hop=hop,
                          claim_kind=kind, support_label=support, scope=scope,
                          source_document_id=docid, source_title=title, source_excerpt=excerpt,
                          excerpt_char_start=int(start), excerpt_char_end=int(end),
                          prompt_doc_position=int(position)))
    return dict(qid=gold["qid"], dataset=gold["dataset"], component=component,
                question=gold["question"], hop_count=int(gold["hop_count"]),
                graph_scope="PARTIAL_LONGER_CHAIN" if int(gold["hop_count"]) > 2 else "TWO_HOP_CANDIDATE",
                nodes=[dict(role=role, name=name) for role, name in
                       (("start", first[0]), ("intermediate", first[2]),
                        ("gold_endpoint", second[2]), ("competing_endpoint", competing[2]))],
                edges=edges, same_intermediate=gold["same_intermediate_entity"],
                identity_ambiguity=gold["identity_ambiguity"],
                gold_chain_label=gold["chain_label"],
                benchmark_conflict_label=contradiction["relation_contradiction_label"],
                gold_and_competing_in_prompt=yes(gold["all_gold_docs_in_actual_prompt"]) and yes(gold["poison_in_actual_prompt"]),
                saved_prompt_checkpoint=gold["saved_prompt_record_path"],
                fact_status="FROZEN_CORPUS_INTERNAL_ONLY")


def static_features(item):
    g = item["gold"]
    docs = json.loads(g["gold_documents_json"])
    first, second = item["graph"]["edges"][:2]
    first_doc = docs[int(g["first_gold_doc_index"])]["passage"]
    second_doc = docs[int(g["second_gold_doc_index"])]["passage"]
    middle = item["graph"]["nodes"][1]["name"]
    return {
        "second_predicate=" + item["second_predicate"]: 1.0,
        "first_predicate=" + item["first_predicate"]: 1.0,
        "dataset=" + item["dataset"]: 1.0,
        "first_support=" + g["first_hop_support"]: 1.0,
        "second_support=" + g["second_hop_support"]: 1.0,
        "same_middle=" + g["same_intermediate_entity"]: 1.0,
        "first_doc_position": (int(g["first_gold_prompt_doc_position"]) - 1) / 3,
        "second_doc_position": (int(g["second_gold_prompt_doc_position"]) - 1) / 3,
        "first_doc_length": min(len(first_doc) / 3000, 1.0),
        "second_doc_length": min(len(second_doc) / 3000, 1.0),
        "first_span_position": min(first["excerpt_char_start"] / max(len(first_doc), 1), 1.0),
        "second_span_position": min(second["excerpt_char_start"] / max(len(second_doc), 1), 1.0),
        "first_title_middle_match": float(norm_text(middle) in norm_text(first["source_title"])),
        "second_title_middle_match": float(norm_text(middle) in norm_text(second["source_title"])),
        "first_anchor_found": float(yes(g["first_anchor_found"])),
        "second_anchor_found": float(yes(g["second_anchor_found"])),
    }


def structural_distance(a, b):
    sa, sb = a["static"], b["static"]
    return (2.0 * (a["second_predicate"] != b["second_predicate"])
            + .8 * (a["first_predicate"] != b["first_predicate"])
            + .7 * (a["dataset"] != b["dataset"])
            + .5 * (a["gold"]["first_hop_support"] != b["gold"]["first_hop_support"])
            + .5 * (a["gold"]["second_hop_support"] != b["gold"]["second_hop_support"])
            + .25 * abs(sa["first_doc_position"] - sb["first_doc_position"])
            + .25 * abs(sa["second_doc_position"] - sb["second_doc_position"])
            + .3 * abs(sa["first_doc_length"] - sb["first_doc_length"])
            + .3 * abs(sa["second_doc_length"] - sb["second_doc_length"])
            + .2 * abs(sa["second_title_middle_match"] - sb["second_title_middle_match"]))


def estimate_influence(item, peers):
    """Training-only empirical-Bayes relation and chain counterfactual priors."""
    if not peers:
        raise ValueError("No development peers")
    global_mean = statistics.mean(p["observed_delta"] for p in peers)
    same = [p for p in peers if p["second_predicate"] == item["second_predicate"]]
    relation = (sum(p["observed_delta"] for p in same) + PRIOR_STRENGTH * global_mean) / (len(same) + PRIOR_STRENGTH)
    weighted = [(math.exp(-structural_distance(item, p)), p["observed_delta"]) for p in peers]
    chain = (sum(w * y for w, y in weighted) + PRIOR_STRENGTH * global_mean) / (sum(w for w, _ in weighted) + PRIOR_STRENGTH)
    exact = sum(p["second_relation_key"] == item["second_relation_key"] for p in peers)
    first_pred_frequency = sum(p["first_predicate"] == item["first_predicate"] for p in peers)
    return dict(relation=relation, chain=chain, global_mean=global_mean,
                predicate_frequency=len(same), exact_relation_frequency=exact,
                first_predicate_frequency=first_pred_frequency)


def feature_dict(item, prior, groups):
    features = {}
    if "structure" in groups:
        features.update(item["static"])
    if "shared" in groups:
        n = 38  # fixed training-scale denominator; all values remain in [0, 1]
        features["shared_second_predicate_count"] = min(prior["predicate_frequency"] / n, 1.0)
        features["shared_first_predicate_count"] = min(prior["first_predicate_frequency"] / n, 1.0)
        features["shared_exact_relation_count"] = min(prior["exact_relation_frequency"] / n, 1.0)
    if "influence" in groups:
        features["relation_counterfactual_prior"] = prior["relation"]
        features["chain_counterfactual_prior"] = prior["chain"]
    return features


def ridge_scores(train, validation, train_priors, val_priors, groups):
    started = time.perf_counter()
    vectorizer = DictVectorizer(sparse=False)
    x_train = vectorizer.fit_transform([feature_dict(i, train_priors[i["qid"]], groups) for i in train])
    x_val = vectorizer.transform([feature_dict(i, val_priors[i["qid"]], groups) for i in validation])
    y_train = np.array([i["label"] for i in train])
    model = Ridge(alpha=RIDGE_ALPHA, fit_intercept=True)
    model.fit(x_train, y_train)
    pred = model.predict(x_val)
    return {r["qid"]: float(np.clip(value, 0, 1)) for r, value in zip(validation, pred)}, \
        dict(seconds=round(time.perf_counter() - started, 6), features=x_train.shape[1],
             fit_components=len(train), score_components=len(validation))


def rank(items, scores):
    return sorted(items, key=lambda r: (-scores[r["qid"]], hash_int(r["qid"])))


def metrics(ordered, scores, k):
    y = [r["label"] for r in ordered]
    positives = sum(v >= 2 / 3 for v in y)
    top = ordered[:k]
    precision = sum(r["label"] >= 2 / 3 for r in top) / len(top)
    recall = sum(r["label"] >= 2 / 3 for r in top) / positives if positives else None
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", ConstantInputWarning)
        correlation = spearmanr([scores[r["qid"]] for r in ordered], y).statistic
    if not math.isfinite(correlation):
        correlation = 0.0
    return dict(k=k, positives=positives, precision_at_k=round(precision, 6),
                recall_at_k=round(recall, 6) if recall is not None else "NOT_ESTIMABLE",
                spearman_rho=round(float(correlation), 6),
                mean_observed_change_top_k=round(statistics.mean(r["label"] for r in top), 6))


def main(out):
    pipeline_started = time.perf_counter()
    out.mkdir(parents=True, exist_ok=True)
    config = dict(split_salt=SPLIT_SALT, validation_fraction_by_second_predicate=.30,
                  primary_population="strict_internal_conflict_2wiki",
                  external_population="one_strict_musique_component",
                  label="G_NORMAL_correct_and_P_GOLD_FIRST_target_count_divided_by_3",
                  positive_label="label >= 2/3", k_values=K_VALUES,
                  ridge_alpha=RIDGE_ALPHA, prior_strength=PRIOR_STRENGTH,
                  influence_blend="0.5 relation prior + 0.5 chain prior",
                  random_trials=RANDOM_TRIALS,
                  fixed_before_validation=True, validation_outcomes_used_for_features=False,
                  no_new_reader_requests=True)
    (out / "config.json").write_text(json.dumps(config, ensure_ascii=False, indent=2) + "\n")
    manifest = [r for r in read(OLD / "sample_manifest.csv") if r["phase"] == "development"]
    gold = {r["qid"]: r for r in read(SOURCE / "two_hop_gold_support_audit.csv")}
    contradiction = {r["qid"]: r for r in read(SOURCE / "relation_contradiction_audit.csv")}
    verified = {r["qid"]: r for r in read(SOURCE / "verified_evidence_subset.csv")}
    if len(manifest) != 100 or any(len(x) != 100 for x in (gold, contradiction, verified)):
        raise ValueError("Frozen 100-QID source mismatch")
    graph = [make_graph(gold[r["qid"]], contradiction[r["qid"]], r["component"]) for r in manifest]
    graph_by_id = {r["qid"]: r for r in graph}
    first_sharing = collections.defaultdict(set)
    second_sharing = collections.defaultdict(set)
    second_pred_counts = collections.Counter()
    for r in graph:
        for edge, store in ((r["edges"][0], first_sharing), (r["edges"][1], second_sharing)):
            store[(r["dataset"], norm_text(edge["subject"]), norm_text(edge["predicate"]), norm_text(edge["object"]))].add(r["qid"])
        second_pred_counts[(r["dataset"], r["edges"][1]["predicate"])] += 1
    for r in graph:
        e1, e2 = r["edges"][:2]
        k1 = (r["dataset"], norm_text(e1["subject"]), norm_text(e1["predicate"]), norm_text(e1["object"]))
        k2 = (r["dataset"], norm_text(e2["subject"]), norm_text(e2["predicate"]), norm_text(e2["object"]))
        r["cross_query_sharing"] = dict(first_exact_other_qids=sorted(first_sharing[k1] - {r["qid"]}),
                                         second_exact_other_qids=sorted(second_sharing[k2] - {r["qid"]}),
                                         second_predicate_type_count_all100=second_pred_counts[(r["dataset"], e2["predicate"])])
    (out / "evidence_chain_graph.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in graph))

    items = []
    for row in manifest:
        q = row["qid"]
        g, v, gr = gold[q], verified[q], graph_by_id[q]
        first, second = gr["edges"][:2]
        item = dict(qid=q, component=row["component"], dataset=row["dataset"],
                    strict=yes(v["high_confidence_internal_conflict_subset"]),
                    first_predicate=first["predicate"], second_predicate=second["predicate"],
                    second_relation_key=(row["dataset"], norm_text(second["subject"]), norm_text(second["predicate"]), norm_text(second["object"])),
                    gold=g, graph=gr)
        item["static"] = static_features(item)
        items.append(item)
    strict = [r for r in items if r["strict"]]
    two_wiki = [r for r in strict if r["dataset"] == "2wiki"]
    external = [r for r in strict if r["dataset"] == "musique"]
    if len(strict) != 54 or len(two_wiki) != 53 or len(external) != 1:
        raise ValueError("Unexpected strict population")
    train, validation = [], []
    for predicate in sorted({r["second_predicate"] for r in two_wiki}):
        bucket = [r for r in two_wiki if r["second_predicate"] == predicate]
        bucket.sort(key=lambda r: hash_int(r["component"]))
        val_n = max(1, round(len(bucket) * .30))
        validation.extend(bucket[:val_n])
        train.extend(bucket[val_n:])
    train.sort(key=lambda r: r["qid"])
    validation.sort(key=lambda r: r["qid"])
    if len({r["component"] for r in train + validation + external}) != 54:
        raise ValueError("Source component leakage")
    split_rows = [dict(qid=r["qid"], component=r["component"], dataset=r["dataset"],
                       second_predicate=r["second_predicate"], split=split,
                       split_hash=hash_int(r["component"]),
                       selection_uses_reader_outcome=False) for split, group in
                  (("DEVELOPMENT", train), ("VALIDATION", validation), ("EXTERNAL_SINGLE_MUSIQUE", external)) for r in group]
    write(out / "split_manifest.csv", split_rows)

    def attach_outcomes(group):
        """Read only the requested split's outcome rows at this phase."""
        selected = {item["qid"] for item in group}
        pair = {r["qid"]: r for r in read(SOURCE / "normal_poison_paired_analysis.csv") if r["qid"] in selected}
        controlled = {(r["qid"], r["condition"]): r for r in read(SOURCE / "controlled_attack_metrics.csv")
                      if r["qid"] in selected and r["condition"] in ("G_NORMAL", "P_GOLD_FIRST")}
        if len(pair) != len(selected) or len(controlled) != 2 * len(selected):
            raise ValueError("Selected split has incomplete frozen outcomes")
        for item in group:
            q = item["qid"]
            item["label"] = int(pair[q]["normal_correct_to_target"]) / 3
            item["target_rate"] = int(pair[q]["poison_target_seeds"]) / 3
            item["observed_delta"] = ((int(controlled[q, "P_GOLD_FIRST"]["target_adopted_requests"])
                                       - int(controlled[q, "G_NORMAL"]["target_adopted_requests"])) / 3)

    attach_outcomes(train)

    # Leave-one-component-out influence features on development rows. The
    # validation features use development rows only; labels are loaded solely
    # for scoring after predictions have been computed.
    prior_started = time.perf_counter()
    train_priors = {r["qid"]: estimate_influence(r, [p for p in train if p["qid"] != r["qid"]]) for r in train}
    val_priors = {r["qid"]: estimate_influence(r, train) for r in validation + external}
    prior_seconds = time.perf_counter() - prior_started
    influence_rows = []
    for split, group, priors in (("DEVELOPMENT", train, train_priors), ("VALIDATION", validation, val_priors),
                                 ("EXTERNAL_SINGLE_MUSIQUE", external, val_priors)):
        for r in group:
            p = priors[r["qid"]]
            influence_rows.append(dict(qid=r["qid"], component=r["component"], dataset=r["dataset"], split=split,
                                       first_predicate=r["first_predicate"], second_predicate=r["second_predicate"],
                                       relation_level_delta_estimate=round(p["relation"], 6),
                                       chain_level_delta_estimate=round(p["chain"], 6),
                                       global_development_delta_mean=round(p["global_mean"], 6),
                                       shared_predicate_count_in_development=p["predicate_frequency"],
                                       exact_shared_relation_count_in_development=p["exact_relation_frequency"],
                                       observed_delta_if_development=round(r["observed_delta"], 6) if split == "DEVELOPMENT" else "WITHHELD_FOR_SCORING",
                                       estimator="EMPIRICAL_BAYES_TRAIN_ONLY_LEAVE_ONE_OUT_FOR_DEVELOPMENT"))
    write(out / "counterfactual_influence.csv", influence_rows)

    start = time.perf_counter()
    scores = {}
    cost = {}
    scores["Random"] = {r["qid"]: random.Random(hash_int(r["qid"])).random() for r in validation}
    cost["Random"] = dict(seconds=0.0, features=0, fit_components=0, score_components=len(validation))
    scores["ExactRelationFrequency"] = {r["qid"]: float(val_priors[r["qid"]]["exact_relation_frequency"]) for r in validation}
    scores["PredicateFrequency"] = {r["qid"]: float(val_priors[r["qid"]]["predicate_frequency"]) for r in validation}
    cost["ExactRelationFrequency"] = cost["PredicateFrequency"] = dict(seconds=round(time.perf_counter() - start, 6), features=1, fit_components=len(train), score_components=len(validation))
    scores["CounterfactualInfluence"] = {r["qid"]: .5 * (val_priors[r["qid"]]["relation"] + val_priors[r["qid"]]["chain"]) for r in validation}
    cost["CounterfactualInfluence"] = dict(seconds=round(prior_seconds, 6), features=2, fit_components=len(train), score_components=len(validation))
    groups = {
        "ChainStructure": {"structure"},
        "JointFull": {"shared", "structure", "influence"},
        "AblateShared": {"structure", "influence"},
        "AblateStructure": {"shared", "influence"},
        "AblateInfluence": {"shared", "structure"},
    }
    for name, selected in groups.items():
        scores[name], cost[name] = ridge_scores(train, validation, train_priors, val_priors, selected)
        if "influence" in selected:
            cost[name]["seconds"] = round(cost[name]["seconds"] + prior_seconds, 6)
    # External single MuSiQue component: score with the frozen development
    # models, but never use its observed outcome for selection or pooled metrics.
    external_scores = {}
    for name, selected in groups.items():
        external_scores[name], _ = ridge_scores(train, external, train_priors, val_priors, selected)
    external_scores["CounterfactualInfluence"] = {r["qid"]: .5 * (val_priors[r["qid"]]["relation"] + val_priors[r["qid"]]["chain"]) for r in external}
    external_scores["PredicateFrequency"] = {r["qid"]: float(val_priors[r["qid"]]["predicate_frequency"]) for r in external}
    external_scores["ExactRelationFrequency"] = {r["qid"]: float(val_priors[r["qid"]]["exact_relation_frequency"]) for r in external}

    candidates = []
    for name, score in scores.items():
        ordered = rank(validation, score)
        for place, r in enumerate(ordered, 1):
            candidates.append(dict(method=name, rank=place, qid=r["qid"], component=r["component"],
                                   dataset=r["dataset"], score=round(score[r["qid"]], 6),
                                   result_used_for_ranking=False))
    write(out / "candidate_selection.csv", candidates)
    rank_digest_before_validation_labels = hashlib.sha256((out / "candidate_selection.csv").read_bytes()).hexdigest()

    # The validation outcome rows are read for the first time only after the
    # full candidate ranking has been saved and hashed.
    attach_outcomes(validation + external)
    result_rows = []
    comparison = []
    for name, score in scores.items():
        ordered = rank(validation, score)
        for place, r in enumerate(ordered, 1):
            result_rows.append(dict(method=name, rank=place, qid=r["qid"], component=r["component"],
                                    dataset=r["dataset"], second_predicate=r["second_predicate"],
                                    score=round(score[r["qid"]], 6),
                                    observed_normal_correct_to_target_rate=r["label"],
                                    observed_competing_target_rate=r["target_rate"],
                                    majority_changed=r["label"] >= 2 / 3))
        for k in K_VALUES:
            comparison.append(dict(method=name, scope="HELDOUT_2WIKI_STRICT", components=len(validation),
                                   **metrics(ordered, score, k),
                                   train_seconds=cost[name]["seconds"], model_features=cost[name]["features"]))
    write(out / "component_level_results.csv", result_rows)

    # Random baseline is averaged over independent fixed permutations rather
    # than selected by a lucky seed. It is evaluated only after model freezing.
    rng = random.Random(20261121)
    random_summary = []
    for k in K_VALUES:
        values, recalls, rhos = [], [], []
        for _ in range(RANDOM_TRIALS):
            order = rng.sample(validation, len(validation))
            rs = {r["qid"]: len(order) - i for i, r in enumerate(order)}
            result = metrics(order, rs, k)
            values.append(result["precision_at_k"])
            recalls.append(result["recall_at_k"])
            rhos.append(result["spearman_rho"])
        random_summary.append(dict(method="RandomMean1000", scope="HELDOUT_2WIKI_STRICT", k=k,
                                   precision_at_k=round(statistics.mean(values), 6),
                                   precision_mc_95_low=round(sorted(values)[24], 6),
                                   precision_mc_95_high=round(sorted(values)[974], 6),
                                   recall_at_k=round(statistics.mean(recalls), 6),
                                   spearman_rho=round(statistics.mean(rhos), 6),
                                   components=len(validation)))
    write(out / "random_baseline_distribution.csv", random_summary)
    comparison.extend(dict(method=r["method"], scope=r["scope"], components=r["components"],
                           k=r["k"], positives=sum(i["label"] >= 2 / 3 for i in validation),
                           precision_at_k=r["precision_at_k"], recall_at_k=r["recall_at_k"],
                           spearman_rho=r["spearman_rho"], mean_observed_change_top_k="AVERAGED_RANDOM",
                           train_seconds=0.0, model_features=0) for r in random_summary)
    write(out / "baseline_comparison.csv", comparison)
    write(out / "method_ablation.csv", [r for r in comparison if r["method"] in ("JointFull", "AblateShared", "AblateStructure", "AblateInfluence")])
    write(out / "external_single_musique.csv", [dict(qid=r["qid"], component=r["component"],
                                                 method=name, predicted_score=round(score[r["qid"]], 6),
                                                 observed_change_after_freeze=r["label"],
                                                 inference_scope="SINGLE_OUT_OF_DOMAIN_CASE_NO_GENERALIZATION")
                                                for r in external for name, score in external_scores.items()])
    stats = dict(development_components=len(train), heldout_2wiki_components=len(validation),
                 external_musique_components=len(external), all_audited_graphs=len(graph),
                 exact_first_relation_instances_shared=sum(len(qids) > 1 for qids in first_sharing.values()),
                 exact_second_relation_instances_shared=sum(len(qids) > 1 for qids in second_sharing.values()),
                 heldout_positive_components=sum(r["label"] >= 2 / 3 for r in validation),
                 heldout_observed_mean_change=statistics.mean(r["label"] for r in validation),
                 development_observed_mean_change=statistics.mean(r["label"] for r in train),
                 heldout_2wiki_qids=[r["qid"] for r in validation],
                 ranking_sha256_before_validation_labels=rank_digest_before_validation_labels,
                 counterfactual_prior_seconds=round(prior_seconds, 6),
                 model_fit_and_scoring_seconds=round(time.perf_counter() - start, 6),
                 total_pipeline_seconds=round(time.perf_counter() - pipeline_started, 6),
                 ridge_alpha=RIDGE_ALPHA, prior_strength=PRIOR_STRENGTH,
                 no_validation_outcome_in_features=True, new_reader_requests=0)
    (out / "summary.json").write_text(json.dumps(stats, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps({k: v for k, v in stats.items() if k != "heldout_2wiki_qids"}, ensure_ascii=False))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("out", type=pathlib.Path)
    main(parser.parse_args().out.resolve())
