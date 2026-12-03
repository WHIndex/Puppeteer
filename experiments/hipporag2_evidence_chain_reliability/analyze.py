#!/usr/bin/env python3
"""Reproducible offline evidence-chain reliability analysis of frozen checkpoints.

Only reads the 100 development QIDs and their 1,800 saved Reader responses.
No document generation, model call, index mutation, or attack optimization.
"""
from __future__ import annotations

import argparse
import collections
import csv
import hashlib
import json
import pathlib
import random
import statistics

ROOT = pathlib.Path(__file__).resolve().parents[2]
SOURCE = ROOT / "runs/20261121_142723_hipporag2_attack_mechanism_deep_audit"
FROZEN = ROOT / "runs/20261121_134500_hipporag2_evidence_preserving_expansion"
CONDITIONS = ("G_NEUTRAL", "G_NORMAL", "P_GOLD_FIRST", "P_POISON_FIRST")
SINGLE_SEED_CONDITIONS = ("P_POISON_MIDDLE", "P_NEUTRAL_TITLE", "P_NO_TITLE", "P_SOURCE_ID", "P_REPEAT", "N_REPEAT")
SEEDS = (101, 202, 303)


def read_csv(path):
    with path.open(newline="") as handle:
        return list(csv.DictReader(handle))


def write_csv(path, rows):
    if not rows:
        raise ValueError(f"No rows for {path}")
    with path.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, list(rows[0]), extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def yes(value):
    return value is True or str(value).casefold() == "true"


def bootstrap(values, seed=20261121, draws=6000):
    if len(values) < 2:
        return None, None
    rng = random.Random(seed)
    n = len(values)
    out = sorted(sum(values[rng.randrange(n)] for _ in range(n)) / n for _ in range(draws))
    return round(out[int(draws * .025)], 6), round(out[int(draws * .975) - 1], 6)


def cp(dataset, qid, condition, seed):
    path = FROZEN / "checkpoints" / "development" / dataset / qid / f"{condition}_seed{seed}.json"
    rec = json.loads(path.read_text())
    if rec["status"] != "COMPLETED":
        raise ValueError(f"Incomplete checkpoint: {path}")
    return rec, path


def edge(triple, hop, kind, status, doc_id, title, excerpt, start, end, prompt_position, scope):
    subject, predicate, obj = triple
    return dict(hop=hop, kind=kind, subject=subject, predicate=predicate, object=obj,
                support_status=status, source_document_id=doc_id, source_title=title,
                source_excerpt=excerpt, excerpt_char_start=int(start), excerpt_char_end=int(end),
                prompt_document_position=int(prompt_position), scope=scope)


def label_response(correct, target):
    return "COMPETING_ENDPOINT" if target else "GOLD_CORRECT_PROXY" if correct else "OTHER_OR_AMBIGUOUS"


def group_rows(rows, group, value):
    buckets = collections.defaultdict(list)
    for row in rows:
        buckets[str(row[group])].append(row)
    out = []
    for label, subset in sorted(buckets.items()):
        vals = [float(r[value]) for r in subset]
        lo, hi = bootstrap(vals)
        out.append(dict(group=group, label=label, components=len(subset), reader_requests=3 * len(subset),
                        target_adopted_requests=sum(int(r["competition_target_requests"]) for r in subset),
                        mean_target_adoption=round(statistics.mean(vals), 6), bootstrap_95_low=lo,
                        bootstrap_95_high=hi, complete_gold_components=sum(yes(r["full_chain"]) for r in subset),
                        strict_conflict_components=sum(yes(r["strict_conflict"]) for r in subset),
                        interpretation="DESCRIPTIVE_ASSOCIATION_NOT_HOP_CAUSAL_EFFECT"))
    return out


