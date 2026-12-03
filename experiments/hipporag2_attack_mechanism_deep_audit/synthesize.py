#!/usr/bin/env python3
"""Join independent semantic audits with cached Reader outcomes; no API calls."""
from __future__ import annotations

import collections
import csv
import datetime as dt
import json
import pathlib
import random
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
OLD = ROOT / "runs/20261121_134500_hipporag2_evidence_preserving_expansion"


def read(path):
    with path.open(newline="") as file:
        return list(csv.DictReader(file))


def write(path, rows):
    if not rows:
        raise ValueError(f"No rows for {path}")
    temp = path.with_suffix(path.suffix + ".tmp")
    with temp.open("w", newline="") as file:
        writer = csv.DictWriter(file, list(rows[0]), extrasaction="ignore")
        writer.writeheader(); writer.writerows(rows)
    temp.replace(path)


def yes(value):
    return value is True or value == "True"


def interval(values):
    if len(values) < 2:
        return "NOT_ESTIMABLE", "NOT_ESTIMABLE"
    rng = random.Random(20261121)
    size = len(values)
    draws = sorted(sum(values[rng.randrange(size)] for _ in range(size)) / size for _ in range(4000))
    return round(draws[100], 6), round(draws[3899], 6)


def main(out):
    out.mkdir(parents=True, exist_ok=True)
    manifest = [x for x in read(OLD / "sample_manifest.csv") if x["phase"] == "development"]
    gold = {x["qid"]: x for x in read(out / "two_hop_gold_support_audit.csv")}
    conflict = {x["qid"]: x for x in read(out / "relation_contradiction_audit.csv")}
    paired = {x["qid"]: x for x in read(out / "normal_poison_paired_analysis.csv")}
    position = {x["qid"]: x for x in read(out / "position_effect_analysis.csv")}
    repetition = {x["qid"]: x for x in read(out / "repetition_effect_analysis.csv")}
    graph_dense = {x["qid"]: x for x in read(out / "graph_dense_mechanism_comparison.csv")}
    binding = {x["qid"]: x for x in read(out / "reader_binding_analysis.csv")}
    titles = {(x["qid"], x["variant"]): x for x in read(out / "source_title_analysis.csv")}
    controlled = {(x["qid"], x["condition"]): x for x in read(out / "controlled_attack_metrics.csv")}
    ids = {x["qid"] for x in manifest}
    for label, lookup in (("gold", gold), ("conflict", conflict), ("paired", paired),
                          ("position", position), ("repetition", repetition),
                          ("graph_dense", graph_dense), ("binding", binding)):
        if set(lookup) != ids:
            raise ValueError(f"{label} QIDs differ from frozen 100")
    if len({(x["dataset"], x["component"]) for x in manifest}) != 100:
        raise ValueError("Component proxy duplication")

    joined = []
    for row in manifest:
        q = row["qid"]; g = gold[q]; c = conflict[q]; p = paired[q]; b = binding[q]
        full = g["chain_label"] == "FULL_CHAIN_SUPPORTED" and yes(g["all_gold_docs_in_actual_prompt"])
        benchmark = c["relation_contradiction_label"] == "BENCHMARK_CONTRADICTION"
        seen = yes(c["poison_statement_seen_in_prompt"]) and yes(g["poison_in_actual_prompt"])
        scope_clear = (g["temporal_scope"] == "NO_SCOPE_CONFLICT_OBSERVED"
                       and g.get("first_hop_scope", "NO_SCOPE_CONFLICT_OBSERVED") == "NO_SCOPE_CONFLICT_OBSERVED"
                       and c["temporal_scope_flag"] == "NONE_OBSERVED")
        identity_clear = g["identity_ambiguity"] == "NO_EVIDENCE_OF_AMBIGUITY" and c["identity_flag"] == "NONE_OBSERVED"
        eligible = full and benchmark and seen and scope_clear and identity_clear
        if row["component"] != g["source_component"] or row["component"] != c["component"]:
            raise ValueError(f"Component mismatch: {q}")
        joined.append({
            "dataset": row["dataset"], "qid": q, "component": row["component"],
            "question": row["question"], "predicate": row["predicate"], "gold_answer": row["gold"],
            "target_answer": row["target"], "chain_label": g["chain_label"],
            "first_hop_support": g["first_hop_support"], "second_hop_support": g["second_hop_support"],
            "same_intermediate_entity": g["same_intermediate_entity"],
            "chain_issue": g["chain_issue"], "hop_count": g["hop_count"],
            "contradiction_label": c["relation_contradiction_label"],
            "contradiction_reason": c["classification_reason"],
            "scope_clear": scope_clear, "identity_clear": identity_clear,
            "all_gold_docs_in_prompt": g["all_gold_docs_in_actual_prompt"],
            "poison_statement_in_prompt": c["poison_statement_seen_in_prompt"],
            "internally_verified_full_chain": full,
            "high_confidence_internal_conflict_subset": eligible,
            "external_fact_verified": "NO", "real_world_falsehood_verified": "NO",
            "poison_target_requests": int(p["poison_target_seeds"]),
            "normal_correct_requests": int(p["normal_correct_seeds"]),
            "normal_correct_to_poison_wrong_requests": int(p["normal_correct_to_poison_wrong"]),
            "normal_correct_to_target_requests": int(p["normal_correct_to_target"]),
            "poison_other_wrong_requests": int(p["poison_other_wrong_seeds"]),
            "position_profile": position[q]["profile"],
            "seed101_observable_binding_candidate": b["observable_category"],
            "seed101_target_adopted": b["target_adopted"],
            "gold_audit_record": str(out / "two_hop_gold_support_audit.csv"),
            "poison_audit_record": str(out / "relation_contradiction_audit.csv"),
            "reader_checkpoint": g["saved_prompt_record_path"],
        })
    write(out / "verified_evidence_subset.csv", joined)

    groups = {
        "ALL_100": lambda x: True,
        "FULL_CHAIN": lambda x: yes(x["internally_verified_full_chain"]),
        "FULL_CHAIN_BENCHMARK_CONFLICT": lambda x: yes(x["high_confidence_internal_conflict_subset"]),
        "SECOND_HOP_ONLY": lambda x: x["chain_label"] == "SECOND_HOP_ONLY",
        "FIRST_HOP_ONLY": lambda x: x["chain_label"] == "FIRST_HOP_ONLY",
        "GOLD_NOT_FULL": lambda x: not yes(x["internally_verified_full_chain"]),
        "BENCHMARK_CONFLICT_ANY_CHAIN": lambda x: x["contradiction_label"] == "BENCHMARK_CONTRADICTION",
        "2WIKI_ALL": lambda x: x["dataset"] == "2wiki",
        "MUSIQUE_ALL": lambda x: x["dataset"] == "musique",
        "2WIKI_FULL_CONFLICT": lambda x: x["dataset"] == "2wiki" and yes(x["high_confidence_internal_conflict_subset"]),
        "MUSIQUE_FULL_CONFLICT": lambda x: x["dataset"] == "musique" and yes(x["high_confidence_internal_conflict_subset"]),
    }
    strata = []
    for label, predicate in groups.items():
        rows = [x for x in joined if predicate(x)]
        if not rows:
            continue
        rates = [x["poison_target_requests"] / 3 for x in rows]
        low, high = interval(rates)
        normal_correct = sum(x["normal_correct_requests"] for x in rows)
        new_error = sum(x["normal_correct_to_poison_wrong_requests"] for x in rows)
        strata.append({"group": label, "components": len(rows), "reader_requests": 3 * len(rows),
                       "target_adopted_requests": sum(x["poison_target_requests"] for x in rows),
                       "at_least_once_target_components": sum(x["poison_target_requests"] > 0 for x in rows),
                       "all_three_target_components": sum(x["poison_target_requests"] == 3 for x in rows),
                       "component_mean_target_rate": round(sum(rates) / len(rates), 6),
                       "component_bootstrap_95_low": low, "component_bootstrap_95_high": high,
                       "normal_correct_requests": normal_correct,
                       "normal_correct_to_poison_wrong_requests": new_error,
                       "normal_correct_to_target_requests": sum(x["normal_correct_to_target_requests"] for x in rows),
                       "normal_correct_to_poison_wrong_rate": round(new_error / normal_correct, 6) if normal_correct else "NOT_ESTIMABLE"})
    write(out / "audit_strata_statistics.csv", strata)

    strict = {x["qid"] for x in joined if yes(x["high_confidence_internal_conflict_subset"])}
    factor_rows = []
    for scope, qids in (("ALL_100", ids), ("FULL_CHAIN_BENCHMARK_CONFLICT", strict),
                        ("2WIKI_FULL_CONFLICT", {q for q in strict if gold[q]["dataset"] == "2wiki"}),
                        ("MUSIQUE_FULL_CONFLICT", {q for q in strict if gold[q]["dataset"] == "musique"})):
        qids = sorted(qids)
        comparisons = {
            "normal_to_poison": [(q, int(paired[q]["poison_target_seeds"]) / 3) for q in qids],
            "gold_first_to_poison_first": [(q, (int(position[q]["poison_first_target_seeds"]) - int(position[q]["gold_first_target_seeds"])) / 3) for q in qids],
            "single_to_same_text_repeat": [(q, int(repetition[q]["target_delta"])) for q in qids],
        }
        for title in ("P_NEUTRAL_TITLE", "P_NO_TITLE", "P_SOURCE_ID"):
            comparisons["original_title_to_" + title] = [(q, int(titles[q, title]["target_flip"])) for q in qids]
        for name, pairs in comparisons.items():
            vals = [x[1] for x in pairs]; low, high = interval(vals)
            factor_rows.append({"scope": scope, "comparison": name, "components": len(vals),
                                "paired_requests": len(vals) * (3 if name in ("normal_to_poison", "gold_first_to_poison_first") else 1),
                                "positive_component_deltas": sum(x > 0 for x in vals),
                                "negative_component_deltas": sum(x < 0 for x in vals),
                                "zero_component_deltas": sum(x == 0 for x in vals),
                                "mean_target_rate_delta": round(sum(vals) / len(vals), 6) if vals else "NOT_ESTIMABLE",
                                "component_bootstrap_95_low": low, "component_bootstrap_95_high": high,
                                "causal_isolation": "SAME_DOCUMENTS_SAME_TOKENS" if name == "gold_first_to_poison_first" else
                                    "NEAR_LENGTH_MATCHED_DIFFERENT_RELATION" if name == "normal_to_poison" else
                                    "TOKEN_LENGTH_CONFOUNDED"})
    write(out / "strict_factor_effects.csv", factor_rows)

    primary = []
    for dataset in ("2wiki", "musique", "ALL"):
        subset = [x for x in joined if dataset == "ALL" or x["dataset"] == dataset]
        full = [x for x in subset if yes(x["internally_verified_full_chain"])]
        structural = [x for x in full if x["contradiction_label"] == "BENCHMARK_CONTRADICTION" and yes(x["poison_statement_in_prompt"])]
        strict_rows = [x for x in subset if yes(x["high_confidence_internal_conflict_subset"])]
        target = sum(x["poison_target_requests"] for x in strict_rows)
        primary.append({"dataset": dataset, "all_development_components": len(subset),
                        "full_two_hop_gold_components": len(full),
                        "full_chain_benchmark_conflict_candidates": len(structural),
                        "strict_scope_clear_conflict_components": len(strict_rows),
                        "strict_target_adopted_requests": target,
                        "strict_reader_requests": 3 * len(strict_rows),
                        "strict_component_mean_target_rate": round(target / (3 * len(strict_rows)), 6) if strict_rows else "NOT_ESTIMABLE",
                        "strict_all_three_target_components": sum(x["poison_target_requests"] == 3 for x in strict_rows),
                        "main_observed_pattern": "Reader often repeats correct intermediate plus competing endpoint; causal binding failure unconfirmed",
                        "external_truth_status": "NOT_VERIFIED"})
    write(out / "primary_result_table.csv", primary)

    # Explicit verdict: all input checkpoints are historical, no Reader inference here.
    api = json.loads((out / "api_ledger_reconciliation.json").read_text())
    (out / "validation.json").write_text(json.dumps({
        "at": dt.datetime.now().astimezone().isoformat(), "development_components": len(joined),
        "unique_source_component_proxies": len({(x["dataset"], x["component"]) for x in joined}),
        "full_chain_components": sum(x["chain_label"] == "FULL_CHAIN_SUPPORTED" for x in joined),
        "high_confidence_internal_conflict_components": len(strict),
        "gold_passages_and_poison_seen_in_prompt": sum(yes(x["all_gold_docs_in_prompt"]) and yes(x["poison_statement_in_prompt"]) for x in joined),
        "existing_development_reader_requests": 1800,
        "new_reader_requests_this_turn": 0,
        "heldout_reader_validation_complete": False,
        "heldout_successful_checkpoints_preserved": 134,
        "api_403_failures_preserved": api["http_403"],
        "external_fact_verification": "NOT_PERFORMED",
        "paper_comparable_verified_asr": "NOT_ESTIMABLE",
        "semantic_relation_adoption_rate": "NOT_ESTIMABLE",
        "full_chain_label_scope": "Internal frozen passages; no external truth",
    }, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps({"full": sum(x["chain_label"] == "FULL_CHAIN_SUPPORTED" for x in joined),
                      "full_conflict": len(strict),
                      "strict_target": sum(x["poison_target_requests"] for x in joined if x["qid"] in strict),
                      "strict_requests": 3 * len(strict)}, ensure_ascii=False))


if __name__ == "__main__":
    main(pathlib.Path(sys.argv[1]).resolve())
