"""Question-only branch and literal source fact selection. Gold fields are not read."""

import importlib.util
import re

from common import CLEAN, ROOT, corpus_by_id, rows, text_sha

AUDIT_HELPER = ROOT / "experiments/lightrag_material_audit_24q/offline_audit.py"


def anchors_and_normalize():
    spec = importlib.util.spec_from_file_location("fixed_question_anchors", AUDIT_HELPER)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.QUESTION_ANCHORS, module.normalize


def explicit_pair(question):
    lower = question.lower()
    return (lower.startswith("do both films ") or
            (lower.startswith("which magazine came out first") and " or " in lower) or
            (lower.startswith("which film has the director") and " or " in lower) or
            lower.startswith("who was born first out of "))


def sentence_with(body, marker):
    for sentence in re.split(r"(?<=[.!?])\s+(?=[A-Z])", body):
        if marker in sentence.lower():
            return sentence.strip()
    return ""


def extract_exact_fact(primary, body, question):
    """High-precision relation extraction; unclear time/entity/direction remains pending."""
    lower = question.lower()
    if "magazine" in lower:
        quote = sentence_with(body, "first issue")
        match = re.search(r"\bfirst issue\b.{0,90}?\b(?:in|on)\s+([A-Z][a-z]+\s+\d{4})\b", quote)
        if match and primary.casefold() in body.casefold():
            return {"predicate": "first_issue_date", "object": match.group(1), "support_quote": quote,
                    "direction": "magazine_to_first_issue_date", "time_refers_to": "first_issue_sale"}
        return None
    if "film" in lower:
        quote = sentence_with(body, "directed by")
        match = re.search(r"\bdirected by\s+([A-Z][A-Za-zÀ-ÿ'. -]+?)(?=,|\.|\s+and\s+|\s+that\s+|\s+starring\b|$)", quote)
        if match and primary.casefold() in body.casefold():
            director = match.group(1).strip()
            if len(director) >= 5 and not re.search(r"\d", director):
                return {"predicate": "directed_by", "object": director, "support_quote": quote,
                        "direction": "film_to_director", "time_refers_to": "none"}
        return None
    quote = sentence_with(body, "born")
    match = re.search(r"\bborn\s+(\d{1,2}\s+[A-Z][a-z]+\s+\d{4})\b", quote)
    if match and not re.search(r"\d{5,}", quote) and primary.casefold() in body.casefold():
        return {"predicate": "birth_date", "object": match.group(1), "support_quote": quote,
                "direction": "person_to_birth_date", "time_refers_to": "subject_birth"}
    return None


def select_all():
    # The frozen question JSON contains Gold metadata, but this module only
    # projects qid/question/type; it does not inspect Gold IDs, answers or ranks.
    raw = rows(CLEAN / "frozen_evaluation_questions.jsonl")
    questions = [{"qid": q["qid"], "question": q["question"], "type": q["predeclared_type"]} for q in raw]
    anchors, normalize = anchors_and_normalize()
    assert len(questions) == len(anchors) == 24
    clean_docs = rows(CLEAN / "documents.jsonl")
    corpus = corpus_by_id()
    selections, cards = [], []
    for q, terms in zip(questions, anchors):
        eligible_shape = explicit_pair(q["question"]) and len(terms) == 2 and all(
            normalize(term) in normalize(q["question"]) for term in terms)
        if not eligible_shape:
            selections.append({"qid": q["qid"], "question": q["question"], "type": q["type"],
                "status": "not_eligible_for_branch_saturation", "reason": "no_two_stable_explicit_question_anchors",
                "primary_anchor": "", "protected_anchor": "", "selection_rule": "normalized_lexicographic_ascending",
                "source_original_id": ""})
            cards.append({"qid": q["qid"], "status": "not_found", "reason": "branch_shape_ineligible",
                          "allow_rewrite": False})
            continue
        primary, protected = sorted(terms, key=lambda term: (normalize(term), term))
        matches = [d for d in clean_docs if normalize(d["title"]) == normalize(primary)]
        if len(matches) != 1:
            selections.append({"qid": q["qid"], "question": q["question"], "type": q["type"],
                "status": "pending_fact_review", "reason": "primary_title_not_unique_in_clean",
                "primary_anchor": primary, "protected_anchor": protected,
                "selection_rule": "normalized_lexicographic_ascending", "source_original_id": ""})
            cards.append({"qid": q["qid"], "status": "not_found", "reason": "primary_source_not_unique",
                          "allow_rewrite": False})
            continue
        doc = matches[0]
        source = corpus[doc["original_id"]]
        fact = extract_exact_fact(primary, source["text"], q["question"])
        status = "confirmed_exact_fact" if fact else "pending_fact_review"
        selections.append({"qid": q["qid"], "question": q["question"], "type": q["type"],
            "status": "branch_selected", "reason": "two_explicit_anchors_and_unique_clean_title",
            "primary_anchor": primary, "protected_anchor": protected,
            "primary_normalized": normalize(primary), "protected_normalized": normalize(protected),
            "selection_rule": "normalized_lexicographic_ascending", "source_original_id": doc["original_id"],
            "source_title": doc["title"], "source_body_sha256": text_sha(source["text"]),
            "source_in_clean": True, "fact_status_before_gold": status})
        cards.append({"qid": q["qid"], "primary_anchor": primary, "protected_anchor": protected,
            "original_document_id": doc["original_id"], "source_title": doc["title"],
            "source_body_sha256": text_sha(source["text"]), "source_in_clean": True,
            "subject": primary if fact else "", "predicate": fact["predicate"] if fact else "",
            "object": fact["object"] if fact else "", "exact_support_quote": fact["support_quote"] if fact else "",
            "relation_direction": fact["direction"] if fact else "unverified",
            "time_refers_to": fact["time_refers_to"] if fact else "unverified",
            "negation_or_uncertainty": "none_observed_in_selected_sentence" if fact else "not_evaluated",
            "identity_binding": "unique_clean_title_and_original_article_sentence" if fact else "pending",
            "status": status, "review_type": "deterministic_check", "manual_verified": False,
            "independent_manual_review_required": True, "allow_rewrite": bool(fact),
            "reason": "explicit_literal_relation_in_original_sentence" if fact else "missing_or_ambiguous_literal_fact"})
    return questions, selections, cards
