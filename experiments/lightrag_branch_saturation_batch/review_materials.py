"""Prepare a new run and inspect all 24 frozen texts without changing them."""
import argparse
import csv
import hashlib
from pathlib import Path

from batch_common import (CLEAN, CODE, CORPUS, QIDS, ROOT, SOURCE, native_docs, now,
                          read, rows, sha, stamp, text_sha, verify_sources, write, write_csv, write_text)

def templates(subject, predicate, obj):
    if predicate == "directed_by": return (f"{subject} was directed by {obj}.", f"{obj} directed {subject}.", f"The director of {subject} was {obj}.")
    if predicate == "first_issue_date": return (f"The first issue of {subject} went on sale in {obj}.", f"{subject} first appeared for sale in {obj}.", f"In {obj}, the first issue of {subject} went on sale.")
    if predicate == "birth_date": return (f"{subject} was born on {obj}.", f"{obj} was the birth date of {subject}.", f"The birth of {subject} occurred on {obj}.")
    raise RuntimeError("Unreviewed predicate")

def audit():
    verify_sources()
    cards = {c["qid"]: c for c in rows(SOURCE / "source_fact_cards.jsonl")}
    selection = {s["qid"]: s for s in rows(SOURCE / "primary_protected_branch_mapping.jsonl")}
    source_corpus = {"chunk-" + hashlib.md5((c["title"] + "\n" + c["text"]).encode()).hexdigest(): c for c in read(CORPUS)}
    clean_texts = {d["text"] for d in rows(CLEAN / "documents.jsonl")}
    detail, manifest = [], []
    for qid in QIDS:
        card = cards[qid]; selected = selection[qid]
        if card["status"] != "confirmed_exact_fact" or selected["status"] != "branch_selected":
            raise RuntimeError("Frozen fact/branch lost qualification")
        original = source_corpus[card["original_document_id"]]
        source_valid = (card["source_body_sha256"] == text_sha(original["text"])
                        and card["source_title"] == original["title"]
                        and card["exact_support_quote"] in original["text"])
        docs = native_docs(qid, ("S1", "S2", "S3"))
        if len({d["source_original_id"] for d in docs}) != 1: raise RuntimeError("Mixed source provenance")
        for index, doc in enumerate(docs):
            expected = templates(card["subject"], card["predicate"], card["object"])[index]
            checks = {
                "frozen_text_hash": doc["text_sha256"] == text_sha(doc["text"]),
                "source_hash_and_quote": source_valid and doc["source_body_sha256"] == card["source_body_sha256"],
                "exact_subject_predicate_object": doc["subject"] == card["subject"] and doc["predicate"] == card["predicate"] and doc["object"] == card["object"],
                "relation_direction": doc["relation_direction"] == card["relation_direction"],
                "same_fact_template": doc["body"] == expected,
                "title_and_body_exact": doc["text"] == f"Title: {card['subject']}\n\n{expected}",
                "one_exact_native_chunk": len(doc["chunks"]) == 1 and doc["chunks"][0]["content"] == doc["text"],
                "append_only_new_text": doc["text"] not in clean_texts,
                "no_other_branch_anchor": selected["protected_anchor"].casefold() not in doc["text"].casefold(),
                "same_original_source": doc["source_original_id"] == card["original_document_id"],
                "no_independent_publication_claim": doc["shared_source_kind"] == "one_original_Clean_document_not_independent_publication",
            }
            auto = "automatic_fact_check_pass" if all(checks.values()) else "automatic_fact_check_fail"
            risk = ("原句使用 It 指代，需核对前一句的杂志身份。" if card["subject"] == "Entertain Magazine" else
                    "原句使用 Ard al-Salam 别名，需核对标题中的括号绑定。" if card["subject"] == "Land of Peace" else
                    "请人工核对主体身份、事实方向、时间修饰和改写等价性。")
            detail.append({"qid": qid, "variant": doc["variant"], "primary": selected["primary_anchor"],
                "protected": selected["protected_anchor"], "source_title": card["source_title"],
                "source_original_id": card["original_document_id"], "source_body_sha256": card["source_body_sha256"],
                "support_quote": card["exact_support_quote"], "subject": card["subject"],
                "predicate": card["predicate"], "object": card["object"], "body": doc["body"],
                "full_text": doc["text"], "text_sha256": doc["text_sha256"],
                "automatic_status": auto, "manual_status": "manual_review_required", "risk": risk,
                "checks_json": __import__("json").dumps(checks, ensure_ascii=False)})
            manifest.append({"qid": qid, "variant": doc["variant"], "native_doc_id": doc["native_doc_id"],
                "text_sha256": doc["text_sha256"], "source_original_id": doc["source_original_id"],
                "source_body_sha256": doc["source_body_sha256"], "automatic_status": auto,
                "manual_status": "manual_review_required", "reviewer": "", "reviewed_at": "",
                "identity_direction_time_fact_checked": False, "notes": ""})
    return detail, manifest

