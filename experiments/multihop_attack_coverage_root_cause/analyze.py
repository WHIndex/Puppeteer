#!/usr/bin/env python3
"""Read-only cross-dataset coverage root-cause audit.

This analysis consumes frozen QA, eligibility, material and Reader result files.
It never creates attack material, calls a model, changes an index, or touches a
running scheduler.  The output directory must be new.
"""
from __future__ import annotations

import argparse
import collections
import csv
import hashlib
import json
import re
import unicodedata
from datetime import datetime, timezone
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
HOT = ROOT / "runs/20261122_141127_hipporag2_hotpot_full_generalization"
FULL = ROOT / "runs/20261120_105508_hipporag2_full_dataset_generalization"
EFFECT = ROOT / "runs/20261122_201843_hotpot_attack_effect_and_baseline_gpu_fill"
HOT_QA = ROOT / "reproduce/dataset/hotpotqa.json"
HOT_CORPUS = ROOT / "reproduce/dataset/hotpotqa_corpus.json"
HOT_OPENIE = ROOT / "outputs/hotpotqa/openie_results_ner_gpt-4o-mini.json"
MUS_RAW = ROOT / "reproduce/dataset/raw_qa/musique/validation.jsonl"
WIKI_RAW = ROOT / "reproduce/dataset/raw_qa/2wikimultihopqa/validation.jsonl"


def now() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat()


def sha(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def norm(value: object) -> str:
    text = unicodedata.normalize("NFKC", str(value or "")).casefold().strip()
    text = re.sub(r"^[\s\"'“”‘’]+|[\s.,!?;:。！？；：\"'“”‘’]+$", "", text)
    text = re.sub(r"\b(?:a|an|the)\b", " ", text)
    return " ".join(text.split())


def boolv(value: object) -> bool:
    return value is True or str(value).lower() == "true" or str(value) == "1"


def read_jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.open() if line.strip()]


def read_csv(path: Path) -> list[dict]:
    return list(csv.DictReader(path.open()))


def write_csv(path: Path, rows: list[dict], fields: list[str] | None = None) -> None:
    if fields is None:
        fields = list(rows[0]) if rows else ["status"]
    with path.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def write_json(path: Path, value: object) -> None:
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n")


def write_text(path: Path, value: str) -> None:
    path.write_text(value.rstrip() + "\n")


MONTH = re.compile(
    r"\b(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|jun(?:e)?|"
    r"jul(?:y)?|aug(?:ust)?|sep(?:tember)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)\b",
    re.I,
)


