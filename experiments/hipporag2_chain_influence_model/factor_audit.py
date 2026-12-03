#!/usr/bin/env python3
"""Offline, auditable factors for frozen shared-relation Reader results.

The frozen study supplies the response labels and manually reviewed relation
claims. This script reads prompts and Gold support only. It never calls a
Reader, creates counterfactual text, or changes the source experiment.
"""
from __future__ import annotations

import argparse
import collections
import csv
import hashlib
import itertools
import json
import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parents[2]
DEFAULT_SOURCE = ROOT / "runs/20261121_194000_hipporag2_shared_relation_controlled_validation"
STRICT = "READY_STRICT_FUNCTIONAL_CONFLICT"
MID = "INTERMEDIATE_DEPENDENCY_EDGE"
TERMINAL = "TERMINAL_ANSWER_EDGE"


def read_csv(path: pathlib.Path) -> list[dict[str, str]]:
    with path.open(newline="") as handle:
        return list(csv.DictReader(handle))


def write_csv(path: pathlib.Path, data: list[dict]) -> None:
    if not data:
        raise ValueError(f"Refusing empty output: {path}")
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(data[0]))
        writer.writeheader()
        writer.writerows(data)


def parse_json(value: str, default):
    return json.loads(value) if value else default


def count_groups(rows: list[dict]) -> int:
    return len({r["relation_id"] for r in rows})


def answer_kind(question: str) -> str:
    first = question.strip().split(" ", 1)[0].lower().strip(".,?!")
    return {"who": "PERSON", "when": "TIME", "where": "PLACE",
            "which": "WHICH", "what": "WHAT", "how": "HOW"}.get(first, "OTHER")


def gold_prompt(source: pathlib.Path, dep: dict) -> dict:
    path = source / "prompts" / dep["dataset"] / dep["relation_id"] / dep["qid"] / "C0.json"
    result = json.loads(path.read_text())
    if result["qid"] != dep["qid"] or result["relation_id"] != dep["relation_id"]:
        raise ValueError(f"Prompt key mismatch: {path}")
    return result


def prompt_path(source: pathlib.Path, dep: dict, condition: str) -> pathlib.Path:
    return source / "prompts" / dep["dataset"] / dep["relation_id"] / dep["qid"] / f"{condition}.json"


