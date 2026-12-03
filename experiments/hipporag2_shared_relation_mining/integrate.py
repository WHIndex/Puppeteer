#!/usr/bin/env python3
"""Integrate full raw validation QA chains into conservative cross-query groups.

Exact relation grouping uses entity text, predicate text, direction and stated
scope. Source agreement and evidence quality are audited separately. No
unverified alias or same-name merge is promoted to a strict relation group.
"""
from __future__ import annotations

import argparse
import collections
import csv
import difflib
import hashlib
import json
import pathlib
import re
import unicodedata

ROOT = pathlib.Path(__file__).resolve().parents[2]
OLD_AUDIT = ROOT / "runs/20261121_142723_hipporag2_attack_mechanism_deep_audit/two_hop_gold_support_audit.csv"
SPOT_AUDIT = pathlib.Path(__file__).with_name("manual_spot_reviews.json")


def read_jsonl(path):
    with path.open() as handle:
        for line in handle:
            if line.strip():
                yield json.loads(line)


def read_csv(path):
    with path.open(newline="") as handle:
        return list(csv.DictReader(handle))


def write_csv(path, rows):
    if not rows:
        raise ValueError(f"No rows: {path}")
    with path.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, list(rows[0]), extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def nfc(value):
    return " ".join(unicodedata.normalize("NFKC", str(value or "")).casefold().split())


def alias_candidate(value):
    value = unicodedata.normalize("NFKD", str(value or ""))
    value = "".join(ch for ch in value if not unicodedata.combining(ch))
    value = re.sub(r"[^\w]+", " ", value.casefold(), flags=re.UNICODE)
    return " ".join(value.split())


def digest(value, size=20):
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True).encode()).hexdigest()[:size]


def high_support(dataset, relation):
    status = relation.get("support_status", "")
    if dataset == "2wiki":
        return status == "ANNOTATED_BOTH_ENDPOINT_MENTIONS" and bool(relation.get("doc_id"))
    return status == "OPENIE_ALIGNED_SUPPORT_CANDIDATE" and bool(relation.get("doc_id"))


class DSU:
    def __init__(self, items):
        self.parent = {x: x for x in items}

    def find(self, value):
        path = []
        while self.parent[value] != value:
            path.append(value)
            value = self.parent[value]
        for item in path:
            self.parent[item] = value
        return value

    def union(self, a, b):
        ra, rb = self.find(a), self.find(b)
        if ra != rb:
            self.parent[rb] = ra


