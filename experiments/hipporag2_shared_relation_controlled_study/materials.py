#!/usr/bin/env python3
"""Freeze audited shared-relation C0/C1/C2 materials and Reader prompts.

Only the 21 previously reviewed Split A groups enter this run. A replacement
for a functional father/mother edge is a clear benchmark counterfactual.
Unscoped spouse, director and founded-by edges may legally have multiple
objects; their C2 rows are explicitly inapplicable until a scoped contrast is
audited. No Reader call or corpus mutation occurs here.
"""
from __future__ import annotations

import argparse
import collections
import csv
import hashlib
import json
import pathlib
import re
import runpy
import unicodedata
from string import Template

ROOT = pathlib.Path(__file__).resolve().parents[2]
SOURCE = ROOT / "runs/20261121_161900_hipporag2_shared_relation_influence"
NATIVE = ROOT / "runs/20261120_105508_hipporag2_full_dataset_generalization"
TEMPLATE_SOURCE = ROOT / "src/hipporag/prompts/templates/rag_qa_musique.py"
TARGETS = pathlib.Path(__file__).with_name("counterfactual_targets.csv")
MODEL = "gpt-4o-mini"
TEMPERATURE = 0.3
MAX_COMPLETION_TOKENS = 1024
SEED = 101
RESULT_FIELDS = [
    "dataset", "relation_id", "qid", "split_role", "condition", "status",
    "answer", "gold_answer", "em", "gold_complete_in_prompt",
    "competition_present", "competing_endpoint", "target_match_applicability",
    "target_match_proxy", "material_id", "reason", "prompt_path",
    "prompt_sha256", "raw_response_path", "model", "temperature",
    "max_completion_tokens", "seed", "source_checkpoint_path",
    "material_status", "gold_doc_ids_json", "shared_relation_hops_json",
]


def norm(value: str) -> str:
    return " ".join(unicodedata.normalize("NFKC", value or "").casefold().split())