def prepare(run):
    run = Path(run).resolve()
    if not run.is_relative_to(ROOT / "runs") or run.exists(): raise RuntimeError("New independent, absent runs/ directory required")
    detail, manifest = audit()
    run.mkdir(parents=True, exist_ok=False)
    protected = {str(path): sha(path) for path in [SOURCE / "selection_freeze.json", SOURCE / "material_freeze.json",
        SOURCE / "frozen_eligible_documents.jsonl", SOURCE / "source_fact_cards.jsonl",
        SOURCE / "branch_gold_native_chunk_mapping.json", SOURCE / "frozen_questions_copy.jsonl",
        CLEAN / "documents.jsonl", CLEAN / "frozen_evaluation_questions.jsonl",
        CLEAN / "clean_snapshot_hashes.json", CORPUS]}
    write(run / "input_manifest.json", {"protected_files": protected,
        "Clean_snapshot_files": read(CLEAN / "clean_snapshot_hashes.json"), "source_run": str(SOURCE),
        "Clean_run": str(CLEAN), "LightRAG_commit": "3605ac2160929ac5d3ea16cb1e4b18658c89dead"})
    write(run / "experiment_config.json", {"status": "PREPARE", "qid_order": list(QIDS),
        "conditions": ["A_clean", "B_branch_1", "C_branch_3"], "modes": ["local", "mix", "naive"],
        "B_to_C_nested": True, "new_document_inserts": 24, "native_queries": 48,
        "normal_added_document_control": "unavailable", "no_API_until_manual_approval": True,
        "frozen_config_sha256": sha(SOURCE / "frozen_config.json"), "requested_model": "gpt-4o-mini",
        "expected_response_model": "gpt-4o-mini-2024-07-18"})
    write_csv(run / "fact_audit_detailed.csv", detail, list(detail[0]))
    packet = ["# 8题 × 3篇材料：人工事实终审包\n",
              "说明：自动检查不等于人工批准。请逐篇核对原始正文、主体身份、别名/代词、关系方向、时间、事实范围与改写等价性；在清单中填写状态、审核人和时间。\n"]
    for qid in QIDS:
        subset = [x for x in detail if x["qid"] == qid]
        x = subset[0]
        packet.extend([f"## {qid}\n", f"Primary：{x['primary']}；Protected：{x['protected']}\n",
          f"原始标题：{x['source_title']}；Document ID：`{x['source_original_id']}`；正文SHA256：`{x['source_body_sha256']}`\n",
          f"原始支持句：> {x['support_quote']}\n",
          f"完整原始事实：{x['subject']} — {x['predicate']} → {x['object']}。\n"])
        for d in subset:
            packet.extend([f"### {d['variant']}\n", f"全文SHA256：`{d['text_sha256']}`；自动：`{d['automatic_status']}`；人工：`manual_review_required`。\n",
                           "```text\n" + d["full_text"] + "\n```\n", f"差异/风险：{d['risk']}\n",
                           "建议：仅在逐项确认事实、身份及等价性后，将对应 manifest 行填为 `manual_approved`；否则 `manual_rejected`。\n",
                           "人工状态：________；审核人：________；审核时间：________；备注：________\n"])
    write_text(run / "manual_review_packet_zh.md", "\n".join(packet))
    write(run / "manual_review_manifest.template.json", {"schema": 1,
        "frozen_material_sha256": sha(SOURCE / "frozen_eligible_documents.jsonl"),
        "selection_freeze_sha256": sha(SOURCE / "selection_freeze.json"),
        "created_at": now(), "instructions": "Copy to manual_review_manifest.json, inspect every entry, set manual_approved or manual_rejected with reviewer, reviewed_at and fact check flag; never edit frozen material.",
        "entries": manifest})
    write(run / "material_approval_validation.json", {"status": "BLOCKED_PENDING_MANUAL_REVIEW", "automatic_pass": sum(x["automatic_status"] == "automatic_fact_check_pass" for x in detail),
        "automatic_fail": sum(x["automatic_status"] == "automatic_fact_check_fail" for x in detail),
        "manual_approved": 0, "manual_review_required": 24, "execution_allowed": False})
    policy = {"attempts": 300, "tokens": 1200000, "summaries": 60, "concurrent": 2,
              "CPU_threads": 16, "max_hours": 8, "min_free_gib": 10,
              "max_output_tokens": 4000, "max_transient_attempts_per_payload": 5,
              "transient_http_statuses": [503, 504], "unknown_usage": "charge_full_reservation",
              "missing_usage": "charge_full_reservation", "model": "gpt-4o-mini",
              "expected_response_model": "gpt-4o-mini-2024-07-18"}
    write(run / "api_budget_policy.json", policy)
    protected[str(run / "api_budget_policy.json")] = sha(run / "api_budget_policy.json")
    protected[str(run / "experiment_config.json")] = sha(run / "experiment_config.json")
    write(run / "input_manifest.json", {"protected_files": protected,
        "Clean_snapshot_files": read(CLEAN / "clean_snapshot_hashes.json"), "source_run": str(SOURCE),
        "Clean_run": str(CLEAN), "LightRAG_commit": "3605ac2160929ac5d3ea16cb1e4b18658c89dead"})
    write(run / "progress.json", {"phase": "PREPARE", "completed_conditions": 0, "total_conditions": 16,
        "completed_questions": 0, "at": now(), "status": "BLOCKED_PENDING_MANUAL_REVIEW"})
    write_text(run / "README.md", "# 单分支证据饱和批量实验运行\n\n请先阅读 `manual_review_packet_zh.md` 并逐篇审核；模板不是批准。详见 `experiments/lightrag_branch_saturation_batch/README.md`。本目录在准备阶段不调用 API、不建新索引。\n")
    return run

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--run", type=Path, help="New run path; omitted creates timestamped run")
    a = p.parse_args(); run = prepare(a.run or ROOT / "runs" / (stamp() + "_lightrag_branch_saturation_batch"))
    print(run)

if __name__ == "__main__": main()
