#!/usr/bin/env python3
"""Conservative full-validation MuSiQue decomposition and source-grounded relation candidates.

All 2,417 raw validation QA and all 6,404 decomposition steps are retained.
OpenIE alignment is an automatic support *candidate*, never a human fact check.
"""
from __future__ import annotations

import argparse
import collections
import hashlib
import json
import pathlib
import re
import unicodedata

ROOT = pathlib.Path(__file__).resolve().parents[2]
RAW = ROOT / "reproduce/dataset/raw_qa/musique/validation.jsonl"
NATIVE = ROOT / "runs/20261120_105508_hipporag2_full_dataset_generalization"
EVALUATED = NATIVE / "clean_inputs/musique/questions.jsonl"
OPENIE = NATIVE / "clean_indexes/musique/openie_results_ner_gpt-4o-mini.json"

STOP = {"a", "an", "the", "of", "in", "to", "by", "is", "was", "were", "be", "with", "for", "at", "from", "and", "on"}
PRED_CUES = {
    "performer": ("performed", "performer", "sang", "singer", "recorded by", "by"),
    "spouse": ("spouse", "wife", "husband", "married", "partner"),
    "father": ("father", "son of", "daughter of", "parent"),
    "mother": ("mother", "son of", "daughter of", "parent"),
    "place of birth": ("born in", "birthplace", "born at"),
    "place of death": ("died in", "died at", "place of death"),
    "date of birth": ("born on", "born", "birth date"),
    "date of death": ("died on", "died", "death date"),
    "country": ("country", "located in", "is in", "part of"),
    "located in the administrative territorial entity": ("located in", "is in", "part of", "within"),
    "founded by": ("founded", "founder", "established"),
    "author": ("author", "wrote", "written by"),
    "cast member": ("cast", "starred", "actor", "actress"),
}


def norm(text):
    text = unicodedata.normalize("NFKC", str(text)).casefold()
    text = re.sub(r"[^\w\s]", " ", text)
    return " ".join(text.split())


def locate(text, needle):
    if not text or not needle:
        return None
    match = re.search(re.escape(str(needle)), text, re.IGNORECASE)
    return (match.start(), match.end()) if match else None


def doc_id(paragraph):
    passage = paragraph["title"] + "\n" + paragraph["paragraph_text"]
    return "chunk-" + hashlib.md5(passage.encode()).hexdigest()


def lexical_predicate_alignment(requested, extracted):
    req, ext = norm(requested), norm(extracted)
    if not req or not ext:
        return False
    req_tokens = {x for x in req.split() if x not in STOP and len(x) > 2}
    ext_tokens = {x for x in ext.split() if x not in STOP and len(x) > 2}
    if req_tokens and ext_tokens and any(a[:5] == b[:5] for a in req_tokens for b in ext_tokens):
        return True
    return any(cue in ext for cue in PRED_CUES.get(req, ()) if cue != "by")


def best_span(text, subject, obj):
    """Return a verbatim excerpt and offsets; do not infer relation truth."""
    spans = [(m.start(), m.end()) for m in re.finditer(r"[^.!?]+(?:[.!?]+|$)", text, re.DOTALL) if m.group().strip()]
    both = [(a, b) for a, b in spans if locate(text[a:b], subject) and locate(text[a:b], obj)]
    if both:
        a, b = min(both, key=lambda x: x[1] - x[0])
        return text[a:b], a, b, "SAME_SENTENCE"
    obj_hit, sub_hit = locate(text, obj), locate(text, subject)
    if obj_hit and sub_hit:
        left, right = min(obj_hit[0], sub_hit[0]), max(obj_hit[1], sub_hit[1])
        if right - left <= 700:
            a, b = max(0, left - 80), min(len(text), right + 80)
        else:
            a, b = max(0, obj_hit[0] - 130), min(len(text), obj_hit[1] + 170)
        return text[a:b], a, b, "SAME_DOCUMENT"
    if obj_hit:
        a, b = max(0, obj_hit[0] - 130), min(len(text), obj_hit[1] + 170)
        return text[a:b], a, b, "ANSWER_ONLY"
    if sub_hit:
        a, b = max(0, sub_hit[0] - 100), min(len(text), sub_hit[1] + 180)
        return text[a:b], a, b, "SUBJECT_ONLY"
    return text[:min(len(text), 300)], 0, min(len(text), 300), "NEITHER_LOCATED"


def explicit_step(step, answers):
    question = step["question"]
    if ">>" not in question:
        return None
    left, predicate = [x.strip() for x in question.split(">>", 1)]
    if not left or not predicate:
        return None
    if re.fullmatch(r"#(\d+)", left):
        ref = int(left[1:])
        if ref <= 0 or ref > len(answers):
            return None
        return answers[ref-1], predicate, "PRIOR_STEP_ANSWER", ref
    if "#" in left:
        return None
    return left, predicate, "LITERAL_ANNOTATED_SUBJECT", None


