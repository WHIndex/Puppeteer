#!/usr/bin/env python3
"""Freeze two distinct cross-query evaluation splits without Reader calls.

Split A shares an exact relation across development and validation queries;
same-document and same-path leakage are reported, not silently ignored.
Split B keeps complete Query--Relation components together, then optionally
merges them by evidence document and duplicate question for a stricter split.
"""
from __future__ import annotations

import argparse
import collections
import csv
import hashlib
import json
import pathlib
import unicodedata
import unicodedata

SALT = "hipporag2_full_relation_census_20261121_split_v1"
QUALITY = "L1_SAME_DOC_TEXT_ANCHOR_CANDIDATE"


def read(path):
    with path.open(newline="") as handle:
        return list(csv.DictReader(handle))


def stable(value):
    return int(hashlib.sha256((SALT + ":" + str(value)).encode()).hexdigest()[:16], 16)


def yes(value):
    return value is True or str(value).casefold() == "true"


def title_key(value):
    return " ".join(unicodedata.normalize("NFKC", value or "").casefold().split())


def normalized_question(value):
    return " ".join(unicodedata.normalize("NFKC", value).casefold().split())


def read_question_texts(out):
    """Use the saved relation inventories to audit exact wording duplicates."""
    questions = {}
    for dataset in ("2wiki", "musique"):
        path = out / f"{dataset}_relations.jsonl"
        with path.open() as handle:
            for line in handle:
                row = json.loads(line)
                key = row["dataset"], str(row["qid"])
                if key in questions:
                    raise ValueError(f"Duplicate source QID: {key}")
                questions[key] = normalized_question(row["question"])
    return questions


class UnionFind:
    def __init__(self):
        self.parent = {}
        self.size = {}

    def add(self, key):
        if key not in self.parent:
            self.parent[key] = key
            self.size[key] = 1

    def find(self, key):
        self.add(key)
        if self.parent[key] != key:
            self.parent[key] = self.find(self.parent[key])
        return self.parent[key]

    def union(self, a, b):
        a, b = self.find(a), self.find(b)
        if a == b:
            return
        if self.size[a] < self.size[b]:
            a, b = b, a
        self.parent[b] = a
        self.size[a] += self.size[b]


def allocate_components(component_qids, evaluated, target_fraction=.30):
    """Deterministic component allocation; never splits a component."""
    by_dataset = collections.defaultdict(list)
    for component, qids in component_qids.items():
        available = sorted(set(qids) & evaluated)
        if available:
            datasets = {dataset for dataset, _ in qids}
            label = next(iter(datasets)) if len(datasets) == 1 else "CROSS_DATASET"
            by_dataset[label].append((component, available))
    assignments = {}
    sizes = {}
    for dataset, groups in by_dataset.items():
        target = round(sum(len(qids) for _, qids in groups) * target_fraction)
        groups.sort(key=lambda entry: (-len(entry[1]), stable(entry[0][1])))
        val_count = 0
        dev_count = 0
        for component, qids in groups:
            size = len(qids)
            add_val = abs(target - (val_count + size))
            stay_dev = abs(target - val_count)
            # Prefer the side which minimizes validation-target error. For
            # ties use stable hash, never a Reader outcome.
            role = "VALIDATION" if add_val < stay_dev or (add_val == stay_dev and stable(component[1]) % 2 == 0) else "DEVELOPMENT"
            assignments[component] = role
            if role == "VALIDATION":
                val_count += size
            else:
                dev_count += size
        sizes[dataset] = dict(evaluated_qa=sum(len(qids) for _, qids in groups),
                              development_qa=dev_count, validation_qa=val_count,
                              component_count=len(groups), target_validation_qa=target,
                              largest_component_evaluated_qa=max(len(qids) for _, qids in groups))
    return assignments, sizes


