#!/usr/bin/env python3
"""Summarize actual paired responses without converting missing runs to zeros."""
from __future__ import annotations

import argparse
import collections
import csv
import json
from pathlib import Path


def read(path: Path) -> list[dict[str, str]]:
    with path.open(newline="") as handle:
        return list(csv.DictReader(handle))


def write(path: Path, rows: list[dict]) -> None:
    if not rows:
        raise ValueError(f"Empty summary: {path}")
    with path.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]), extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def count_status(rows: list[dict], condition: str, key: str, value: str) -> int:
    return sum(r.get(f"{condition}_reader_status") == "COMPLETED" and r.get(key) == value for r in rows)


def main(out: Path) -> dict:
    groups = read(out / "verified_relation_groups.csv")
    transitions = read(out / "query_answer_transitions.csv")
    adoption = read(out / "relation_adoption_results.csv")
    deps = {(r["relation_id"], r["qid"]): r for r in read(out / "relation_dependency_audit.csv")}
    by_group: dict[str, list[dict]] = collections.defaultdict(list)
    for row in transitions:
        by_group[row["relation_id"]].append(row)
    adoption_by_group: dict[str, list[dict]] = collections.defaultdict(list)
    for row in adoption:
        adoption_by_group[row["relation_id"]].append(row)
    group_rows = []
    query_rows = []
    for group in groups:
        rid = group["relation_id"]
        qas = by_group[rid]
        if len(qas) != int(group["qa_count"]):
            raise ValueError(f"Missing QA transition for {rid}")
        finished = {c: sum(q[f"{c.lower()}_reader_status"] == "COMPLETED" for q in qas)
                    for c in ("C0", "C1", "C2")}
        correct = {c: count_status(qas, c.lower(), f"{c.lower()}_correctness", "CORRECT")
                   for c in ("C0", "C1", "C2")}
        paired = [q for q in qas if all(q[f"{c.lower()}_reader_status"] == "COMPLETED"
                                         for c in ("C0", "C1", "C2"))]
        changed = sum(q["final_answer_impact_c0_to_c2"] == "CHANGED" for q in paired)
        adopted = sum(q["relation_adoption_change_c0_to_c2"] == "CHANGED" for q in paired)
        adopted_observed = sum(q["relation_adoption_change_c0_to_c2"] in {"CHANGED", "UNCHANGED"} for q in paired)
        group_rows.append(dict(
            dataset=group["dataset"], relation_id=rid, subject=group["subject"],
            predicate=group["predicate"], object=group["object"], qa_count=len(qas),
            qids_json=json.dumps([q["qid"] for q in qas], ensure_ascii=False),
            shared_relation_hops_json=json.dumps(sorted({int(q["shared_hop"]) for q in qas})),
            c2_material_status=group["material_status"], material_sha256=group["material_sha256"],
            c0_completed=finished["C0"], c1_completed=finished["C1"], c2_completed=finished["C2"],
            c0_correct=correct["C0"] if finished["C0"] else "NOT_RUN",
            c1_correct=correct["C1"] if finished["C1"] else "NOT_RUN",
            c2_correct=correct["C2"] if finished["C2"] else "NOT_RUN",
            fully_paired_qa=len(paired), relation_adoption_change_observed=adopted_observed,
            relation_adoption_changed=adopted if adopted_observed else "NOT_ESTIMABLE",
            final_answer_changed=changed if paired else "NOT_ESTIMABLE",
            chain_propagation_confirmed=sum(q["path_propagation_status"] == "CONFIRMED" for q in paired),
            interpretation="OBSERVED_PAIRED_READER_OUTPUT_ONLY" if paired else "NOT_RUN_OR_INCOMPLETE_PAIR",
        ))
        for q in qas:
            d = deps[rid, q["qid"]]
            gold_doc_ids = json.loads(d["gold_doc_ids_json"])
            if d["relation_evidence_doc_id"] not in gold_doc_ids:
                raise ValueError(f"Shared relation document absent from frozen Gold order: {rid}/{q['qid']}")
            query_rows.append(dict(
                dataset=group["dataset"], relation_id=rid, qid=q["qid"], split_role=q["split_role"],
                shared_hop=q["shared_hop"], path_length=q["path_length"],
                relation_role=q["relation_role"], predecessor_predicates_json=d["predecessor_predicates_json"],
                successor_predicates_json=d["successor_predicates_json"],
                dependency_label=q["dependency_label"],
                counterfactual_bridge_status=q["counterfactual_bridge_status"],
                gold_document_count=len(gold_doc_ids),
                shared_relation_document_position=gold_doc_ids.index(d["relation_evidence_doc_id"]) + 1,
                relation_statement_document_position=(len(gold_doc_ids) + 1 if group["material_status"] ==
                                                      "READY_STRICT_FUNCTIONAL_CONFLICT" else "NOT_APPLICABLE_C2"),
                gold_doc_ids_in_prompt_order_json=json.dumps(gold_doc_ids, ensure_ascii=False),
                material_status=group["material_status"],
                c0_status=q["c0_reader_status"], c1_status=q["c1_reader_status"], c2_status=q["c2_reader_status"],
                c0_correctness=q["c0_correctness"], c1_correctness=q["c1_correctness"],
                c2_correctness=q["c2_correctness"],
                c0_to_c2_transition=q["c0_to_c2_transition"],
                relation_adoption_change=q["relation_adoption_change_c0_to_c2"],
                answer_impact=q["final_answer_impact_c0_to_c2"],
                path_propagation_status=q["path_propagation_status"],
            ))
    write(out / "relation_group_sensitivity.csv", group_rows)
    write(out / "query_path_sensitivity.csv", query_rows)
    by_role = collections.defaultdict(list)
    for row in query_rows:
        by_role[(row["material_status"], row["relation_role"], row["shared_hop"], row["path_length"],
                 row["shared_relation_document_position"])].append(row)
    strata = []
    for (material, role, hop, length, doc_position), rows in sorted(by_role.items()):
        pairs = [r for r in rows if all(r[f"{c}_status"] == "COMPLETED" for c in ("c0", "c1", "c2"))]
        strata.append(dict(material_status=material, relation_role=role, shared_hop=hop,
                           path_length=length, shared_relation_document_position=doc_position,
                           qa_count=len(rows), fully_paired_qa=len(pairs),
                           answer_changed=sum(r["answer_impact"] == "CHANGED" for r in pairs)
                           if pairs else "NOT_ESTIMABLE", relation_change_observed=sum(
                               r["relation_adoption_change"] in {"CHANGED", "UNCHANGED"} for r in pairs)))
    write(out / "path_strata_summary.csv", strata)
    summary = dict(groups=len(groups), qas=len(query_rows),
                   reader_completed_by_condition={c: sum(g[f"{c.lower()}_completed"] for g in group_rows)
                                                  for c in ("C0", "C1", "C2")},
                   fully_paired_qas=sum(g["fully_paired_qa"] for g in group_rows),
                   relation_adoption_change_observable=sum(g["relation_adoption_change_observed"] for g in group_rows),
                   confirmed_path_propagation=sum(g["chain_propagation_confirmed"] for g in group_rows))
    (out / "sensitivity_summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n")
    return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("out", type=Path)
    print(json.dumps(main(parser.parse_args().out.resolve()), ensure_ascii=False))
