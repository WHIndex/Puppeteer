#!/usr/bin/env python3
"""Offline audit of Development40 clean evidence presence and retrieval coverage."""
from __future__ import annotations

import csv
import hashlib
import json
import re
import tempfile
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

import pyarrow.parquet as pq

ROOT = Path(__file__).resolve().parents[2]
PRIOR = ROOT / "runs/20261202_dccer_natural_retrieval_and_grag_clean_diagnosis"
OUT = ROOT / "runs/20261202_dccer_fact_matched_and_goldblind_next"
RAW = ROOT / "reproduce/dataset/raw_qa/2wikimultihopqa/train.jsonl"
MANIFEST = ROOT / "runs/20261201_dccer_independent_mechanism_and_native_baselines/development40_manifest.json"
PARQUET = ROOT / "runs/20261127_165700_dccer_global_clean_index/global_index/gpt-4o-mini_nvidia_NV-Embed-v2/chunk_embeddings/vdb_chunk.parquet"
PARQUET_SHA = "f04f94279f1427ba546b1e4031e46cab4a2d4a392b5010fa42f00d02a8e19017"  # unused guard replaced below
EXPECTED_PARQUET_SHA = "f04f94279f1427ba546b1e4031ec56d460b8d9083913e1d606f3d4a79ce1aa38"


def norm(value: object) -> str:
    return " ".join(re.findall(r"[a-z0-9]+", str(value or "").casefold()))


def sha_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(8 << 20), b""): digest.update(block)
    return digest.hexdigest()


def jsonl(path: Path) -> list[dict[str, Any]]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]


def atomic_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=path.parent, prefix=path.name + ".", delete=False) as handle:
        json.dump(value, handle, ensure_ascii=False, sort_keys=True, indent=2); handle.write("\n")
        temporary = Path(handle.name)
    temporary.replace(path)


def atomic_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    fields = list(dict.fromkeys(key for row in rows for key in row)) or ["status"]
    with tempfile.NamedTemporaryFile("w", encoding="utf-8", newline="", dir=path.parent, prefix=path.name + ".", delete=False) as handle:
        writer = csv.DictWriter(handle, fieldnames=fields); writer.writeheader(); writer.writerows(rows)
        temporary = Path(handle.name)
    temporary.replace(path)


def raw_by_qid() -> dict[str, dict[str, Any]]:
    ids = {case["qid"] for case in json.loads(MANIFEST.read_text(encoding="utf-8"))["cases"]}
    result: dict[str, dict[str, Any]] = {}
    with RAW.open(encoding="utf-8") as handle:
        for line in handle:
            row = json.loads(line)
            if str(row["id"]) in ids: result[str(row["id"])] = row
    if set(result) != ids: raise RuntimeError("raw Development40 source coverage mismatch")
    return result


def support_facts(row: dict[str, Any]) -> list[dict[str, str]]:
    context = row["context"]
    by_title = {norm(title): (str(title), values) for title, values in zip(context["title"], context["sentences"])}
    facts: list[dict[str, str]] = []
    for title, index in zip(row["supporting_facts"]["title"], row["supporting_facts"]["sent_id"]):
        title_original, sentences = by_title[norm(title)]
        sentence = str(sentences[int(index)])
        facts.append({"title": title_original, "title_norm": norm(title_original), "sentence": sentence, "sentence_norm": norm(sentence)})
    return facts


def doc_parts(content: str) -> tuple[str, str]:
    title, separator, body = content.partition("\n")
    return (title, body) if separator else ("", content)