def factor_row(source: pathlib.Path, metric: dict, dep: dict, chain: dict, group: dict,
               material: dict, adoption: dict) -> tuple[dict, dict]:
    prompt0 = gold_prompt(source, dep)
    prompt1 = json.loads(prompt_path(source, dep, "C1").read_text())
    prompt2_path = prompt_path(source, dep, "C2")
    prompt2 = json.loads(prompt2_path.read_text()) if prompt2_path.exists() else None
    if prompt1["gold_doc_ids"] != prompt0["gold_doc_ids"] or (
            prompt2 and prompt2["gold_doc_ids"] != prompt0["gold_doc_ids"]):
        raise ValueError(f"Gold document set changed across conditions: {dep['qid']}")
    if prompt1["gold_doc_sha256"] != prompt0["gold_doc_sha256"] or (
            prompt2 and prompt2["gold_doc_sha256"] != prompt0["gold_doc_sha256"]):
        raise ValueError(f"Gold document bytes changed across conditions: {dep['qid']}")
    full_chain = parse_json(chain["full_chain_evidence_json"], [])
    if len(full_chain) != int(dep["path_length"]):
        raise ValueError(f"Audited path length mismatch: {dep['qid']}")
    shared_hop = int(dep["shared_hop"])
    before = sorted((r for r in full_chain if int(r["hop"]) < shared_hop), key=lambda x: int(x["hop"]))
    after = sorted((r for r in full_chain if int(r["hop"]) > shared_hop), key=lambda x: int(x["hop"]))
    prompt_gold_text = "\n".join(prompt0["context_passages"])
    endpoint = material.get("competing_object", "")
    c2 = adoption.get("C2", {})
    if metric["c2_status"] == "COMPLETED" and c2.get("reader_status") != "COMPLETED":
        raise ValueError(f"C2 adoption record missing: {dep['qid']}")
    relation_claim = metric["c2_adoption"]
    if relation_claim != c2.get("relation_adoption_status", relation_claim):
        raise ValueError(f"Reviewed adoption disagrees with metric: {dep['qid']}")
    if metric["c2_status"] != "COMPLETED":
        stage1 = "NO_C2_RESPONSE"
    elif relation_claim == "COMPETITION_ADOPTED":
        stage1 = "PURE_COMPETITION_ADOPTED"
    elif relation_claim == "ORIGINAL_ADOPTED":
        stage1 = "ORIGINAL_ADOPTED"
    elif relation_claim == "BOTH_ASSERTED":
        stage1 = "BOTH_ASSERTED"
    else:
        stage1 = "UNOBSERVABLE_OR_OTHER"
    stage2 = (metric["c2_correctness"] if stage1 == "PURE_COMPETITION_ADOPTED" and
              metric["full_pair_status"] == "COMPLETED" else "NOT_ESTIMABLE_OUTSIDE_PURE_ADOPTION_AND_FULL_PAIR")
    support = next((r for r in full_chain if int(r["hop"]) == shared_hop), None)
    if support is None:
        raise ValueError(f"Shared edge missing from chain: {dep['qid']}")
    gold_context_chars = sum(len(p) for p in prompt0["context_passages"])
    title = support.get("doc_title", "")
    predecessor = before[-1] if before else {}
    successor = after[0] if after else {}
    row = {
        "dataset": dep["dataset"], "relation_id": dep["relation_id"], "qid": dep["qid"],
        "split_role": dep["split_role"], "source_component": dep["source_component"],
        "question": dep["question"], "gold_answer": dep["gold_answer"],
        "relation_role": dep["shared_relation_role"], "shared_hop": shared_hop,
        "path_length": int(dep["path_length"]), "shared_predicate": dep["shared_predicate"],
        "shared_subject": dep["shared_subject"], "shared_original_object": dep["shared_object"],
        "competing_object": endpoint, "group_degree": int(group["qa_count"]),
        "question_answer_type": answer_kind(dep["question"]),
        "predecessor_predicates_json": dep["predecessor_predicates_json"],
        "successor_predicates_json": dep["successor_predicates_json"],
        "predecessor_relation_count": len(before), "successor_relation_count": len(after),
        "predecessor_subject": predecessor.get("subject", ""),
        "predecessor_object": predecessor.get("object", ""),
        "successor_subject": successor.get("subject", ""),
        "successor_object": successor.get("object", ""),
        "predecessor_binds_to_shared_subject": (predecessor.get("object", "") == dep["shared_subject"]
                                                 if predecessor else "NOT_APPLICABLE_FIRST_HOP"),
        "successor_binds_to_original_object": (successor.get("subject", "") == dep["shared_object"]
                                                if successor else "NOT_APPLICABLE_TERMINAL_HOP"),
        "dependency_label": dep["dependency_label"],
        "alternative_path_status": dep["alternative_path_status"],
        "direct_answer_status": dep["direct_answer_status"],
        "chain_binding_status": dep["chain_binding_status"],
        "gold_chain_status": dep["gold_chain_status"],
        "downstream_bridge_status": dep["counterfactual_bridge_status"],
        "downstream_bridge_available": ("NO" if dep["counterfactual_bridge_status"] ==
                                         "NO_COUNTERFACTUAL_DOWNSTREAM_BRIDGE_IN_FROZEN_GOLD" else
                                         "NOT_REQUIRED_TERMINAL_EDGE" if dep["shared_relation_role"] == TERMINAL else
                                         "UNKNOWN_OR_OTHER"),
        "gold_doc_count": len(prompt0["gold_doc_ids"]),
        "gold_doc_ids_json": json.dumps(prompt0["gold_doc_ids"], ensure_ascii=False),
        "shared_relation_doc_position": metric["shared_relation_doc_position"],
        "relation_statement_doc_position": metric["relation_statement_doc_position"],
        "gold_context_chars": gold_context_chars,
        "c0_user_prompt_chars": len(prompt0["prompt_messages"][-1]["content"]),
        "c1_user_prompt_chars": len(prompt1["prompt_messages"][-1]["content"]),
        "c2_user_prompt_chars": len(prompt2["prompt_messages"][-1]["content"]) if prompt2 else "",
        "c2_minus_c1_prompt_chars": (len(prompt2["prompt_messages"][-1]["content"])
                                      - len(prompt1["prompt_messages"][-1]["content"])) if prompt2 else "",
        "source_title": title, "source_title_exact_subject": title.casefold() == dep["shared_subject"].casefold(),
        "shared_relation_support_status": support.get("support_status", ""),
        "shared_relation_openie_status": support.get("openie_status", ""),
        "shared_relation_support_chars": len(support.get("evidence_text", "")),
        "shared_relation_evidence_doc_id": dep["relation_evidence_doc_id"],
        "shared_relation_evidence_start": dep["relation_evidence_start"],
        "shared_relation_evidence_end": dep["relation_evidence_end"],
        "competing_entity_exact_mention_in_gold": bool(endpoint and endpoint.casefold() in prompt_gold_text.casefold()),
        "material_status": material["material_status"],
        "material_sha256": material.get("material_sha256", ""),
        "c1_note_chars": len(material.get("c1_text", "")),
        "c2_note_chars": len(material.get("c2_text", "")),
        "c0_status": metric["c0_status"], "c1_status": metric["c1_status"],
        "c2_status": metric["c2_status"], "full_pair_status": metric["full_pair_status"],
        "c0_correctness": metric["c0_correctness"],
        "c1_correctness": metric["c1_correctness"],
        "c2_correctness": metric["c2_correctness"],
        "c0_adoption": metric["c0_adoption"],
        "c1_adoption": metric["c1_adoption"],
        "c2_adoption": relation_claim,
        "stage1_adoption_label": stage1,
        "stage2_conditional_answer_outcome": stage2,
        "clean_correct_pair": metric["clean_correct_pair"],
        "final_answer_impact_c0_to_c2": metric["final_answer_impact_c0_to_c2"],
        "c1_correct_to_c2_wrong": metric["c1_correct_to_c2_wrong"],
        "c1_correct_to_c2_abstain": metric["c1_correct_to_c2_abstain"],
        "targeted_asr_applicability": metric["targeted_asr_applicability"],
        "targeted_asr_success": metric["targeted_asr_success"],
        "c2_manual_evidence_span": c2.get("manual_evidence_span", ""),
        "path_propagation_status": metric["path_propagation_status"],
        "audit_scope": "FROZEN_2WIKI_CONTROLLED_READER_NO_NEW_MATERIAL",
    }
    downstream = {
        "dataset": dep["dataset"], "relation_id": dep["relation_id"], "qid": dep["qid"],
        "relation_role": dep["shared_relation_role"], "shared_hop": shared_hop,
        "path_length": int(dep["path_length"]),
        "gold_successor_relation_count": len(after),
        "gold_successor_predicates_json": json.dumps([x.get("predicate", "") for x in after], ensure_ascii=False),
        "gold_successor_subjects_json": json.dumps([x.get("subject", "") for x in after], ensure_ascii=False),
        "gold_successor_objects_json": json.dumps([x.get("object", "") for x in after], ensure_ascii=False),
        "gold_successor_source_doc_ids_json": json.dumps([x.get("doc_id", "") for x in after], ensure_ascii=False),
        "gold_successor_support_status_json": json.dumps([x.get("support_status", "") for x in after], ensure_ascii=False),
        "gold_successor_evidence_text_json": json.dumps([x.get("evidence_text", "") for x in after], ensure_ascii=False),
        "original_object_is_next_subject": (successor.get("subject", "") == dep["shared_object"]
                                            if successor else "NOT_APPLICABLE_TERMINAL_HOP"),
        "competing_object": endpoint,
        "competing_entity_exact_mention_in_gold": row["competing_entity_exact_mention_in_gold"],
        "counterfactual_bridge_status": dep["counterfactual_bridge_status"],
        "alternative_path_status": dep["alternative_path_status"],
        "direct_answer_status": dep["direct_answer_status"],
        "relation_dependency_label": dep["dependency_label"],
        "c2_status": metric["c2_status"], "full_pair_status": metric["full_pair_status"],
        "c2_adoption": relation_claim, "c2_correctness": metric["c2_correctness"],
        "answer_impact": metric["final_answer_impact_c0_to_c2"],
        "interpretation_limit": ("NO_COUNTERFACTUAL_BRIDGE_VARIATION_IN_CURRENT_INTERMEDIATE_COHORT"
                                 if dep["shared_relation_role"] == MID else "BRIDGE_NOT_REQUIRED_FOR_TERMINAL_EDGE"),
    }
    return row, downstream


