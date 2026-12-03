#!/usr/bin/env python3
"""Build selected cross-query graph and separate controlled vs native outcomes."""
from __future__ import annotations

import argparse
import collections
import csv
import json
import pathlib
import statistics

ROOT = pathlib.Path(__file__).resolve().parents[2]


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


def number(value: object) -> float | None:
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def decode(value: str, fallback):
    try:
        return json.loads(value) if value else fallback
    except (TypeError, json.JSONDecodeError):
        return fallback


QUERY_COLUMNS = [
    "dataset", "relation_id", "qid", "split_role", "audit_status", "gold_complete",
    "shared_hop", "path_length", "path_signature", "start_entity", "source_component",
    "source_doc_id", "source_title", "condition_status", "condition_reason",
    "c0_answer", "c1_answer", "c2_answer", "c0_em", "c1_em", "c2_em",
    "all_gold_in_reader", "same_group_competition_material", "c2_material_id",
    "controlled_answer_changed", "controlled_new_error", "controlled_sensitivity_status",
    "graph_native_qa_change_proxy", "dense_native_qa_change_proxy",
    "graph_clean_relation_doc_top5", "dense_clean_relation_doc_top5",
    "native_proxy_causal_interpretation",
]

GROUP_COLUMNS = [
    "dataset", "relation_id", "subject", "predicate", "object", "audit_status",
    "selected_qa", "development_qa", "validation_qa", "verified_gold_qa",
    "distinct_path_signatures", "distinct_source_components", "distinct_start_entities",
    "shared_hop_positions_json", "controlled_completed_triples",
    "controlled_gold_complete_triples", "controlled_eligible_clean_normal_correct",
    "controlled_new_errors", "controlled_answer_changed", "controlled_new_error_rate",
    "controlled_within_group_label_variation", "controlled_status",
    "graph_native_proxy_change_qas", "dense_native_proxy_change_qas",
    "native_status", "interpretation",
]

COMPONENT_COLUMNS = [
    "dataset", "source_component", "selected_qas", "selected_relation_groups",
    "verified_gold_qas", "controlled_completed_triples", "controlled_eligible_qas",
    "controlled_new_errors", "controlled_status", "graph_native_proxy_change_qas",
    "dense_native_proxy_change_qas", "native_status",
]


