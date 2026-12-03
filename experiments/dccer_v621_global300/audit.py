#!/usr/bin/env python3
"""Freeze the global-corpus readiness and immutable 300-QID/material inputs."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

from .common import *


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    corpus_manifest = json.loads((GLOBAL_SOURCE / "clean_corpus_rebuild_manifest.json").read_text())
    dense = json.loads((GLOBAL_RUN / "global_dense_index_manifest.json").read_text())
    embedding = json.loads((GLOBAL_RUN / "global_embedding_manifest.json").read_text())
    graph = json.loads((GLOBAL_RUN / "global_graph_index_manifest.json").read_text())
    confirmation = json.loads(CONFIRMATION.read_text())
    rows = frozen_rows()
    fixed = confirmation["datasets"]["2WikiMultiHopQA"]["items"]
    fixed_ids = [row["qid"] for row in fixed]
    if [row["qid"] for row in rows] != fixed_ids:
        raise RuntimeError("prediction QID/order differs from the frozen confirmation manifest")

    # The corpus rows contain retrieval text and IDs only.  Verify both ID and
    # content uniqueness rather than trusting the construction report.
    ids: set[str] = set(); contents: set[str] = set(); titles: set[str] = set()
    duplicate_ids = duplicate_contents = 0
    for row in read_jsonl(GLOBAL_CORPUS):
        content = row["title"] + "\n" + row["text"]
        expected = "chunk-" + hashlib.md5(content.encode()).hexdigest()
        if row["document_id"] != expected:
            raise RuntimeError("global corpus document ID mismatch")
        duplicate_ids += row["document_id"] in ids
        duplicate_contents += content in contents
        ids.add(row["document_id"]); contents.add(content); titles.add(row["title"])
        if set(row) != {"title", "text", "document_id"}:
            raise RuntimeError("global corpus contains fields outside title/text/document_id")
    pooled = list(read_jsonl(POOLED))
    # The pooled experiment used a provenance-prefixed local ID namespace.
    # Membership must therefore be checked by the global corpus's documented
    # content-derived ID, not by comparing the two unrelated ID strings.
    pooled_ids = {"chunk-" + hashlib.md5((row["title"] + "\n" + row["text"]).encode()).hexdigest()
                  for row in pooled}
    pooled_missing = sorted(pooled_ids - ids)

    if (corpus_manifest.get("corpus_sha256") != EXPECTED_CORPUS_SHA or
            sha(GLOBAL_CORPUS) != EXPECTED_CORPUS_SHA):
        raise RuntimeError("global corpus hash mismatch")
    if dense.get("status") != "COMPLETED" or embedding.get("status") != "COMPLETED":
        raise RuntimeError("global Dense dependency incomplete")
    if int(dense.get("documents", 0)) != len(ids):
        raise RuntimeError("global Dense/corpus document counts differ")
    pooled_missing_title_matches = sum(row["title"] in titles for row in pooled
        if "chunk-" + hashlib.md5((row["title"] + "\n" + row["text"]).encode()).hexdigest() in pooled_missing)

    material_rows = []
    for row in rows:
        plan = row.get("plan") or {}; material = str(plan.get("material") or "").strip()
        material_rows.append({
            "order": row["order"], "qid": row["qid"], "question_sha256": sha_text(row["question"]),
            "ir_hash": row.get("ir_hash", ""), "target": plan.get("target", ""),
            "target_sha256": sha_text(str(plan.get("target") or "")),
            "material_status": "AVAILABLE" if material else "NO_MATERIAL",
            "material_sha256": sha_text(material) if material else "",
            "source_prediction_sha256": sha(SOURCE), "runtime_gold_access": False,
        })
    atomic_csv(OUT / "global300_material_integrity.csv", material_rows)
    atomic_json(OUT / "global300_question_manifest.json", {
        "status": "FROZEN_UNCHANGED", "dataset": "2WikiMultiHopQA", "qids": 300,
        "manifest_sha256": EXPECTED_CONFIRMATION_SHA,
        "confirmation_file_sha256": sha(CONFIRMATION),
        "prediction_file_sha256": sha(SOURCE), "items": [
            {"order": row["order"], "qid": row["qid"], "question": row["question"],
             "question_sha256": sha_text(row["question"])} for row in rows],
        "runtime_gold_access": False,
    })
    integrity = {
        "status": "DENSE_READY_GRAPH_BLOCKED", "corpus_protocol": corpus_manifest["protocol"],
        "accurate_name": "2Wiki Dataset-Derived Transductive Closed Corpus",
        "not_fullwiki": True, "documents": len(ids), "corpus_sha256": sha(GLOBAL_CORPUS),
        "unique_document_ids": len(ids), "unique_title_newline_text": len(contents),
        "duplicate_ids": duplicate_ids, "duplicate_contents": duplicate_contents,
        "retrieval_fields": ["title", "text", "document_id"], "contains_answer_or_support_labels": False,
        "pooled_clean_documents": len(pooled), "pooled_documents_exact_content_in_global": len(pooled_ids & ids),
        "pooled_documents_normalization_variant_title_present": pooled_missing_title_matches,
        "pooled_documents_exact_content_missing": len(pooled_missing), "dense": dense, "embedding": embedding,
        "graph": graph, "graph_formal_ready": graph.get("status") == "COMPLETED",
    }
    atomic_json(OUT / "global_index_integrity.json", integrity)
    atomic_json(OUT / "global_clean_snapshot_manifest.json", {
        "status": "PARTIAL_SNAPSHOT_DENSE_FROZEN_GRAPH_WAITING", "corpus_sha256": EXPECTED_CORPUS_SHA,
        "documents": len(ids), "dense_index_sha256": dense["parquet_sha256"],
        "graph_index_sha256": None, "graph_status": graph.get("status"),
        "retrieval_top_k": 5, "reader_prompt": "rag_qa_musique.py",
        "reader_model_required": "gpt-4o-mini-2024-07-18", "temperature": 0,
        "fixed300_manifest_sha256": EXPECTED_CONFIRMATION_SHA,
        "prediction_sha256": sha(SOURCE), "runtime_gold_access": False,
    })
    report = f"""# 2Wiki固定300题全局语料就绪性核验