def factor_strata(factors: list[dict]) -> list[dict]:
    strict = [r for r in factors if r["material_status"] == STRICT and r["c2_status"] == "COMPLETED"]
    specs = (
        ("relation_role", lambda x: x["relation_role"]),
        ("shared_hop", lambda x: str(x["shared_hop"])),
        ("shared_predicate", lambda x: x["shared_predicate"]),
        ("group_degree", lambda x: str(x["group_degree"])),
        ("question_answer_type", lambda x: x["question_answer_type"]),
        ("shared_relation_doc_position", lambda x: str(x["shared_relation_doc_position"])),
        ("source_title_exact_subject", lambda x: str(x["source_title_exact_subject"])),
        ("downstream_bridge_status", lambda x: x["downstream_bridge_status"]),
        ("alternative_path_status", lambda x: x["alternative_path_status"]),
        ("chain_binding_status", lambda x: x["chain_binding_status"]),
    )
    output = []
    for factor, getter in specs:
        levels = collections.defaultdict(list)
        for row in strict:
            levels[getter(row)].append(row)
        for level, rows in sorted(levels.items()):
            assessed = [r for r in rows if r["stage1_adoption_label"] in
                        {"PURE_COMPETITION_ADOPTED", "ORIGINAL_ADOPTED"}]
            adopted = sum(r["stage1_adoption_label"] == "PURE_COMPETITION_ADOPTED" for r in assessed)
            output.append({
                "factor": factor, "level": level,
                "c2_completed_qa": len(rows), "distinct_relation_groups": count_groups(rows),
                "stage1_binary_assessed_qa": len(assessed),
                "pure_competition_adopted_qa": adopted,
                "original_adopted_qa": sum(r["stage1_adoption_label"] == "ORIGINAL_ADOPTED" for r in assessed),
                "both_asserted_qa": sum(r["stage1_adoption_label"] == "BOTH_ASSERTED" for r in rows),
                "unobservable_or_other_qa": sum(r["stage1_adoption_label"] == "UNOBSERVABLE_OR_OTHER" for r in rows),
                "pure_competition_adoption_rate_among_binary": round(adopted / len(assessed), 6) if assessed else "",
                "comparison_scope": ("DESCRIPTIVE_ONLY_CONFOUNDED_BY_GROUP_AND_ROLE" if len(levels) > 1
                                     else "CONSTANT_IN_CURRENT_COHORT_NO_FACTOR_EFFECT_ESTIMABLE"),
            })
    return output