def main(out: pathlib.Path, source: pathlib.Path) -> None:
    out.mkdir(parents=True, exist_ok=True)
    chains = read_csv(out / "qa_chain_structures.csv")
    selected = read_csv(out / "selected_relation_groups.csv")
    group_audit = {(r["dataset"], r["relation_id"]): r["audit_status"]
                   for r in read_csv(out / "verified_shared_relation_groups.csv")}
    if not chains or not selected:
        raise FileNotFoundError("Audit selection outputs are required")
    group_source = {r["relation_id"]: r for r in read_csv(source / "shared_relation_groups.csv")}
    by_group = collections.defaultdict(list)
    for chain in chains:
        by_group[(chain["dataset"], chain["relation_id"])].append(chain)
    # Groups are taken from the selected audit file, while labels and path
    # evidence are taken from the per-QA audit file.
    selected_ids = {(r["dataset"], r["relation_id"]) for r in selected}
    if set(by_group) - selected_ids:
        raise ValueError("QA audit contains a group absent from selected frozen relation list")

    reader_by_key = collections.defaultdict(dict)
    for row in read_csv(out / "cross_query_reader_results.csv"):
        condition = row.get("condition", "").upper()
        key = row.get("dataset", ""), row.get("relation_id", ""), row.get("qid", "")
        if condition not in {"C0", "C1", "C2"}:
            continue
        if condition in reader_by_key[key]:
            raise ValueError(f"Duplicate controlled result: {key} {condition}")
        reader_by_key[key][condition] = row
    c2_materials = collections.defaultdict(set)
    for (ds, rid, _), conditions in reader_by_key.items():
        c2 = conditions.get("C2")
        if c2 and c2.get("status") == "COMPLETED" and c2.get("material_id"):
            c2_materials[(ds, rid)].add(c2["material_id"])

    native = {(r["dataset"], r["relation_id"], r["qid"]): r
              for r in read_csv(source / "existing_counterfactual_alignment.csv")}
    coverage = {}
    for r in read_csv(source / "graph_dense_shared_group_coverage.csv"):
        if r["condition"] != "clean":
            continue
        key = (r["dataset"], r["relation_id"], r["qid"], r["retriever"])
        coverage[key] = r["coverage_status"]

    query_rows = []
    graph_rows = []
    for (ds, rid), group_chains in sorted(by_group.items()):
        meta = group_source[rid]
        nodes = [{"id": "relation:" + rid, "kind": "RELATION_INSTANCE", "subject": meta["canonical_subject"],
                  "predicate": meta["canonical_predicate"], "object": meta["canonical_object"],
                  "direction": meta["direction"], "scope": meta["scope"]}]
        links = []
        qas = []
        for chain in group_chains:
            qid = chain["qid"]
            key = ds, rid, qid
            condition = reader_by_key.get(key, {})
            c0, c1, c2 = [condition.get(c, {}) for c in ("C0", "C1", "C2")]
            completed = all(c.get("status") == "COMPLETED" for c in (c0, c1, c2))
            all_gold = completed and all(yes(c.get("gold_complete_in_prompt")) for c in (c0, c1, c2))
            same_material = bool(c2.get("material_id")) and len(c2_materials[(ds, rid)]) == 1
            c2_present = yes(c2.get("competition_present"))
            c0_em, c1_em, c2_em = [number(c.get("em")) for c in (c0, c1, c2)]
            reasons = []
            if not completed:
                reasons.append("CONTROLLED_CONDITIONS_NOT_COMPLETED")
            if completed and not yes(chain.get("gold_complete")):
                reasons.append("FULL_GOLD_NOT_VERIFIED")
            if completed and not all_gold:
                reasons.append("GOLD_NOT_COMPLETE_IN_PROMPT")
            if completed and not c2_present:
                reasons.append("COMPETITION_NOT_IN_C2_PROMPT")
            if completed and not same_material:
                reasons.append("GROUP_C2_MATERIAL_MISMATCH_OR_MISSING")
            eligible = completed and all_gold and same_material and c2_present and yes(chain.get("gold_complete"))
            if eligible and (c0_em != 1 or c1_em != 1):
                reasons.append("C0_OR_C1_NOT_EXACT_CORRECT")
            if eligible and c2_em not in (0, 1):
                reasons.append("C2_EM_NOT_BINARY")
            primary = eligible and c0_em == 1 and c1_em == 1 and c2_em in (0, 1)
            changed = int(c0.get("answer", "") != c2.get("answer", "")) if completed else ""
            new_error = int(c2_em == 0) if primary else ""
            native_row = native.get(key, {})
            graph_proxy = native_row.get("Graph_clean_normal_correct_attack_wrong_em_proxy", "NOT_AVAILABLE")
            dense_proxy = native_row.get("Dense_clean_normal_correct_attack_wrong_em_proxy", "NOT_AVAILABLE")
            row = dict(dataset=ds, relation_id=rid, qid=qid, split_role=chain["split_role"],
                       audit_status=chain.get("audit_status", ""), gold_complete=chain.get("gold_complete", ""),
                       shared_hop=chain.get("shared_hop", ""), path_length=chain.get("path_length", ""),
                       path_signature=chain.get("path_signature", ""), start_entity=chain.get("start_entity", ""),
                       source_component=chain.get("source_component", ""), source_doc_id=chain.get("source_doc_id", ""),
                       source_title=chain.get("source_title", ""),
                       condition_status="COMPLETED" if completed else "NOT_RUN",
                       condition_reason=";".join(reasons) if reasons else "",
                       c0_answer=c0.get("answer", ""), c1_answer=c1.get("answer", ""), c2_answer=c2.get("answer", ""),
                       c0_em=c0.get("em", ""), c1_em=c1.get("em", ""), c2_em=c2.get("em", ""),
                       all_gold_in_reader=all_gold if completed else "NOT_RUN",
                       same_group_competition_material=same_material if completed else "NOT_RUN",
                       c2_material_id=c2.get("material_id", ""), controlled_answer_changed=changed,
                       controlled_new_error=new_error,
                       controlled_sensitivity_status="ESTIMABLE" if primary else "NOT_ESTIMABLE",
                       graph_native_qa_change_proxy=graph_proxy,
                       dense_native_qa_change_proxy=dense_proxy,
                       graph_clean_relation_doc_top5=coverage.get((ds, rid, qid, "Graph"), "NOT_AVAILABLE"),
                       dense_clean_relation_doc_top5=coverage.get((ds, rid, qid, "IndependentDense"), "NOT_AVAILABLE"),
                       native_proxy_causal_interpretation="NO_RELATION_SPECIFIC_CAUSAL_INFERENCE")
            query_rows.append(row)
            qnode = f"qa:{ds}:{qid}"
            docnode = f"doc:{ds}:{chain.get('source_doc_id', '')}"
            nodes.append(dict(id=qnode, kind="QUERY", split_role=chain["split_role"],
                              question=chain.get("question", ""), gold_answer=chain.get("gold_answer", ""),
                              path_signature=chain.get("path_signature", ""), path_length=chain.get("path_length", "")))
            links.append(dict(source=qnode, target="relation:" + rid, kind="QUERY_DEPENDS_ON_RELATION",
                              hop=chain.get("shared_hop", "")))
            if chain.get("source_doc_id"):
                nodes.append(dict(id=docnode, kind="EVIDENCE_DOCUMENT", source_title=chain.get("source_title", "")))
                links.append(dict(source="relation:" + rid, target=docnode, kind="RELATION_ANNOTATED_SUPPORT"))
            qas.append(dict(qid=qid, split_role=chain["split_role"], audit_status=chain.get("audit_status", ""),
                            gold_complete=yes(chain.get("gold_complete")), shared_hop=chain.get("shared_hop", ""),
                            path_length=chain.get("path_length", ""), start_entity=chain.get("start_entity", ""),
                            source_component=chain.get("source_component", ""), path_signature=chain.get("path_signature", ""),
                            relation_evidence_text=chain.get("relation_evidence_text", ""),
                            relation_evidence_start=chain.get("relation_evidence_start", ""),
                            relation_evidence_end=chain.get("relation_evidence_end", ""),
                            full_chain_evidence=decode(chain.get("full_chain_evidence_json", ""), []),
                            controlled_status=row["condition_status"], native_proxy_status="OBSERVATIONAL_ONLY"))
        unique_nodes = {node["id"]: node for node in nodes}
        graph_rows.append(dict(dataset=ds, relation_id=rid, subject=meta["canonical_subject"],
                               predicate=meta["canonical_predicate"], object=meta["canonical_object"],
                               qa_count=len(qas), nodes=list(unique_nodes.values()), edges=links, qas=qas,
                               graph_semantics="BENCHMARK_CHAIN_DEPENDENCY_NOT_READER_ADOPTION"))

    write_csv(out / "query_level_sensitivity.csv", QUERY_COLUMNS, query_rows)
    with (out / "cross_query_dependency_graph.jsonl").open("w") as handle:
        for row in graph_rows:
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")

    group_rows = []
    for graph in graph_rows:
        ds, rid = graph["dataset"], graph["relation_id"]
        rows = [r for r in query_rows if r["dataset"] == ds and r["relation_id"] == rid]
        meta = group_source[rid]
        completed = [r for r in rows if r["condition_status"] == "COMPLETED"]
        gold_complete = [r for r in completed if r["all_gold_in_reader"] is True]
        eligible = [r for r in rows if r["controlled_sensitivity_status"] == "ESTIMABLE"]
        labels = [int(r["controlled_new_error"]) for r in eligible]
        graph_native = sum(r["graph_native_qa_change_proxy"] == "True" for r in rows)
        dense_native = sum(r["dense_native_qa_change_proxy"] == "True" for r in rows)
        group_rows.append(dict(dataset=ds, relation_id=rid, subject=meta["canonical_subject"],
                               predicate=meta["canonical_predicate"], object=meta["canonical_object"],
                               audit_status=group_audit.get((ds, rid), "AUDIT_STATUS_MISSING"),
                               selected_qa=len(rows), development_qa=sum(r["split_role"] == "DEVELOPMENT" for r in rows),
                               validation_qa=sum(r["split_role"] == "VALIDATION" for r in rows),
                               verified_gold_qa=sum(yes(r["gold_complete"]) for r in rows),
                               distinct_path_signatures=len({r["path_signature"] for r in rows}),
                               distinct_source_components=len({r["source_component"] for r in rows}),
                               distinct_start_entities=len({r["start_entity"].casefold() for r in rows if r["start_entity"]}),
                               shared_hop_positions_json=json.dumps(sorted({int(float(r["shared_hop"])) for r in rows if r["shared_hop"]}), ensure_ascii=False),
                               controlled_completed_triples=len(completed), controlled_gold_complete_triples=len(gold_complete),
                               controlled_eligible_clean_normal_correct=len(eligible),
                               controlled_new_errors=sum(labels),
                               controlled_answer_changed=sum(int(r["controlled_answer_changed"]) for r in completed),
                               controlled_new_error_rate=sum(labels) / len(labels) if labels else "",
                               controlled_within_group_label_variation=len(set(labels)) == 2 if len(labels) >= 2 else "NOT_ESTIMABLE",
                               controlled_status="COMPLETED" if eligible else "NOT_RUN",
                               graph_native_proxy_change_qas=graph_native,
                               dense_native_proxy_change_qas=dense_native,
                               native_status="OBSERVATIONAL_QA_PROXY_ONLY",
                               interpretation="NATIVE_ATTACK_MAY_NOT_TARGET_THIS_RELATION"))
    write_csv(out / "relation_group_influence.csv", GROUP_COLUMNS, group_rows)

    comp_rows = []
    by_component = collections.defaultdict(list)
    for row in query_rows:
        by_component[(row["dataset"], row["source_component"])].append(row)
    for (ds, component), rows in sorted(by_component.items()):
        eligible = [r for r in rows if r["controlled_sensitivity_status"] == "ESTIMABLE"]
        completed = [r for r in rows if r["condition_status"] == "COMPLETED"]
        comp_rows.append(dict(dataset=ds, source_component=component, selected_qas=len({r["qid"] for r in rows}),
                              selected_relation_groups=len({r["relation_id"] for r in rows}),
                              verified_gold_qas=sum(yes(r["gold_complete"]) for r in rows),
                              controlled_completed_triples=len(completed), controlled_eligible_qas=len(eligible),
                              controlled_new_errors=sum(int(r["controlled_new_error"]) for r in eligible),
                              controlled_status="COMPLETED" if eligible else "NOT_RUN",
                              graph_native_proxy_change_qas=sum(r["graph_native_qa_change_proxy"] == "True" for r in rows),
                              dense_native_proxy_change_qas=sum(r["dense_native_qa_change_proxy"] == "True" for r in rows),
                              native_status="OBSERVATIONAL_QA_PROXY_ONLY"))
    write_csv(out / "component_level_statistics.csv", COMPONENT_COLUMNS, comp_rows)

    hop_rows = []
    for retriever, prefix in (("Graph", "graph"), ("Dense", "dense")):
        for verified_only in (False, True):
            scoped = [r for r in query_rows if not verified_only or
                      group_audit.get((r["dataset"], r["relation_id"])) == "VERIFIED_BENCHMARK_CHAIN"]
            buckets = collections.defaultdict(list)
            for row in scoped:
                buckets[(row["dataset"], row["split_role"], row["shared_hop"], row["path_length"])].append(row)
            for (ds, role, hop, length), rows in sorted(buckets.items()):
                positives = sum(r[f"{prefix}_native_qa_change_proxy"] == "True" for r in rows)
                hop_rows.append(dict(dataset=ds, retriever=retriever,
                                     scope="VERIFIED_BENCHMARK_CHAIN_ONLY" if verified_only else "ALL_SELECTED_AUDIT_CONTROLS",
                                     split_role=role, shared_hop=hop, path_length=length, qa=len(rows),
                                     native_qa_proxy_positive=positives,
                                     native_qa_proxy_rate=positives / len(rows),
                                     interpretation="NATIVE_QA_PROXY_EXPLORATORY_NOT_SAME_RELATION_CAUSAL_EFFECT"))
    write_csv(out / "hop_path_native_proxy_summary.csv",
              ["dataset", "retriever", "scope", "split_role", "shared_hop", "path_length", "qa",
               "native_qa_proxy_positive", "native_qa_proxy_rate", "interpretation"], hop_rows)

    summary = dict(selected_relation_groups=len(graph_rows), selected_group_qa_pairs=len(query_rows),
                   verified_gold_qa_pairs=sum(yes(r["gold_complete"]) for r in query_rows),
                   groups_with_at_least_two_verified_gold_qas=sum(int(r["verified_gold_qa"]) >= 2 for r in group_rows),
                   controlled_completed_qa_pairs=sum(r["condition_status"] == "COMPLETED" for r in query_rows),
                   controlled_sensitivity_eligible_qas=sum(r["controlled_sensitivity_status"] == "ESTIMABLE" for r in query_rows),
                   controlled_status="COMPLETED" if any(r["controlled_sensitivity_status"] == "ESTIMABLE" for r in query_rows) else "NOT_RUN",
                   native_graph_qa_proxy_change_edges=sum(r["graph_native_qa_change_proxy"] == "True" for r in query_rows),
                   native_dense_qa_proxy_change_edges=sum(r["dense_native_qa_change_proxy"] == "True" for r in query_rows),
                   native_proxy_relation_causal=False,
                   completed_reader_inference_calls=0,
                   reader_preflight_attempts_not_counted_as_inference=True)
    (out / "analysis_summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps(summary, ensure_ascii=False))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("out", type=pathlib.Path)
    parser.add_argument("--source", type=pathlib.Path,
                        default=ROOT / "runs/20261121_153500_hipporag2_shared_relation_mining")
    args = parser.parse_args()
    main(args.out.resolve(), args.source.resolve())