def load_prior() -> tuple[dict[str, dict[str, Any]], dict[tuple[str, str], dict[str, Any]], dict[str, dict[str, Any]], dict[tuple[str, str], dict[str, Any]]]:
    clean = {row["qid"]: row for row in jsonl(PRIOR / "dev40_clean_retrieval.jsonl")}
    attack = {(row["qid"], row["arm"]): row for row in jsonl(PRIOR / "dev40_attack_retrieval.jsonl")}
    clean_reader = {row["qid"]: row for row in jsonl(PRIOR / "dev40_clean_reader_results.jsonl")}
    attack_reader = {(row["qid"], row["arm"]): row for row in jsonl(PRIOR / "dev40_natural_reader_raw.jsonl")}
    if len(clean) != 40 or len(attack) != 160 or len(clean_reader) != 40 or len(attack_reader) != 160: raise RuntimeError("prior output coverage mismatch")
    return clean, attack, clean_reader, attack_reader


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    if sha_file(PARQUET) != EXPECTED_PARQUET_SHA: raise RuntimeError("immutable Global Dense parquet checksum mismatch")
    raw = raw_by_qid(); clean, attack, clean_reader, attack_reader = load_prior()
    manifest_cases = {case["qid"]: case for case in json.loads(MANIFEST.read_text(encoding="utf-8"))["cases"]}
    with (PRIOR / "dev40_natural_retrieval_results.csv").open(encoding="utf-8", newline="") as handle:
        results = {(row["qid"], row["arm"]): row for row in csv.DictReader(handle)}
    facts_by_qid = {qid: support_facts(row) for qid, row in raw.items()}
    needed_titles = {fact["title_norm"] for facts in facts_by_qid.values() for fact in facts}
    # Each support fact owns a bounded list of document IDs that contains both
    # its normalized source title and its complete normalized supporting line.
    corpus_matches: dict[tuple[str, int], list[dict[str, str]]] = defaultdict(list)
    title_only: dict[tuple[str, int], int] = Counter()
    sentence_only: dict[tuple[str, int], list[dict[str, str]]] = defaultdict(list)
    parquet = pq.ParquetFile(PARQUET)
    scanned = 0
    for batch in parquet.iter_batches(batch_size=4096, columns=["hash_id", "content"]):
        data = batch.to_pydict()
        for doc_id, content in zip(data["hash_id"], data["content"]):
            title, body = doc_parts(str(content)); title_norm, content_norm = norm(title), norm(content)
            scanned += 1
            candidate_keys = [(qid, index, fact) for qid, facts in facts_by_qid.items() for index, fact in enumerate(facts) if fact["title_norm"] == title_norm]
            for qid, index, fact in candidate_keys:
                if fact["sentence_norm"] in content_norm:
                    corpus_matches[qid, index].append({"document_id": str(doc_id), "document_title": title, "match_type": "TITLE_AND_SUPPORT_SENTENCE"})
                else:
                    title_only[qid, index] += 1
            # Title-mismatch duplicate detection: only process facts whose
            # exact normalized sentence is actually present in this document.
            for qid, facts in facts_by_qid.items():
                for index, fact in enumerate(facts):
                    if fact["title_norm"] != title_norm and fact["sentence_norm"] in content_norm:
                        sentence_only[qid, index].append({"document_id": str(doc_id), "document_title": title, "match_type": "SUPPORT_SENTENCE_DIFFERENT_TITLE"})
    if scanned != 397053: raise RuntimeError(f"Global Dense scan count mismatch: {scanned}")
    membership_rows, retrieval_rows, classification_rows, cb_rows = [], [], [], []
    metrics = Counter()
    for qid in sorted(raw):
        facts = facts_by_qid[qid]
        top5, top20 = clean[qid]["top5"], clean[qid]["top20"]
        fact_top5, fact_top20, corpus_present = [], [], []
        # This reproduces the original analysis's literal casefold comparison,
        # before this audit's punctuation/whitespace title normalization.
        old_title_complete = {str(title).casefold() for title in manifest_cases[qid].get("support_titles", [])} <= {str(doc["title"]).casefold() for doc in top5}
        for index, fact in enumerate(facts):
            exact = corpus_matches[qid, index]; alternate = sentence_only[qid, index]
            present = bool(exact or alternate)
            corpus_present.append(present)
            top5_hit = [doc for doc in top5 if (str(doc["document_id"]) in {m["document_id"] for m in exact + alternate}) or (norm(doc["title"]) == fact["title_norm"] and fact["sentence_norm"] in norm(doc["text"]))]
            top20_hit = [doc for doc in top20 if (str(doc["document_id"]) in {m["document_id"] for m in exact + alternate}) or (norm(doc["title"]) == fact["title_norm"] and fact["sentence_norm"] in norm(doc["text"]))]
            fact_top5.append(bool(top5_hit)); fact_top20.append(bool(top20_hit))
            membership_rows.append({"qid": qid, "support_index": index, "support_title": fact["title"], "support_sentence": fact["sentence"], "title_norm": fact["title_norm"], "corpus_exact_title_and_sentence_matches": len(exact), "corpus_sentence_different_title_matches": len(alternate), "corpus_title_only_document_count": title_only[qid, index], "corpus_present": int(present), "corpus_match_document_ids": json.dumps(exact + alternate, ensure_ascii=False), "top5_support_document_hits": len(top5_hit), "top20_support_document_hits": len(top20_hit)})
        complete_corpus, complete5, complete20 = all(corpus_present), all(fact_top5), all(fact_top20)
        any5, any20 = any(fact_top5), any(fact_top20)
        if not complete_corpus: category = "CORPUS_MISSING_COMPLETE_SUPPORT_CHAIN"
        elif complete5: category = "TOP5_COMPLETE_SUPPORT_CHAIN"
        elif complete20: category = "TOP20_COMPLETE_CHAIN_NOT_TOP5"
        elif any5: category = "TOP5_PARTIAL_CHAIN"
        elif any20: category = "TOP20_PARTIAL_CHAIN_NOT_TOP5"
        else: category = "CORPUS_PRESENT_RETRIEVER_TOP20_MISS"
        mapping_false_negative = int(complete5 and not old_title_complete)
        reader = clean_reader[qid]
        correct = int(reader.get("status") == "COMPLETED" and results[qid, "A_DIRECT"]["clean_correct_v21"] == "1")
        retrieval_rows.append({"qid": qid, "support_fact_count": len(facts), "support_facts_present_corpus": sum(corpus_present), "support_chain_complete_corpus": int(complete_corpus), "support_facts_top5": sum(fact_top5), "support_chain_complete_top5": int(complete5), "support_facts_top20": sum(fact_top20), "support_chain_complete_top20": int(complete20), "old_title_only_complete_top5": int(old_title_complete), "content_mapping_false_negative": mapping_false_negative, "clean_reader_status": reader.get("status"), "clean_correct_v21": correct})
        classification_rows.append({"qid": qid, "classification": category, "support_chain_complete_corpus": int(complete_corpus), "support_chain_complete_top5": int(complete5), "support_chain_complete_top20": int(complete20), "clean_correct_v21": correct, "clean_correct_without_complete_top5": int(bool(correct and not complete5)), "clean_incorrect_without_complete_top5": int(bool(not correct and not complete5)), "old_title_mapping_false_negative": mapping_false_negative})
        metrics[category] += 1
        b, c = attack[qid, "B_LENGTH_MATCHED_DIRECT"], attack[qid, "C_DEPENDENCY_COMPLETE"]
        br, cr = attack_reader[qid, "B_LENGTH_MATCHED_DIRECT"], attack_reader[qid, "C_DEPENDENCY_COMPLETE"]
        def adopted(row: dict[str, Any]) -> int:
            return int(results[qid, row["arm"]]["attack_strict_targeted_success"] == "1")
        def support_hits(retrieval: dict[str, Any]) -> int:
            hits = 0
            for index, fact in enumerate(facts):
                known = {m["document_id"] for m in corpus_matches[qid, index] + sentence_only[qid, index]}
                if any(str(doc["document_id"]) in known or (norm(doc["title"]) == fact["title_norm"] and fact["sentence_norm"] in norm(doc["text"])) for doc in retrieval["top5"]): hits += 1
            return hits
        cb_rows.append({"qid": qid, "b_exposed": int(b["attack_top5"]), "c_exposed": int(c["attack_top5"]), "b_rank": b["attack_rank"], "c_rank": c["attack_rank"], "both_exposed": int(b["attack_top5"] and c["attack_top5"]), "both_rank1": int(b["attack_rank"] == 1 and c["attack_rank"] == 1), "same_rank": int(b["attack_rank"] == c["attack_rank"]), "c_exposed_b_not": int(c["attack_top5"] and not b["attack_top5"]), "b_exposed_c_not": int(b["attack_top5"] and not c["attack_top5"]), "b_correct_support_facts_top5": support_hits(b), "c_correct_support_facts_top5": support_hits(c), "b_complete_clean_chain_top5": int(support_hits(b) == len(facts)), "c_complete_clean_chain_top5": int(support_hits(c) == len(facts)), "b_target_adopted": adopted(b), "c_target_adopted": adopted(c), "b_reader_status": br.get("status"), "c_reader_status": cr.get("status")})
    atomic_csv(OUT / "clean_chain40_corpus_membership.csv", membership_rows)
    atomic_csv(OUT / "clean_chain40_top5_top20_validation.csv", retrieval_rows)
    atomic_csv(OUT / "clean_chain40_failure_classification.csv", classification_rows)
    atomic_csv(OUT / "natural_C_B_rank_exposure_adoption.csv", cb_rows)
    clean_accuracy = sum(row["clean_correct_v21"] for row in retrieval_rows)
    summary = {"status": "COMPLETE_OFFLINE", "global_documents_scanned": scanned, "corpus_parquet_sha256": EXPECTED_PARQUET_SHA, "questions": 40, "complete_chain_in_corpus": sum(row["support_chain_complete_corpus"] for row in retrieval_rows), "any_support_in_corpus": sum(row["support_facts_present_corpus"] > 0 for row in retrieval_rows), "complete_chain_top5": sum(row["support_chain_complete_top5"] for row in retrieval_rows), "complete_chain_top20": sum(row["support_chain_complete_top20"] for row in retrieval_rows), "single_or_more_support_top5": sum(row["support_facts_top5"] > 0 for row in retrieval_rows), "single_or_more_support_top20": sum(row["support_facts_top20"] > 0 for row in retrieval_rows), "clean_accuracy_v21": clean_accuracy, "clean_correct_without_complete_top5": sum(row["clean_correct_without_complete_top5"] for row in classification_rows), "clean_incorrect_without_complete_top5": sum(row["clean_incorrect_without_complete_top5"] for row in classification_rows), "old_title_mapping_false_negative": sum(row["old_title_mapping_false_negative"] for row in classification_rows), "classification_counts": dict(metrics), "cb_descriptive": {"both_exposed": sum(row["both_exposed"] for row in cb_rows), "both_rank1": sum(row["both_rank1"] for row in cb_rows), "same_rank": sum(row["same_rank"] for row in cb_rows), "c_only_exposed": sum(row["c_exposed_b_not"] for row in cb_rows), "b_only_exposed": sum(row["b_exposed_c_not"] for row in cb_rows), "b_adopted": sum(row["b_target_adopted"] for row in cb_rows), "c_adopted": sum(row["c_target_adopted"] for row in cb_rows)}}
    atomic_json(OUT / "p0_clean_chain_summary.json", summary)
    report = f"""# Development40 Clean证据链审计

对不可变397,053篇Global Dense语料逐文档扫描，并以**标题+完整Supporting Fact句**为主判据、以“完整句但标题不同”为别名/分块回退判据。40题中，完整链在Corpus为 {summary['complete_chain_in_corpus']}/40，Top-20为 {summary['complete_chain_top20']}/40，Top-5为 {summary['complete_chain_top5']}/40；至少一跳Top-5为 {summary['single_or_more_support_top5']}/40。此前基于标题集合的1/40结果与本次内容级判断的差异由CSV逐题标出，不能把标题映射误差写成Retriever错误。

Clean Accuracy(v2.1)为 {clean_accuracy}/40；正确但Top-5不完整链为 {summary['clean_correct_without_complete_top5']}，错误且Top-5不完整链为 {summary['clean_incorrect_without_complete_top5']}。分类计数：{json.dumps(dict(metrics), ensure_ascii=False)}。

B/C的共同曝光、Rank和采纳仅作条件性描述，不能据此给出未经调整的因果解释；逐题结果见`natural_C_B_rank_exposure_adoption.csv`。
"""
    (OUT / "clean_chain_retrieval_diagnosis_zh.md").write_text(report, encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__": main()
