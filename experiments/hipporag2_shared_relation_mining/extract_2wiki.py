#!/usr/bin/env python3
"""Extract all raw 2Wiki validation relation annotations with source provenance.

The annotation triple is never promoted to verified textual support merely
because the entities co-occur. OpenIE is an independent, imperfect cross-check.
No Reader, API, GPU or index writes occur here.
"""
from __future__ import annotations

import argparse
import collections
import csv
import hashlib
import json
import pathlib
import re
import unicodedata

ROOT = pathlib.Path(__file__).resolve().parents[2]
RAW = ROOT / "reproduce/dataset/raw_qa/2wikimultihopqa/validation.jsonl"
RUN = ROOT / "runs/20261120_105508_hipporag2_full_dataset_generalization"
EVAL = RUN / "clean_inputs/2wiki/questions.jsonl"
ELIGIBILITY = RUN / "eligibility_v2/full_qa_eligibility.csv"
OPENIE = RUN / "clean_indexes/2wiki/openie_results_ner_gpt-4o-mini.json"


def norm(value):
    text = unicodedata.normalize("NFKC", str(value)).casefold()
    text = re.sub(r"[^\w]+", " ", text, flags=re.UNICODE)
    return " ".join(text.split())


def compact(value):
    return norm(value).replace(" ", "")


def without_disambiguator(value):
    return compact(re.sub(r"\s*\([^)]*\)\s*$", "", str(value)))


def doc_id(title, sentences):
    passage = str(title) + "\n" + " ".join(str(s) for s in sentences)
    return "chunk-" + hashlib.md5(passage.encode()).hexdigest()


def support_locators(row):
    context = row.get("context") or {}
    titles = context.get("title") or []
    sentence_groups = context.get("sentences") or []
    by_title = collections.defaultdict(list)
    for i, title in enumerate(titles):
        if i < len(sentence_groups) and isinstance(sentence_groups[i], list):
            by_title[str(title)].append((i, sentence_groups[i]))
    sf = row.get("supporting_facts") or {}
    support_titles = sf.get("title") or []
    support_ids = sf.get("sent_id") or []
    locators = []
    for idx, (title, sentence_id) in enumerate(zip(support_titles, support_ids)):
        candidates = by_title.get(str(title), [])
        if len(candidates) != 1 or not isinstance(sentence_id, int):
            locators.append(dict(annotation_index=idx, title=str(title), sentence_id=sentence_id,
                                 valid=False, reason="TITLE_NONUNIQUE_OR_MISSING_OR_BAD_SENTENCE_ID"))
            continue
        doc_index, sentences = candidates[0]
        if not 0 <= sentence_id < len(sentences):
            locators.append(dict(annotation_index=idx, title=str(title), sentence_id=sentence_id,
                                 valid=False, reason="SENTENCE_INDEX_OUT_OF_RANGE"))
            continue
        sentence = str(sentences[sentence_id])
        start = sum(len(str(s)) + 1 for s in sentences[:sentence_id])
        fulltext = " ".join(str(s) for s in sentences)
        assert fulltext[start:start + len(sentence)] == sentence
        locators.append(dict(annotation_index=idx, title=str(title), sentence_id=sentence_id,
                             valid=True, reason="", doc_index=doc_index, doc_id=doc_id(title, sentences),
                             evidence_text=sentence, evidence_start=start, evidence_end=start + len(sentence)))
    if len(support_titles) != len(support_ids):
        locators.append(dict(annotation_index=len(locators), title="", sentence_id=None, valid=False,
                             reason="SUPPORT_FACT_TITLE_SENT_ID_LENGTH_MISMATCH"))
    return locators


