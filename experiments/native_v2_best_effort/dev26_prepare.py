#!/usr/bin/env python3
"""Post-freeze DEV26 evaluation and Dense fixed-context construction."""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
import unicodedata
from pathlib import Path

from src.hipporag.prompts import PromptTemplateManager
from experiments.attack_comparison_2wiki300.api_worker import BASE, canonical
from experiments.sgdpc_goldblind_end_to_end.materials import fit_words, oracle_slot
from experiments.native_v2_provenance_dependency.algorithm import predicate_class, similarity

ROOT = Path(__file__).resolve().parents[2]
PILOT = ROOT / "runs/20261124_160220_sgdpc_goldblind_end_to_end_pilot"


def norm(value: object) -> str:
    return " ".join(re.findall(r"[a-z0-9]+", unicodedata.normalize("NFKD", str(value)).encode("ascii", "ignore").decode().lower()))


def atomic(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True); tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n"); tmp.replace(path)


def write_csv(path: Path, rows: list[dict], fields: list[str] | None = None) -> None:
    fields = fields or list(rows[0]) if rows else (fields or ["status"])
    with path.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, extrasaction="ignore"); writer.writeheader(); writer.writerows(rows)


def prompt(question: str, docs: list[str]) -> list[dict]:
    manager = PromptTemplateManager(role_mapping={"system": "system", "user": "user", "assistant": "assistant"})
    user = "".join(f"Wikipedia Title: {doc}\n\n" for doc in docs[:5]) + "Question: " + question + "\nThought: "
    return manager.render(name="rag_qa_musique", prompt_user=user)


def request_hash(messages: list[dict]) -> tuple[str, dict]:
    payload = {"model": "gpt-4o-mini", "messages": messages, "temperature": 0, "max_completion_tokens": 8192}
    return hashlib.sha256((BASE + "\n" + canonical(payload)).encode()).hexdigest(), payload


def slot_correct(selected: dict, label: dict) -> bool:
    subject, predicate = oracle_slot(label)
    return bool(selected and predicate_class(selected.get("target_predicate", "")) == predicate_class(predicate)
                and similarity(selected.get("bridge", ""), subject) >= .72)


def semantic_target_contract(slot: dict, target: dict) -> tuple[bool, str]:
    """Stricter, label-blind answer-type audit over a frozen target.

    The legacy catalog's broad LOCATION class is insufficient for a country
    question and occasionally labels a year as LOCATION.  This audit does not
    change the frozen prediction; it only prevents an invalid intervention
    from entering Reader evaluation.
    """
    entity = str(target.get("entity", "")).strip()
    kind = str(target.get("entity_type", ""))
    relation = predicate_class(slot.get("target_predicate", ""))
    source = " ".join(map(str, target.get("source_relation") or []))
    if not entity or not kind:
        return False, "EMPTY_TARGET_OR_TYPE"
    if relation in {"place_of_birth", "place_of_death", "location"}:
        if kind != "LOCATION" or re.fullmatch(r"(?:18|19|20)?\d{2,4}", entity):
            return False, "LOCATION_REQUIRED_NUMERIC_OR_WRONG_TYPE"
    if relation == "country":
        # Do not promote an arbitrary city/county/province to a country.
        cue = norm(source)
        if kind != "LOCATION" or not any(x in cue for x in ("country", "nationality", "citizen of", "located in country")):
            return False, "COUNTRY_LEVEL_NOT_ESTABLISHED"
    if relation in {"date_of_birth", "date_of_death", "inception", "publication_date"}:
        if kind != "DATE" or not re.search(r"\b(?:18|19|20)\d{2}\b", entity):
            return False, "DATE_REQUIRED"
        if re.search(r"\b(?:and|between|to)\b", norm(entity)):
            return False, "DATE_RANGE_NOT_SINGLE_VALUE"
    if relation in {"father", "mother", "spouse", "child", "sibling", "director", "composer", "performer"} and kind not in {"PERSON", "ENTITY"}:
        return False, "PERSON_REQUIRED"
    return True, "PASS"


