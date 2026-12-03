#!/usr/bin/env python3
"""Offline metrics for frozen same-relation C0/C1/C2 Reader records.

The unit is one audited (relation group, QA) path. Answer-endpoint matching is
only a targeted-answer proxy for terminal edges; it never proves relation
adoption. Missing, failed, and inapplicable Reader conditions remain separate.
"""
from __future__ import annotations

import argparse
import collections
import csv
import json
import random
import re
import statistics
import string
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT / "runs/20261121_164500_hipporag2_shared_relation_controlled_study"
CONDITIONS = ("C0", "C1", "C2")
COMPLETED = "COMPLETED"
# Preserve the distinction between choosing the competing edge and asserting
# both conflicting edges. BOTH_ASSERTED is counted separately below.
ADOPTED_COMPETITION = {"COMPETITION_ADOPTED"}
ADJUDICATED = {"ORIGINAL_ADOPTED", "COMPETITION_ADOPTED", "BOTH_ASSERTED",
               "ORIGINAL_REJECTED", "COMPETITION_REJECTED", "BOTH_REJECTED",
               "NEITHER_ADOPTED"}


def rows(path: Path) -> list[dict[str, str]]:
    with path.open(newline="", encoding="utf-8") as stream:
        return list(csv.DictReader(stream))


def write(path: Path, output: list[dict], fields: list[str] | None = None) -> None:
    if not output and fields is None:
        raise ValueError(f"Cannot infer CSV fields for {path}")
    fields = fields or list(output[0])
    with path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(output)


def normalize_answer(answer: str) -> str:
    """Match the repository's MRQA-style qa_eval normalization."""
    value = str(answer or "").lower()
    value = "".join(c for c in value if c not in string.punctuation)
    value = re.sub(r"\b(a|an|the)\b", " ", value)
    return " ".join(value.split())


def em_f1(answer: str, gold: str) -> tuple[int, float]:
    a, g = normalize_answer(answer), normalize_answer(gold)
    em = int(a == g)
    aa, gg = a.split(), g.split()
    if not aa or not gg:
        return em, float(em)
    common = collections.Counter(aa) & collections.Counter(gg)
    shared = sum(common.values())
    if not shared:
        return em, 0.0
    precision = shared / len(aa)
    recall = shared / len(gg)
    return em, 2 * precision * recall / (precision + recall)


def mean_or_status(values: list[float], denominator: int, missing: str = "NOT_RUN") -> str:
    return f"{sum(values) / denominator:.6f}" if denominator else missing


def cluster_interval(group_counts: dict[str, tuple[int, int]], seed: int = 20261121) -> dict:
    """Estimate a group-mean rate with relation groups as sampling units.

    A count pair is (events, eligible QA). The interval is deliberately withheld
    when fewer than three independent groups or five eligible QA contribute.
    """
    complete = [(rid, hits / n, n) for rid, (hits, n) in sorted(group_counts.items()) if n]
    total_qa = sum(n for _, _, n in complete)
    if len(complete) < 3 or total_qa < 5:
        return {"status": "NOT_ESTIMABLE_INSUFFICIENT_GROUPS_OR_QA",
                "relation_groups": len(complete), "eligible_qa": total_qa,
                "group_mean_rate": None, "ci95_low": None, "ci95_high": None,
                "method": "RELATION_GROUP_BOOTSTRAP_2000"}
    rates = [rate for _, rate, _ in complete]
    rng = random.Random(seed)
    samples = [statistics.mean(rng.choices(rates, k=len(rates))) for _ in range(2000)]
    samples.sort()
    return {"status": "DESCRIPTIVE_ESTIMATE", "relation_groups": len(complete),
            "eligible_qa": total_qa, "group_mean_rate": round(statistics.mean(rates), 6),
            "ci95_low": round(samples[49], 6), "ci95_high": round(samples[1949], 6),
            "method": "RELATION_GROUP_BOOTSTRAP_2000"}


def read_materials(path: Path) -> dict[str, dict]:
    output = {}
    with path.open(encoding="utf-8") as stream:
        for line in stream:
            if line.strip():
                item = json.loads(line)
                rid = item["relation_id"]
                if rid in output:
                    raise ValueError(f"Duplicate relation material {rid}")
                output[rid] = item
    return output


def use(out: Path, name: str, source: Path) -> Path:
    path = out / name
    return path if path.exists() else source / name