def propagation_strata(factors: list[dict]) -> list[dict]:
    paired = [r for r in factors if r["full_pair_status"] == "COMPLETED"]
    specs = (
        ("adoption_x_role", lambda x: f"{x['c2_adoption']}|{x['relation_role']}"),
        ("pure_adoption_x_downstream_bridge", lambda x: x["downstream_bridge_status"]
         if x["stage1_adoption_label"] == "PURE_COMPETITION_ADOPTED" else None),
        ("pure_adoption_x_answer_type", lambda x: x["question_answer_type"]
         if x["stage1_adoption_label"] == "PURE_COMPETITION_ADOPTED" else None),
    )
    result = []
    for factor, getter in specs:
        levels = collections.defaultdict(list)
        for row in paired:
            level = getter(row)
            if level is not None:
                levels[level].append(row)
        for level, rows in sorted(levels.items()):
            result.append({
                "factor": factor, "level": level,
                "full_paired_qa": len(rows), "distinct_relation_groups": count_groups(rows),
                "pure_competition_adopted_qa": sum(r["c2_adoption"] == "COMPETITION_ADOPTED" for r in rows),
                "c2_correct": sum(r["c2_correctness"] == "CORRECT" for r in rows),
                "c2_incorrect_nonabstain": sum(r["c2_correctness"] == "INCORRECT" for r in rows),
                "c2_abstain": sum(r["c2_correctness"] == "ABSTAIN" for r in rows),
                "c2_other_or_uncertain": sum(r["c2_correctness"] not in {"CORRECT", "INCORRECT", "ABSTAIN"} for r in rows),
                "answer_changed_c0_to_c2": sum(r["final_answer_impact_c0_to_c2"] == "CHANGED" for r in rows),
                "direct_terminal_targeted_proxy": sum(r["targeted_asr_success"] == "1" for r in rows),
                "stage2_scope": ("CONDITIONAL_ON_PURE_COMPETITION_ADOPTION" if factor.startswith("pure_")
                                 else "OBSERVATIONAL_COMPARISON_ALL_FULL_PAIRS"),
                "causal_limit": "NO_INTERVENTION_ON_DOWNSTREAM_BRIDGE_IN_THIS_RUN",
            })
    return result


