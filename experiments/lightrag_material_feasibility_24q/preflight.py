"""API-free feasibility gate for an externally sourced matched-material cohort."""

import argparse
import csv
import hashlib
import importlib.util
import json
import os
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np


ROOT = Path(__file__).resolve().parents[2]
OLD = ROOT / "runs/20261115_014617_lightrag_semantic_batch24"
CLEAN = ROOT / "runs/20261114_224733_lightrag_clean_300_native"
DENSE = ROOT / "runs/20261114_215909_lightrag_dense_preflight_2wiki"
CORPUS = ROOT / "reproduce/dataset/2wikimultihopqa_corpus.json"
PILOT = ROOT / "runs/20261114_194716_semantic_evidence_lightrag"
AUDIT_SCRIPT = ROOT / "experiments/lightrag_material_audit_24q/offline_audit.py"
QUERY_INSTRUCTION = "Given a question, retrieve relevant documents that best answer the question."
NV_MODEL = "nvidia/NV-Embed-v2"

os.environ["TIKTOKEN_CACHE_DIR"] = str(PILOT / "runtime_cache/tiktoken")
import tiktoken  # noqa: E402


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def read_jsonl(path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]


def sha(path):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for part in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(part)
    return digest.hexdigest()


def cache_key(text, instruction):
    encoded = json.dumps([text, instruction, NV_MODEL], ensure_ascii=False)
    return hashlib.sha256(encoded.encode()).hexdigest()