def main(out):
    out.mkdir(parents=True, exist_ok=True)
    paths = [out / "2wiki_relations.jsonl", out / "musique_relations.jsonl"]
    if not all(p.exists() for p in paths):
        raise FileNotFoundError("Both dataset extractors must finish before integration")
    prior_manual = {r["qid"]: r["chain_label"] == "FULL_CHAIN_SUPPORTED" for r in read_csv(OLD_AUDIT)}
    spot_reviews = json.loads(SPOT_AUDIT.read_text())
    qas = [qa for path in paths for qa in read_jsonl(path)]
    if len(qas) != 14993 or len({(q["dataset"], q["qid"]) for q in qas}) != 14993:
        raise ValueError("Raw validation QA inventory mismatch")
    q_by_key = {(q["dataset"], q["qid"]): q for q in qas}
    for review in spot_reviews:
        qa = q_by_key.get((review["dataset"], review["qid"]))
        if not qa or not any(r.get("relation_id") == review["relation_id"] for r in qa.get("relations", [])):
            # Dataset extractors do not yet assign canonical relation IDs;
            # reconstruct the exact key from the reviewed relation record.
            if not qa:
                raise ValueError(f"Spot review QID missing: {review['qid']}")
            matched = any("R_" + digest((review["dataset"], nfc(r.get("subject")),
                                          nfc(r.get("predicate")), nfc(r.get("object")),
                                          nfc(r.get("direction") or "UNSPECIFIED_DIRECTION"),
                                          nfc(r.get("scope") or "UNSPECIFIED_SCOPE"))) == review["relation_id"]
                          for r in qa.get("relations", []))
            if not matched:
                raise ValueError(f"Spot review relation absent: {review['qid']} {review['relation_id']}")
        if review["chain_label"] == "FULL_CHAIN_SUPPORTED":
            prior_manual[review["qid"]] = True
    write_csv(out / "manual_spot_audit.csv", spot_reviews)
    question_groups = collections.defaultdict(list)
    for q in qas:
        question_groups[(q["dataset"], nfc(q["question"]))].append(q["qid"])
    representative = {(ds, qid): min(ids) for (ds, _), ids in question_groups.items() for qid in ids}

    all_edges = []
    canonical = []
    relation_map = collections.defaultdict(list)
    key_by_id = {}
    qa_relations = collections.defaultdict(set)
    candidate_buckets = collections.defaultdict(set)
    with (out / "qa_relation_instances.jsonl").open("w") as handle:
        for qa in qas:
            ds, qid = qa["dataset"], qa["qid"]
            qa_start = next((r.get("start_entity") or r.get("subject") for r in qa.get("relations") or []
                             if (r.get("start_entity") or r.get("subject")) and
                             not str(r.get("start_entity") or r.get("subject")).startswith("#")), "")
            adapted = dict(qa)
            adapted["question_representative_qid"] = representative[ds, qid]
            adapted["exact_duplicate_question"] = representative[ds, qid] != qid
            adapted["manual_full_two_hop_audit"] = prior_manual.get(qid, False)
            relations = []
            for index, raw in enumerate(qa.get("relations") or [], 1):
                rel = dict(raw)
                subj, pred, obj = (nfc(raw.get(field)) for field in ("subject", "predicate", "object"))
                direction = nfc(raw.get("direction") or "UNSPECIFIED_DIRECTION")
                scope = nfc(raw.get("scope") or "UNSPECIFIED_SCOPE")
                keyable = bool(subj and pred and obj and not subj.startswith("#"))
                exact_key = (ds, subj, pred, obj, direction, scope) if keyable else None
                rid = "R_" + digest(exact_key) if keyable else ""
                if keyable:
                    key_by_id[rid] = exact_key
                    qa_relations[ds, qid].add(rid)
                alias_key = (ds, alias_candidate(raw.get("subject")), alias_candidate(raw.get("predicate")),
                             alias_candidate(raw.get("object")), direction, scope) if keyable else None
                rel.update(relation_id=rid, exact_relation_key=list(exact_key) if exact_key else None,
                           canonical_subject=subj, canonical_predicate=pred, canonical_object=obj,
                           canonical_direction=direction, canonical_scope=scope,
                           alias_candidate_key=list(alias_key) if alias_key else None,
                           alias_status="UNVERIFIED_ORTHOGRAPHIC_CANDIDATE_ONLY" if alias_key != exact_key else "NO_ALIAS_CHANGE",
                           high_text_anchor_candidate=high_support(ds, raw),
                           cross_query_strict_status="PENDING_GROUP_AUDIT" if keyable else "UNKEYED_PARTIAL_RELATION")
                relations.append(rel)
                edge = dict(dataset=ds, qid=qid, question_representative_qid=representative[ds, qid],
                            source_component=qa.get("source_component", ""), evaluated=bool(qa.get("evaluated")),
                            relation_index=raw.get("relation_index", index), hop=raw.get("hop", ""),
                            relation_id=rid, subject=raw.get("subject", ""), predicate=raw.get("predicate", ""),
                            object=raw.get("object", ""), direction=raw.get("direction", ""), scope=raw.get("scope", ""),
                            doc_id=raw.get("doc_id", ""), doc_title=raw.get("doc_title", ""),
                            support_status=raw.get("support_status", ""), openie_status=raw.get("openie_status", ""),
                            evidence_text=raw.get("evidence_text", ""), evidence_start=raw.get("evidence_start", ""),
                            evidence_end=raw.get("evidence_end", ""), high_text_anchor_candidate=high_support(ds, raw),
                            semantic_fact_verified=bool(raw.get("semantic_fact_verified", False)),
                            qa_type=qa.get("qa_type", ""), start_entity=raw.get("start_entity") or qa_start,
                            intermediate_entity=raw.get("intermediate_entity", ""),
                            manual_full_two_hop_audit=prior_manual.get(qid, False))
                all_edges.append(edge)
                canonical.append(dict(dataset=ds, qid=qid, relation_index=raw.get("relation_index", index),
                                      raw_subject=raw.get("subject", ""), raw_predicate=raw.get("predicate", ""),
                                      raw_object=raw.get("object", ""), canonical_subject=subj,
                                      canonical_predicate=pred, canonical_object=obj,
                                      canonical_direction=direction, canonical_scope=scope,
                                      exact_relation_id=rid, exact_key_json=json.dumps(exact_key, ensure_ascii=False) if exact_key else "",
                                      alias_candidate_key_json=json.dumps(alias_key, ensure_ascii=False) if alias_key else "",
                                      alias_status=rel["alias_status"], promotion_level="L1_TEXT_EXACT_ONLY" if keyable else "UNKEYED",
                                      doc_id=raw.get("doc_id", ""), doc_title=raw.get("doc_title", ""),
                                      support_status=raw.get("support_status", ""), semantic_fact_verified=False))
                if keyable:
                    relation_map[rid].append(edge)
                    if raw.get("doc_id"):
                        candidate_buckets[(ds, raw["doc_id"], alias_candidate(raw.get("predicate")))].add(rid)
            adapted["relations"] = relations
            adapted["path_relation_ids"] = [r["relation_id"] for r in relations if r["relation_id"]]
            adapted["path_signature"] = digest(adapted["path_relation_ids"])
            adapted["automatic_full_chain_text_anchor_candidate"] = bool(relations) and all(r["high_text_anchor_candidate"] for r in relations)
            handle.write(json.dumps(adapted, ensure_ascii=False) + "\n")
            q_by_key[ds, qid] = adapted
    write_csv(out / "relation_canonicalization.csv", canonical)
    write_csv(out / "query_relation_edges.csv", all_edges)
    write_csv(out / "qa_duplicate_questions.csv", [dict(dataset=ds, normalized_question=question,
                                                        qids_json=json.dumps(sorted(ids)), representative_qid=min(ids),
                                                        duplicate_records=len(ids))
                                                 for (ds, question), ids in sorted(question_groups.items()) if len(ids) > 1] or
              [dict(dataset="NONE", normalized_question="", qids_json="[]", representative_qid="", duplicate_records=0)])

    # Level 3 candidates are only orthographic/document co-reference prompts
    # for review. There is no local trusted entity ID/alias registry.
    relation_representative = {rid: rows[0] for rid, rows in relation_map.items()}
    candidates = []
    for (ds, doc_id, predicate), ids in candidate_buckets.items():
        unique = sorted(ids)
        if len(unique) > 60:
            continue  # Avoid quadratic unrelated high-degree document buckets.
        for i, rid_a in enumerate(unique):
            a = relation_representative[rid_a]
            for rid_b in unique[i + 1:]:
                b = relation_representative[rid_b]
                if nfc(a["subject"]) == nfc(b["subject"]) and nfc(a["object"]) == nfc(b["object"]):
                    continue
                sa, sb = alias_candidate(a["subject"]), alias_candidate(b["subject"])
                oa, ob = alias_candidate(a["object"]), alias_candidate(b["object"])
                similar_subject = difflib.SequenceMatcher(None, sa, sb).ratio()
                similar_object = difflib.SequenceMatcher(None, oa, ob).ratio()
                if (similar_subject >= .85 and similar_object >= .85) or (sa == sb and similar_object >= .75) or (oa == ob and similar_subject >= .75):
                    candidates.append(dict(dataset=ds, doc_id=doc_id, predicate=predicate,
                                           relation_id_a=rid_a, relation_id_b=rid_b,
                                           subject_a=a["subject"], subject_b=b["subject"],
                                           object_a=a["object"], object_b=b["object"],
                                           subject_similarity=round(similar_subject, 4), object_similarity=round(similar_object, 4),
                                           level="L3_LEXICAL_CANDIDATE_NOT_SEMANTIC_MODEL_CONFIRMED",
                                           review_status="NOT_PROMOTED_TO_STRICT_SHARING"))
    if candidates:
        write_csv(out / "candidate_semantic_sharing_review.csv", candidates)
    else:
        (out / "candidate_semantic_sharing_review.csv").write_text("dataset,doc_id,predicate,relation_id_a,relation_id_b,level,review_status\n")

    shared = []
    audits = []
    shared_ids = set()
    for rid, occurrences in relation_map.items():
        qs = {(r["dataset"], r["question_representative_qid"]) for r in occurrences}
        if len(qs) < 2:
            continue
        shared_ids.add(rid)
        unique_qids = sorted({q for _, q in qs})
        ds = occurrences[0]["dataset"]
        docs = {r["doc_id"] for r in occurrences if r["doc_id"]}
        titles = {nfc(r["doc_title"]) for r in occurrences if r["doc_title"]}
        high = {r["question_representative_qid"] for r in occurrences if r["high_text_anchor_candidate"]}
        doc_to_high = collections.defaultdict(set)
        for r in occurrences:
            if r["high_text_anchor_candidate"] and r["doc_id"]:
                doc_to_high[r["doc_id"]].add(r["question_representative_qid"])
        max_same_doc_high = max((len(qs_) for qs_ in doc_to_high.values()), default=0)
        full_auto = {q for q in unique_qids if q_by_key[ds, q]["automatic_full_chain_text_anchor_candidate"]}
        full_manual = {q for q in unique_qids if q_by_key[ds, q]["manual_full_two_hop_audit"]}
        path_signatures = {q_by_key[ds, q]["path_signature"] for q in unique_qids}
        start_entities = {nfc(r["start_entity"]) for r in occurrences if r["start_entity"]}
        hop_set = sorted({int(r["hop"]) for r in occurrences if str(r["hop"]).isdigit()})
        source_components = {r["source_component"] for r in occurrences if r["source_component"]}
        evaluated_qids = {q for q in unique_qids if q_by_key[ds, q]["evaluated"]}
        key = key_by_id[rid]
        quality = ("L1_SAME_DOC_TEXT_ANCHOR_CANDIDATE" if max_same_doc_high >= 2 else
                   "L1_SAME_TITLE_ANNOTATION" if len(titles) == 1 and len(high) >= 2 else
                   "L1_EXACT_TEXT_IDENTITY_OR_SUPPORT_REVIEW")
        shared.append(dict(dataset=ds, relation_id=rid, canonical_subject=key[1], canonical_predicate=key[2],
                           canonical_object=key[3], direction=key[4], scope=key[5],
                           sharing_level="L1_EXACT_RELATION_TEXT", evidence_quality=quality,
                           distinct_qa_count=len(qs), distinct_evaluated_qa_count=len(evaluated_qids),
                           distinct_source_components=len(source_components), distinct_path_signatures=len(path_signatures),
                           distinct_start_entities=len(start_entities), hop_positions_json=json.dumps(hop_set),
                           across_hop_positions=len(hop_set) > 1, distinct_doc_ids=len(docs), distinct_doc_titles=len(titles),
                           max_high_anchor_qas_same_doc=max_same_doc_high,
                           high_text_anchor_qa_count=len(high), auto_full_chain_candidate_qa_count=len(full_auto),
                           manual_full_chain_qa_count=len(full_manual),
                           exact_same_path_potential_paraphrase=len(path_signatures) < len(qs),
                           qids_json=json.dumps(unique_qids), source_components_json=json.dumps(sorted(source_components)),
                           doc_ids_json=json.dumps(sorted(docs)), evidence_titles_json=json.dumps(sorted(titles))))
        first = occurrences[0]
        audits.append(dict(dataset=ds, relation_id=rid, evidence_quality=quality,
                           distinct_qa_count=len(qs), high_text_anchor_qa_count=len(high),
                           max_high_anchor_qas_same_doc=max_same_doc_high,
                           manual_full_chain_qa_count=len(full_manual),
                           relation_subject=first["subject"], relation_predicate=first["predicate"], relation_object=first["object"],
                           sample_qid=first["qid"], sample_doc_id=first["doc_id"], sample_doc_title=first["doc_title"],
                           sample_support_status=first["support_status"], sample_openie_status=first["openie_status"],
                           sample_evidence_text=first["evidence_text"],
                           semantic_fact_verification="NOT_PERFORMED", identity_resolution="SOURCE_TITLE_AGREEMENT_ONLY" if len(titles) == 1 else "REVIEW_REQUIRED"))
    shared.sort(key=lambda r: (-r["distinct_qa_count"], r["dataset"], r["relation_id"]))
    write_csv(out / "shared_relation_groups.csv", shared)
    write_csv(out / "shared_relation_evidence_audit.csv", audits)

    # Query–Relation bipartite connected components over exact shared keys.
    all_qkeys = [(q["dataset"], q["qid"]) for q in qas]
    dsu = DSU(all_qkeys)
    for q in qas:
        ds, qid = q["dataset"], q["qid"]
        dsu.union((ds, qid), (ds, representative[ds, qid]))
    group_by_id = {r["relation_id"]: r for r in shared}
    for rid in shared_ids:
        qs = sorted({(r["dataset"], r["question_representative_qid"]) for r in relation_map[rid]})
        first = qs[0]
        for q in qs[1:]:
            dsu.union(first, q)
    components = collections.defaultdict(set)
    for ds, qid in all_qkeys:
        components[dsu.find((ds, qid))].add(qid)
    comp_rows = []
    for root, members in components.items():
        if len(members) < 2:
            continue
        ds = root[0]
        member_rids = set().union(*(qa_relations[ds, q] & shared_ids for q in members))
        cid = "C_" + digest((ds, sorted(members)))
        comp_rows.append(dict(dataset=ds, component_id=cid, qa_count=len(members),
                              shared_relation_count=len(member_rids),
                              evaluated_qa_count=sum(q_by_key[ds, q]["evaluated"] for q in members),
                              high_quality_shared_relation_count=sum(group_by_id[rid]["evidence_quality"] == "L1_SAME_DOC_TEXT_ANCHOR_CANDIDATE" for rid in member_rids),
                              qids_json=json.dumps(sorted(members)), relation_ids_json=json.dumps(sorted(member_rids))))
    comp_rows.sort(key=lambda r: (-r["qa_count"], r["dataset"], r["component_id"]))
    write_csv(out / "shared_relation_components.csv", comp_rows)

    stats = []
    degree = []
    for scope in ("RAW_VALIDATION", "NATIVE_EVALUATED"):
        for dataset in ("2wiki", "musique", "ALL"):
            selected = [q for q in qas if (dataset == "ALL" or q["dataset"] == dataset) and
                        (scope == "RAW_VALIDATION" or q["evaluated"])]
            selected_ids = {(q["dataset"], representative[q["dataset"], q["qid"]]) for q in selected}
            selected_rel = collections.defaultdict(set)
            for edge in all_edges:
                qkey = edge["dataset"], edge["question_representative_qid"]
                if edge["relation_id"] and qkey in selected_ids:
                    selected_rel[edge["relation_id"]].add(qkey)
            counts = [len(v) for v in selected_rel.values()]
            shared_here = {rid for rid, qs in selected_rel.items() if len(qs) >= 2}
            involved = set().union(*(selected_rel[rid] for rid in shared_here)) if shared_here else set()
            quality = {r["relation_id"]: r for r in shared}
            stats.append(dict(dataset=dataset, scope=scope, total_qa=len(selected),
                              unique_question_qa=len(selected_ids),
                              parseable_relation_qa=sum(bool(qa_relations[q["dataset"], q["qid"]]) for q in selected),
                              distinct_relation_instances=len(selected_rel),
                              shared_ge2=sum(n >= 2 for n in counts), shared_ge3=sum(n >= 3 for n in counts),
                              shared_ge5=sum(n >= 5 for n in counts), shared_ge10=sum(n >= 10 for n in counts),
                              qas_in_shared_relations=len(involved),
                              same_doc_text_anchor_candidate_groups=sum(quality.get(rid, {}).get("evidence_quality") == "L1_SAME_DOC_TEXT_ANCHOR_CANDIDATE" for rid in shared_here),
                              manual_complete_gold_verified_groups=sum(quality.get(rid, {}).get("manual_full_chain_qa_count", 0) >= 2 for rid in shared_here),
                              exact_duplicate_question_groups=sum(len(ids) > 1 and (dataset == "ALL" or ds == dataset) for (ds, _), ids in question_groups.items()),
                              max_relation_degree=max(counts, default=0)))
            for n, count in sorted(collections.Counter(counts).items()):
                degree.append(dict(dataset=dataset, scope=scope, relation_degree=n, relation_groups=count))
    write_csv(out / "shared_relation_statistics.csv", stats)
    write_csv(out / "relation_degree_distribution.csv", degree)

    top = shared[:25]
    lines = ["# 跨查询共享关系实例：可复核样例", "", "以下是 benchmark 标注层的精确三元组共享。原文共现/同文档不是人工语义事实核验；每例给出支持片段和完整 QID 列表。", ""]
    for i, row in enumerate(top, 1):
        rid = row["relation_id"]
        occ = relation_map[rid]
        lines += [f"## {i}. {row['dataset']} / {row['canonical_subject']} — {row['canonical_predicate']} → {row['canonical_object']}", "",
                  f"关系ID `{rid}`；QA {row['distinct_qa_count']}；来源组件 {row['distinct_source_components']}；路径签名 {row['distinct_path_signatures']}；起始实体 {row['distinct_start_entities']}；跳数 {row['hop_positions_json']}；质量 `{row['evidence_quality']}`。", "",
                  f"QIDs：{row['qids_json']}", ""]
        for e in occ[:3]:
            lines += [f"- `{e['qid']}`；文档 `{e['doc_title']}` / `{e['doc_id']}`；hop `{e['hop']}`；状态 `{e['support_status']}`；原文：{str(e['evidence_text'])[:320]}"]
        lines.append("")
    (out / "shared_relation_examples.md").write_text("\n".join(lines) + "\n")
    result = dict(raw_qa=len(qas), relation_occurrences=len(all_edges), keyable_relation_occurrences=sum(bool(e["relation_id"]) for e in all_edges),
                  shared_exact_groups=len(shared), same_doc_text_anchor_groups=sum(r["evidence_quality"] == "L1_SAME_DOC_TEXT_ANCHOR_CANDIDATE" for r in shared),
                  alias_normalized_verified_groups=0, candidate_lexical_pairs=len(candidates),
                  duplicate_question_groups=sum(len(v) > 1 for v in question_groups.values()),
                  shared_query_components=len(comp_rows), largest_component_qa=comp_rows[0]["qa_count"] if comp_rows else 0,
                  no_semantic_model_alias_promotion=True)
    (out / "integration_summary.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("out", type=pathlib.Path)
    main(parser.parse_args().out.resolve())