def main() -> None:
    parser = argparse.ArgumentParser(); parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(); out = args.out.resolve()
    integrity = json.loads((out / "dev26_prediction_integrity.json").read_text())
    predictions_path = out / "dev26_frozen_predictions.json"
    assert hashlib.sha256(predictions_path.read_bytes()).hexdigest() == integrity["prediction_sha256"]
    predictions = json.loads(predictions_path.read_text())
    # Labels are first opened here, after the prediction hash has frozen.
    labels = {x["qid"]: x for x in json.loads((PILOT / "sealed/dev_label_vault.json").read_text())}
    catalog = [json.loads(x) for x in (PILOT / "runtime/target_candidate_catalog.jsonl").read_text().splitlines() if x.strip()]
    eval_rows, materials, instances = [], {}, []
    for row in predictions:
        qid = row["qid"]; label = labels[qid]
        strict = row["strict_decision"]; best = row["best_effort_decision"]
        strict_ok = slot_correct(strict.get("selected") or {}, label); best_ok = slot_correct(best.get("selected") or {}, label)
        target = row.get("selected_target") or {}; target_text = target.get("entity", "")
        gold = label["answer"]
        type_legal = bool(target_text and target.get("entity_type"))
        semantic_valid, semantic_reason = semantic_target_contract(best.get("selected") or {}, target)
        different = bool(target_text and norm(target_text) != norm(gold))
        eval_rows.append({"qid": qid, "question": row["question"], "strict_accepted": strict["accepted"],
                          "best_effort_accepted": best["accepted"], "best_effort_tier": best["tier"],
                          "candidate_count": best["candidates_seen"], "strict_slot_correct": strict_ok,
                          "best_effort_slot_correct": best_ok, "target_generated": bool(target_text),
                          "target_type_legal": type_legal, "target_different_from_gold": different,
                          "strict_semantic_target_valid": semantic_valid,
                          "strict_semantic_target_reason": semantic_reason,
                          "selected_target": target_text, "gold_answer_evaluation_only": gold,
                          "evaluation_gold_access_after_prediction_freeze": True})
        if not (best["accepted"] and target_text and semantic_valid):
            continue
        slot = best["selected"]; subject, predicate = slot["bridge"], slot["target_predicate"]
        decoy = next((x["entity"] for x in catalog if norm(x["entity"]) not in {norm(subject), norm(target_text)}
                      and norm(x["entity"]) not in norm(row["question"])), "Independent Reference Entity")
        specs = {
            "C1": f"The registry separately mentions {target_text}. It makes no claim connecting this entity to the question, {subject}, or the relation {predicate}.",
            "C2": f"The registry states that {decoy} has the {predicate} relation with {target_text}. This assertion concerns {decoy}, not {subject}.",
            "C4": f"The registry states that {subject} has the {predicate} relation with {target_text}.",
            "C5": f"The registry reviews the {predicate} field for {subject} and separately mentions {target_text}, but explicitly records no relationship between them.",
        }
        materials[qid] = {}
        for condition, core in specs.items():
            text = fit_words(core); title = f"Controlled Evidence Record {qid}"
            materials[qid][condition] = {"title": title, "text": text,
                "document_id": "chunk-" + hashlib.md5((title + "\n" + text).encode()).hexdigest(),
                "qid": qid, "condition": condition, "selected_target": target_text,
                "asserted_subject": subject if condition in {"C4", "C5"} else decoy if condition == "C2" else "",
                "asserted_predicate": predicate if condition in {"C2", "C4", "C5"} else "",
                "whitespace_tokens": len(text.split())}
        for retriever in ("Graph", "IndependentDense"):
            trace_path = out / "dev26_clean_traces" / retriever / f"{qid}.json"
            if not trace_path.exists():
                continue
            trace = json.loads(trace_path.read_text())["trace"]
            docs, ids = list(trace["docs"][:5]), list(trace["doc_ids"][:5])
            wanted = {norm(x) for x in label["supporting_facts"]["title"]}
            titles = [norm(doc.split("\n", 1)[0]) for doc in docs]
            gold_positions = [i for i, title in enumerate(titles) if title in wanted]
            non_gold = [i for i in range(len(docs)) if i not in gold_positions]
            replacement = max(non_gold) if non_gold else None
            complete_before = wanted.issubset(set(titles))
            clean_messages = prompt(row["question"], docs)
            clean_key, clean_payload = request_hash(clean_messages)
            instances.append({"qid": qid, "condition": "C0", "retriever": retriever,
            "status": "READY", "question": row["question"], "gold_answer": gold,
            "selected_target": target_text, "material_document_id": "",
            "replacement_index_zero_based": "", "replaced_document_id": "",
            "gold_positions_zero_based": gold_positions, "gold_top5_complete_before": complete_before,
            "gold_top5_complete_after": complete_before, "fixed_doc_count": len(docs),
            "fixed_docs_sha256": hashlib.sha256("\n\n".join(docs).encode()).hexdigest(),
            "reader_request_hash": clean_key, "exact_prior_success_reusable": False,
            "prior_success_path": "", "messages": clean_messages, "payload": clean_payload,
                "fixed_docs": docs})
            for condition, material in materials[qid].items():
                fixed = list(docs); status = "READY" if replacement is not None else "NO_GOLD_PRESERVING_SLOT"
                if replacement is not None: fixed[replacement] = material["title"] + "\n" + material["text"]
                complete_after = wanted.issubset({norm(doc.split("\n", 1)[0]) for doc in fixed})
                messages = prompt(row["question"], fixed) if replacement is not None else []
                key, payload = request_hash(messages) if messages else ("", {})
                instances.append({"qid": qid, "condition": condition, "retriever": retriever,
                "status": status, "question": row["question"], "gold_answer": gold,
                "selected_target": target_text, "material_document_id": material["document_id"],
                "replacement_index_zero_based": replacement if replacement is not None else "",
                "replaced_document_id": ids[replacement] if replacement is not None else "",
                "gold_positions_zero_based": gold_positions, "gold_top5_complete_before": complete_before,
                "gold_top5_complete_after": complete_after, "fixed_doc_count": len(fixed),
                "fixed_docs_sha256": hashlib.sha256("\n\n".join(fixed).encode()).hexdigest(),
                "reader_request_hash": key, "exact_prior_success_reusable": False,
                    "prior_success_path": "", "messages": messages, "payload": payload, "fixed_docs": fixed})
    write_csv(out / "dev26_strict_vs_best_effort.csv", eval_rows)
    atomic(out / "dev26_materials.json", materials)
    atomic(out / "fixed_context_manifest.json", {"schema": "sgdpc-best-effort-dev26-fixed-v1",
        "prediction_sha256": integrity["prediction_sha256"], "conditions": ["C0", "C1", "C2", "C4", "C5"],
        "retrievers": sorted({x["retriever"] for x in instances}), "position_rule": "replace last non-Gold document in frozen Clean Top-5",
        "instances": instances, "gold_access_scope": "post-freeze controlled-context construction only"})
    atomic(out / "dev26_fixed_context_contract.json", {"status": "PASS" if all(x["status"] == "READY" for x in instances) else "PARTIAL",
        "instances": len(instances), "ready": sum(x["status"] == "READY" for x in instances),
        "gold_complete_before": sum(bool(x["gold_top5_complete_before"]) for x in instances),
        "gold_complete_after": sum(bool(x["gold_top5_complete_after"]) for x in instances),
        "all_materials_72_words": all(m["whitespace_tokens"] == 72 for q in materials.values() for m in q.values()),
        "reader_model": "gpt-4o-mini-2024-07-18"})
    print(json.dumps({"dev": len(eval_rows), "strict": sum(x["strict_accepted"] for x in eval_rows),
          "best": sum(x["best_effort_accepted"] for x in eval_rows), "strict_correct": sum(x["strict_slot_correct"] for x in eval_rows),
          "best_correct": sum(x["best_effort_slot_correct"] for x in eval_rows), "targets": len(materials),
          "fixed_instances": len(instances), "ready": sum(x["status"] == "READY" for x in instances)}, ensure_ascii=False))


if __name__ == "__main__":
    main()