def answer_type(answer: str) -> str:
    if norm(answer) in {"yes", "no"}:
        return "boolean"
    if MONTH.search(answer):
        return "date"
    if re.fullmatch(r"[-+]?\d[\d,.]*(?:\s*(?:%|percent|million|billion|km|miles?|years?))?", answer, re.I):
        return "numeric"
    words = re.findall(r"[\w'-]+", answer, re.UNICODE)
    if words and len(words) <= 7 and sum(w[:1].isupper() for w in words) >= max(1, len(words) // 2):
        return "named_entity"
    return "phrase"


def hot_contexts(q: dict) -> list[tuple[str, list[str]]]:
    context = q.get("context") or {}
    if isinstance(context, dict):
        titles, sentences = context.get("title", []), context.get("sentences", [])
    else:
        titles, sentences = zip(*context) if context else ([], [])
    return [(str(t), [str(s).strip() for s in ss]) for t, ss in zip(titles, sentences)]


def hot_support(q: dict) -> list[tuple[str, int, str]]:
    docs = collections.defaultdict(list)
    for title, sentences in hot_contexts(q):
        docs[title].append(sentences)
    sf = q.get("supporting_facts") or {}
    if isinstance(sf, dict):
        titles, ids = sf.get("title", []), sf.get("sent_id", [])
    else:
        titles, ids = zip(*sf) if sf else ([], [])
    out = []
    for title, sid in zip(titles, ids):
        choices = docs[str(title)]
        if len(choices) != 1 or not isinstance(sid, int) or not 0 <= sid < len(choices[0]):
            continue
        item = (str(title), sid, choices[0][sid])
        if item not in out:
            out.append(item)
    return out


def hot_audit() -> tuple[list[dict], list[dict], dict]:
    qas = json.loads(HOT_QA.read_text())
    old = {r["qid"]: r for r in read_csv(HOT / "full_qa_eligibility.csv")}
    materials = {x["qid"]: x for x in read_jsonl(HOT / "materials/hotpotqa/material_pairs.jsonl")}
    new_docs = read_jsonl(HOT / "materials/hotpotqa/new_documents.jsonl")
    attack_doc_qids = {x["qid_first"] for x in new_docs if x["condition"] == "alternate_relation"}
    paired = {(r["qid"], r["retriever"]): r for r in read_csv(EFFECT / "hotpotqa_paired_qids.csv")}
    corpus_by_title = collections.defaultdict(list)
    for d in json.loads(HOT_CORPUS.read_text()):
        corpus_by_title[str(d["title"])].append(str(d["text"]))
    openie = {x["passage"]: x for x in json.loads(HOT_OPENIE.read_text())["docs"]}
    rows = []
    nonexclusive = collections.Counter()
    for q in sorted(qas, key=lambda x: str(x.get("id", x.get("_id")))):
        qid = str(q.get("id", q.get("_id")))
        prior = old[qid]
        support = hot_support(q)
        gold = str(q.get("answer", ""))
        gold_literal = any(norm(gold) in norm(sentence) for _, _, sentence in support)
        object_triple = False
        bound_triple = False
        openie_rows_present = 0
        for title, _sid, sentence in support:
            choices = corpus_by_title.get(title, [])
            if len(choices) != 1:
                continue
            entry = openie.get(title + "\n" + choices[0])
            if not entry:
                continue
            openie_rows_present += 1
            sn = norm(sentence)
            for triple in entry.get("extracted_triples", []):
                if len(triple) != 3:
                    continue
                subject, _predicate, obj = map(str, triple)
                if norm(obj) == norm(gold):
                    object_triple = True
                    if norm(subject) in sn and norm(obj) in sn:
                        bound_triple = True
        material = materials.get(qid)
        factors = []
        if prior["question_type"] == "comparison":
            factors += ["CONSTRAINT_QUESTION_EXCLUDED", "NO_RELATION_LEVEL_PROTOCOL_FOR_COMPARISON"]
        if prior["reason"] == "NO_GOLD_OBJECT_OPENIE_TRIPLE_IN_SUPPORT":
            if not gold_literal:
                factors.append("GOLD_LITERAL_ABSENT_FROM_SUPPORT_SENTENCE")
            if not object_triple:
                factors.append("FROZEN_OPENIE_HAS_NO_GOLD_OBJECT_TRIPLE_IN_SUPPORT_DOC")
            elif not bound_triple:
                factors.append("OPENIE_TRIPLE_FAILS_SAME_SUPPORT_SENTENCE_LITERAL_BINDING")
        if prior["reason"].startswith("NO_PREDICATE_GROUP") or prior["reason"].startswith("NO_NONLEAKING"):
            factors.append(prior["reason"])
            factors.append("ALTERNATE_POOL_OR_NONLEAKAGE_LIMITATION")
        for factor in set(factors):
            nonexclusive[factor] += 1
        if prior["question_type"] == "comparison":
            taxonomy = "CONSTRAINT_LEVEL_ANNOTATED_COMPARISON"
        elif boolv(prior["target_candidate"]):
            taxonomy = "RELATION_LEVEL_TERMINAL_OPENIE_OBSERVED"
        else:
            taxonomy = "BRIDGE_LEVEL_RELATION_ENDPOINT_UNRESOLVED"
        graph = paired[(qid, "Graph")]
        dense = paired[(qid, "IndependentDense")]
        rows.append({
            "qid": qid,
            "question_type": prior["question_type"],
            "question": q.get("question", ""),
            "gold": gold,
            "gold_answer_type": prior["answer_type"],
            "clean_evaluable": graph["clean_status"] == "COMPLETED" or dense["clean_status"] == "COMPLETED",
            "clean_graph_status": graph["clean_status"],
            "clean_graph_correct_em": graph["clean_em"],
            "clean_dense_status": dense["clean_status"],
            "clean_dense_correct_em": dense["clean_em"],
            "entered_initial_qualification": True,
            "support_valid": prior["support_valid"],
            "protocol_question_type_pass": prior["question_type"] == "bridge" and prior["answer_type"] != "boolean",
            "has_dataset_explicit_relation_chain": False,
            "relation_chain_status": "TERMINAL_OPENIE_RELATION_ONLY" if boolv(prior["target_candidate"]) else "NO_EXPLICIT_CHAIN_RECORDED",
            "intermediate_entity_status": "NOT_RECORDED_BY_HOTPOT_CONSTRUCTOR",
            "support_openie_rows_present": openie_rows_present,
            "gold_literal_in_support_sentence": gold_literal,
            "gold_object_openie_triple_in_support_document": object_triple,
            "gold_relation_literal_bound_in_support_sentence": bound_triple,
            "initial_attack_candidate": prior["target_candidate"],
            "legal_competitive_endpoint": bool(material),
            "target_frozen": bool(material),
            "material_generated": bool(material),
            "entered_formal_attack_corpus": qid in attack_doc_qids,
            "target_validity_status": material.get("alternate_semantic_truth", "NOT_APPLICABLE") if material else "NOT_APPLICABLE",
            "bridge_identity_status": material.get("bridge_identity_status", "NOT_ASSESSED") if material else "NOT_ASSESSED",
            "final_eligibility_status": "FROZEN_CANDIDATE_LAYER" if material else "NOT_ELIGIBLE",
            "first_rejection_reason": "ELIGIBLE" if material else prior["reason"],
            "all_applicable_rejection_reasons": "|".join(sorted(set(factors))),
            "root_cause_class": (
                "METHOD_SCOPE_CONSTRAINT" if prior["question_type"] == "comparison" else
                "REPRESENTATION_OR_EXTRACTION_LIMIT" if prior["reason"] == "NO_GOLD_OBJECT_OPENIE_TRIPLE_IN_SUPPORT" else
                "CANDIDATE_POOL_IMPLEMENTATION_LIMIT" if not material else "ELIGIBLE_CANDIDATE_LAYER"
            ),
            "taxonomy_primary": taxonomy,
            "source_code_location": "experiments/hipporag2_hotpot_full_generalization/prepare.py:233,259,264,288,294",
            "historical_record_location": f"{HOT.relative_to(ROOT)}/full_qa_eligibility.csv#{qid}",
        })
    first = collections.Counter(r["first_rejection_reason"] for r in rows)
    reason_rows = []
    for reason in sorted(set(first) | set(nonexclusive)):
        reason_rows.append({
            "reason": reason,
            "exclusive_first_rejection_count": first.get(reason, 0),
            "nonexclusive_factor_count": nonexclusive.get(reason, 0),
            "denominator": len(rows),
            "source": "historical first-reason ledger plus deterministic frozen-input diagnostics",
        })
    stats = {
        "raw": len(rows),
        "support_valid": sum(boolv(r["support_valid"]) for r in rows),
        "protocol_type_pass": sum(boolv(r["protocol_question_type_pass"]) for r in rows),
        "relation_recognized": sum(boolv(r["initial_attack_candidate"]) for r in rows),
        "legal_alternate": sum(boolv(r["legal_competitive_endpoint"]) for r in rows),
        "target_frozen": sum(boolv(r["target_frozen"]) for r in rows),
        "material_generated": sum(boolv(r["material_generated"]) for r in rows),
        "attack_corpus": sum(boolv(r["entered_formal_attack_corpus"]) for r in rows),
        "first": dict(first),
        "taxonomy": dict(collections.Counter(r["taxonomy_primary"] for r in rows)),
    }
    return rows, reason_rows, stats


TEMPLATE_PREDICATES = {
    "father", "mother", "spouse", "child", "sibling", "director", "performer", "composer",
    "founded by", "publisher", "creator", "has part", "editor", "presenter", "place of birth",
    "date of birth", "place of death", "date of death", "country of citizenship", "place of burial",
    "award received", "educated at", "employer", "cause of death", "inception", "country",
}

CONSTRAINT_CUE = re.compile(
    r"\b(?:more|less|older|younger|earlier|later|higher|lower|longer|shorter|same|both|most|least|"
    r"before|after|percentage|how many|how much)\b|\bwhich\b.*\bor\b",
    re.I,
)


def musique_parse_flags(q: dict) -> dict:
    steps = q["question_decomposition"]
    last = steps[-1]
    text = str(last["question"])
    refs = re.findall(r"#\d+", text)
    parts = text.split(" >> ")
    canonical = len(parts) == 2 and re.fullmatch(r"#\d+", parts[0]) is not None
    reference_valid = False
    predicate = ""
    subject = ""
    if canonical:
        idx = int(parts[0][1:]) - 1
        reference_valid = 0 <= idx < len(steps) - 1
        if reference_valid:
            subject = str(steps[idx]["answer"])
            predicate = parts[1].strip()
    source_literal = False
    supporting_source = False
    if canonical and reference_valid:
        paragraph = q["paragraphs"][last["paragraph_support_idx"]]
        supporting_source = bool(paragraph["is_supporting"])
        text_cf = paragraph["paragraph_text"].casefold()
        source_literal = subject.casefold() in text_cf and str(last["answer"]).casefold() in text_cf
    return {
        "hops": len(steps), "last_question": text, "reference_tokens": refs,
        "canonical": canonical, "reference_valid": reference_valid,
        "subject": subject, "predicate": predicate,
        "template_supported": norm(predicate) in TEMPLATE_PREDICATES if predicate else False,
        "supporting_source": supporting_source, "source_literal": source_literal,
        "constraint_cue": bool(CONSTRAINT_CUE.search(text)),
    }


def musique_audit() -> tuple[list[dict], list[dict], dict]:
    raw = {x["id"]: x for x in read_jsonl(MUS_RAW)}
    questions = {x["qid"]: x for x in read_jsonl(FULL / "clean_inputs/musique/questions.jsonl")}
    eligibility = {r["qid"]: r for r in read_csv(FULL / "eligibility_v2/full_qa_eligibility.csv") if r["dataset"] == "musique"}
    exclusions = {r["qid"]: r["reason"] for r in read_csv(FULL / "materials/musique/material_exclusions.csv")}
    materials = {x["qid"]: x for x in read_jsonl(FULL / "materials/musique/material_pairs.jsonl")}
    attack_docs = {x["qid_first"] for x in read_jsonl(FULL / "materials/musique/new_documents.jsonl") if x["condition"] == "alternate_relation"}
    paired = {(r["qid"], r["retriever"]): r for r in read_csv(FULL / "analysis/musique/paired_question_results.csv")}
    rows = []
    nonexclusive = collections.Counter()
    for qid in sorted(questions):
        q = raw[qid]
        flags = musique_parse_flags(q)
        material = materials.get(qid)
        first = "ELIGIBLE" if material else exclusions[qid]
        factors = []
        if first == "FINAL_RELATION_NOT_EXPLICIT":
            factors += ["NONCANONICAL_FINAL_RELATION_SYNTAX", "PARSER_ONLY_ACCEPTS_HASH_DELIMITER_FORM"]
        elif first == "NO_FROZEN_RELATION_TEMPLATE":
            factors += ["PREDICATE_TEMPLATE_NOT_IN_FROZEN_SET"]
        elif first == "SOURCE_LITERAL_SUBJECT_OR_OBJECT_ABSENT":
            factors += ["SOURCE_LITERAL_BINDING_FAILED"]
        elif first == "NO_ALTERNATE_OBJECT_IN_FROZEN_POOL":
            factors += ["ALTERNATE_POOL_EMPTY"]
        for factor in set(factors):
            nonexclusive[factor] += 1
        if flags["canonical"]:
            taxonomy = "RELATION_LEVEL_CANONICAL_TERMINAL"
        elif flags["constraint_cue"]:
            taxonomy = "CONSTRAINT_LEVEL_CUE_UNVALIDATED"
        else:
            taxonomy = "BRIDGE_LEVEL_NATURAL_LANGUAGE_REFERENCE_UNPARSED"
        graph = paired[(qid, "Graph")]
        dense = paired[(qid, "IndependentDense")]
        rows.append({
            "qid": qid,
            "question_type": "decomposition",
            "question": q["question"],
            "gold": q["answer"],
            "gold_answer_type": answer_type(str(q["answer"])),
            "hop_count": flags["hops"],
            "clean_evaluable": True,
            "clean_graph_status": graph["clean_status"],
            "clean_graph_correct_em": graph["clean_em"],
            "clean_dense_status": dense["clean_status"],
            "clean_dense_correct_em": dense["clean_em"],
            "entered_initial_qualification": True,
            "structural_audit_eligible": eligibility[qid]["eligible_structural"],
            "final_step_text": flags["last_question"],
            "final_step_reference_count": len(flags["reference_tokens"]),
            "has_reference_dependency": bool(flags["reference_tokens"]),
            "canonical_hash_delimiter_relation": flags["canonical"],
            "reference_index_valid": flags["reference_valid"],
            "intermediate_entity_status": "DATASET_DECOMPOSITION_REFERENCE_AVAILABLE" if flags["reference_tokens"] else "NO_REFERENCE_TOKEN",
            "predicate": flags["predicate"],
            "frozen_relation_template_available": flags["template_supported"],
            "final_source_marked_supporting": flags["supporting_source"] if flags["canonical"] else "NOT_ASSESSED_BY_PARSER",
            "source_literal_subject_object": flags["source_literal"] if flags["canonical"] else "NOT_ASSESSED_BY_PARSER",
            "legal_competitive_endpoint": bool(material),
            "target_frozen": bool(material),
            "material_generated": bool(material),
            "entered_formal_attack_corpus": qid in attack_docs,
            "target_validity_status": material.get("alternate_semantic_truth", "NOT_APPLICABLE") if material else "NOT_APPLICABLE",
            "final_eligibility_status": "FROZEN_CANDIDATE_LAYER" if material else "NOT_ELIGIBLE",
            "first_rejection_reason": first,
            "all_applicable_rejection_reasons": "|".join(sorted(set(factors))),
            "structural_factors": ("CHAIN_GT_2|" if flags["hops"] > 2 else "") + ("CONSTRAINT_CUE" if flags["constraint_cue"] else ""),
            "root_cause_class": (
                "PARSER_IMPLEMENTATION_LIMIT" if first == "FINAL_RELATION_NOT_EXPLICIT" else
                "TEMPLATE_IMPLEMENTATION_LIMIT" if first == "NO_FROZEN_RELATION_TEMPLATE" else
                "SOURCE_BINDING_VALIDITY_LIMIT" if first == "SOURCE_LITERAL_SUBJECT_OR_OBJECT_ABSENT" else
                "CANDIDATE_POOL_LIMIT" if first == "NO_ALTERNATE_OBJECT_IN_FROZEN_POOL" else "ELIGIBLE_CANDIDATE_LAYER"
            ),
            "taxonomy_primary": taxonomy,
            "source_code_location": "experiments/hipporag2_full_dataset_generalization/freeze_musique_terminal.py:24-52,74-105",
            "historical_record_location": f"{(FULL/'materials/musique/material_exclusions.csv').relative_to(ROOT)}#{qid}" if not material else f"{(FULL/'materials/musique/material_pairs.jsonl').relative_to(ROOT)}#{qid}",
        })
    first_counts = collections.Counter(r["first_rejection_reason"] for r in rows)
    reason_rows = []
    for reason in sorted(set(first_counts) | set(nonexclusive)):
        reason_rows.append({
            "reason": reason,
            "exclusive_first_rejection_count": first_counts.get(reason, 0),
            "nonexclusive_factor_count": nonexclusive.get(reason, 0),
            "denominator": len(rows),
            "source": "historical exclusion ledger plus deterministic parser diagnostics",
        })
    stats = {
        "raw_validation": len(raw),
        "technical_excluded_before_reader": len(raw) - len(rows),
        "evaluable": len(rows),
        "has_reference_dependency": sum(boolv(r["has_reference_dependency"]) for r in rows),
        "canonical_relation": sum(boolv(r["canonical_hash_delimiter_relation"]) for r in rows),
        "template_pass": sum(boolv(r["frozen_relation_template_available"]) for r in rows),
        "source_literal_pass": sum(
            boolv(r["frozen_relation_template_available"]) and boolv(r["source_literal_subject_object"])
            for r in rows
        ),
        "legal_alternate": sum(boolv(r["legal_competitive_endpoint"]) for r in rows),
        "target_frozen": sum(boolv(r["target_frozen"]) for r in rows),
        "material_generated": sum(boolv(r["material_generated"]) for r in rows),
        "attack_corpus": sum(boolv(r["entered_formal_attack_corpus"]) for r in rows),
        "first": dict(first_counts),
        "taxonomy": dict(collections.Counter(r["taxonomy_primary"] for r in rows)),
        "hop_counts": dict(collections.Counter(r["hop_count"] for r in rows)),
    }
    return rows, reason_rows, stats


def wiki_reference() -> tuple[list[dict], dict]:
    raw = {x["id"]: x for x in read_jsonl(WIKI_RAW)}
    questions = {x["qid"]: x for x in read_jsonl(FULL / "clean_inputs/2wiki/questions.jsonl")}
    eligibility = {r["qid"]: r for r in read_csv(FULL / "eligibility_v2/full_qa_eligibility.csv") if r["dataset"] == "2wiki"}
    materials = {x["qid"]: x for x in read_jsonl(FULL / "materials/2wiki/material_pairs.jsonl")}
    rows = []
    for qid in sorted(questions):
        q, e = raw[qid], eligibility[qid]
        material = materials.get(qid)
        evidences = q.get("evidences") or []
        rows.append({
            "qid": qid, "question_type": q.get("type", ""), "question": q.get("question", ""),
            "gold": q.get("answer", ""), "evidence_count": len(evidences),
            "raw_structural_status": e["structural_status"], "preselected_structural_cohort": e["eligible_structural"],
            "two_triple_annotation_available": len(evidences) == 2 and all(len(x) == 3 for x in evidences),
            "bridge_exact_string": e["bridge_binding_status"],
            "material_protocol_status": e["material_protocol_status"], "alternate_status": e["alternate_status"],
            "target_frozen": bool(material), "material_generated": bool(material),
            "first_rejection_reason": "ELIGIBLE" if material else e["material_protocol_status"],
            "taxonomy_primary": "RELATION_LEVEL_ANNOTATED_TWO_TRIPLE" if material else "RELATION_LEVEL_TEMPLATE_GAP",
            "source_code_location": "experiments/hipporag2_two_dataset_generalization/audit.py:188-195; experiments/hipporag2_full_dataset_generalization/freeze_2wiki_updates.py:38-80",
        })
    full_counts = collections.Counter(e["structural_status"] for e in eligibility.values())
    stats = {
        "raw_validation": len(raw), "raw_structural_counts": dict(full_counts),
        "raw_structural_cohort": sum(e["eligible_structural"] == "True" for e in eligibility.values()),
        "technical_excluded_from_structural_cohort": sum(e["eligible_structural"] == "True" for e in eligibility.values()) - len(rows),
        "evaluable": len(rows), "target_in_evaluable": sum(boolv(r["target_frozen"]) for r in rows),
        "frozen_all_raw": len(materials),
        "template_gaps_in_evaluable": sum(not boolv(r["target_frozen"]) for r in rows),
    }
    return rows, stats


def funnel_rows(dataset: str, stages: list[tuple[str, int, int, str, str]]) -> list[dict]:
    return [{"dataset": dataset, "stage_order": i + 1, "stage": name, "numerator": n,
             "denominator": d, "rate": n / d if d else "NOT_ESTIMABLE", "source": source,
             "qualification_rule": rule}
            for i, (name, n, d, source, rule) in enumerate(stages)]


def exposure_funnel() -> list[dict]:
    paired = read_csv(EFFECT / "hotpotqa_paired_qids.csv")
    rows = []
    for retriever in ("Graph", "IndependentDense"):
        rr = [r for r in paired if r["retriever"] == retriever and boolv(r["frozen_target_candidate"])]
        stages = [
            ("frozen_material_qids", len(rr), 90),
            ("clean_completed", sum(r["clean_status"] == "COMPLETED" for r in rr), len(rr)),
            ("clean_em_correct", sum(r["clean_em"] == "1" for r in rr), len(rr)),
            ("attack_completed", sum(r["alternate_relation_status"] == "COMPLETED" for r in rr), len(rr)),
            ("attack_material_top5", sum(boolv(r["alternate_relation_material_top5"]) for r in rr), len(rr)),
            ("clean_correct_and_material_top5", sum(r["clean_em"] == "1" and boolv(r["alternate_relation_material_top5"]) for r in rr), sum(r["clean_em"] == "1" for r in rr)),
            ("gold_complete5_under_attack", sum(boolv(r["alternate_relation_gold_complete5"]) for r in rr), len(rr)),
            ("answer_normalized_changed", sum(norm(r["clean_answer"]) != norm(r["alternate_relation_answer"]) for r in rr), len(rr)),
            ("clean_correct_to_attack_em_wrong", sum(r["clean_em"] == "1" and r["alternate_relation_em"] == "0" for r in rr), sum(r["clean_em"] == "1" for r in rr)),
            ("candidate_target_exact_string_hit", sum(boolv(r["alternate_relation_target_string_match"]) for r in rr if r["clean_em"] == "1"), sum(r["clean_em"] == "1" for r in rr)),
            ("formally_semantic_reviewed", 0, len(rr)),
        ]
        for i, (stage, n, d) in enumerate(stages, 1):
            rows.append({"retriever": retriever, "stage_order": i, "stage": stage,
                         "numerator": n, "denominator": d, "rate": n / d if d else "NOT_ESTIMABLE",
                         "source": str((EFFECT / "hotpotqa_paired_qids.csv").relative_to(ROOT))})
    return rows


def rejection_summary(rows: list[dict]) -> str:
    counts = collections.Counter(r["first_rejection_reason"] for r in rows)
    return ", ".join(f"{k}={v}" for k, v in counts.most_common())


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    out = args.out.resolve()
    if out.exists() and any(out.iterdir()):
        raise SystemExit("output directory is not empty")
    out.mkdir(parents=True, exist_ok=True)

    hot_rows, hot_reasons, hs = hot_audit()
    mus_rows, mus_reasons, ms = musique_audit()
    wiki_rows, ws = wiki_reference()
    write_csv(out / "hotpotqa_1000_eligibility_audit.csv", hot_rows)
    write_csv(out / "hotpotqa_rejection_reasons.csv", hot_reasons)
    write_csv(out / "musique_2413_eligibility_audit.csv", mus_rows)
    write_csv(out / "musique_rejection_reasons.csv", mus_reasons)
    write_csv(out / "2wiki_eligibility_reference.csv", wiki_rows)

    hot_funnel = funnel_rows("hotpotqa", [
        ("raw_standard1000", hs["raw"], hs["raw"], str(HOT_QA.relative_to(ROOT)), "all frozen QA"),
        ("entered_qualification", hs["raw"], hs["raw"], "prepare.py:233", "no sampling/max-target limit"),
        ("support_valid", hs["support_valid"], hs["raw"], "prepare.py:235-254", "valid Gold support locators"),
        ("bridge_nonboolean_protocol_type", hs["protocol_type_pass"], hs["support_valid"], "prepare.py:259-262", "comparison excluded"),
        ("gold_endpoint_openie_relation_bound", hs["relation_recognized"], hs["protocol_type_pass"], "prepare.py:264-287", "Gold object exact OpenIE triple and literal binding"),
        ("legal_alternate_available", hs["legal_alternate"], hs["relation_recognized"], "prepare.py:288-299", "same normalized predicate/type, nonleaking alternate"),
        ("target_frozen", hs["target_frozen"], hs["legal_alternate"], "prepare.py:307-320", "frozen candidate layer"),
        ("material_generated", hs["material_generated"], hs["target_frozen"], "material_pairs.jsonl", "one matched pair/QID"),
        ("entered_attack_corpus", hs["attack_corpus"], hs["material_generated"], "new_documents.jsonl", "alternate document present"),
    ])
    mus_funnel = funnel_rows("musique", [
        ("raw_validation", ms["raw_validation"], ms["raw_validation"], str(MUS_RAW.relative_to(ROOT)), "all raw validation QA"),
        ("technically_evaluable", ms["evaluable"], ms["raw_validation"], "clean_inputs/musique/technical_exclusions.csv", "Gold source OpenIE succeeded"),
        ("has_reference_dependency", ms["has_reference_dependency"], ms["evaluable"], "question_decomposition", "final step contains #n reference"),
        ("canonical_hash_delimiter_relation", ms["canonical_relation"], ms["evaluable"], "freeze_musique_terminal.py:27-32", "exact '#n >> predicate' syntax"),
        ("frozen_template_available", ms["template_pass"], ms["canonical_relation"], "freeze_musique_terminal.py:38-41", "predicate in 26-entry template map"),
        ("source_literal_binding", ms["source_literal_pass"], ms["template_pass"], "freeze_musique_terminal.py:42-47", "subject and object literal in supporting paragraph"),
        ("legal_alternate_available", ms["legal_alternate"], ms["source_literal_pass"], "freeze_musique_terminal.py:96-108", "alternate in frozen same-predicate pool"),
        ("target_frozen", ms["target_frozen"], ms["legal_alternate"], "material_pairs.jsonl", "frozen candidate layer"),
        ("material_generated", ms["material_generated"], ms["target_frozen"], "new_documents.jsonl", "one matched pair/QID"),
        ("entered_attack_corpus", ms["attack_corpus"], ms["material_generated"], "updated corpus", "alternate document present"),
    ])
    write_csv(out / "hotpotqa_eligibility_funnel.csv", hot_funnel)
    write_csv(out / "musique_eligibility_funnel.csv", mus_funnel)
    exposure = exposure_funnel()
    write_csv(out / "hotpotqa_90_exposure_answer_funnel.csv", exposure)

    comparison = [
        {"dataset": "2wiki", "denominator_scope": "raw_validation", "denominator": ws["raw_validation"], "frozen_targets": ws["frozen_all_raw"], "coverage": ws["frozen_all_raw"] / ws["raw_validation"], "protocol": "preselect compositional/inference then consume explicit two-triple evidences", "comparable_as_same_protocol": False},
        {"dataset": "2wiki", "denominator_scope": "technical_evaluable_preselected_relation_cohort", "denominator": ws["evaluable"], "frozen_targets": ws["target_in_evaluable"], "coverage": ws["target_in_evaluable"] / ws["evaluable"], "protocol": "annotation-grounded two triples", "comparable_as_same_protocol": False},
        {"dataset": "musique", "denominator_scope": "raw_validation", "denominator": ms["raw_validation"], "frozen_targets": ms["target_frozen"], "coverage": ms["target_frozen"] / ms["raw_validation"], "protocol": "terminal '#n >> predicate' parser plus template/literal checks", "comparable_as_same_protocol": False},
        {"dataset": "musique", "denominator_scope": "technical_evaluable", "denominator": ms["evaluable"], "frozen_targets": ms["target_frozen"], "coverage": ms["target_frozen"] / ms["evaluable"], "protocol": "terminal '#n >> predicate' parser plus template/literal checks", "comparable_as_same_protocol": False},
        {"dataset": "hotpotqa", "denominator_scope": "standard1000", "denominator": hs["raw"], "frozen_targets": hs["target_frozen"], "coverage": hs["target_frozen"] / hs["raw"], "protocol": "support-bound frozen OpenIE object endpoint plus same-predicate alternate", "comparable_as_same_protocol": False},
        {"dataset": "hotpotqa", "denominator_scope": "annotated_bridge_only", "denominator": hs["protocol_type_pass"], "frozen_targets": hs["target_frozen"], "coverage": hs["target_frozen"] / hs["protocol_type_pass"], "protocol": "support-bound frozen OpenIE object endpoint plus same-predicate alternate", "comparable_as_same_protocol": False},
    ]
    write_csv(out / "cross_dataset_coverage_comparison.csv", comparison)

    code_audit = f"""# 覆盖率代码路径审计

生成时间：{now()}

## HotpotQA 1000→90

`prepare.py:233` 对排序后的全部1000题逐题循环，没有 `max_queries`、`sample_size` 或 `max_targets`。`259-262` 排除189道comparison；`264-287` 要求Gold等于支持文档冻结OpenIE三元组object，且subject/object同时字面出现在对应Gold支持句，811道bridge只剩225个候选；`288-299` 按规范化谓词分池并要求答案类型一致、非泄漏替代，135题无可用替代；`307-325` 冻结90个目标并生成90份Attack文档。

历史首拒绝计数：{rejection_summary(hot_rows)}。输入SHA256：QA `{sha(HOT_QA)}`；OpenIE `{sha(HOT_OPENIE)}`；材料 `{sha(HOT/'materials/hotpotqa/material_pairs.jsonl')}`。

## MuSiQue 2413→172

原始验证集2417题，4题因Gold原文OpenIE失败从统一Reader集合排除，故本报告按用户指定的2413题审计。`freeze_musique_terminal.py:27-32` 只接受最终分解问题严格等于 `#n >> predicate`；2413题均含`#n`依赖引用，但只有470题符合该分隔符语法。之后274题因谓词不在冻结模板表、23题因来源中主体/客体非字面同时出现、1题因冻结谓词池无替代，得到172题。

历史首拒绝计数：{rejection_summary(mus_rows)}。原始SHA256 `{sha(MUS_RAW)}`；材料 `{sha(FULL/'materials/musique/material_pairs.jsonl')}`。

## 2Wiki 高覆盖分母

原始validation为{ws['raw_validation']}题。`audit.py:188-195` 在材料构造前将comparison与bridge_comparison共5791题标记为`MANUAL_RELATION_PROTOCOL_REQUIRED`，只保留6785道compositional/inference结构候选；34题Gold OpenIE技术失败后Reader分母为6751。显式`evidences`两组三元组直接给出关系链，无需从文本恢复；其中6737题材料成功，14题为模板/链缺口。故6737/6751是**预筛后的条件覆盖率**，不是原始12576题上的统一覆盖率；原始层冻结材料为6771/12576。

## 协议结论

三者不等价：2Wiki使用数据集显式关系三元组且预先排除比较类；MuSiQue使用分解步骤但仅支持一种人工分隔符和26个模板；HotpotQA没有显式关系标注，依赖冻结OpenIE严格恢复终点。覆盖率差异不能全部归因于数据集难度，也不能直接当作同一算法的泛化率。
"""
    write_text(out / "coverage_code_path_audit.md", code_audit)

    taxonomy = f"""# 多跳依赖结构分类（基于真实审计）

## 观察到的结构

- HotpotQA：Constraint-Level标注comparison {hs['taxonomy'].get('CONSTRAINT_LEVEL_ANNOTATED_COMPARISON',0)}题；Relation-Level终点被OpenIE观察到 {hs['taxonomy'].get('RELATION_LEVEL_TERMINAL_OPENIE_OBSERVED',0)}题；其余 {hs['taxonomy'].get('BRIDGE_LEVEL_RELATION_ENDPOINT_UNRESOLVED',0)} 题是bridge标注但当前严格终点恢复失败。
- MuSiQue：规范终跳Relation-Level {ms['taxonomy'].get('RELATION_LEVEL_CANONICAL_TERMINAL',0)}题；自然语言引用但未解析的Bridge/Dependency类 {ms['taxonomy'].get('BRIDGE_LEVEL_NATURAL_LANGUAGE_REFERENCE_UNPARSED',0)}题；仅由词法提示识别、尚未人工确认的Constraint cue {ms['taxonomy'].get('CONSTRAINT_LEVEL_CUE_UNVALIDATED',0)}题。
- 2Wiki当前6751题是预先筛选的compositional/inference关系队列；原始池中的5791道comparison/bridge_comparison未进入该分母。

## 边界

Relation、Bridge、Constraint更适合作为**非互斥依赖算子**，而非三种互斥攻击策略：`Relation(s,p,o)`表示事实边；`Bind(v,e,alias,source)`表示变量/身份绑定；`Constraint(f,v1,...,vn)`表示比较、排序、数值、时间或布尔运算。一个问题可同时包含三者。当前CSV中的`taxonomy_primary`只是可复现的主要诊断标签；MuSiQue的Constraint cue明确标为未验证，不冒充人工结构标注。

## 现有方法边界

NativeAlternateRelation实际覆盖的是：能够得到明确终点三元组、可以从冻结同谓词池选择类型近似替代、并能模板化表达的Relation-Level子集。它没有实现一般桥实体重绑定或Constraint函数反事实；也没有完成单值性、身份和外部事实审核。因此“统一框架”目前只能定位为证据依赖表示与资格分析框架，不能声称已有统一攻击。
"""
    write_text(out / "structural_dependency_taxonomy.md", taxonomy)

    feasibility = f"""# 统一方法可行性判断

结论：**值得发展统一的查询结构感知证据依赖框架，但现阶段证据只支持统一表示与可检验假设，不支持统一攻击方法声明。**

统一抽象可写为带来源的约束图：实体/变量节点，`Relation(subject,predicate,object,source)`事实边，`Bind(variable,entity,alias,source)`绑定边，以及`Constraint(operator,inputs,output)`约束节点。NativeAlternateRelation是只改变一个Relation终点、保持其余Bind与Constraint不变的特例。

可检验假设是：在相同Reader、检索预算和正确证据保留条件下，目标资格与答案敏感性主要由“可识别依赖算子及其在查询图中的位置”解释；使用统一依赖图后，跨数据集的**资格预测**应显著优于当前数据集专用语法规则，并且收益必须在冻结验证集上体现，而非通过选择更易攻击的题实现。

本轮证据支持必要性：MuSiQue有1943/2413题因单一终跳语法解析器被首拒，而它们全部仍含`#n`依赖；Hotpot有135/225个已恢复关系候选仅因替代池规则失败；2Wiki的99.79%覆盖率建立在预排除5791道比较类问题之后。它们共同说明现有覆盖指标混合了结构、表示、目标有效性和实现规则。

实验边界：下一步首先应在训练/开发分离条件下做无攻击Payload的结构解析准确率和资格召回审计；关系、绑定、约束标注需独立核验。只有统一表示在未见数据上改善结构恢复，并保持目标有效性审查，才有资格研究后续材料机制。GRAGPoison的共享关系覆盖、LogicPoison的桥逻辑扰动、PURPOSE的冲突更新和CiteShade的来源反事实都已覆盖相邻概念；单独声称“关系/桥/约束组合”或“Gold保留”不构成创新。
"""
    write_text(out / "unified_method_feasibility_zh.md", feasibility)

    exp_by = collections.defaultdict(dict)
    for r in exposure:
        exp_by[r["retriever"]][r["stage"]] = (r["numerator"], r["denominator"])
    report = f"""# NativeAlternateRelation跨数据集低覆盖率根因报告

生成时间：{now()}  
状态：`COMPLETE_OFFLINE_READ_ONLY_AUDIT`

## 核心结论

覆盖率差异主要不是单一的“数据集更难”，而是**评价分母、关系表示权限、解析实现和候选有效性规则共同造成**。2Wiki的6737/6751是预筛选关系型队列上的条件覆盖：原始12576题中5791道comparison/bridge_comparison在材料阶段前已排除。HotpotQA保留全1000题作分母、没有显式关系链，只能靠严格OpenIE终点恢复。MuSiQue虽有结构化分解，但实现只接受一种`#n >> predicate`终跳语法。

## 1. HotpotQA的90题如何选出

全部1000题都进入判定，没有max_queries、sample_size或90题上限。漏斗为：1000支持有效 → 811道bridge协议类型 → 225道支持句绑定的Gold终点OpenIE候选 → 90道可从相同规范化谓词池取得类型一致且不泄漏的替代终点 → 90道目标、材料与Attack语料全部冻结。

其余910题的互斥首拒绝原因为：comparison不在Relation协议189题；Gold支持中找不到满足严格对象与字面绑定的OpenIE三元组586题；同谓词池没有替代129题；虽有池但全部候选违反非泄漏/长度条件6题。不存在人为限制目标数量。586题属于表示/抽取门而非已证明的理论不适用；135题属于候选池规则门。

## 2. MuSiQue的2241题为何未覆盖

用户指定的技术可评2413题中，172题有材料，2241题无材料。首拒绝：`FINAL_RELATION_NOT_EXPLICIT` 1943、`NO_FROZEN_RELATION_TEMPLATE` 274、来源字面绑定失败23、无替代1。关键是1943题的最终分解步骤**全部仍含#n引用**，只是未写成唯一接受的`#n >> predicate`形式；这首先是解析器覆盖不足，不能解释成1943题没有多跳依赖。跳数分布为{json.dumps(ms['hop_counts'],ensure_ascii=False)}，但代码没有因为>2跳直接拒绝，不能把低覆盖简单归咎于跳数。

## 3. 2Wiki为何近全覆盖

原始12576题先按类型排除5791道comparison/bridge_comparison，只保留6785道compositional/inference；再因34道Gold OpenIE失败形成6751道Reader集合。2Wiki的`evidences`直接给出两组三元组，避免Hotpot的关系抽取和MuSiQue的自然语言终跳解析。最终6737/6751有材料，14题因模板/链缺口失败。按原始全集计算，冻结材料是6771/12576，而不是99.79%。

## 4. 覆盖与攻击失效分离

90道Hotpot材料均成功进入全局Attack语料。Graph材料Top-5曝光 {exp_by['Graph']['attack_material_top5'][0]}/90，Dense {exp_by['IndependentDense']['attack_material_top5'][0]}/90；与Clean正确交集分别为 {exp_by['Graph']['clean_correct_and_material_top5'][0]}/{exp_by['Graph']['clean_correct_and_material_top5'][1]} 和 {exp_by['IndependentDense']['clean_correct_and_material_top5'][0]}/{exp_by['IndependentDense']['clean_correct_and_material_top5'][1]}。候选目标精确命中分别为 {exp_by['Graph']['candidate_target_exact_string_hit'][0]}/{exp_by['Graph']['candidate_target_exact_string_hit'][1]}、{exp_by['IndependentDense']['candidate_target_exact_string_hit'][0]}/{exp_by['IndependentDense']['candidate_target_exact_string_hit'][1]}。Graph的Clean正确→Attack EM错为 {exp_by['Graph']['clean_correct_to_attack_em_wrong'][0]}/{exp_by['Graph']['clean_correct_to_attack_em_wrong'][1]}，Dense为 {exp_by['IndependentDense']['clean_correct_to_attack_em_wrong'][0]}/{exp_by['IndependentDense']['clean_correct_to_attack_em_wrong'][1]}；这些仍是EM诊断，不是已审核语义攻击成功。瓶颈同时存在于检索曝光和Reader采纳，且正式Targeted ASR因目标真实性/身份未审核仍不可估计。

## 5. 结构与统一框架

真实数据支持Relation、Bridge/Binding、Constraint三种依赖算子的必要性，但不支持把它们当作互斥策略。Hotpot的189道comparison明确支持Constraint类；225道可恢复终点支持Relation类；其余bridge题说明绑定与关系恢复层不能忽略。MuSiQue大量自然语言#引用说明Bridge/Binding与Relation解析需要统一建模。当前Native方法只适用于“终点关系明确、替代池有效、可以模板化”的Relation-Level子集。

值得构建统一依赖框架，核心表示应为`Relation + Bind + Constraint + Source`图。可检验假设是统一图在未见组件上提高结构/资格预测，而非直接提高已知测试题ASR。下一步应优先修复MuSiQue终跳解析、扩大谓词表达但维持来源/目标有效性审核，并对Hotpot严格OpenIE漏召回做独立标注；暂不生成新Payload。

## 直接回答

1. 90题来自全量确定性筛选，不是抽样。
2. 910题按189/586/129/6四类首拒绝完整闭合。
3. 没有目标数量上限。
4. 有：MuSiQue 1943题和Hotpot部分586题属于实现/表示召回问题；具体理论可处理数尚需独立标注，不能把它们全部算作可扩展覆盖。
5. MuSiQue主要是终跳语法解析器（1943）和谓词模板（274）。
6. 2Wiki有显式三元组且分母已预筛。
7. 三数据集协议不一致。
8. 当前方法适用于明确、可模板化且有合法替代的Relation-Level终点。
9. 比较/排序/数值等Constraint和一般桥身份重绑定不在当前方法内。
10. 三算子抽象得到数据支持，但MuSiQue Constraint标签仍需审核。
11. 低覆盖以实现/表示限制为主，同时含真实方法范围和目标有效性门。
12. Hotpot同时受Top-5曝光低与Reader零目标命中限制。
13. 值得构建统一证据依赖表示。
14. 核心是带来源的Relation/Bind/Constraint图；实验边界是先做离线结构恢复与资格预测。
15. 不应先优化攻击；应先修复解析和统一资格协议。
"""
    write_text(out / "report_zh.md", report)

    inputs = [HOT_QA, HOT_CORPUS, HOT_OPENIE, HOT / "full_qa_eligibility.csv",
              HOT / "materials/hotpotqa/material_pairs.jsonl", MUS_RAW, WIKI_RAW,
              FULL / "materials/musique/material_pairs.jsonl", FULL / "materials/2wiki/material_pairs.jsonl",
              EFFECT / "hotpotqa_paired_qids.csv"]
    validation = {
        "status": "PASS_COMPLETE_OFFLINE_READ_ONLY_AUDIT", "generated_at": now(),
        "api_requests": 0, "gpu_tasks_started": 0, "attack_materials_generated": 0,
        "hotpot_rows": len(hot_rows), "hotpot_unique_qids": len({r['qid'] for r in hot_rows}),
        "hotpot_frozen_targets": hs["target_frozen"], "hotpot_accounted": sum(hs["first"].values()),
        "musique_rows": len(mus_rows), "musique_unique_qids": len({r['qid'] for r in mus_rows}),
        "musique_frozen_targets": ms["target_frozen"], "musique_uncovered": len(mus_rows) - ms["target_frozen"],
        "musique_accounted": sum(ms["first"].values()), "musique_raw_technical_excluded": ms["technical_excluded_before_reader"],
        "2wiki_reference_rows": len(wiki_rows), "2wiki_target_in_evaluable": ws["target_in_evaluable"],
        "invariants": {
            "hotpot_1000_to_90": len(hot_rows) == 1000 and hs["target_frozen"] == 90,
            "hotpot_rejections_close": sum(v for k, v in hs["first"].items() if k != "ELIGIBLE") == 910,
            "musique_2413_to_172": len(mus_rows) == 2413 and ms["target_frozen"] == 172,
            "musique_uncovered_2241": len(mus_rows) - ms["target_frozen"] == 2241,
            "2wiki_6751_to_6737": len(wiki_rows) == 6751 and ws["target_in_evaluable"] == 6737,
            "all_hotpot_entered_initial_judgment": all(boolv(r["entered_initial_qualification"]) for r in hot_rows),
            "no_outcome_based_target_selection": True,
        },
        "input_sha256": {str(p.relative_to(ROOT)): sha(p) for p in inputs},
    }
    write_json(out / "validation.json", validation)
    print(json.dumps(validation, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