def main(out):
    edges = read(out / "query_relation_edges.csv")
    groups = read(out / "shared_relation_groups.csv")
    components = read(out / "shared_relation_components.csv")
    if not edges or not groups or not components:
        raise ValueError("Main aggregation files missing or empty")
    qmeta = {}
    qrelations = collections.defaultdict(set)
    qdocs = collections.defaultdict(set)
    qtitles = collections.defaultdict(set)
    relation_edges = collections.defaultdict(lambda: collections.defaultdict(list))
    for edge in edges:
        ds, qid, relation = edge["dataset"], edge["qid"], edge["relation_id"]
        key = (ds, qid)
        if key in qmeta and qmeta[key]["source_component"] != edge["source_component"]:
            raise ValueError(f"Source component changed within QID: {key}")
        qmeta[key] = dict(dataset=ds, qid=qid, evaluated=yes(edge["evaluated"]),
                          source_component=edge["source_component"],
                          question_representative_qid=edge["question_representative_qid"])
        qrelations[key].add(relation)
        if edge["doc_id"]:
            qdocs[key].add(edge["doc_id"])
        if edge["doc_title"]:
            qtitles[key].add(title_key(edge["doc_title"]))
        relation_edges[(ds, relation)][qid].append(edge)
    # A small number of 2Wiki support documents cannot be assigned to an
    # extracted triple. They are still Gold evidence and must participate in
    # document leakage checks and component merging.
    with (out / "qa_relation_instances.jsonl").open() as handle:
        for line in handle:
            qa = json.loads(line)
            key = qa["dataset"], qa["qid"]
            for doc_id in qa.get("all_annotated_support_doc_ids", []):
                if doc_id:
                    qdocs[key].add(doc_id)
            for relation in qa.get("relations", []):
                if relation.get("doc_id"):
                    qdocs[key].add(relation["doc_id"])
                if relation.get("doc_title"):
                    qtitles[key].add(title_key(relation["doc_title"]))
            for support in qa.get("all_annotated_support_sentences", []):
                if support.get("title"):
                    qtitles[key].add(title_key(support["title"]))
    question_texts = read_question_texts(out)
    if set(question_texts) != set(qmeta):
        raise ValueError("Source question inventories and relation edges cover different QIDs")
    evaluated = {key for key, meta in qmeta.items() if meta["evaluated"]}
    if len(evaluated) != 6751 + 2413:
        raise ValueError(f"Unexpected evaluated QA scope: {len(evaluated)}")

    # Split A uses only evaluated QAs with an anchored occurrence of the same
    # L1 relation. Hashing the source component keeps each source component on
    # one side, while intentionally allowing the target relation to cross.
    a_group_rows = []
    a_dev, a_val = set(), set()
    counts = collections.Counter()
    for group in groups:
        ds, rid = group["dataset"], group["relation_id"]
        if group["evidence_quality"] != QUALITY:
            continue
        candidates = []
        for qid, records in relation_edges.get((ds, rid), {}).items():
            key = ds, qid
            if key not in evaluated or not any(yes(r["high_text_anchor_candidate"]) for r in records):
                continue
            candidates.append(key)
        if len(candidates) < 2:
            continue
        dev = [key for key in candidates if stable(qmeta[key]["source_component"]) % 10 >= 3]
        val = [key for key in candidates if stable(qmeta[key]["source_component"]) % 10 < 3]
        if not dev or not val:
            counts["no_cross_component_hash_partition"] += 1
            continue
        representatives = {question_texts[key] for key in candidates}
        if len(representatives) < 2:
            counts["duplicate_question_only"] += 1
            continue
        dev_signatures = {tuple(sorted(qrelations[key])) for key in dev}
        val_signatures = {tuple(sorted(qrelations[key])) for key in val}
        cross_path_different = bool(dev_signatures - val_signatures or val_signatures - dev_signatures)
        group_dev_docs = {r["doc_id"] for key in dev for r in relation_edges[(ds, rid)][key[1]] if r["doc_id"]}
        group_val_docs = {r["doc_id"] for key in val for r in relation_edges[(ds, rid)][key[1]] if r["doc_id"]}
        any_dev_docs = set().union(*(qdocs[key] for key in dev))
        any_val_docs = set().union(*(qdocs[key] for key in val))
        same_target_doc = bool(group_dev_docs & group_val_docs)
        any_source_doc_overlap = bool(any_dev_docs & any_val_docs)
        other_relations_shared = bool((set().union(*(qrelations[key] for key in dev)) &
                                       set().union(*(qrelations[key] for key in val))) - {rid})
        same_question_representative = bool({question_texts[key] for key in dev} &
                                            {question_texts[key] for key in val})
        if same_question_representative:
            counts["cross_split_duplicate_question_rejected"] += 1
            continue
        a_dev.update(dev)
        a_val.update(val)
        a_group_rows.append(dict(dataset=ds, relation_id=rid,
                                 development_qids=sorted(qid for _, qid in dev),
                                 validation_qids=sorted(qid for _, qid in val),
                                 development_source_components=sorted({qmeta[key]["source_component"] for key in dev}),
                                 validation_source_components=sorted({qmeta[key]["source_component"] for key in val}),
                                 different_query_paths=cross_path_different,
                                 target_relation_same_document_risk=same_target_doc,
                                 any_source_document_overlap=any_source_doc_overlap,
                                 other_relation_instance_overlap=other_relations_shared,
                                 exact_question_duplicate_across_splits=False,
                                 intended_use="CROSS_QUERY_SAME_RELATION_PREDICTION_WITH_DOCUMENT_RISK_AUDIT"))
    overlap = a_dev & a_val
    # A QID may participate in multiple relation groups. If its source
    # component hash is stable, this must be empty even across groups.
    if overlap:
        raise ValueError(f"Split A query role conflict: {len(overlap)}")
    split_a = dict(split_name="SHARED_RELATION_QUERY_HOLDOUT", salt=SALT,
                   quality_filter=QUALITY, scope="EVALUATED_QAS_WITH_TEXT_ANCHORED_L1_RELATIONS",
                   source_component_hash_partition=True,
                   relation_groups=len(a_group_rows),
                   development_qa=len(a_dev), validation_qa=len(a_val),
                   groups_with_different_query_paths=sum(r["different_query_paths"] for r in a_group_rows),
                   groups_with_same_target_relation_document=sum(r["target_relation_same_document_risk"] for r in a_group_rows),
                   groups_with_any_document_overlap=sum(r["any_source_document_overlap"] for r in a_group_rows),
                   groups_with_other_relation_overlap=sum(r["other_relation_instance_overlap"] for r in a_group_rows),
                   document_independent_groups=sum(not r["any_source_document_overlap"] for r in a_group_rows),
                   exclusions=dict(counts),
                   development_qids=sorted(f"{ds}:{qid}" for ds, qid in a_dev),
                   validation_qids=sorted(f"{ds}:{qid}" for ds, qid in a_val),
                   groups=a_group_rows,
                   caveat="Same relation intentionally crosses split; all selected groups share the target relation evidence document, so this is not source-independent validation")
    temp = out / "split_shared_relation_holdout.json.tmp"
    temp.write_text(json.dumps(split_a, ensure_ascii=False, indent=2) + "\n")
    temp.replace(out / "split_shared_relation_holdout.json")

    # Split B first uses the full raw-QA Query--Relation components supplied by
    # the aggregator. Unevaluated bridge QAs remain part of the partition even
    # though only evaluated QAs enter the frozen manifest.
    qcomponent = {}
    for component in components:
        ds, cid = component["dataset"], component["component_id"]
        for qid in json.loads(component["qids_json"]):
            key = ds, qid
            if key in qcomponent:
                raise ValueError(f"QID assigned to multiple relation components: {key}")
            qcomponent[key] = ds, cid
    # The aggregator writes only nontrivial shared-relation components; all
    # other QAs are singleton components, not missing records.
    if set(qcomponent) - set(qmeta):
        raise ValueError("Query-relation component file references unknown QIDs")
    singleton_count = 0
    for key in set(qmeta) - set(qcomponent):
        qcomponent[key] = key[0], "SINGLETON_" + key[1]
        singleton_count += 1
    raw_component_qids = collections.defaultdict(set)
    for key, component in qcomponent.items():
        raw_component_qids[component].add(key)
    relation_only_assign, relation_only_sizes = allocate_components(raw_component_qids, evaluated)
    relation_only_dev = {key for key in evaluated if relation_only_assign.get(qcomponent[key]) == "DEVELOPMENT"}
    relation_only_val = {key for key in evaluated if relation_only_assign.get(qcomponent[key]) == "VALIDATION"}
    relation_only_doc_overlap = len(set().union(*(qdocs[key] for key in relation_only_dev)) &
                                    set().union(*(qdocs[key] for key in relation_only_val))) if relation_only_dev and relation_only_val else 0

    uf = UnionFind()
    for component in raw_component_qids:
        uf.add(component)
    document_owner = {}
    title_owner = {}
    relation_owner = {}
    question_owner = {}
    for key, comp in qcomponent.items():
        for relation in qrelations[key]:
            if relation in relation_owner:
                uf.union(comp, relation_owner[relation])
            else:
                relation_owner[relation] = comp
        for doc in qdocs[key]:
            if doc in document_owner:
                uf.union(comp, document_owner[doc])
            else:
                document_owner[doc] = comp
        for title in qtitles[key]:
            if title in title_owner:
                uf.union(comp, title_owner[title])
            else:
                title_owner[title] = comp
        rep = question_texts[key]
        if rep in question_owner:
            uf.union(comp, question_owner[rep])
        else:
            question_owner[rep] = comp
    safe_qids = collections.defaultdict(set)
    for key, comp in qcomponent.items():
        safe_qids[uf.find(comp)].add(key)
    safe_assign, safe_sizes = allocate_components(safe_qids, evaluated)
    safe_dev = {key for key in evaluated if safe_assign.get(uf.find(qcomponent[key])) == "DEVELOPMENT"}
    safe_val = {key for key in evaluated if safe_assign.get(uf.find(qcomponent[key])) == "VALIDATION"}
    relation_overlap = len(set().union(*(qrelations[key] for key in safe_dev)) &
                           set().union(*(qrelations[key] for key in safe_val))) if safe_dev and safe_val else 0
    document_overlap = len(set().union(*(qdocs[key] for key in safe_dev)) &
                           set().union(*(qdocs[key] for key in safe_val))) if safe_dev and safe_val else 0
    title_overlap = len(set().union(*(qtitles[key] for key in safe_dev)) &
                        set().union(*(qtitles[key] for key in safe_val))) if safe_dev and safe_val else 0
    question_overlap = len({question_texts[key] for key in safe_dev} &
                           {question_texts[key] for key in safe_val}) if safe_dev and safe_val else 0
    if relation_overlap or document_overlap or title_overlap or question_overlap:
        raise ValueError(f"Strict Split B leakage invariant failed: relation={relation_overlap}, document={document_overlap}, title={title_overlap}, question={question_overlap}")
    feasible = bool(safe_dev and safe_val and len(safe_val) >= 30)
    split_b = dict(split_name="UNSEEN_RELATION_HOLDOUT", salt=SALT,
                   scope="EVALUATED_QAS_PARTITIONED_BY_ALL_RAW_QUERY_RELATION_COMPONENTS",
                   relation_only_candidate=dict(dataset_sizes=relation_only_sizes,
                                                singleton_relation_components=singleton_count,
                                                development_qa=len(relation_only_dev),
                                                validation_qa=len(relation_only_val),
                                                cross_split_document_ids=relation_only_doc_overlap,
                                                use_for_independent_evaluation=False),
                   document_and_question_safe=dict(dataset_sizes=safe_sizes,
                                                   connected_components=len(safe_qids),
                                                   development_qa=len(safe_dev), validation_qa=len(safe_val),
                                                   cross_split_relation_ids=relation_overlap,
                                                   cross_split_document_ids=document_overlap,
                                                   cross_split_source_titles=title_overlap,
                                                   cross_split_duplicate_questions=question_overlap,
                                                   feasible_for_frozen_evaluation=feasible,
                                                   development_qids=sorted(f"{ds}:{qid}" for ds, qid in safe_dev) if feasible else [],
                                                   validation_qids=sorted(f"{ds}:{qid}" for ds, qid in safe_val) if feasible else []),
                   caveat="Document-safe component merging may collapse many QAs; do not split a component to reach a nominal sample size")
    temp = out / "split_unseen_relation_holdout.json.tmp"
    temp.write_text(json.dumps(split_b, ensure_ascii=False, indent=2) + "\n")
    temp.replace(out / "split_unseen_relation_holdout.json")
    print(json.dumps(dict(split_a_groups=len(a_group_rows), split_a_dev=len(a_dev), split_a_val=len(a_val),
                          split_a_document_independent_groups=split_a["document_independent_groups"],
                          split_b_relation_only_document_overlap=relation_only_doc_overlap,
                          split_b_safe_dev=len(safe_dev), split_b_safe_val=len(safe_val),
                          split_b_safe_feasible=feasible), ensure_ascii=False))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("out", type=pathlib.Path)
    main(parser.parse_args().out.resolve())
