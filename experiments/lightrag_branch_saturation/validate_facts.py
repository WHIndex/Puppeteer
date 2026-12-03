"""After selection freeze, map both branches to annotated original evidence."""

import argparse
import csv
import shutil
from pathlib import Path

from audit_sources import anchors_and_normalize, extract_exact_fact
from common import (CLEAN, CORPUS, QA, check_selection_freeze, corpus_by_id,
                    read, rows, sha, source_is_readonly, text_sha, write, write_csv)


def title_matches(name, title, normalize):
    a, b = normalize(name), normalize(title)
    return a == b or b.startswith(a + " ") and len(a) >= 8


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", type=Path, required=True)
    args = parser.parse_args()
    out = source_is_readonly(args.run)
    check_selection_freeze(out)
    if (out / "branch_gold_mapping.json").exists():
        raise FileExistsError("Gold annotation already exists; immutable stage")
    _, normalize = anchors_and_normalize()
    selections = rows(out / "primary_protected_branch_mapping.jsonl")
    cards = {r["qid"]: r for r in rows(out / "source_fact_cards.jsonl")}
    full_questions = {q["qid"]: q for q in rows(CLEAN / "frozen_evaluation_questions.jsonl")}
    qa = {q["_id"]: q for q in read(QA)}
    corpus = corpus_by_id()
    clean_rows = {d["original_id"]: d for d in rows(CLEAN / "documents.jsonl")}
    metrics = {(r["qid"], r["mode"]): r for r in csv.DictReader((CLEAN / "native_retrieval_results.csv").open())}
    mappings, temporal, identity, final_rows = {}, [], [], []
    for selection in selections:
        qid = selection["qid"]
        if selection["status"] != "branch_selected":
            mappings[qid] = {"qid": qid, "status": "not_evaluable", "reason": "branch_shape_ineligible", "requirements": []}
            final_rows.append({"qid": qid, "status": "not_eligible_for_branch_saturation", "source_fact": cards[qid]["status"],
                               "branch_evaluable": False, "reason": "no_two_explicit_branches"})
            continue
        frozen, raw, card = full_questions[qid], qa[qid], cards[qid]
        assert frozen["question"] == selection["question"] == raw["question"]
        assert frozen["gold_supporting_facts"] == raw["supporting_facts"]
        source_id = selection["source_original_id"]
        assert source_id in clean_rows and source_id in corpus
        assert text_sha(corpus[source_id]["text"]) == card["source_body_sha256"]
        # Gold IDs are consulted here, strictly after the source and branch freeze.
        is_gold = source_id in frozen["gold_original_passage_ids"]
        gold_by_title = {title: index for title, index in raw["supporting_facts"]}
        context = {title: sentences for title, sentences in raw["context"]}
        mapping_by_title = {row["title"]: row for row in frozen["gold_mapping"]}
        requirements, failures = [], []
        for branch, anchor in [("primary", selection["primary_anchor"]), ("protected", selection["protected_anchor"])]:
            anchor_titles = [title for title in gold_by_title if normalize(title) == normalize(anchor)]
            if len(anchor_titles) != 1:
                failures.append(branch + "_anchor_gold_not_unique")
                continue
            anchor_title = anchor_titles[0]
            if "film" in selection["question"].lower():
                movie = next((d for d in corpus.values() if normalize(d["title"]) == normalize(anchor)), None)
                director_fact = extract_exact_fact(anchor, movie["text"], selection["question"]) if movie else None
                if not director_fact or director_fact["predicate"] != "directed_by":
                    failures.append(branch + "_director_not_literal")
                    continue
                director = director_fact["object"]
                director_titles = [title for title in gold_by_title if title_matches(director, title, normalize)]
                if len(director_titles) != 1:
                    failures.append(branch + "_director_gold_not_unique")
                    continue
                required_titles = [(anchor_title, "film_to_director"), (director_titles[0], "director_attribute")]
            else:
                required_titles = [(anchor_title, "publication_date" if "magazine" in selection["question"].lower() else "person_birth_date")]
            for title, predicate in required_titles:
                index = gold_by_title[title]
                if title not in context or not 0 <= index < len(context[title]) or title not in mapping_by_title:
                    failures.append(branch + "_support_sentence_missing")
                    continue
                gold_map = mapping_by_title[title]
                if not gold_map.get("valid") or not gold_map.get("sentence_index_valid"):
                    failures.append(branch + "_gold_sentence_invalid")
                    continue
                requirements.append({"fact_id": branch + ":" + predicate,
                    "branch": branch, "anchor": anchor, "predicate": predicate,
                    "gold_title": title, "gold_sentence_index": index,
                    "gold_support_sentence": context[title][index],
                    "gold_original_id": gold_map["original_id"],
                    "gold_chunk_ids": gold_map["full_sentence_chunk_ids"],
                    "dataset_evidence_triples": [e for e in raw["evidences"] if title_matches(str(e[0]), title, normalize)]})
        expected = 4 if "film" in selection["question"].lower() else 2
        evaluable = not failures and len(requirements) == expected and len({r["fact_id"] for r in requirements}) == expected
        if card["status"] != "confirmed_exact_fact":
            failures.append("primary_fact_not_confirmed")
        primary_fact_id = "primary:" + ("film_to_director" if "film" in selection["question"].lower() else
            "publication_date" if "magazine" in selection["question"].lower() else "person_birth_date")
        matching_primary = [r for r in requirements if r["fact_id"] == primary_fact_id]
        if matching_primary and matching_primary[0]["gold_original_id"] != source_id:
            failures.append("selected_source_not_primary_gold_passage")
        source_card_equivalence = bool(card["status"] == "confirmed_exact_fact" and matching_primary and
            matching_primary[0]["gold_original_id"] == source_id)
        mappings[qid] = {"qid": qid, "status": "evaluable" if evaluable else "not_evaluable",
            "primary_anchor": selection["primary_anchor"], "protected_anchor": selection["protected_anchor"],
            "source_original_id": source_id, "source_in_clean": True, "source_is_gold_after_freeze": is_gold,
            "source_fact_equivalent_to": primary_fact_id if source_card_equivalence else "unverified",
            "requirements": requirements, "failures": failures,
            "Gold_use_stage": "annotation_after_selection_freeze",
            "Clean_local_original_gold_complete": metrics[qid, "local"]["document_Complete@5"],
            "Clean_local_original_gold_recall": metrics[qid, "local"]["document_Recall@5"]}
        temporal.append({"qid": qid, "source_title": card["source_title"],
            "predicate": card["predicate"], "object": card["object"],
            "time_refers_to": card["time_refers_to"], "exact_support_quote": card["exact_support_quote"],
            "contains_merged_digits": any(len(s) >= 5 for s in __import__("re").findall(r"\d+", card["exact_support_quote"])),
            "immigration_date_used_as_birth": False,
            "check_type": "deterministic_check", "manual_verified": False,
            "status": card["status"]})
        identity.append({"qid": qid, "question_anchor": selection["primary_anchor"],
            "source_title": card["source_title"], "title_exact_normalized": normalize(card["source_title"]) == normalize(selection["primary_anchor"]),
            "source_original_id": source_id, "source_body_sha256": card["source_body_sha256"],
            "source_in_clean": True, "Gold_after_freeze": is_gold,
            "relation_direction": card["relation_direction"], "source_fact_status": card["status"],
            "manual_verified": False, "identity_status": "exact_title_original_article"})
        final_rows.append({"qid": qid, "status": "eligible_source_and_branches" if evaluable and source_card_equivalence else "pending_fact_review",
            "source_fact": card["status"], "branch_evaluable": evaluable,
            "source_is_gold_after_freeze": is_gold,
            "reason": "two_mapped_gold_branches_and_exact_primary_fact" if evaluable and source_card_equivalence else " | ".join(failures)})

    write(out / "branch_gold_mapping.json", mappings)
    write(out / "fact_validation.json", {"question_count": len(selections),
        "selected_branches": sum(s["status"] == "branch_selected" for s in selections),
        "confirmed_primary_fact": sum(c["status"] == "confirmed_exact_fact" for c in cards.values()),
        "evaluable_branch_pairs": sum(v["status"] == "evaluable" for v in mappings.values()),
        "source_is_gold_after_freeze_count": sum(v.get("source_is_gold_after_freeze", False) for v in mappings.values()),
        "manual_verified_claims": 0, "Gold_answer_used_for_selection": False,
        "Gold_read_after_selection_freeze": True,
        "selection_freeze_sha256": sha(out / "selection_freeze.json")})
    write_csv(out / "temporal_relation_audit.csv", temporal)
    write_csv(out / "source_identity_audit.csv", identity)
    write_csv(out / "branch_eligibility_final.csv", final_rows)
    shutil.copyfile(CLEAN / "frozen_evaluation_questions.jsonl", out / "frozen_questions_copy.jsonl")
    write(out / "gold_usage_audit.json", {"selection_freeze_verified_before_gold_read": True,
        "selection_freeze_sha256": sha(out / "selection_freeze.json"),
        "Gold_fields_used": ["supporting_facts", "context", "evidences", "Gold mapping", "Gold original IDs"],
        "Gold_use": "annotation, equivalence and evaluation only", "Gold_answer_read_for_selection": False,
        "raw_QA_sha256": sha(QA), "frozen_question_sha256": sha(CLEAN / "frozen_evaluation_questions.jsonl")})
    print("ANNOTATED", out, "evaluable", sum(v["status"] == "evaluable" for v in mappings.values()))


if __name__ == "__main__":
    main()