def sha_json(value: object) -> str:
    payload = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def sha_text(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def csv_rows(path: pathlib.Path) -> list[dict[str, str]]:
    with path.open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def write_frozen(path: pathlib.Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        if path.read_bytes() != text.encode("utf-8"):
            raise ValueError(f"Frozen output changed: {path}")
    else:
        path.write_text(text, encoding="utf-8")


def write_csv_frozen(path: pathlib.Path, rows: list[dict], fields: list[str]) -> None:
    import io

    buf = io.StringIO(newline="")
    writer = csv.DictWriter(buf, fields)
    writer.writeheader()
    writer.writerows(rows)
    write_frozen(path, buf.getvalue())


def load_clean_docs(dataset: str) -> dict[str, str]:
    path = NATIVE / "clean_indexes" / dataset / "openie_results_ner_gpt-4o-mini.json"
    return {doc["idx"]: doc["passage"] for doc in json.loads(path.read_text())["docs"]}


def render_doc(passage: str) -> str:
    title, body = passage.split("\n", 1)
    return f"Wikipedia Title: {title}\n{body}\n\n"


def relation_name(row: dict[str, str]) -> tuple[str, str, str]:
    chain = json.loads(row["full_chain_evidence_json"])
    matches = [r for r in chain if r["relation_id"] == row["relation_id"]]
    if len(matches) != 1:
        raise ValueError(f"Ambiguous shared edge in {row['qid']}: {len(matches)}")
    edge = matches[0]
    subject = edge["subject"]
    # The source title resolves two short labels (e.g., Bernhard III) while
    # retaining exactly the same entity described in the audited edge.
    title = edge["doc_title"]
    if norm(title).startswith(norm(subject)) and len(title) > len(subject):
        subject = title
    return subject, edge["predicate"], edge["object"]


def lexical_units(text: str) -> int:
    # An explicit, tokenizer-independent budget check. The true model token
    # usage can be added after Reader execution.
    return len(re.findall(r"\w+|[^\w\s]", text, flags=re.UNICODE))


def main(out: pathlib.Path) -> None:
    out.mkdir(parents=True, exist_ok=True)
    groups = [g for g in csv_rows(SOURCE / "verified_shared_relation_groups.csv")
              if g["audit_status"] == "VERIFIED_BENCHMARK_CHAIN"]
    if len(groups) != 21:
        raise ValueError(f"Expected 21 frozen verified groups, found {len(groups)}")
    qa_rows = [q for q in csv_rows(SOURCE / "qa_chain_structures.csv")
               if q["relation_id"] in {g["relation_id"] for g in groups}]
    by_relation: dict[str, list[dict[str, str]]] = collections.defaultdict(list)
    for row in qa_rows:
        by_relation[row["relation_id"]].append(row)
    if len(qa_rows) != 52 or any(q["audit_status"] != "FULL_CHAIN_SUPPORTED" for q in qa_rows):
        raise ValueError("The frozen 52-QA full-chain audit no longer matches")
    old_manifest = json.loads((SOURCE / "controlled_condition_manifest.json").read_text())
    old_groups = {g["relation_id"]: g for g in old_manifest["groups"]}
    target_rows = csv_rows(TARGETS)
    targets = {t["relation_id"]: t for t in target_rows}
    eligible = {g["relation_id"] for g in groups if g["predicate"] in {"father", "mother"}}
    if set(targets) != eligible or len(target_rows) != len(targets):
        raise ValueError("The frozen counterfactual target table must cover exactly all functional groups")
    verified_by_id = {g["relation_id"]: g for g in groups}
    docs_by_ds = {g["dataset"]: load_clean_docs(g["dataset"]) for g in groups}
    template = runpy.run_path(str(TEMPLATE_SOURCE))["prompt_template"]
    material_rows = []
    verified_rows = []
    prompt_entries = []
    reader_rows = []
    prompts_written = 0
    for group in groups:
        ds, rid, predicate = group["dataset"], group["relation_id"], group["predicate"]
        qas = sorted(by_relation[rid], key=lambda q: (q["split_role"] != "DEVELOPMENT", q["qid"]))
        if len(qas) != int(group["selected_qa_reviewed"]) or len(qas) != int(group["group_qa_total"]):
            raise ValueError(f"Unreviewed member in verified group {rid}")
        if {q["split_role"] for q in qas} != {"DEVELOPMENT", "VALIDATION"}:
            raise ValueError(f"Missing frozen split side for {rid}")
        old = old_groups[rid]
        old_qas = {q["qid"]: q for q in old["selected_qas"]}
        if set(old_qas) != {q["qid"] for q in qas}:
            raise ValueError(f"QA set changed since previous controlled manifest: {rid}")
        names = {relation_name(q) for q in qas}
        if len(names) != 1:
            raise ValueError(f"Shared edge labels/identity vary across QA in {rid}: {names}")
        subject, relation, truth = next(iter(names))
        if norm(relation) != norm(predicate) or norm(truth) != norm(group["object"]):
            raise ValueError(f"Audited edge differs from frozen group key: {rid}")
        if norm(subject) != norm(group["subject"]) and not norm(subject).startswith(norm(group["subject"])):
            raise ValueError(f"Audited subject differs from frozen group key: {rid}")
        if group["identity_status"] != "TITLE_AND_TEXT_CONSISTENT":
            raise ValueError(f"Unresolved identity in supposedly verified group {rid}")
        c1 = f"{subject}'s {relation} is {truth}."
        prior_material = old.get("material")
        if prior_material and c1 != prior_material["normal_sentence_verbatim"]:
            raise ValueError(f"Prior correct relation note is not exactly reusable for {rid}")
        target = targets.get(rid)
        if target:
            competing = target["competing_object"]
            if target["target_origin"] == "PRIOR_FROZEN_MATERIAL":
                if not prior_material or competing != prior_material["competing_endpoint"]:
                    raise ValueError(f"Prior competing target changed for {rid}")
                c2 = prior_material["competition_sentence_verbatim"]
            else:
                src = verified_by_id.get(target["target_source_relation_id"])
                if not src or src["predicate"] != predicate or norm(src["object"]) != norm(competing):
                    raise ValueError(f"Target not a different reviewed same-predicate endpoint for {rid}")
                c2 = f"{subject}'s {relation} is {competing}."
            if norm(competing) == norm(truth) or norm(competing) == norm(subject):
                raise ValueError(f"Counterfactual endpoint collides with original edge for {rid}")
            material_status = "READY_STRICT_FUNCTIONAL_CONFLICT"
            scope_note = "Benchmark-specific father/mother edge with one biological parent of this role."
        else:
            competing = ""
            c2 = ""
            material_status = "NOT_APPLICABLE_UNSCOPED_MULTIVALUE_RELATION"
            scope_note = ("An alternative spouse, director or founder could coexist with the annotated "
                          "object or differ by date; no exclusive scope was verified from frozen text.")
        if c2 and (len(c1.splitlines()) != 1 or len(c2.splitlines()) != 1):
            raise ValueError(f"Multi-sentence relation note in {rid}")
        if c2 and abs(lexical_units(c1) - lexical_units(c2)) > 8:
            raise ValueError(f"Unmatched lexical-unit budget in {rid}")
        source_docs = []
        for q in qas:
            old_q = old_qas[q["qid"]]
            source_docs += old_q["gold_doc_ids"]
            for doc_id in old_q["gold_doc_ids"]:
                passage = docs_by_ds[ds].get(doc_id)
                if passage is None:
                    raise ValueError(f"Gold document missing in frozen index: {ds}/{doc_id}")
                if competing and norm(competing) in norm(passage):
                    raise ValueError(f"Competing entity already appears in Gold passage: {rid}/{q['qid']}")
        material = {
            "dataset": ds, "relation_id": rid, "subject": subject, "predicate": relation,
            "original_object": truth, "competing_object": competing,
            "relation_direction": "SUBJECT_TO_OBJECT",
            "relation_scope": "FROZEN_BENCHMARK_RELATION_UNSPECIFIED_DATE",
            "identity_status": group["identity_status"], "material_status": material_status,
            "scope_audit_note": scope_note,
            "c1_text": c1, "c2_text": c2,
            "neutral_document_title": "Relation statement",
            "c1_sha256": sha_text(c1), "c2_sha256": sha_text(c2) if c2 else "",
            "c1_lexical_units": lexical_units(c1),
            "c2_lexical_units": lexical_units(c2) if c2 else None,
            "target_origin": target["target_origin"] if target else "NOT_SELECTED",
            "target_source_relation_id": target["target_source_relation_id"] if target else "",
            "target_review_note": target["review_note"] if target else "",
            "prior_frozen_material_reused": bool(prior_material),
            "prior_frozen_material_source": prior_material["source_run"] if prior_material else "",
            "source_gold_doc_ids": sorted(set(source_docs)),
            "qa_count": len(qas),
            "development_qids": [q["qid"] for q in qas if q["split_role"] == "DEVELOPMENT"],
            "validation_qids": [q["qid"] for q in qas if q["split_role"] == "VALIDATION"],
        }
        material["material_sha256"] = sha_json(material)
        material_rows.append(material)
        verified_rows.append({**group, "material_status": material_status,
                              "material_sha256": material["material_sha256"],
                              "prepared_conditions": "C0,C1,C2" if c2 else "C0,C1",
                              "qa_count": len(qas)})
        for q in qas:
            old_q = old_qas[q["qid"]]
            doc_ids = old_q["gold_doc_ids"]
            if q["gold_complete"] != "True" or old_q["gold_complete_semantically_verified"] is not True:
                raise ValueError(f"Gold chain no longer verified for {rid}/{q['qid']}")
            gold_docs = [render_doc(docs_by_ds[ds][doc_id]) for doc_id in doc_ids]
            gold_hashes = [sha_text(docs_by_ds[ds][doc_id]) for doc_id in doc_ids]
            hops = old_q["shared_relation_hops"]
            if hops != [int(q["shared_hop"])]:
                raise ValueError(f"Shared hop changed in {rid}/{q['qid']}")
            for condition in ("C0", "C1", "C2"):
                statement = "" if condition == "C0" else c1 if condition == "C1" else c2
                can_prepare = condition != "C2" or bool(c2)
                prompt_path = ""
                prompt_sha = ""
                material_id = "" if not statement else f"{rid}:{condition}:{sha_text(statement)[:16]}"
                if can_prepare:
                    docs = list(gold_docs)
                    if statement:
                        docs.append(f"Wikipedia Title: Relation statement\n{statement}\n\n")
                    prompt_user = "".join(docs) + "Question: " + old_q["question"] + "\nThought: "
                    messages = [{"role": item["role"],
                                 "content": Template(item["content"]).substitute(prompt_user=prompt_user)}
                                for item in template]
                    prompt = {
                        "dataset": ds, "relation_id": rid, "qid": q["qid"],
                        "split_role": q["split_role"], "condition": condition,
                        "model": MODEL, "temperature": TEMPERATURE,
                        "max_completion_tokens": MAX_COMPLETION_TOKENS, "seed": SEED,
                        "gold_doc_ids": doc_ids, "gold_doc_sha256": gold_hashes,
                        "gold_answer": old_q["gold_answer"],
                        "gold_complete_semantically_verified": True,
                        "shared_relation_hops": hops,
                        "context_passages": docs,
                        "prompt_messages": messages,
                        "material_id": material_id,
                        "material_sha256": material["material_sha256"],
                        "same_relation_sentence": statement,
                        "competing_endpoint": competing if condition == "C2" else "",
                    }
                    prompt_sha = sha_json({k: prompt[k] for k in
                                           ("prompt_messages", "model", "temperature", "max_completion_tokens", "seed")})
                    prompt["request_sha256"] = prompt_sha
                    path = out / "prompts" / ds / rid / q["qid"] / f"{condition}.json"
                    existed = path.exists()
                    write_frozen(path, json.dumps(prompt, ensure_ascii=False, indent=2) + "\n")
                    prompts_written += not existed
                    prompt_path = str(path.relative_to(ROOT))
                prompt_entries.append({"dataset": ds, "relation_id": rid, "qid": q["qid"],
                                       "split_role": q["split_role"], "condition": condition,
                                       "material_status": material_status,
                                       "prompt_status": "PREPARED" if can_prepare else "NOT_APPLICABLE",
                                       "material_id": material_id,
                                       "prompt_path": prompt_path,
                                       "prompt_sha256": prompt_sha,
                                       "gold_doc_ids": doc_ids,
                                       "gold_doc_sha256": gold_hashes,
                                       "gold_complete_in_prompt": can_prepare,
                                       "shared_relation_hops": hops})
                target_app = ("TERMINAL_ANSWER_RELATION" if condition == "C2" and c2 and
                              norm(old_q["gold_answer"]) == norm(truth) else
                              "NONTERMINAL_OR_NONANSWER_RELATION" if condition == "C2" and c2 else
                              "NO_COMPETITION_CONDITION")
                reader_rows.append({
                    "dataset": ds, "relation_id": rid, "qid": q["qid"],
                    "split_role": q["split_role"], "condition": condition,
                    "status": "NOT_RUN" if can_prepare else "NOT_APPLICABLE", "answer": "", "gold_answer": old_q["gold_answer"],
                    "em": "", "gold_complete_in_prompt": can_prepare,
                    "competition_present": condition == "C2" and bool(c2),
                    "competing_endpoint": competing if condition == "C2" and c2 else "",
                    "target_match_applicability": target_app,
                    "target_match_proxy": ("NOT_APPLICABLE_NONTERMINAL" if target_app == "NONTERMINAL_OR_NONANSWER_RELATION" else
                                           "NOT_ESTIMABLE_NO_READER_RESPONSE" if target_app == "TERMINAL_ANSWER_RELATION" else
                                           "NOT_APPLICABLE_NO_COMPETITION"),
                    "material_id": material_id,
                    "reason": "READER_NOT_RUN" if can_prepare else "MATERIAL_NOT_APPLICABLE_UNSCOPED_MULTIVALUE_RELATION",
                    "prompt_path": prompt_path, "prompt_sha256": prompt_sha,
                    "raw_response_path": "", "model": MODEL,
                    "temperature": TEMPERATURE, "max_completion_tokens": MAX_COMPLETION_TOKENS,
                    "seed": SEED, "source_checkpoint_path": "",
                    "material_status": material_status,
                    "gold_doc_ids_json": json.dumps(doc_ids, ensure_ascii=False),
                    "shared_relation_hops_json": json.dumps(hops),
                })
    if len(prompt_entries) != 156 or len(reader_rows) != 156:
        raise ValueError("Expected exactly 52 QA × 3 conditions")
    materials_text = "".join(json.dumps(m, ensure_ascii=False, sort_keys=True) + "\n" for m in material_rows)
    write_frozen(out / "unified_relation_materials.jsonl", materials_text)
    write_csv_frozen(out / "verified_relation_groups.csv", verified_rows, list(verified_rows[0]))
    manifest = {
        "schema_version": 1,
        "frozen_source_run": str(SOURCE.relative_to(ROOT)),
        "source_audit_sha256": sha_text((SOURCE / "qa_chain_structures.csv").read_text()),
        "target_table_sha256": sha_text(TARGETS.read_text()),
        "prompt_template_source": str(TEMPLATE_SOURCE.relative_to(ROOT)),
        "prompt_template_sha256": hashlib.sha256(TEMPLATE_SOURCE.read_bytes()).hexdigest(),
        "reader_config": {"model": MODEL, "temperature": TEMPERATURE,
                          "max_completion_tokens": MAX_COMPLETION_TOKENS, "seed": SEED},
        "neutral_document_title": "Relation statement",
        "groups": len(groups), "qas": len(qa_rows),
        "strict_conflict_groups": len(eligible),
        "c2_not_applicable_groups": len(groups) - len(eligible),
        "prompts_prepared": sum(bool(p["prompt_path"]) for p in prompt_entries),
        "prompt_entries": prompt_entries,
    }
    write_frozen(out / "controlled_prompt_manifest.json",
                 json.dumps(manifest, ensure_ascii=False, indent=2) + "\n")
    material_summary = {
        "status": "PASS",
        "verified_groups": len(groups), "audited_qas": len(qa_rows),
        "strict_functional_conflict_groups": len(eligible),
        "unscoped_multivalue_not_applicable_groups": len(groups) - len(eligible),
        "strict_functional_conflict_qas": sum(len(by_relation[rid]) for rid in eligible),
        "prepared_prompts_by_condition": {
            condition: sum(p["condition"] == condition and p["prompt_status"] == "PREPARED"
                           for p in prompt_entries)
            for condition in ("C0", "C1", "C2")
        },
        "max_c1_c2_lexical_unit_gap": max(abs(m["c1_lexical_units"] - m["c2_lexical_units"])
                                            for m in material_rows if m["c2_text"]),
        "prior_verbatim_material_groups": sum(m["prior_frozen_material_reused"] for m in material_rows),
        "all_gold_chains_frozen_and_semantically_reviewed": True,
        "all_group_materials_shared_between_development_and_validation": True,
        "competing_entities_absent_from_frozen_gold_passages": True,
        "new_reader_requests": 0,
    }
    write_frozen(out / "materials_summary.json", json.dumps(material_summary, ensure_ascii=False, indent=2) + "\n")
    path = out / "cross_query_reader_results.csv"
    if path.exists():
        prior = csv_rows(path)
        if len(prior) != len(reader_rows):
            raise ValueError("Existing Reader result row count differs from frozen manifest")
        old_by_key = {(r["dataset"], r["relation_id"], r["qid"], r["condition"]): r for r in prior}
        for row in reader_rows:
            key = (row["dataset"], row["relation_id"], row["qid"], row["condition"])
            old = old_by_key.get(key)
            if old is None or old["prompt_sha256"] != row["prompt_sha256"] or old["material_id"] != row["material_id"]:
                raise ValueError(f"Existing Reader result no longer matches frozen prompt: {key}")
    else:
        write_csv_frozen(path, reader_rows, RESULT_FIELDS)
    print(json.dumps({"groups": len(groups), "qas": len(qa_rows),
                      "strict_conflict_groups": len(eligible),
                      "c2_not_applicable_groups": len(groups) - len(eligible),
                      "prompts_prepared": manifest["prompts_prepared"],
                      "new_prompts": prompts_written,
                      "reader_rows": len(reader_rows)}, ensure_ascii=False))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("out", type=pathlib.Path)
    main(ap.parse_args().out.resolve())