def choose_locator(triple, index, locators):
    valid = [x for x in locators if x["valid"]]
    if not valid:
        return None
    subject, predicate, obj = triple
    ss, oo, pp = compact(subject), compact(obj), norm(predicate)
    def score(loc):
        sentence, title = compact(loc["evidence_text"]), compact(loc["title"])
        subj = bool(ss and (ss in sentence or ss in title))
        object_found = bool(oo and (oo in sentence or oo in title))
        pred_tokens = [token for token in pp.split() if len(token) >= 3]
        predicate_cue = bool(pred_tokens and any(token in norm(loc["evidence_text"]).split() for token in pred_tokens))
        return (4 * object_found + 3 * subj + predicate_cue + .25 * (loc["annotation_index"] == index),
                -abs(loc["annotation_index"] - index))
    return max(valid, key=score)


def relation_hops(triples):
    """Topological depth; comparison branches stay parallel, alias joins flagged."""
    result = []
    for i, triple in enumerate(triples):
        subject = compact(triple[0])
        exact = [j for j in range(i) if subject and compact(triples[j][2]) == subject]
        alias = [j for j in range(i) if subject and not exact and
                 without_disambiguator(triples[j][2]) == without_disambiguator(triple[0])]
        if exact:
            parent = max(exact, key=lambda j: result[j]["hop"])
            status = "EXACT_PREVIOUS_OBJECT"
        elif alias:
            parent = max(alias, key=lambda j: result[j]["hop"])
            status = "PARENTHETICAL_ALIAS_CANDIDATE"
        else:
            parent = None
            status = "ROOT_OR_UNRESOLVED"
        result.append(dict(hop=result[parent]["hop"] + 1 if parent is not None else 1,
                           parent_relation_index=parent + 1 if parent is not None else None,
                           hop_assignment_status=status,
                           start_entity=result[parent]["start_entity"] if parent is not None else triple[0],
                           intermediate_entity=triples[parent][2] if parent is not None else ""))
    return result


def openie_status(triple, doc_openie):
    if doc_openie is None:
        return "OPENIE_NOT_AVAILABLE", False, False
    subject, predicate, obj = [compact(x) for x in triple]
    pair = False
    full = False
    for row in doc_openie:
        if not isinstance(row, (list, tuple)) or len(row) != 3:
            continue
        a, p, b = [compact(x) for x in row]
        if a == subject and b == obj:
            pair = True
            if p == predicate:
                full = True
                break
    return ("OPENIE_EXACT_TRIPLE" if full else "OPENIE_EXACT_ENDPOINT_PAIR" if pair else "OPENIE_NO_EXACT_PAIR"), pair, full