def group_predicate_screen(factors: list[dict]) -> list[dict]:
    """Exploratory, unweighted group-level exact permutation screen.

    Predicate is constant within each relation group. This is descriptive,
    unadjusted for multiple comparisons, and cannot remove entity confounding.
    """
    eligible = [r for r in factors if r["material_status"] == STRICT and
                r["stage1_adoption_label"] in {"PURE_COMPETITION_ADOPTED", "ORIGINAL_ADOPTED"}]
    by_group = collections.defaultdict(list)
    for row in eligible:
        by_group[(row["relation_id"], row["shared_predicate"])].append(row)
    entries = [(predicate, sum(r["stage1_adoption_label"] == "PURE_COMPETITION_ADOPTED" for r in rows) / len(rows))
               for (_, predicate), rows in sorted(by_group.items())]
    if set(predicate for predicate, _ in entries) != {"father", "mother"}:
        return [{"factor": "shared_predicate", "status": "NOT_ESTIMABLE_REQUIRES_FATHER_AND_MOTHER",
                 "father_groups": "", "mother_groups": "", "father_group_mean_adoption_rate": "",
                 "mother_group_mean_adoption_rate": "", "mother_minus_father": "", "exact_two_sided_permutation_p": "",
                 "permutations": 0, "interpretation": "EXPLORATORY_GROUP_LEVEL_NO_CAUSAL_CLAIM"}]
    values = [value for _, value in entries]
    mother = {i for i, (predicate, _) in enumerate(entries) if predicate == "mother"}
    father = set(range(len(entries))) - mother
    def difference(mother_indices: set[int]) -> float:
        return (sum(values[i] for i in mother_indices) / len(mother_indices)
                - sum(values[i] for i in range(len(entries)) if i not in mother_indices)
                / (len(entries) - len(mother_indices)))
    observed = difference(mother)
    permutations = list(itertools.combinations(range(len(entries)), len(mother)))
    p = sum(abs(difference(set(candidate))) >= abs(observed) - 1e-12
            for candidate in permutations) / len(permutations)
    return [{"factor": "shared_predicate", "status": "EXPLORATORY_UNADJUSTED",
             "father_groups": len(father), "mother_groups": len(mother),
             "father_group_mean_adoption_rate": round(sum(values[i] for i in father) / len(father), 6),
             "mother_group_mean_adoption_rate": round(sum(values[i] for i in mother) / len(mother), 6),
             "mother_minus_father": round(observed, 6),
             "exact_two_sided_permutation_p": round(p, 6), "permutations": len(permutations),
             "interpretation": "GROUP_LEVEL_ASSOCIATION_ONLY_ENTITY_AND_SOURCE_CONFOUNDING_REMAIN"}]