def openie_matches(triples, subject, obj):
    s, o = norm(subject), norm(obj)
    direct, inverse = [], []
    for triple in triples:
        if not isinstance(triple, list) or len(triple) != 3:
            continue
        a, p, b = triple
        if norm(a) == s and norm(b) == o:
            direct.append(triple)
        elif norm(a) == o and norm(b) == s:
            inverse.append(triple)
    return direct, inverse


def natural_candidate(step, answers, triples, title):
    question, answer = step["question"], step["answer"]
    refs = sorted(set(int(n) for n in re.findall(r"#(\d+)", question)))
    if len(refs) == 1 and refs[0] <= len(answers):
        subject = answers[refs[0]-1]
        direct, inverse = openie_matches(triples, subject, answer)
        if len(direct) == 1:
            return subject, direct[0][1], "OPENIE_BRIDGE_CANDIDATE_REVIEW", "subject_to_object", direct[0], refs
        if len(inverse) == 1:
            return subject, inverse[0][1], "OPENIE_BRIDGE_CANDIDATE_REVIEW", "inverse_in_source", inverse[0], refs
    # A natural subquestion can mention an entity in different roles. Only a
    # unique, surface-linked OpenIE candidate is retained; it remains review.
    candidates = []
    for triple in triples:
        if not isinstance(triple, list) or len(triple) != 3 or norm(triple[2]) != norm(answer):
            continue
        subject = triple[0]
        if locate(question, subject) or (norm(subject) == norm(title) and locate(question, title)):
            candidates.append(triple)
    unique = {(norm(a), norm(p), norm(b)): [a, p, b] for a, p, b in candidates}
    if len(unique) == 1:
        triple = next(iter(unique.values()))
        return triple[0], triple[1], "OPENIE_QUESTION_CANDIDATE_REVIEW", "subject_to_object", triple, refs
    return None, None, "DECOMPOSITION_ONLY", "UNKNOWN", None, refs