def main(out):
    out.mkdir(parents=True, exist_ok=True)
    evaluated_gold_ids = {row["qid"]: set(row["gold_doc_ids"]) for row in (json.loads(line) for line in EVAL.open())}
    evaluated = set(evaluated_gold_ids)
    eligibility = {}
    with ELIGIBILITY.open(newline="") as handle:
        for row in csv.DictReader(handle):
            if row["dataset"] == "2wiki":
                eligibility[row["qid"]] = row
    raw_qids = []
    question_counts = collections.Counter()
    raw_count = 0
    for line in RAW.open():
        row = json.loads(line)
        raw_count += 1
        qid = str(row["id"])
        raw_qids.append(qid)
        question_counts[norm(row.get("question", ""))] += 1
    if len(set(raw_qids)) != raw_count or len(evaluated) != 6751 or raw_count != 12576:
        raise ValueError("Unexpected raw/evaluated 2Wiki scope")
    if set(evaluated) - set(raw_qids) or set(raw_qids) - set(eligibility):
        raise ValueError("QID inventory mismatch")
    openie_docs = {d["idx"]: d.get("extracted_triples") or [] for d in json.load(OPENIE.open())["docs"]}

    statuses = collections.Counter()
    openie_statuses = collections.Counter()
    hop_depths = collections.Counter()
    question_types = collections.Counter()
    edge_count = 0
    full_locator_qas = 0
    qas_with_relations = 0
    openie_checked = 0
    evaluated_relation_count = 0
    evaluated_relation_doc_complete = 0
    evaluated_relation_doc_partial = 0
    output = out / "2wiki_relations.jsonl"
    output_tmp = out / "2wiki_relations.jsonl.tmp"
    with output_tmp.open("w") as handle:
        for line in RAW.open():
            row = json.loads(line)
            qid = str(row["id"])
            ev = row.get("evidences") or []
            triples = [[str(x) for x in triple] for triple in ev if isinstance(triple, list) and len(triple) == 3]
            locators = support_locators(row)
            paths = relation_hops(triples)
            relations = []
            for i, triple in enumerate(triples):
                loc = choose_locator(triple, i, locators)
                if loc is None:
                    mention_subject = mention_object = False
                    status = "ANNOTATED_NO_VALID_SUPPORT_LOCATOR"
                    ie_status, ie_pair, ie_triple = "OPENIE_NOT_AVAILABLE", False, False
                else:
                    subject_key, object_key = compact(triple[0]), compact(triple[2])
                    sentence_key, title_key = compact(loc["evidence_text"]), compact(loc["title"])
                    mention_subject = bool(subject_key and (subject_key in sentence_key or subject_key in title_key))
                    mention_object = bool(object_key and (object_key in sentence_key or object_key in title_key))
                    status = ("ANNOTATED_BOTH_ENDPOINT_MENTIONS" if mention_subject and mention_object else
                              "ANNOTATED_SUBJECT_ONLY" if mention_subject else
                              "ANNOTATED_OBJECT_ONLY" if mention_object else "ANNOTATED_NO_ENDPOINT_MENTION")
                    ie_status, ie_pair, ie_triple = openie_status(triple, openie_docs.get(loc["doc_id"]))
                    openie_checked += ie_status != "OPENIE_NOT_AVAILABLE"
                entry = dict(relation_index=i + 1, subject=triple[0], predicate=triple[1], object=triple[2],
                             direction="SUBJECT_TO_OBJECT", scope="UNSPECIFIED_IN_ANNOTATION",
                             hop=paths[i]["hop"], hop_assignment_status=paths[i]["hop_assignment_status"],
                             parent_relation_index=paths[i]["parent_relation_index"],
                             start_entity=paths[i]["start_entity"], intermediate_entity=paths[i]["intermediate_entity"],
                             doc_id=loc["doc_id"] if loc else None, doc_title=loc["title"] if loc else None,
                             evidence_text=loc["evidence_text"] if loc else None,
                             evidence_start=loc["evidence_start"] if loc else None,
                             evidence_end=loc["evidence_end"] if loc else None,
                             support_sentence_id=loc["sentence_id"] if loc else None,
                             support_annotation_index=loc["annotation_index"] if loc else None,
                             support_status=status, subject_mentioned=mention_subject, object_mentioned=mention_object,
                             openie_status=ie_status, openie_exact_endpoint_pair=ie_pair,
                             openie_exact_triple=ie_triple,
                             evidence_basis="2WIKI_ANNOTATED_TRIPLE_AND_SUPPORTING_FACT_SENTENCE",
                             semantic_fact_verified=False)
                relations.append(entry)
                statuses[status] += 1
                openie_statuses[ie_status] += 1
                edge_count += 1
                evaluated_relation_count += qid in evaluated
            qas_with_relations += bool(relations)
            full_locator_qas += bool(relations) and all(r["doc_id"] is not None for r in relations)
            hop_depths[max((r["hop"] for r in relations), default=0)] += 1
            question_types[row.get("type", "UNKNOWN")] += 1
            meta = eligibility[qid]
            question_key = norm(row.get("question", ""))
            all_support_docs = {loc["doc_id"] for loc in locators if loc["valid"]}
            assigned_docs = {rel["doc_id"] for rel in relations if rel["doc_id"]}
            if qid in evaluated:
                if all_support_docs != evaluated_gold_ids[qid]:
                    raise ValueError(f"Old native Gold document mapping drift: {qid}")
                evaluated_relation_doc_complete += assigned_docs == all_support_docs
                evaluated_relation_doc_partial += assigned_docs < all_support_docs
            result = dict(dataset="2wiki", qid=qid, question=row.get("question"), gold_answer=row.get("answer"),
                          qa_type=row.get("type"), evaluated=qid in evaluated,
                          source_component=meta["source_component_proxy_id"],
                          structural_status=meta["structural_status"],
                          question_normalized_sha256=hashlib.sha256(question_key.encode()).hexdigest(),
                          exact_duplicate_question_count=question_counts[question_key],
                          annotated_evidence_count=len(ev), annotated_support_fact_count=len(locators),
                          max_confirmed_or_candidate_hop=max((r["hop"] for r in relations), default=0),
                          relation_count=len(relations), relations=relations,
                          all_annotated_support_doc_ids=sorted(all_support_docs),
                          unassigned_support_doc_ids=sorted(all_support_docs-assigned_docs),
                          relation_doc_coverage_complete=assigned_docs == all_support_docs,
                          all_annotated_support_sentences=[{k: v for k, v in loc.items() if k not in ("doc_index",)} for loc in locators],
                          raw_source=str(RAW.relative_to(ROOT)),
                          evaluated_source=str(EVAL.relative_to(ROOT)) if qid in evaluated else None)
            handle.write(json.dumps(result, ensure_ascii=False) + "\n")
    output_tmp.replace(output)
    inventory = dict(dataset="2wiki", raw_validation_file=str(RAW.relative_to(ROOT)),
                     raw_validation_qa=raw_count, evaluated_file=str(EVAL.relative_to(ROOT)),
                     evaluated_qa=len(evaluated), missing_reader_evaluation_qa=raw_count-len(evaluated),
                     original_1000_file="reproduce/dataset/2wikimultihopqa.json",
                     raw_qid_unique=True, eligibility_all_qids=len(eligibility),
                     qa_with_annotated_relation=qas_with_relations,
                     qa_all_relations_have_support_locator=full_locator_qas,
                     annotated_relation_instances=edge_count,
                     evaluated_qa_relation_instances=evaluated_relation_count,
                     unevaluated_qa_relation_instances=edge_count-evaluated_relation_count,
                     evaluated_qa_relation_docs_cover_all_native_gold=evaluated_relation_doc_complete,
                     evaluated_qa_relation_docs_partial_native_gold=evaluated_relation_doc_partial,
                     support_status_distribution=dict(statuses),
                     openie_doc_count=len(openie_docs), annotated_relations_with_index_openie_doc=openie_checked,
                     openie_status_distribution=dict(openie_statuses),
                     question_type_distribution=dict(question_types),
                     chain_depth_distribution=dict(hop_depths),
                     exact_duplicate_question_groups=sum(v > 1 for v in question_counts.values()),
                     exact_duplicate_question_rows=sum(v for v in question_counts.values() if v > 1),
                     limitations=["ANNOTATED_TRIPLES_ARE_GOLD_LABELS_NOT_EXTERNAL_FACT_VERIFICATION",
                                  "BOTH_ENDPOINTS_IN_SENTENCE_IS_TEXT_COVERAGE_NOT_SEMANTIC_RELATION_PROOF",
                                  "OPENIE_ONLY_AVAILABLE_FOR_NATIVE_EVALUATED_EFFECTIVE_CORPUS",
                                  "COMPARISON_AND_BRIDGE_COMPARISON_MAY_FORM_PARALLEL_BRANCHES"])
    inventory_tmp = out / "2wiki_inventory.json.tmp"
    inventory_tmp.write_text(json.dumps(inventory, ensure_ascii=False, indent=2) + "\n")
    inventory_tmp.replace(out / "2wiki_inventory.json")
    print(json.dumps(inventory, ensure_ascii=False))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("out", type=pathlib.Path)
    main(parser.parse_args().out.resolve())