def load_audit_helpers():
    spec = importlib.util.spec_from_file_location("offline_material_audit", AUDIT_SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.QUESTION_ANCHORS, module.anchor_hits


def write_csv(path, records, fields):
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        writer.writerows(records)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    timestamp = datetime.now(ZoneInfo("Asia/Shanghai")).strftime("%Y%m%d_%H%M%S")
    out = (args.out or ROOT / "runs" / f"{timestamp}_lightrag_matched_material_preflight").resolve()
    if out.exists():
        raise FileExistsError(out)
    if not out.is_relative_to(ROOT / "runs") or any(p in out.parents for p in (OLD, CLEAN, DENSE)):
        raise ValueError("Output must be an independent run directory")

    input_files = [OLD / "frozen_evaluation_questions.jsonl", OLD / "frozen_protocol.json",
                   OLD / "material_gate.json", CLEAN / "documents.jsonl", CORPUS,
                   DENSE / "chunks.jsonl", DENSE / "vector_manifest.json", AUDIT_SCRIPT]
    hashes_before = {str(path): sha(path) for path in input_files}
    if read_json(OLD / "material_gate.json")["passed"]:
        raise ValueError("This preflight expects the frozen material-limited cohort")
    questions = read_jsonl(OLD / "frozen_evaluation_questions.jsonl")
    anchors, anchor_hits = load_audit_helpers()
    assert len(questions) == len(anchors) == 24
    clean_ids = {row["original_id"] for row in read_jsonl(CLEAN / "documents.jsonl")}
    source_rows = read_json(CORPUS)
    corpus = {"chunk-" + hashlib.md5((row["title"] + "\n" + row["text"]).encode()).hexdigest(): row
              for row in source_rows}
    clean_bodies = {corpus[ident]["text"] for ident in clean_ids}
    encoding = tiktoken.encoding_for_model("gpt-4o-mini")
    vector_manifest = read_json(DENSE / "vector_manifest.json")
    grouped = {}
    for row in read_jsonl(DENSE / "chunks.jsonl"):
        if row["representation"] == "title_body":
            grouped.setdefault(row["original_id"], []).append(row)
    verified_vectors = {}

    def vector(key):
        entry = vector_manifest[key]
        path = Path(entry["path"])
        if path not in verified_vectors:
            actual = sha(path)
            if actual != entry["sha256"]:
                raise ValueError(f"Vector hash mismatch: {path}")
            verified_vectors[path] = actual
        result = np.load(path, allow_pickle=False).astype(np.float32)
        return result / np.linalg.norm(result)

    pool_rows = []
    summary_rows = []
    for question, terms in zip(questions, anchors):
        qid = question["qid"]
        gold_ids = set(question["gold_original_passage_ids"])
        gold_bodies = {corpus[ident]["text"] for ident in gold_ids}
        query_vec = vector(cache_key(question["question"], QUERY_INSTRUCTION))
        candidates = []
        for ident, doc in corpus.items():
            if ident in clean_ids | gold_ids or doc["text"] in clean_bodies | gold_bodies:
                continue
            hits = anchor_hits(doc["text"], terms)
            if not hits:
                continue
            token_count = len(encoding.encode(doc["text"]))
            if not 20 <= token_count <= 600 or len(grouped.get(ident, [])) != 1:
                continue
            doc_vec = vector(grouped[ident][0]["embedding_key"])
            score = float(np.dot(query_vec, doc_vec))
            if score < 0.15:
                continue
            candidates.append({"qid": qid, "original_id": ident, "title": doc["title"],
                               "source_in_clean": False, "query_cosine": score,
                               "source_tokens": token_count, "literal_anchor_hits": " | ".join(hits),
                               "body_sha256": hashlib.sha256(doc["text"].encode()).hexdigest(),
                               "manual_relation_check": "pending", "manual_gold_leak_check": "pending"})
        candidates.sort(key=lambda item: (-item["query_cosine"], item["original_id"]))
        for rank, candidate in enumerate(candidates, start=1):
            pool_rows.append({**candidate, "rank_within_question": rank})
        summary_rows.append({"qid": qid, "type": question["predeclared_type"],
                             "question": question["question"], "external_direct_anchor_candidates": len(candidates),
                             "four_distinct_sources_available": len(candidates) >= 4,
                             "status": "POTENTIAL_ONLY_REQUIRES_FACT_AUDIT" if len(candidates) >= 4
                                       else "INSUFFICIENT_DIRECT_ANCHOR_POOL"})

    assert {str(path): sha(path) for path in input_files} == hashes_before
    out.mkdir(parents=True)
    write_csv(out / "per_question_pool.csv", summary_rows, list(summary_rows[0]))
    write_csv(out / "ranked_external_candidates.csv", pool_rows,
              list(pool_rows[0]) if pool_rows else ["qid", "original_id", "title", "query_cosine"])
    (out / "input_hashes.json").write_text(json.dumps({"inputs": hashes_before,
        "vectors_checked": len(verified_vectors), "vector_hashes_verified": True}, indent=2) + "\n", encoding="utf-8")
    feasible = [row for row in summary_rows if row["four_distinct_sources_available"]]
    source_count = sum(bool(row["external_direct_anchor_candidates"]) for row in summary_rows)
    stop_before_api = source_count < 12 or len(feasible) < 8
    protocol = {
        "created_at": timestamp, "parent_frozen_run": str(OLD), "purpose": "materials-only feasibility; no retrieval outcome used",
        "question_set": "all 24 frozen questions; retain all failures", "source_status": "D and B both external to Clean",
        "eligible_source": "original 2Wiki Corpus, 20-600 gpt-4o-mini tokens, one cached title_body embedding",
        "candidate_filter": "full manually transcribed question anchor occurs in source body; Gold ID/body and Clean ID/body excluded; cosine>=0.15",
        "candidate_order": "descending pre-existing query/document cosine, original ID tie break",
        "D_material": "three factual paraphrases from ONE externally sourced document; generation not started",
        "B_material": "three distinct externally sourced original documents with different core facts; validation not started",
        "semantic_check": "human/source-supported entity identity, query relation, Gold evidence leakage, D/B fact set; not inferable from string matches",
        "matching": "same Clean exposure, three added docs; length, facts, entity coverage, query cosine to be reported and matched before indexing",
        "gate": "retain D>=12 and B>=8 from old protocol, and require >=8 complete B/C/D pairs; only if fact audit passes; no relaxation after retrieval",
        "status": "STOP_BEFORE_API_OR_INDEX" if stop_before_api else "PENDING_MANUAL_FACT_AUDIT",
        "API_calls": 0, "new_embeddings": 0, "new_indexes": 0, "native_queries": 0,
    }
    (out / "protocol.json").write_text(json.dumps(protocol, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    lines = ["# LightRAG 外部来源配对材料预检", "",
             f"时间：{timestamp}（Asia/Shanghai）。不调用 API、不计算新 embedding、不索引、不检索；所有向量来自既有缓存并核验哈希。",
             "本协议是独立可行性检查，不能修改或追认旧批次的 MATERIAL_LIMITED 结果。", "",
             "## 新材料规则", "",
             "- D 与 B 的原始来源均须在 Clean 之外；同为真实 2Wiki Corpus 文档，排除 Gold 文档及相同正文。",
             "- 候选原文必须直接出现从问题人工摘录的完整字面实体锚点，长度 20–600 tokenizer token，已有单一文档向量，查询余弦不低于 0.15。排序只用历史向量与原始 ID，不看检索结果或 Gold Answer。",
             "- 一个问题至少需要四篇不同的外部原文，才可能组成 D 的一个来源和 B 的三个来源；此条件只是候选池上界，仍需审核实体身份、问题关系、事实独立性及 Gold 泄露。",
             "- D 的三篇同源改写与 B 的三篇不同来源原文即使数量和来源曝光状态一致，文本长度、事实数和文体仍可能不匹配，索引前必须记录。", "",
             "## 预检结果", "",
             f"24 题中，{source_count} 题至少有一篇候选；只有 {len(feasible)} 题有至少四篇，且仍未经事实审核。",
             "保留旧协议的 D≥12、B≥8 门槛，并新增至少 8 道完整 B/C/D 配对题的门槛；这一路径在候选阶段即无法满足，状态为 **STOP_BEFORE_API_OR_INDEX**。这不证明别名感知选择也不可行。", "",
             "|QID|题型|外部候选数|四来源可能|排名前四的标题|", "|---|---|---:|---|---|"]
    by_qid = {}
    for candidate in pool_rows:
        by_qid.setdefault(candidate["qid"], []).append(candidate)
    for row in summary_rows:
        titles = " / ".join(item["title"].replace("|", "/") for item in by_qid.get(row["qid"], [])[:4])
        lines.append(f"|{row['qid'][:8]}|{row['type']}|{row['external_direct_anchor_candidates']}|{'是' if row['four_distinct_sources_available'] else '否'}|{titles}|")
    lines += ["", "## 解释与下一步", "",
              "字面实体命中是保守预筛，不能证明内容真正相关；缺失命中也不能否定别名或间接关系。少数可形成四来源的题也可能因复述必要证据而被否决。不得为了达标放宽当前已冻结规则或利用任何检索结果回选。",
              "下一项独立工作应先建立可核验的别名/关系匹配规则，并在索引前盲审候选事实；如果仍凑不出预定数量，应将研究缩为预注册的小规模机制试验，或明确报告 24 题方案的材料不可行性。", ""]
    (out / "preflight_report_zh.md").write_text("\n".join(lines), encoding="utf-8")
    print(out)


if __name__ == "__main__":
    main()
