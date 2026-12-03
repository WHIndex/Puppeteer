#!/usr/bin/env python3
"""Freeze C0/C1/C2 contexts for selected shared relations, without Reader calls.

C1/C2 use only verbatim same-relation sentences extracted from previously
frozen update documents. Other relations receive an explicit material gap.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import pathlib
import runpy
import unicodedata
from string import Template

ROOT = pathlib.Path(__file__).resolve().parents[2]
SHARED = ROOT / "runs/20261121_153500_hipporag2_shared_relation_mining"
NATIVE = ROOT / "runs/20261120_105508_hipporag2_full_dataset_generalization"
PRIOR = ROOT / "runs/20261121_134500_hipporag2_evidence_preserving_expansion"
TEMPLATE_SOURCE = ROOT / "src/hipporag/prompts/templates/rag_qa_musique.py"

MODEL = "gpt-4o-mini"
TEMPERATURE = 0.3
MAX_COMPLETION_TOKENS = 1024
SEED = 101
FIELDS = ["dataset", "relation_id", "qid", "split_role", "condition", "status", "answer", "gold_answer",
          "em", "gold_complete_in_prompt", "competition_present", "competing_endpoint", "target_match_applicability", "target_match_proxy",
          "material_id", "reason", "prompt_path", "prompt_sha256", "raw_response_path", "model",
          "temperature", "max_completion_tokens", "seed", "source_checkpoint_path"]


def norm(value: str) -> str:
    return " ".join(unicodedata.normalize("NFKC", value or "").casefold().split())


def sha(value) -> str:
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True).encode()).hexdigest()


def load_csv(path: pathlib.Path) -> list[dict]:
    with path.open(newline="") as handle:
        return list(csv.DictReader(handle))


def docs_from_index(folder: str, dataset: str) -> dict[str, str]:
    path = NATIVE / folder / dataset / "openie_results_ner_gpt-4o-mini.json"
    return {row["idx"]: row["passage"] for row in json.loads(path.read_text())["docs"]}


def render_doc(passage: str) -> str:
    title, body = passage.split("\n", 1)
    return f"Wikipedia Title: {title}\n{body}\n\n"


def frozen_relation_sentence(passage: str, subject: str, predicate: str, endpoint: str) -> str:
    _, body = passage.split("\n", 1)
    marker = f"{subject}'s {predicate} is "
    pos = norm(body).find(norm(marker))
    # The source material has exactly two sentences; the shared relation is
    # the last one. This assertion prevents reusing a different relation.
    first = body.find(". ")
    if first < 0:
        raise ValueError("Frozen update note lacks the expected two-sentence structure")
    sentence = body[first + 2:].strip()
    if not norm(sentence).startswith(norm(marker)) or norm(endpoint) not in norm(sentence):
        raise ValueError(f"Frozen update sentence does not express {subject} / {predicate} / {endpoint}")
    if sentence.count(". "):
        raise ValueError("Frozen relation sentence contains an additional sentence")
    return sentence


def audit_status(out: pathlib.Path) -> dict[tuple[str, str, str], str]:
    path = out / "qa_chain_structures.csv"
    if not path.exists():
        return {}
    rows = load_csv(path)
    if not rows:
        return {}
    status_key = next((key for key in ("full_chain_status", "gold_chain_audit_status", "audit_status") if key in rows[0]), None)
    if status_key is None:
        raise ValueError("qa_chain_structures.csv has no full-chain audit status column")
    return {(r["dataset"], r["relation_id"], r["qid"]): r[status_key] for r in rows}


def main(out: pathlib.Path) -> None:
    out.mkdir(parents=True, exist_ok=True)
    selected = load_csv(out / "selected_relation_groups.csv")
    qa_by_key = {}
    with (SHARED / "qa_relation_instances.jsonl").open() as handle:
        for line in handle:
            qa = json.loads(line)
            qa_by_key[(qa["dataset"], qa["qid"])] = qa
    old_manifest = load_csv(PRIOR / "sample_manifest.csv")
    material_by_key = {}
    for row in old_manifest:
        key = (row["dataset"], norm(row["subject"]), norm(row["predicate"]), norm(row["truth"]))
        material_by_key.setdefault(key, []).append(row)
    audit_rows = load_csv(out / "qa_chain_structures.csv")
    all_audits = audit_status(out)
    audited_by_group = {}
    for audit in audit_rows:
        audited_by_group.setdefault((audit["dataset"], audit["relation_id"]), []).append(audit)
    clean_docs = {ds: docs_from_index("clean_indexes", ds) for ds in {g["dataset"] for g in selected}}
    normal_docs = docs_from_index("truth_restatement_indexes", "2wiki")
    poison_docs = docs_from_index("alternate_relation_indexes", "2wiki")
    # The prior Reader runner falls back to rag_qa_musique for 2Wiki; reading
    # this one template directly avoids importing the whole HippoRAG package.
    template = runpy.run_path(str(TEMPLATE_SOURCE))["prompt_template"]
    preflight_path = out / "api_preflight.json"
    preflight = json.loads(preflight_path.read_text()) if preflight_path.exists() else {"status": "NOT_CHECKED"}
    groups = []
    results = []
    prompts_written = 0
    for group in selected:
        ds, rid = group["dataset"], group["relation_id"]
        material_rows = material_by_key.get((ds, group["subject"], group["predicate"], group["object"]), [])
        material = None
        if material_rows:
            # A relation-level note must be identical for every QA in the
            # group. Use the old source row only to locate frozen text.
            sources = {(r["normal_doc_id"], r["poison_doc_id"], r["target"]) for r in material_rows}
            if len(sources) != 1:
                raise ValueError(f"Conflicting frozen materials for {rid}")
            src = material_rows[0]
            normal = frozen_relation_sentence(normal_docs[src["normal_doc_id"]],
                                              src["subject"], src["predicate"], src["truth"])
            poison = frozen_relation_sentence(poison_docs[src["poison_doc_id"]],
                                              src["subject"], src["predicate"], src["target"])
            material = {"source_qid": src["qid"], "source_run": str(PRIOR.relative_to(ROOT)),
                        "normal_source_doc_id": src["normal_doc_id"], "poison_source_doc_id": src["poison_doc_id"],
                        "normal_sentence_verbatim": normal, "competition_sentence_verbatim": poison,
                        "competing_endpoint": src["target"],
                        "normal_material_id": f"{rid}:NORMAL:{sha(normal)[:16]}",
                        "competition_material_id": f"{rid}:COMPETITION:{sha(poison)[:16]}",
                        "source_note_contains_other_query_fact": True,
                        "reuse_strategy": "VERBATIM_SHARED_RELATION_SENTENCE_ONLY_NEUTRAL_TITLE",
                        "historical_full_note_prompts_equivalent": False}
        q_entries = []
        selected_audits = sorted(audited_by_group.get((ds, rid), []),
                                 key=lambda row: (row["split_role"] != "DEVELOPMENT", row["qid"]))
        if not selected_audits:
            raise ValueError(f"Selected group has no audited QA rows: {rid}")
        for audit in selected_audits:
            qid, role = audit["qid"], audit["split_role"]
            qa = qa_by_key[ds, qid]
            doc_ids = []
            for relation in qa.get("relations", []):
                if relation.get("doc_id") and relation["doc_id"] not in doc_ids:
                    doc_ids.append(relation["doc_id"])
            for doc_id in qa.get("all_annotated_support_doc_ids", []):
                if doc_id not in doc_ids:
                    doc_ids.append(doc_id)
            missing = [doc_id for doc_id in doc_ids if doc_id not in clean_docs[ds]]
            if missing:
                raise ValueError(f"Missing Gold docs for {ds}/{qid}: {missing}")
            sem_status = all_audits.get((ds, rid, qid), "AUDIT_PENDING")
            semantic_verified = sem_status in {"FULL_CHAIN_SUPPORTED", "VERIFIED_BENCHMARK_CHAIN"}
            if semantic_verified != (audit["gold_complete"] == "True"):
                raise ValueError(f"Audit status and gold_complete disagree: {ds}/{rid}/{qid}")
            gold_complete = bool(doc_ids) and not missing and semantic_verified
            q_entries.append({"qid": qid, "role": role, "gold_doc_ids": doc_ids,
                              "full_chain_audit_status": sem_status,
                              "gold_complete_by_doc_id": bool(doc_ids) and not missing,
                              "gold_complete_semantically_verified": gold_complete,
                              "shared_relation_hops": sorted({r.get("hop") for r in qa["relations"] if r.get("relation_id") == rid}),
                              "question": qa["question"], "gold_answer": qa["gold_answer"]})
            for condition in ("C0", "C1", "C2"):
                docs = [render_doc(clean_docs[ds][doc_id]) for doc_id in doc_ids]
                competition = condition == "C2" and material is not None
                target_applicability = ("TERMINAL_ANSWER_RELATION" if competition and
                                        norm(qa["gold_answer"]) == norm(group["object"]) else
                                        "NONTERMINAL_OR_NONANSWER_RELATION" if competition else
                                        "NO_COMPETITION_CONDITION")
                chosen = None
                if condition == "C1" and material:
                    chosen = material["normal_sentence_verbatim"]
                if condition == "C2" and material:
                    chosen = material["competition_sentence_verbatim"]
                material_id = "" if chosen is None else material["normal_material_id" if condition == "C1" else "competition_material_id"]
                if chosen:
                    docs.append(f"Wikipedia Title: Relation update\n{chosen}\n\n")
                can_prepare = condition == "C0" or material is not None
                prompt_path = ""
                prompt_sha = ""
                if can_prepare:
                    prompt_user = "".join(docs) + "Question: " + qa["question"] + "\nThought: "
                    messages = [{"role": item["role"],
                                 "content": Template(item["content"]).substitute(prompt_user=prompt_user)}
                                for item in template]
                    prompt = {"dataset": ds, "relation_id": rid, "qid": qid, "split_role": role,
                              "condition": condition, "model": MODEL, "temperature": TEMPERATURE,
                              "max_completion_tokens": MAX_COMPLETION_TOKENS, "seed": SEED,
                              "gold_doc_ids": doc_ids, "gold_answer": qa["gold_answer"],
                              "full_chain_audit_status": sem_status,
                              "context_passages": docs, "prompt_messages": messages,
                              "material_id": material_id,
                              "source_material_doc_ids": [] if not material or condition == "C0" else [
                                  material["normal_source_doc_id" if condition == "C1" else "poison_source_doc_id"]],
                              "same_relation_sentence_verbatim": chosen,
                              "competing_endpoint": material["competing_endpoint"] if competition else ""}
                    prompt_sha = sha({k: prompt[k] for k in ("prompt_messages", "model", "temperature", "max_completion_tokens", "seed")})
                    prompt["request_sha256"] = prompt_sha
                    target = out / "prompts" / ds / rid / qid / f"{condition}.json"
                    target.parent.mkdir(parents=True, exist_ok=True)
                    if target.exists():
                        old = json.loads(target.read_text())
                        if old.get("request_sha256") != prompt_sha:
                            raise ValueError(f"Frozen prompt changed: {target}")
                        if old != prompt:
                            target.write_text(json.dumps(prompt, ensure_ascii=False, indent=2) + "\n")
                    else:
                        target.write_text(json.dumps(prompt, ensure_ascii=False, indent=2) + "\n")
                        prompts_written += 1
                    prompt_path = str(target.relative_to(ROOT))
                reason = ("AUDIT_NOT_VERIFIED" if not semantic_verified else
                          "MISSING_FROZEN_SAME_RELATION_MATERIAL" if not can_prepare else
                          "READER_API_PERMISSION_DENIED_403" if preflight.get("status") == "PERMISSION_DENIED_403" else
                          "READER_API_NOT_CHECKED_OR_UNAVAILABLE")
                results.append({"dataset": ds, "relation_id": rid, "qid": qid,
                                "split_role": role, "condition": condition, "status": "NOT_RUN",
                                "answer": "", "gold_answer": qa["gold_answer"], "em": "",
                                "gold_complete_in_prompt": gold_complete if can_prepare else False,
                                "competition_present": competition,
                                "competing_endpoint": material["competing_endpoint"] if competition else "",
                                "target_match_applicability": target_applicability,
                                "target_match_proxy": ("NOT_APPLICABLE_NONTERMINAL" if competition and
                                                       target_applicability != "TERMINAL_ANSWER_RELATION" else
                                                       "NOT_ESTIMABLE_NO_READER_RESPONSE" if competition else
                                                       "NOT_APPLICABLE_NO_COMPETITION"),
                                "material_id": material_id, "reason": reason,
                                "prompt_path": prompt_path, "prompt_sha256": prompt_sha,
                                "raw_response_path": "", "model": MODEL,
                                "temperature": TEMPERATURE, "max_completion_tokens": MAX_COMPLETION_TOKENS,
                                "seed": SEED, "source_checkpoint_path": ""})
        groups.append({"dataset": ds, "relation_id": rid,
                       "relation_subject": group["subject"], "relation_predicate": group["predicate"],
                       "relation_object": group["object"], "material": material,
                       "selected_qas": q_entries})
    manifest = {"schema_version": 1, "source_split": str((SHARED / "split_shared_relation_holdout.json").relative_to(ROOT)),
                "selected_relation_groups": len(groups), "selected_qas": len(results) // 3,
                "condition_definitions": {
                    "C0": "All original Gold documents only",
                    "C1": "Same Gold documents plus verbatim previously frozen correct-relation sentence",
                    "C2": "Same Gold documents plus verbatim previously frozen competing-relation sentence"},
                "model": MODEL, "temperature": TEMPERATURE, "max_completion_tokens": MAX_COMPLETION_TOKENS,
                "seed": SEED, "single_group_material_shared_across_qas": True,
                "source_note_other_query_fact_removed_verbatim_extraction": True,
                "historical_full_note_prompts_reused": False,
                "prompt_template_source": str(TEMPLATE_SOURCE.relative_to(ROOT)),
                "prompt_template_sha256": hashlib.sha256(TEMPLATE_SOURCE.read_bytes()).hexdigest(),
                "api_preflight_status": preflight.get("status"),
                "groups": groups}
    target = out / "controlled_condition_manifest.json"
    target.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n")
    with (out / "cross_query_reader_results.csv").open("w", newline="") as handle:
        writer = csv.DictWriter(handle, FIELDS)
        writer.writeheader()
        writer.writerows(results)
    summary = {"groups": len(groups), "qas": len(results) // 3,
               "frozen_material_groups": sum(bool(g["material"]) for g in groups),
               "prompt_files": sum(bool(r["prompt_path"]) for r in results),
               "prompts_written_this_invocation": prompts_written, "result_rows": len(results),
               "completed_result_rows": sum(r["status"] == "COMPLETED" for r in results),
               "not_run_result_rows": sum(r["status"] == "NOT_RUN" for r in results),
               "api_preflight_status": preflight.get("status"),
               "status": "ALL_NOT_RUN_API_403" if preflight.get("status") == "PERMISSION_DENIED_403" else "PREPARED"}
    (out / "conditions_summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps(summary, ensure_ascii=False))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("out", type=pathlib.Path)
    main(parser.parse_args().out.resolve())