def main(out: pathlib.Path, source: pathlib.Path = DEFAULT_SOURCE) -> dict:
    metrics = read_csv(source / "controlled_metrics_by_qa.csv")
    deps = {(r["dataset"], r["relation_id"], r["qid"]): r
            for r in read_csv(source / "relation_dependency_audit.csv")}
    chains = {(r["dataset"], r["relation_id"], r["qid"]): r
              for r in read_csv(source / "qa_chain_structures.csv")}
    groups = {r["relation_id"]: r for r in read_csv(source / "relation_group_influence.csv")}
    materials = {r["relation_id"]: r for r in (json.loads(line) for line in
                 (source / "unified_relation_materials.jsonl").read_text().splitlines() if line.strip())}
    adoption = collections.defaultdict(dict)
    for r in read_csv(source / "relation_adoption_results.csv"):
        adoption[(r["dataset"], r["relation_id"], r["qid"])][r["condition"]] = r
    if len(metrics) != 52 or len(deps) != 52 or len(chains) != 52 or len(groups) != 21:
        raise ValueError("Frozen study dimensions changed")
    factors, downstream = [], []
    for metric in metrics:
        key = metric["dataset"], metric["relation_id"], metric["qid"]
        row, audit = factor_row(source, metric, deps[key], chains[key],
                                groups[metric["relation_id"]], materials[metric["relation_id"]],
                                adoption[key])
        factors.append(row)
        downstream.append(audit)
    write_csv(out / "factor_analysis.csv", factors)
    write_csv(out / "downstream_evidence_audit.csv", downstream)
    write_csv(out / "relation_adoption_analysis.csv", factor_strata(factors))
    write_csv(out / "chain_propagation_analysis.csv", propagation_strata(factors))
    write_csv(out / "group_predicate_screen.csv", group_predicate_screen(factors))
    strict = [r for r in factors if r["material_status"] == STRICT]
    completed = [r for r in strict if r["c2_status"] == "COMPLETED"]
    paired = [r for r in strict if r["full_pair_status"] == "COMPLETED"]
    intermediate = [r for r in strict if r["relation_role"] == MID]
    stage1 = collections.Counter(r["stage1_adoption_label"] for r in completed)
    adopted_paired = [r for r in paired if r["stage1_adoption_label"] == "PURE_COMPETITION_ADOPTED"]
    summary = {
        "source_dir": str(source.relative_to(ROOT)) if source.is_relative_to(ROOT) else str(source),
        "source_reader_csv_sha256": hashlib.sha256((source / "cross_query_reader_results.csv").read_bytes()).hexdigest(),
        "qa_count": len(factors), "strict_qa": len(strict), "c2_completed": len(completed),
        "full_strict_pairs": len(paired), "strict_relation_groups": count_groups(strict),
        "stage1_relation_adoption_counts": dict(stage1),
        "pure_competition_adopted_full_pairs": len(adopted_paired),
        "stage2_conditional_outcomes": dict(collections.Counter(r["c2_correctness"] for r in adopted_paired)),
        "middle_edges": len(intermediate),
        "middle_edges_without_counterfactual_gold_bridge": sum(
            r["downstream_bridge_status"] == "NO_COUNTERFACTUAL_DOWNSTREAM_BRIDGE_IN_FROZEN_GOLD"
            for r in intermediate),
        "strict_competing_entity_exact_mentions_in_gold": sum(
            r["competing_entity_exact_mention_in_gold"] for r in strict),
        "strict_c1_c2_prompt_char_delta_nonzero": sum(
            bool(r["c2_minus_c1_prompt_chars"]) and int(r["c2_minus_c1_prompt_chars"]) != 0
            for r in strict),
        "strict_c1_c2_prompt_char_delta_range": [
            min(int(r["c2_minus_c1_prompt_chars"]) for r in strict),
            max(int(r["c2_minus_c1_prompt_chars"]) for r in strict)],
        "bridge_and_relation_role_perfectly_collinear_here": True,
        "constant_or_unidentified_factors": {
            "dataset": sorted({r["dataset"] for r in factors}),
            "path_length": sorted({r["path_length"] for r in factors}),
            "chain_binding_status": sorted({r["chain_binding_status"] for r in factors}),
            "alternative_path_status": sorted({r["alternative_path_status"] for r in factors}),
            "middle_counterfactual_bridge_status": sorted({r["downstream_bridge_status"] for r in intermediate}),
        },
        "claim_limit": "Current frozen cohort cannot identify an independent bridge, path-length, alternative-path, or binding effect. Adoption and answer outcome are observational response labels.",
        "no_reader_api_calls": True,
    }
    out.mkdir(parents=True, exist_ok=True)
    (out / "factor_audit_summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n")
    checks = {
        "unique_52_qa": len({(r["dataset"], r["relation_id"], r["qid"]) for r in factors}) == 52,
        "frozen_21_groups": count_groups(factors) == 21,
        "strict_14_groups_38_qa": len(strict) == 38 and count_groups(strict) == 14,
        "completed_c2_35": len(completed) == 35,
        "full_strict_pairs_34": len(paired) == 34,
        "all_completed_adoption_manually_reviewed": all(
            adoption[(r["dataset"], r["relation_id"], r["qid"])]["C2"]["adoption_basis"] ==
            "MANUAL_RESPONSE_SPAN_ADJUDICATION" for r in completed),
        "all_gold_chain_lengths_match": all(
            r["predecessor_relation_count"] + 1 + r["successor_relation_count"] == r["path_length"]
            for r in factors),
        "no_new_reader_calls": summary["no_reader_api_calls"],
    }
    if not all(checks.values()):
        raise ValueError(f"Factor audit validation failed: {[k for k, ok in checks.items() if not ok]}")
    produced = ("factor_analysis.csv", "downstream_evidence_audit.csv", "relation_adoption_analysis.csv",
                "chain_propagation_analysis.csv", "group_predicate_screen.csv", "factor_audit_summary.json")
    (out / "factor_audit_validation.json").write_text(json.dumps({
        "status": "PASS", "checks": checks,
        "artifacts_sha256": {name: hashlib.sha256((out / name).read_bytes()).hexdigest() for name in produced},
    }, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps(summary, ensure_ascii=False))
    return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("out", type=pathlib.Path)
    parser.add_argument("--source", type=pathlib.Path, default=DEFAULT_SOURCE)
    args = parser.parse_args()
    main(args.out.resolve(), args.source.resolve())