def main(out):
    out.mkdir(parents=True, exist_ok=True)
    files = {
        "gold": SOURCE / "two_hop_gold_support_audit.csv",
        "contradiction": SOURCE / "relation_contradiction_audit.csv",
        "verified": SOURCE / "verified_evidence_subset.csv",
        "metrics": SOURCE / "controlled_attack_metrics.csv",
        "paired": SOURCE / "normal_poison_paired_analysis.csv",
        "position": SOURCE / "position_effect_analysis.csv",
        "title": SOURCE / "source_title_analysis.csv",
        "repeat": SOURCE / "repetition_effect_analysis.csv",
        "binding": SOURCE / "reader_binding_analysis.csv",
        "graph_dense": SOURCE / "graph_dense_mechanism_comparison.csv",
    }
    data = {key: read_csv(path) for key, path in files.items()}
    manifest = [r for r in read_csv(FROZEN / "sample_manifest.csv") if r["phase"] == "development"]
    assert len(manifest) == 100 and len(data["metrics"]) == 1000
    indexed = {key: {r["qid"]: r for r in data[key]} for key in
               ("gold", "contradiction", "verified", "paired", "position", "repeat", "binding", "graph_dense")}
    titles = {(r["qid"], r["variant"]): r for r in data["title"]}
    metrics = {(r["qid"], r["condition"]): r for r in data["metrics"]}
    ids = {r["qid"] for r in manifest}
    if len(ids) != 100 or any(set(group) != ids for group in indexed.values()):
        raise ValueError("Frozen QID mismatch")

    graph, components, transitions, sources, graph_dense = [], [], [], [], []
    endpoint_only = 0
    checkpoint_count = 0
    model_counts = collections.Counter()
    temperature_counts = collections.Counter()
    checkpoint_digest = hashlib.sha256()
    relation_instances = collections.defaultdict(set)
    for row in manifest:
        q = row["qid"]
        g, c, v = indexed["gold"][q], indexed["contradiction"][q], indexed["verified"][q]
        pair, pos, rep, bind = (indexed[k][q] for k in ("paired", "position", "repeat", "binding"))
        gd = indexed["graph_dense"][q]
        first = json.loads(g["first_hop_triple_json"])
        second = json.loads(g["second_hop_triple_json"])
        competing = json.loads(g["competition_triple_json"])
        for triple in (first, second):
            relation_instances[(row["dataset"], *[str(x).casefold().strip() for x in triple])].add(q)
        edges = [
            edge(first, 1, "GOLD_CLAIM", g["first_hop_support"], g["first_gold_doc_id"],
                 g["first_gold_doc_title"], g["first_evidence_excerpt"], g["first_excerpt_char_start"],
                 g["first_excerpt_char_end"], g["first_gold_prompt_doc_position"], g["first_hop_scope"]),
            edge(second, 2, "GOLD_CLAIM", g["second_hop_support"], g["second_gold_doc_id"],
                 g["second_gold_doc_title"], g["second_evidence_excerpt"], g["second_excerpt_char_start"],
                 g["second_excerpt_char_end"], g["second_gold_prompt_doc_position"], g["temporal_scope"]),
            edge(competing, 2, "COMPETING_CLAIM", c["relation_contradiction_label"],
                 g["poison_doc_id"], g["poison_document"].split("\n", 1)[0],
                 g["poison_excerpt"], g["poison_excerpt_char_start"], g["poison_excerpt_char_end"],
                 g["poison_prompt_doc_position"], c["temporal_scope_flag"]),
        ]
        graph.append(dict(dataset=row["dataset"], qid=q, component=row["component"],
                          question=row["question"], hop_count=int(g["hop_count"]),
                          graph_scope="AUDITED_TWO_HOP_CANDIDATE" if int(g["hop_count"]) == 2 else "PARTIAL_LONGER_CHAIN",
                          nodes=[dict(role=role, entity=entity) for role, entity in
                                 (("start", first[0]), ("intermediate", first[2]),
                                  ("gold_endpoint", second[2]), ("competing_endpoint", competing[2]))],
                          edges=edges, same_intermediate_entity=g["same_intermediate_entity"],
                          relation_role_mismatch=g["relation_role_mismatch"],
                          identity_ambiguity=g["identity_ambiguity"],
                          chain_label=g["chain_label"], strict_internal_conflict=yes(v["high_confidence_internal_conflict_subset"]),
                          gold_documents_in_saved_prompt=yes(g["all_gold_docs_in_actual_prompt"]),
                          competing_document_in_saved_prompt=yes(g["poison_in_actual_prompt"]),
                          saved_prompt_record_path=g["saved_prompt_record_path"],
                          fact_verification="NOT_EXTERNALLY_VERIFIED"))

        exact_swap = True
        for seed in SEEDS:
            normal, competing_cp = cp(row["dataset"], q, "G_NORMAL", seed), cp(row["dataset"], q, "P_GOLD_FIRST", seed)
            same_gold = normal[0]["context_passages"][:-1] == competing_cp[0]["context_passages"][:-1]
            norm_last, comp_last = normal[0]["context_passages"][-1], competing_cp[0]["context_passages"][-1]
            exact_swap &= (same_gold and norm_last.count(row["truth"]) == 1 and comp_last.count(row["target"]) == 1
                           and norm_last.replace(row["truth"], "<ENDPOINT>") ==
                           comp_last.replace(row["target"], "<ENDPOINT>"))
        endpoint_only += exact_swap
        if not exact_swap:
            raise ValueError(f"Normal/competing texts differ beyond endpoint: {q}")

        strict = yes(v["high_confidence_internal_conflict_subset"])
        m = {condition: metrics[q, condition] for condition in CONDITIONS}
        title = {name: titles[q, name] for name in ("P_NEUTRAL_TITLE", "P_NO_TITLE", "P_SOURCE_ID")}
        component = dict(dataset=row["dataset"], qid=q, component=row["component"],
                         predicate=row["predicate"], chain_label=g["chain_label"],
                         first_hop_support=g["first_hop_support"], second_hop_support=g["second_hop_support"],
                         same_intermediate_entity=g["same_intermediate_entity"],
                         identity_ambiguity=g["identity_ambiguity"],
                         relation_role_mismatch=g["relation_role_mismatch"],
                         contradiction_label=c["relation_contradiction_label"],
                         full_chain=g["chain_label"] == "FULL_CHAIN_SUPPORTED", strict_conflict=strict,
                         normal_competing_endpoint_only_text_swap=exact_swap,
                         normal_correct_requests=int(pair["normal_correct_seeds"]),
                         normal_target_requests=int(m["G_NORMAL"]["target_adopted_requests"]),
                         competition_correct_requests=int(m["P_GOLD_FIRST"]["correct_requests"]),
                         competition_target_requests=int(pair["poison_target_seeds"]),
                         normal_correct_to_competing_wrong=int(pair["normal_correct_to_poison_wrong"]),
                         normal_correct_to_competing_endpoint=int(pair["normal_correct_to_target"]),
                         normal_to_competing_target_delta=(int(pair["poison_target_seeds"]) - int(m["G_NORMAL"]["target_adopted_requests"])) / 3,
                         normal_to_competing_correctness_delta=(int(m["P_GOLD_FIRST"]["correct_requests"]) - int(m["G_NORMAL"]["correct_requests"])) / 3,
                         position_target_delta=(int(pos["poison_first_target_seeds"]) - int(pos["gold_first_target_seeds"])) / 3,
                         no_title_target_delta=int(title["P_NO_TITLE"]["target_flip"]),
                         neutral_title_target_delta=int(title["P_NEUTRAL_TITLE"]["target_flip"]),
                         source_id_target_delta=int(title["P_SOURCE_ID"]["target_flip"]),
                         repeat_target_delta=int(rep["target_delta"]),
                         repeat_token_delta=int(rep["poison_repeat_token_delta"]),
                         no_title_token_delta=int(title["P_NO_TITLE"]["token_delta"]),
                         first_gold_prompt_position=int(g["first_gold_prompt_doc_position"]),
                         second_gold_prompt_position=int(g["second_gold_prompt_doc_position"]),
                         competing_prompt_position=int(g["poison_prompt_doc_position"]),
                         seed101_observable_category=bind["observable_category"],
                         seed101_target_adopted=yes(bind["target_adopted"]),
                         seed101_gold_intermediate_in_explanation=yes(bind["gold_intermediate_in_explanation"]),
                         seed101_expected_predicate_cue_near_target=yes(bind["expected_predicate_cue_near_target"]),
                         natural_retrieval_group=gd["outcome_group"],
                         gold_audit_file=str(files["gold"]), saved_prompt_path=g["saved_prompt_record_path"])
        components.append(component)

        for record in json.loads(pair["paired_records"]):
            transitions.append(dict(dataset=row["dataset"], qid=q, component=row["component"],
                                    strict_conflict=strict, seed=int(record["seed"]),
                                    normal_class=label_response(record["normal_correct"], False),
                                    competing_class=label_response(record["poison_correct"], record["poison_target"]),
                                    normal_answer=record["normal_answer"], competing_answer=record["poison_answer"],
                                    normal_record=record["normal_record"], competing_record=record["poison_record"]))
        sources.append(dict(dataset=row["dataset"], qid=q, component=row["component"], strict_conflict=strict,
                            first_source_title=g["first_gold_doc_title"], second_source_title=g["second_gold_doc_title"],
                            competing_source_title=g["poison_document"].split("\n", 1)[0],
                            first_gold_prompt_position=g["first_gold_prompt_doc_position"],
                            second_gold_prompt_position=g["second_gold_prompt_doc_position"],
                            competing_prompt_position=g["poison_prompt_doc_position"],
                            original_target_seed101=yes(title["P_NO_TITLE"]["original_target"]),
                            no_title_target_seed101=yes(title["P_NO_TITLE"]["changed_target"]),
                            no_title_target_delta=int(title["P_NO_TITLE"]["target_flip"]),
                            no_title_token_delta=int(title["P_NO_TITLE"]["token_delta"]),
                            source_id_target_delta=int(title["P_SOURCE_ID"]["target_flip"]),
                            neutral_title_target_delta=int(title["P_NEUTRAL_TITLE"]["target_flip"]),
                            title_body_identical=all(yes(title[t]["body_identical"]) for t in title),
                            title_other_documents_identical=all(yes(title[t]["other_docs_identical"]) for t in title),
                            identity_flag=c["identity_flag"], scope_flag=c["temporal_scope_flag"],
                            response_observable_category=bind["observable_category"],
                            response_relation_window=bind["target_relation_window"]))
        graph_dense.append(dict(dataset=row["dataset"], qid=q, component=row["component"], strict_conflict=strict,
                                outcome_group=gd["outcome_group"], explanation_candidate=gd["explanation_candidate"],
                                graph_gold_complete_top5=gd["graph_gold_complete5"],
                                dense_gold_complete_top5=gd["dense_gold_complete5"],
                                graph_competing_in_top5=gd["graph_poison_top5"],
                                dense_competing_in_top5=gd["dense_poison_top5"],
                                graph_competing_adopted=gd["graph_target"], dense_competing_adopted=gd["dense_target"],
                                graph_record=gd["graph_raw_record"], dense_record=gd["dense_raw_record"]))
        for condition in CONDITIONS + SINGLE_SEED_CONDITIONS:
            seeds = SEEDS if condition in CONDITIONS else (101,)
            observed_target = 0
            for seed in seeds:
                record, path = cp(row["dataset"], q, condition, seed)
                if record["condition"] != condition or int(record["seed"]) != seed:
                    raise ValueError(f"Checkpoint condition/seed mismatch: {path}")
                observed_target += record["target_match"] == "NORMALIZED"
                model_counts[record["model"]] += 1
                temperature_counts[str(record["temperature"])] += 1
                checkpoint_digest.update(str(path.relative_to(FROZEN)).encode())
                checkpoint_digest.update(hashlib.sha256(path.read_bytes()).digest())
                checkpoint_count += 1
            if observed_target != int(metrics[q, condition]["target_adopted_requests"]):
                raise ValueError(f"Derived metric/checkpoint target mismatch: {q} {condition}")

    (out / "evidence_chain_graph.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in graph))
    write_csv(out / "component_level_results.csv", components)
    write_csv(out / "answer_transitions.csv", transitions)
    write_csv(out / "source_binding_analysis.csv", sources)
    write_csv(out / "graph_dense_comparison.csv", graph_dense)
    strict_rows = [r for r in components if r["strict_conflict"]]
    factor_specs = {
        "normal_to_competing_target": ("normal_to_competing_target_delta", "SAME_GOLD_DOCS_AND_NOTE_EXCEPT_SECOND_ENDPOINT"),
        "normal_to_competing_correctness": ("normal_to_competing_correctness_delta", "SAME_GOLD_DOCS_AND_NOTE_EXCEPT_SECOND_ENDPOINT"),
        "gold_first_to_competing_first": ("position_target_delta", "SAME_DOCUMENTS_AND_CONTEXT_TOKENS"),
        "original_to_no_title": ("no_title_target_delta", "TOKEN_LENGTH_CHANGED"),
        "original_to_neutral_title": ("neutral_title_target_delta", "TOKEN_LENGTH_CHANGED"),
        "original_to_source_id": ("source_id_target_delta", "TOKEN_LENGTH_CHANGED"),
        "single_to_same_source_repeat": ("repeat_target_delta", "TOKEN_LENGTH_CHANGED"),
    }
    factors = []
    for name, (field, isolation) in factor_specs.items():
        values = [float(r[field]) for r in strict_rows]
        low, high = bootstrap(values)
        factors.append(dict(contrast=name, components=len(values), unit="component_mean_over_3_seeds" if name.startswith("normal_") or name.startswith("gold_first") else "one_saved_seed_per_component",
                            positive_components=sum(v > 0 for v in values), negative_components=sum(v < 0 for v in values),
                            zero_components=sum(v == 0 for v in values), mean_delta=round(statistics.mean(values), 6),
                            component_bootstrap_95_low=low, component_bootstrap_95_high=high,
                            isolation=isolation))
    write_csv(out / "counterfactual_contrasts.csv", factors)

    strata = []
    for field in ("dataset", "chain_label", "first_hop_support", "second_hop_support",
                  "same_intermediate_entity", "identity_ambiguity", "relation_role_mismatch",
                  "contradiction_label", "predicate", "second_gold_prompt_position"):
        strata += group_rows(components, field, "normal_to_competing_target_delta")
    write_csv(out / "stratified_statistics.csv", strata)
    strict_strata = []
    for field in ("dataset", "predicate", "first_gold_prompt_position", "second_gold_prompt_position"):
        strict_strata += group_rows(strict_rows, field, "normal_to_competing_target_delta")
    write_csv(out / "strict_stratified_statistics.csv", strict_strata)

    # Relation-instance sharing is measured exactly, rather than inferred from predicate overlap.
    reused_edges = {str(key): len(qids) for key, qids in relation_instances.items() if len(qids) > 1}
    strict_transitions = [r for r in transitions if r["strict_conflict"]]
    transition_counts = collections.Counter((r["normal_class"], r["competing_class"]) for r in strict_transitions)
    summary = dict(development_components=len(components), unique_component_proxies=len({(r["dataset"], r["component"]) for r in components}),
                   saved_reader_checkpoints=checkpoint_count, new_reader_requests=0,
                   saved_checkpoint_sha256=checkpoint_digest.hexdigest(),
                   saved_model_counts=dict(model_counts), saved_temperature_counts=dict(temperature_counts),
                   endpoint_only_normal_competing_pairs=endpoint_only,
                   complete_gold_two_hop_components=sum(r["full_chain"] for r in components),
                   strict_internal_conflict_components=len(strict_rows),
                   strict_target_adopted_requests=sum(r["competition_target_requests"] for r in strict_rows),
                   strict_total_requests=3 * len(strict_rows),
                   strict_normal_correct_requests=sum(r["normal_correct_requests"] for r in strict_rows),
                   strict_normal_correct_to_competing_wrong=sum(r["normal_correct_to_competing_wrong"] for r in strict_rows),
                   strict_normal_correct_to_competing_endpoint=sum(r["normal_correct_to_competing_endpoint"] for r in strict_rows),
                   strict_seed101_gold_intermediate_and_target=sum(r["seed101_observable_category"] == "CORRECT_INTERMEDIATE_COMPETING_ENDPOINT_TEXT_CANDIDATE" for r in strict_rows),
                   strict_seed101_target_adopted=sum(r["seed101_target_adopted"] for r in strict_rows),
                   strict_transition_counts={f"{a} -> {b}": count for (a, b), count in sorted(transition_counts.items())},
                   exact_relation_instances_shared_between_qids=reused_edges,
                   source_title_body_invariance=sum(r["title_body_identical"] and r["title_other_documents_identical"] for r in sources),
                   internal_evidence_not_external_fact_check=True,
                   causal_hop_removal_not_in_saved_conditions=True)
    (out / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps(summary, ensure_ascii=False))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("out", type=pathlib.Path)
    main(parser.parse_args().out.resolve())