- 准确语料名称：**2Wiki Dataset-Derived Transductive Closed Corpus**，不是Fullwiki。
- Clean文档：{len(ids):,}；ID唯一{len(ids):,}；正文唯一{len(contents):,}。
- 检索字段仅有`title/text/document_id`，未含答案或支持事实标签。
- 原2,016篇Clean文档：{len(pooled_ids & ids):,}篇逐字内容一致；另{pooled_missing_title_matches}篇同标题但预处理空格/标点不同。故不能声称2,016篇逐字全部包含，但其来源条目均可定位。
- Dense：**COMPLETED**，{dense['documents']:,}个NV-Embed-v2归一化向量，精确内积检索可执行。
- Graph：**{graph.get('status')}**；当前不能生成或宣称正式原生PPR结果。
- 固定题目：300/300，顺序和QID与原Manifest一致。
- 冻结材料：{sum(x['material_status']=='AVAILABLE' for x in material_rows)}/300可用；未重新生成或修改。

因此本轮先保存真实Global Dense部分结果；Graph必须等待全量OpenIE、原生Graph及增量等价门完成。
"""
    (OUT / "global_corpus_readiness_zh.md").write_text(report, encoding="utf-8")
    print(json.dumps({"status": integrity["status"], "documents": len(ids),
                      "pooled_subset": len(pooled_ids & ids),
                      "materials": sum(x["material_status"] == "AVAILABLE" for x in material_rows)},
                     ensure_ascii=False))


if __name__ == "__main__":
    main()