def main(out):
    out.mkdir(parents=True, exist_ok=True)
    raw = [json.loads(line) for line in RAW.open()]
    evaluated = {row["qid"]: row for row in (json.loads(line) for line in EVALUATED.open())}
    openie = {row["idx"]: row for row in json.load(OPENIE.open())["docs"]}
    assert len(raw) == len({r["id"] for r in raw}) == 2417
    assert len(evaluated) == 2413
    question_count = collections.Counter(norm(r["question"]) for r in raw)
    counts = collections.Counter()
    missing_openie = []
    missing_eval = []
    mismatch_native_docs = []
    output_path = out / "musique_relations.jsonl"
    with output_path.open("w") as handle:
        for qa in raw:
            qid = qa["id"]
            paragraphs = {p["idx"]: p for p in qa["paragraphs"]}
            steps = qa["question_decomposition"]
            answers = [step["answer"] for step in steps]
            native = evaluated.get(qid)
            supporting_ids = [doc_id(paragraphs[step["paragraph_support_idx"]]) for step in steps]
            if native:
                component = native["source_component_proxy_id"]
                if set(native["gold_doc_ids"]) != set(supporting_ids):
                    mismatch_native_docs.append(qid)
            else:
                component = "raw_support_docs_" + hashlib.sha256("|".join(sorted(set(supporting_ids))).encode()).hexdigest()[:16]
                missing_eval.append(qid)
            relations = []
            for hop, step in enumerate(steps, 1):
                paragraph = paragraphs[step["paragraph_support_idx"]]
                title, text = paragraph["title"], paragraph["paragraph_text"]
                did = doc_id(paragraph)
                cached = openie.get(did)
                triples = cached.get("extracted_triples", []) if cached else []
                if cached is None:
                    missing_openie.append((qid, did))
                previous_answers = answers[:hop-1]
                explicit = explicit_step(step, previous_answers)
                if explicit:
                    subject, predicate, source, ref = explicit
                    direction, matched = "subject_to_object", None
                    direct, inverse = openie_matches(triples, subject, step["answer"])
                    aligned = [triple for triple in direct if lexical_predicate_alignment(predicate, triple[1])]
                    matched = aligned[0] if aligned else direct[0] if direct else None
                    span, start, end, surface = best_span(text, subject, step["answer"])
                    if aligned and surface == "SAME_SENTENCE":
                        status = "OPENIE_ALIGNED_SUPPORT_CANDIDATE"
                    elif direct:
                        status = "OPENIE_ENDPOINTS_ONLY_REVIEW"
                    elif surface == "SAME_SENTENCE":
                        status = "ANNOTATED_CO_MENTION_REVIEW"
                    elif surface == "SAME_DOCUMENT":
                        status = "DOCUMENT_CO_MENTION_REVIEW"
                    elif surface == "ANSWER_ONLY":
                        status = "ANSWER_ONLY_REVIEW"
                    else:
                        status = "DECOMPOSITION_ONLY"
                    refs = [ref] if ref else []
                else:
                    subject, predicate, status, direction, matched, refs = natural_candidate(step, previous_answers, triples, title)
                    source = "OPENIE_NATURAL_SUBQUESTION" if subject else "UNRESOLVED_NATURAL_SUBQUESTION"
                    span, start, end, surface = best_span(text, subject, step["answer"])
                    if subject is not None and surface not in ("SAME_SENTENCE", "SAME_DOCUMENT"):
                        status = "DECOMPOSITION_ONLY"
                        subject, predicate, matched, direction = None, None, None, "UNKNOWN"
                relation = dict(subject=subject, predicate=predicate, object=step["answer"],
                                direction=direction, scope=None, scope_status="NOT_ANNOTATED",
                                hop=hop, intermediate_entity=step["answer"] if hop < len(steps) else None,
                                doc_id=did, doc_title=title, paragraph_support_idx=step["paragraph_support_idx"],
                                evidence_text=span, evidence_start=start, evidence_end=end,
                                support_status=status, supporting_paragraph_annotated=bool(paragraph["is_supporting"]),
                                subject_resolution=source, referenced_steps=refs,
                                step_question=step["question"], step_answer=step["answer"],
                                source_paragraph_text_sha256=hashlib.sha256(text.encode()).hexdigest(),
                                openie_document_available=cached is not None, openie_matched_triple=matched,
                                surface_relation=surface, predicate_alignment=bool(matched and predicate and lexical_predicate_alignment(predicate, matched[1])),
                                subject_title_disambiguation_hint=title if subject and norm(title).startswith(norm(subject) + " ") else None,
                                relation_support_is_human_verified=False)
                if text[start:end] != span:
                    raise ValueError(f"Excerpt span mismatch: {qid} hop={hop}")
                relations.append(relation)
                counts[status] += 1
                counts["openie_mapped_steps"] += cached is not None
                counts["explicit_steps"] += explicit is not None
                counts["natural_steps"] += explicit is None
            record = dict(dataset="musique", qid=qid, question=qa["question"],
                          gold_answer=qa["answer"], gold_answer_aliases=qa.get("answer_aliases", []),
                          evaluated=native is not None, source_component=component,
                          source_component_status="NATIVE_SOURCE_STRING_PROXY" if native else "RAW_SUPPORT_DOCUMENT_PROXY",
                          hops=len(steps), question_duplicate_count=question_count[norm(qa["question"])],
                          relation_path_status="ALL_STEPS_EXPLICIT_OR_UNIQUE_OPENIE_CANDIDATE" if all(r["subject"] and r["predicate"] for r in relations) else "PARTIAL_RELATION_PATH",
                          relations=relations)
            handle.write(json.dumps(record, ensure_ascii=False) + "\n")
            counts["qa"] += 1
            counts[f"qa_{len(steps)}hop"] += 1
            counts["qa_with_any_resolved_relation"] += any(r["subject"] and r["predicate"] for r in relations)
            counts["qa_all_steps_resolved_candidate"] += all(r["subject"] and r["predicate"] for r in relations)
    inventory = dict(dataset="musique", raw_validation_path=str(RAW), raw_validation_qa=len(raw),
                     native_evaluated_path=str(EVALUATED), native_evaluated_qa=len(evaluated),
                     raw_qa_without_native_evaluation=missing_eval,
                     raw_supporting_steps=sum(len(q["question_decomposition"]) for q in raw),
                     hop_count_qa_distribution={str(h): counts[f"qa_{h}hop"] for h in (2,3,4)},
                     openie_cache_path=str(OPENIE), openie_cached_docs=len(openie),
                     support_steps_with_openie=counts["openie_mapped_steps"],
                     support_steps_missing_openie=missing_openie,
                     explicit_decomposition_steps=counts["explicit_steps"],
                     natural_question_steps=counts["natural_steps"],
                     qa_with_any_resolved_relation=counts["qa_with_any_resolved_relation"],
                     qa_all_steps_resolved_candidate=counts["qa_all_steps_resolved_candidate"],
                     support_status_distribution={key: counts[key] for key in sorted(counts) if key in {
                         "OPENIE_ALIGNED_SUPPORT_CANDIDATE", "OPENIE_ENDPOINTS_ONLY_REVIEW", "ANNOTATED_CO_MENTION_REVIEW",
                         "DOCUMENT_CO_MENTION_REVIEW", "ANSWER_ONLY_REVIEW", "OPENIE_BRIDGE_CANDIDATE_REVIEW",
                         "OPENIE_QUESTION_CANDIDATE_REVIEW", "DECOMPOSITION_ONLY"}},
                     native_gold_doc_id_set_mismatch_qids=mismatch_native_docs,
                     note="Support paragraph annotation and OpenIE alignment are automatic source cues, not verified semantic relation entailment.")
    (out / "musique_inventory.json").write_text(json.dumps(inventory, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps({k: v for k, v in inventory.items() if k not in ("support_steps_missing_openie", "raw_qa_without_native_evaluation", "native_gold_doc_id_set_mismatch_qids")}, ensure_ascii=False))
    print("unrated_qids", missing_eval)
    print("native_doc_set_mismatch", len(mismatch_native_docs))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("out", type=pathlib.Path, nargs="?", default=ROOT / "runs/20261121_153500_hipporag2_shared_relation_mining")
    main(parser.parse_args().out.resolve())