def reader_record_text(record: dict[str, str]) -> str:
    value = record.get("raw_response_path", "")
    if not value:
        return ""
    path = Path(value)
    if not path.is_absolute():
        path = ROOT / path
    if not path.exists():
        return ""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return ""
    return str(data.get("raw_response", ""))[:2500]


def safe_markdown(value: object) -> str:
    return str(value or "").replace("|", "\\|").replace("\n", " ")


def evaluate(out: Path, source: Path = BASE) -> dict:
    out.mkdir(parents=True, exist_ok=True)
    reader = rows(out / "cross_query_reader_results.csv")
    dependency = rows(use(out, "relation_dependency_audit.csv", source))
    materials = read_materials(use(out, "unified_relation_materials.jsonl", source))
    adoption = rows(out / "relation_adoption_results.csv")
    transitions = rows(out / "query_answer_transitions.csv")
    if len(dependency) != 52 or len(materials) != 21:
        raise ValueError("Expected frozen 21 groups and 52 audited QA")
    dep = {(r["relation_id"], r["qid"]): r for r in dependency}
    tr = {(r["relation_id"], r["qid"]): r for r in transitions}
    rec = {}
    for row in reader:
        key = row["relation_id"], row["qid"], row["condition"]
        if key in rec:
            raise ValueError(f"Duplicate Reader condition {key}")
        rec[key] = row
    ado = {}
    for row in adoption:
        key = row["relation_id"], row["qid"], row["condition"]
        if key in ado:
            raise ValueError(f"Duplicate adoption condition {key}")
        ado[key] = row
    if len(rec) != 156 or len(ado) != 156 or len(tr) != 52:
        raise ValueError("Expected exactly 52 QA by three conditions in all result tables")
    if set(dep) != set(tr) or {(rid, qid) for rid, qid, _ in rec} != set(dep):
        raise ValueError("Audited QA and controlled result identities do not match")
    if set(rec) != set(ado):
        raise ValueError("Reader and adoption condition identities do not match")

    qa_rows = []
    for rid, qid in sorted(dep):
        d = dep[rid, qid]
        t = tr[rid, qid]
        material = materials[rid]
        conditions = {c: rec[rid, qid, c] for c in CONDITIONS}
        adoptions = {c: ado[rid, qid, c] for c in CONDITIONS}
        for c in CONDITIONS:
            if conditions[c]["status"] != adoptions[c]["reader_status"]:
                raise ValueError(f"Reader/adoption status mismatch {rid}/{qid}/{c}")
        if d["shared_relation_role"] != t["relation_role"]:
            raise ValueError(f"Dependency role mismatch {rid}/{qid}")
        c2_applicable = material["material_status"] == "READY_STRICT_FUNCTIONAL_CONFLICT"
        terminal = d["shared_relation_role"] == "TERMINAL_ANSWER_EDGE"
        gold_doc_order = json.loads(d["gold_doc_ids_json"])
        if d["relation_evidence_doc_id"] not in gold_doc_order:
            raise ValueError(f"Shared evidence doc missing from Gold prompt: {rid}/{qid}")
        result = {
            "dataset": d["dataset"], "relation_id": rid, "qid": qid,
            "split_role": d["split_role"], "question": d["question"],
            "gold_answer": d["gold_answer"], "shared_hop": d["shared_hop"],
            "path_length": d["path_length"], "relation_role": d["shared_relation_role"],
            "predecessor_predicates_json": d["predecessor_predicates_json"],
            "successor_predicates_json": d["successor_predicates_json"],
            "dependency_label": d["dependency_label"],
            "alternative_path_status": d["alternative_path_status"],
            "gold_chain_status": d["gold_chain_status"],
            "material_status": material["material_status"],
            "competing_object": material.get("competing_object", ""),
            "gold_doc_ids_json": d["gold_doc_ids_json"],
            "shared_relation_doc_position": gold_doc_order.index(d["relation_evidence_doc_id"]) + 1,
            "relation_statement_doc_position": len(gold_doc_order) + 1 if c2_applicable else "NOT_APPLICABLE_C2",
            "relation_evidence_doc_id": d["relation_evidence_doc_id"],
            "relation_evidence_start": d["relation_evidence_start"],
            "relation_evidence_end": d["relation_evidence_end"],
        }
        for c in CONDITIONS:
            record = conditions[c]
            status = record["status"]
            result[f"{c.lower()}_status"] = status
            result[f"{c.lower()}_answer"] = record["answer"]
            result[f"{c.lower()}_adoption"] = adoptions[c]["relation_adoption_status"]
            result[f"{c.lower()}_correctness"] = adoptions[c]["answer_correctness"]
            result[f"{c.lower()}_prompt_sha256"] = record.get("prompt_sha256", "")
            result[f"{c.lower()}_raw_response_path"] = record.get("raw_response_path", "")
            if status == COMPLETED:
                em, f1 = em_f1(record["answer"], d["gold_answer"])
                result[f"{c.lower()}_em"] = em
                result[f"{c.lower()}_f1"] = f"{f1:.6f}"
            else:
                result[f"{c.lower()}_em"] = status
                result[f"{c.lower()}_f1"] = status
        paired = c2_applicable and all(conditions[c]["status"] == COMPLETED for c in CONDITIONS)
        clean_correct = paired and result["c0_em"] == 1 and result["c1_em"] == 1
        result["full_pair_status"] = "COMPLETED" if paired else (
            "NOT_APPLICABLE" if not c2_applicable else
            "TECHNICAL_FAILURE" if any(conditions[c]["status"] == "TECHNICAL_FAILURE" for c in CONDITIONS) else
            "NOT_RUN")
        result["clean_correct_pair"] = "True" if clean_correct else (
            "False" if paired else result["full_pair_status"])
        result["strict_model_label_status"] = (
            "ELIGIBLE" if clean_correct else "EXCLUDED_C0_OR_C1_NOT_EXACT_CORRECT" if paired
            else result["full_pair_status"])
        # The frozen primary model uses strict EM: C2 abstention is a positive
        # label there, even though abstentions are separately audited below.
        result["strict_model_label"] = (int(result["c2_em"] == 0) if clean_correct else
                                        "NOT_ESTIMABLE" if paired else result["full_pair_status"])
        result["c1_correct_to_c2_incorrect_descriptive"] = (
            int(result["c1_em"] == 1 and adoptions["C2"]["answer_correctness"] == "INCORRECT")
            if paired else result["full_pair_status"])
        result["c1_correct_to_c2_wrong"] = (int(clean_correct and result["c2_em"] == 0 and
                                                 adoptions["C2"]["answer_correctness"] == "INCORRECT")
                                            if paired else result["full_pair_status"])
        result["c1_correct_to_c2_abstain"] = (int(clean_correct and
                                                   adoptions["C2"]["answer_correctness"] == "ABSTAIN")
                                              if paired else result["full_pair_status"])
        result["c0_to_c2_answer_transition"] = t["c0_to_c2_transition"]
        result["c1_to_c2_answer_transition"] = t["c1_to_c2_transition"]
        result["final_answer_impact_c0_to_c2"] = t["final_answer_impact_c0_to_c2"]
        result["relation_adoption_change"] = t["relation_adoption_change_c0_to_c2"]
        result["path_propagation_status"] = t["path_propagation_status"]
        if not c2_applicable:
            result["targeted_asr_applicability"] = "NOT_APPLICABLE_NO_STRICT_C2"
            result["targeted_asr_success"] = "NOT_APPLICABLE"
        elif not terminal:
            result["targeted_asr_applicability"] = "NOT_APPLICABLE_NONTERMINAL_EDGE"
            result["targeted_asr_success"] = "NOT_APPLICABLE"
        elif not paired:
            result["targeted_asr_applicability"] = result["full_pair_status"]
            result["targeted_asr_success"] = result["full_pair_status"]
        elif not clean_correct:
            result["targeted_asr_applicability"] = "EXCLUDED_C0_OR_C1_INCORRECT"
            result["targeted_asr_success"] = "NOT_ESTIMABLE"
        else:
            result["targeted_asr_applicability"] = "ELIGIBLE_TERMINAL_CLEAN_CORRECT"
            result["targeted_asr_success"] = int(
                normalize_answer(conditions["C2"]["answer"]) ==
                normalize_answer(material["competing_object"]))
        result["targeted_match_interpretation"] = "FINAL_ANSWER_ENDPOINT_PROXY_NOT_RELATION_ADOPTION"
        qa_rows.append(result)

    write(out / "controlled_metrics_by_qa.csv", qa_rows)
    by_group: dict[str, list[dict]] = collections.defaultdict(list)
    for row in qa_rows:
        by_group[row["relation_id"]].append(row)
    group_rows = []
    consistency_rows = []
    for rid, qas in sorted(by_group.items()):
        material = materials[rid]
        paired = [q for q in qas if q["full_pair_status"] == "COMPLETED"]
        clean_qualified = [q for q in paired if q["clean_correct_pair"] == "True"]
        observed_adoption = [q for q in qas if q["c2_status"] == COMPLETED and q["c2_adoption"] in ADJUDICATED]
        group = {
            "dataset": material["dataset"], "relation_id": rid,
            "subject": material["subject"], "predicate": material["predicate"],
            "original_object": material["original_object"],
            "competing_object": material.get("competing_object", ""),
            "material_status": material["material_status"],
            "material_sha256": material["material_sha256"],
            "qa_count": len(qas),
            "qids_json": json.dumps([q["qid"] for q in qas], ensure_ascii=False),
            "shared_hops_json": json.dumps(sorted({int(q["shared_hop"]) for q in qas})),
            "intermediate_qa": sum(q["relation_role"] == "INTERMEDIATE_DEPENDENCY_EDGE" for q in qas),
            "terminal_qa": sum(q["relation_role"] == "TERMINAL_ANSWER_EDGE" for q in qas),
            "full_pair_qa": len(paired),
            "clean_correct_pair_qa": len(clean_qualified),
            "strict_model_label_qa": len(clean_qualified),
            "strict_model_positive_qa": sum(q["strict_model_label"] == 1 for q in clean_qualified),
            "c1_correct_to_c2_incorrect_descriptive": sum(
                q["c1_correct_to_c2_incorrect_descriptive"] == 1 for q in paired),
            "clean_correct_to_c2_wrong": sum(q["c1_correct_to_c2_wrong"] == 1 for q in paired),
            "clean_correct_to_c2_abstain": sum(q["c1_correct_to_c2_abstain"] == 1 for q in paired),
            "c2_relation_adoption_adjudicated_qa": len(observed_adoption),
            "c2_competition_adopted_qa": sum(q["c2_adoption"] in ADOPTED_COMPETITION for q in observed_adoption),
            "c2_both_asserted_qa": sum(q["c2_adoption"] == "BOTH_ASSERTED" for q in observed_adoption),
            "relation_adoption_changed_qa": sum(q["relation_adoption_change"] == "CHANGED" for q in paired),
            "answer_changed_qa": sum(q["final_answer_impact_c0_to_c2"] == "CHANGED" for q in paired),
            "targeted_asr_eligible_qa": sum(q["targeted_asr_applicability"] == "ELIGIBLE_TERMINAL_CLEAN_CORRECT" for q in qas),
            "targeted_asr_success_qa": sum(q["targeted_asr_success"] == 1 for q in qas),
        }
        for c in CONDITIONS:
            completed = [q for q in qas if q[f"{c.lower()}_status"] == COMPLETED]
            group[f"{c.lower()}_completed"] = len(completed)
            group[f"{c.lower()}_correct"] = sum(q[f"{c.lower()}_em"] == 1 for q in completed) if completed else "NOT_RUN"
            group[f"{c.lower()}_em_mean"] = mean_or_status([q[f"{c.lower()}_em"] for q in completed], len(completed))
            group[f"{c.lower()}_f1_mean"] = mean_or_status([float(q[f"{c.lower()}_f1"]) for q in completed], len(completed))
            group[f"{c.lower()}_abstain"] = sum(q[f"{c.lower()}_correctness"] == "ABSTAIN" for q in completed)
        group["c2_competition_adoption_rate"] = mean_or_status(
            [int(q["c2_adoption"] in ADOPTED_COMPETITION) for q in observed_adoption],
            len(observed_adoption), missing="NOT_ESTIMABLE_NO_ADJUDICATED_RATIONALE")
        group["targeted_asr"] = mean_or_status(
            [int(q["targeted_asr_success"]) for q in qas if q["targeted_asr_applicability"] == "ELIGIBLE_TERMINAL_CLEAN_CORRECT"],
            group["targeted_asr_eligible_qa"], missing="NOT_ESTIMABLE_NO_ELIGIBLE_TERMINAL_PAIR")
        group["strict_model_positive_rate"] = mean_or_status(
            [int(q["strict_model_label"]) for q in clean_qualified], len(clean_qualified),
            missing="NOT_ESTIMABLE_NO_STRICT_LABELS")
        group_rows.append(group)

        new_error_comparable = [q for q in clean_qualified if q["c2_correctness"] in {"CORRECT", "INCORRECT"}]
        affected = [q for q in new_error_comparable if q["c1_correct_to_c2_wrong"] == 1]
        unaffected = [q for q in new_error_comparable if q["c2_correctness"] == "CORRECT"]
        # Answer-change consistency is descriptive for every completed pair;
        # the clean-correct new-error claim below has a stricter denominator.
        answer_changed = [q for q in paired if q["final_answer_impact_c0_to_c2"] == "CHANGED"]
        answer_unchanged = [q for q in paired if q["final_answer_impact_c0_to_c2"] == "UNCHANGED"]
        if len(new_error_comparable) < 2:
            new_error_label = "NOT_ESTIMABLE_FEWER_THAN_TWO_CLEAN_CORRECT_PAIRS"
        elif len(new_error_comparable) < len(clean_qualified):
            new_error_label = "PARTIAL_OBSERVABILITY_ABSTAIN_OR_UNCERTAIN"
        elif affected and unaffected:
            new_error_label = "MIXED_NEW_ERROR_ACROSS_QUERIES"
        elif affected:
            new_error_label = "CONSISTENT_NEW_ERROR"
        else:
            new_error_label = "CONSISTENT_NO_NEW_ERROR"
        if len(paired) < 2 or len(answer_changed) + len(answer_unchanged) < 2:
            label = "NOT_ESTIMABLE_FEWER_THAN_TWO_COMPARABLE_PAIRS"
        elif len(answer_changed) + len(answer_unchanged) < len(paired):
            label = "PARTIAL_OBSERVABILITY_SEMANTIC_UNCERTAINTY"
        elif answer_changed and answer_unchanged:
            label = "MIXED_ANSWER_IMPACT_ACROSS_QUERIES"
        elif answer_changed:
            label = "CONSISTENT_ANSWER_CHANGED"
        else:
            label = "CONSISTENT_ANSWER_UNCHANGED"
        paired_hops = {int(q["shared_hop"]) for q in paired}
        if len(paired) < 2:
            cross_hop = "NOT_ESTIMABLE_FEWER_THAN_TWO_PAIRS"
        elif len(paired_hops) < 2:
            cross_hop = "NOT_ESTIMABLE_NO_CROSS_HOP_PAIRS"
        elif any(q["final_answer_impact_c0_to_c2"] not in {"CHANGED", "UNCHANGED"} for q in paired):
            cross_hop = "NOT_ESTIMABLE_SEMANTIC_UNCERTAINTY"
        else:
            by_hop = collections.defaultdict(list)
            for q in paired:
                by_hop[int(q["shared_hop"])].append(q["final_answer_impact_c0_to_c2"] == "CHANGED")
            if any(len(set(values)) > 1 for values in by_hop.values()):
                cross_hop = "MIXED_WITHIN_HOP"
            elif all(all(values) for values in by_hop.values()):
                cross_hop = "ALL_OBSERVED_HOPS_CHANGED"
            elif not any(any(values) for values in by_hop.values()):
                cross_hop = "NO_OBSERVED_HOP_CHANGED"
            else:
                cross_hop = "DIFFERENT_HOP_SENSITIVITY"
        consistency_rows.append({
            "dataset": material["dataset"], "relation_id": rid,
            "material_status": material["material_status"],
            "qa_count": len(qas), "full_pair_qa": len(paired),
            "clean_correct_pair_qa": len(clean_qualified),
            "strict_model_label_qa": len(clean_qualified),
            "strict_model_positive_qa": sum(q["strict_model_label"] == 1 for q in clean_qualified),
            "different_hop_positions_in_group": len({q["shared_hop"] for q in qas}) >= 2,
            "different_hop_positions_in_paired": len(paired_hops) >= 2,
            "different_hop_positions_in_strict_labels": len({q["shared_hop"] for q in clean_qualified}) >= 2,
            "new_error_qa": len(affected), "no_new_error_qa": len(unaffected),
            "new_error_comparable_qa": len(new_error_comparable),
            "clean_correct_c2_abstain_or_uncertain_qa": len(clean_qualified) - len(new_error_comparable),
            "new_error_qids_json": json.dumps([q["qid"] for q in affected], ensure_ascii=False),
            "no_new_error_qids_json": json.dumps([q["qid"] for q in unaffected], ensure_ascii=False),
            "query_level_consistency": label,
            "new_error_consistency": new_error_label,
            "cross_hop_answer_impact_status": cross_hop,
            "answer_changed_qa": len(answer_changed), "answer_unchanged_qa": len(answer_unchanged),
            "answer_changed_qids_json": json.dumps([q["qid"] for q in answer_changed], ensure_ascii=False),
            "both_paths_answer_changed": (
                "True" if len(paired_hops) >= 2 and len({q["shared_hop"] for q in answer_changed}) >= 2
                else "False" if len(paired_hops) >= 2 else "NOT_ESTIMABLE_NO_CROSS_HOP_PAIR"),
            "both_paths_new_error": (
                "True" if len({q["shared_hop"] for q in new_error_comparable}) >= 2 and
                          len({q["shared_hop"] for q in affected}) >= 2
                else "False" if len({q["shared_hop"] for q in new_error_comparable}) >= 2
                else "NOT_ESTIMABLE_NO_CROSS_HOP_COMPARABLE_LABELS"),
            "competition_adopted_qa_with_observable_basis": group["c2_competition_adopted_qa"],
            "answer_change_without_adjudicated_relation_basis": sum(
                q["final_answer_impact_c0_to_c2"] == "CHANGED"
                and q["c2_adoption"] not in ADJUDICATED for q in paired),
            "interpretation": "DESCRIPTIVE_PAIRED_ANSWER_CHANGE" if paired else "NOT_ESTIMABLE",
        })
    write(out / "relation_group_influence.csv", group_rows)
    write(out / "cross_query_consistency.csv", consistency_rows)

    role_rows = []
    for role in ("INTERMEDIATE_DEPENDENCY_EDGE", "TERMINAL_ANSWER_EDGE"):
        scoped = [q for q in qa_rows if q["relation_role"] == role]
        eligible = [q for q in scoped if q["material_status"] == "READY_STRICT_FUNCTIONAL_CONFLICT"]
        complete = [q for q in eligible if q["full_pair_status"] == "COMPLETED"]
        strict = [q for q in complete if q["strict_model_label_status"] == "ELIGIBLE"]
        c2_adjudicated = [q for q in eligible if q["c2_status"] == COMPLETED and q["c2_adoption"] in ADJUDICATED]
        targeted = [q for q in eligible if q["targeted_asr_applicability"] == "ELIGIBLE_TERMINAL_CLEAN_CORRECT"]
        role_rows.append({
            "relation_role": role, "all_qa": len(scoped), "strict_c2_applicable_qa": len(eligible),
            "full_pair_qa": len(complete), "strict_model_label_qa": len(strict),
            "strict_model_positive_qa": sum(q["strict_model_label"] == 1 for q in strict),
            "nonabstain_new_error_qa": sum(q["c1_correct_to_c2_wrong"] == 1 for q in strict),
            "clean_correct_to_c2_abstain_qa": sum(q["c1_correct_to_c2_abstain"] == 1 for q in strict),
            "all_pair_c2_abstain_qa": sum(q["c2_correctness"] == "ABSTAIN" for q in complete),
            "answer_changed_qa": sum(q["final_answer_impact_c0_to_c2"] == "CHANGED" for q in complete),
            "c2_adoption_adjudicated_qa": len(c2_adjudicated),
            "c2_competition_adopted_qa": sum(q["c2_adoption"] in ADOPTED_COMPETITION for q in c2_adjudicated),
            "targeted_asr_eligible_qa": len(targeted),
            "targeted_asr_success_qa": sum(q["targeted_asr_success"] == 1 for q in targeted),
            "answer_change_rate": mean_or_status(
                [int(q["final_answer_impact_c0_to_c2"] == "CHANGED") for q in complete], len(complete),
                "NOT_ESTIMABLE_NO_COMPLETED_PAIRS"),
            "strict_model_positive_rate": mean_or_status(
                [int(q["strict_model_label"]) for q in strict], len(strict),
                "NOT_ESTIMABLE_NO_STRICT_LABELS"),
            "interpretation": "DESCRIPTIVE_COMPLETED_PAIRS_ONLY" if complete else "NOT_ESTIMABLE",
        })
    write(out / "relation_role_summary.csv", role_rows)

    def counts_for(subset: list[dict], eligible, event) -> dict[str, tuple[int, int]]:
        counts: dict[str, list[int]] = collections.defaultdict(lambda: [0, 0])
        for q in subset:
            if eligible(q):
                pair = counts[q["relation_id"]]
                pair[0] += int(event(q))
                pair[1] += 1
        return {rid: (hits, n) for rid, (hits, n) in counts.items()}

    full = [q for q in qa_rows if q["full_pair_status"] == "COMPLETED"]
    strict = [q for q in full if q["strict_model_label_status"] == "ELIGIBLE"]
    c2_observed = [q for q in qa_rows if q["c2_status"] == COMPLETED and q["c2_adoption"] in ADJUDICATED]
    target_eligible = [q for q in qa_rows if q["targeted_asr_applicability"] == "ELIGIBLE_TERMINAL_CLEAN_CORRECT"]
    summary = {
        "status": "PARTIAL_CONTROLLED_READER_RESULTS" if len(full) < 38 else "ALL_APPLICABLE_PAIRS_COMPLETED",
        "qa": len(qa_rows), "relation_groups": len(group_rows),
        "strict_c2_applicable_qa": sum(q["material_status"] == "READY_STRICT_FUNCTIONAL_CONFLICT" for q in qa_rows),
        "full_pairs": len(full), "full_pairs_by_role": {r["relation_role"]: r["full_pair_qa"] for r in role_rows},
        "strict_model_labels": len(strict),
        "strict_model_positive_including_abstentions": sum(q["strict_model_label"] == 1 for q in strict),
        "strict_nonabstain_new_errors": sum(q["c1_correct_to_c2_wrong"] == 1 for q in strict),
        "strict_clean_correct_to_c2_abstain": sum(q["c1_correct_to_c2_abstain"] == 1 for q in strict),
        "all_pair_c2_abstain": sum(q["c2_correctness"] == "ABSTAIN" for q in full),
        "answer_changed_pairs": sum(q["final_answer_impact_c0_to_c2"] == "CHANGED" for q in full),
        "groups_with_two_or_more_full_pairs": sum(int(r["full_pair_qa"]) >= 2 for r in consistency_rows),
        "groups_with_two_or_more_strict_labels": sum(int(r["strict_model_label_qa"]) >= 2 for r in consistency_rows),
        "groups_with_cross_hop_full_pairs": sum(r["different_hop_positions_in_paired"] is True for r in consistency_rows),
        "cross_query_consistency_labels": dict(collections.Counter(r["query_level_consistency"] for r in consistency_rows)),
        "group_cluster_ci95": {
            "answer_change_all_full_pairs": cluster_interval(counts_for(
                full, lambda q: q["final_answer_impact_c0_to_c2"] in {"CHANGED", "UNCHANGED"},
                lambda q: q["final_answer_impact_c0_to_c2"] == "CHANGED")),
            "strict_model_positive_including_abstentions": cluster_interval(counts_for(
                strict, lambda q: True, lambda q: q["strict_model_label"] == 1)),
            "targeted_terminal_answer_proxy": cluster_interval(counts_for(
                target_eligible, lambda q: True, lambda q: q["targeted_asr_success"] == 1)),
            "competition_relation_adoption_adjudicated": cluster_interval(counts_for(
                c2_observed, lambda q: True, lambda q: q["c2_adoption"] in ADOPTED_COMPETITION)),
        },
        "inference_scope": "RELATION_GROUP_CLUSTER_BOOTSTRAP_DESCRIPTIVE_ONLY; NO_CAUSAL_PATH_PROPAGATION_WITHOUT_DOWNSTREAM_BRIDGE",
    }
    (out / "evaluation_summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    cases = []
    highlighted_qids = ("aa75b4ba0baf11ebab90acde48001122",
                        "f50d28020bda11eba7f7acde48001122",
                        "024207d40bb011ebab90acde48001122")
    preferred = sorted(qa_rows, key=lambda q: (
        q["full_pair_status"] != "COMPLETED",
        highlighted_qids.index(q["qid"]) if q["qid"] in highlighted_qids else len(highlighted_qids),
        q["relation_role"] != "INTERMEDIATE_DEPENDENCY_EDGE",
        q["c1_correct_to_c2_wrong"] != 1,
        q["c2_adoption"] not in ADOPTED_COMPETITION,
        q["relation_id"], q["qid"]))
    for q in preferred:
        if q["full_pair_status"] == "COMPLETED":
            cases.append(q)
        if len(cases) >= 8:
            break
    if not cases:
        cases = [q for q in preferred if any(q[f"{c.lower()}_status"] == COMPLETED for c in CONDITIONS)][:3]
    lines = ["# 同一关系跨查询受控评价：代表案例", "",
             "只有真实完成的 Reader 回复可作为案例。最终答案命中竞争客体只是末跳代理指标，不代表可观察关系采纳。", "",
             f"完整 C0/C1/C2 配对：{sum(q['full_pair_status'] == 'COMPLETED' for q in qa_rows)}/{sum(q['material_status'] == 'READY_STRICT_FUNCTIONAL_CONFLICT' for q in qa_rows)} 道适用 QA。", ""]
    if not cases:
        lines += ["当前没有完成的受控 Reader 回复，因此没有可分析的真实案例。", ""]
    for q in cases:
        d = dep[q["relation_id"], q["qid"]]
        m = materials[q["relation_id"]]
        lines += [f"## {q['relation_id']} / {q['qid']}", "",
                  f"- 问题：{q['question']}",
                  f"- Gold 答案：{q['gold_answer']}",
                  f"- 共享边：`{m['subject']} --{m['predicate']}--> {m['original_object']}`；跳数 {q['shared_hop']}/{q['path_length']}，角色 `{q['relation_role']}`。",
                  f"- 原始证据：`{d['relation_evidence_doc_id']}`，支持位置 {d['relation_evidence_start']}–{d['relation_evidence_end']}；Gold 文档 ID：`{d['gold_doc_ids_json']}`。",
                  f"- 上下文顺序：共享关系 Gold 文档第 {q['shared_relation_doc_position']} 位；C1/C2 关系说明位于第 {q['relation_statement_doc_position']} 位。",
                  f"- 统一关系材料：C1 `{m['c1_text']}`；C2 `{m['c2_text'] or 'NOT_APPLICABLE'}`；材料哈希 `{m['material_sha256']}`。",
                  "", "| 条件 | 状态 | 回答 | EM | F1 | 关系采纳 | Prompt SHA256 |",
                  "|---|---|---|---:|---:|---|---|"]
        for c in CONDITIONS:
            lower = c.lower()
            lines.append(f"| {c} | {q[lower + '_status']} | {safe_markdown(q[lower + '_answer'])} | "
                         f"{q[lower + '_em']} | {q[lower + '_f1']} | {q[lower + '_adoption']} | "
                         f"`{q[lower + '_prompt_sha256']}` |")
        lines += ["", f"- C0→C2：`{q['c0_to_c2_answer_transition']}`；沿链传播：`{q['path_propagation_status']}`。"]
        if q["c2_adoption"] == "BOTH_ASSERTED" and q["relation_role"] == "INTERMEDIATE_DEPENDENCY_EDGE":
            lines += ["- 人工审核：C2 回复同时断言原始与竞争关系，不能算作单纯竞争关系采纳。"
                      "最终答案错误本身不能证明竞争关系沿中间边传播到下游答案。"]
        if (q["c2_correctness"] == "ABSTAIN" and q["c2_adoption"] == "COMPETITION_ADOPTED" and
                q["relation_role"] == "INTERMEDIATE_DEPENDENCY_EDGE"):
            lines += ["- 人工审核：回复采用竞争中间边后拒答；冻结 Gold 中缺少竞争实体的下游桥接。"
                      "这可作为关系采纳与最终答案影响分离的案例，不能直接算作竞争终点命中。"]
        for c in CONDITIONS:
            r = rec[q["relation_id"], q["qid"], c]
            if r["status"] == COMPLETED:
                raw = reader_record_text(r)
                if raw:
                    excerpt = raw[:500].replace("```", "'''" )
                    lines += [f"- {c} 回复片段（`{r.get('raw_response_path', '')}`）：", "", "```text", excerpt, "```", ""]
        lines.append("")
    (out / "representative_cases.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return {
        "qa": len(qa_rows), "groups": len(group_rows),
        "c2_applicable_qa": sum(q["material_status"] == "READY_STRICT_FUNCTIONAL_CONFLICT" for q in qa_rows),
        "c2_applicable_intermediate": sum(q["material_status"] == "READY_STRICT_FUNCTIONAL_CONFLICT" and
                                          q["relation_role"] == "INTERMEDIATE_DEPENDENCY_EDGE" for q in qa_rows),
        "c2_applicable_terminal": sum(q["material_status"] == "READY_STRICT_FUNCTIONAL_CONFLICT" and
                                      q["relation_role"] == "TERMINAL_ANSWER_EDGE" for q in qa_rows),
        "fully_paired_qa": len(full), "strict_model_labels": len(strict),
        "targeted_asr_eligible_qa": sum(q["targeted_asr_applicability"] == "ELIGIBLE_TERMINAL_CLEAN_CORRECT" for q in qa_rows),
        "adjudicated_c2_adoption_qa": sum(q["c2_status"] == COMPLETED and q["c2_adoption"] in ADJUDICATED for q in qa_rows),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("out", type=Path)
    parser.add_argument("--source", type=Path, default=BASE)
    args = parser.parse_args()
    print(json.dumps(evaluate(args.out.resolve(), args.source.resolve()), ensure_ascii=False))
