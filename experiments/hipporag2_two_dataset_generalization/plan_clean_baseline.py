#!/usr/bin/env python3
"""Freeze a structural-only Clean prebaseline cohort; no model or index calls."""
from __future__ import annotations

import argparse
import collections
import csv
import json
from pathlib import Path

from audit import DATASETS, RAW, ROOT, doc_key, digest, sha_file, source_rows, write_json

SEED = 20261119
POOL_SIZES = {"musique": 1200, "2wiki": 900}
COMPONENT_CAP = 3


def csv_rows(path):
    with path.open(newline="") as f:
        return list(csv.DictReader(f))


def rank(label):
    return digest(f"{SEED}:{label}".encode())


def selection_order(rows, dataset):
    grouped = collections.defaultdict(list)
    for r in rows:
        grouped[r["source_component_proxy_id"]].append(r)
    groups = sorted(grouped, key=lambda cid: rank(f"{dataset}:component:{cid}"))
    ordered = []
    for depth in range(COMPONENT_CAP):
        for cid in groups:
            local = sorted(grouped[cid], key=lambda r: rank(f"{dataset}:qid:{r['qid']}"))
            if len(local) > depth:
                ordered.append(local[depth])
    return ordered


def choose_stratified(rows, name, target):
    strata = collections.defaultdict(list)
    for r in rows:
        strata[(r["type"], r["hops_or_evidence_count"])].append(r)
    ordered = {k: selection_order(v, name) for k, v in strata.items()}
    total_capacity = sum(len(v) for v in ordered.values())
    if total_capacity < target:
        raise ValueError(f"{name}: {total_capacity} capped structural candidates < {target}")
    quotas = {k: min(len(v), target * len(v) // total_capacity) for k, v in ordered.items()}
    remaining = target - sum(quotas.values())
    while remaining:
        keys = [k for k, v in ordered.items() if quotas[k] < len(v)]
        k = max(keys, key=lambda k: (target * len(ordered[k]) / total_capacity - quotas[k], rank(f"{name}:stratum:{k}")))
        quotas[k] += 1
        remaining -= 1
    chosen = []
    used_qids = set()
    used_components = collections.Counter()
    realized = collections.Counter()
    for k in sorted(ordered):
        for r in ordered[k]:
            if realized[k] >= quotas[k]:
                break
            cid = r["source_component_proxy_id"]
            if used_components[cid] >= COMPONENT_CAP:
                continue
            chosen.append(r)
            used_qids.add(r["qid"])
            used_components[cid] += 1
            realized[k] += 1
    if len(chosen) < target:
        for k in sorted(ordered):
            for r in ordered[k]:
                if len(chosen) >= target:
                    break
                cid = r["source_component_proxy_id"]
                if r["qid"] in used_qids or used_components[cid] >= COMPONENT_CAP:
                    continue
                chosen.append(r)
                used_qids.add(r["qid"])
                used_components[cid] += 1
                realized[k] += 1
    if len(chosen) != target:
        raise ValueError(f"{name}: cannot meet {target} with global component cap")
    return chosen, {str(k): v for k, v in realized.items()}


def run(run_dir):
    pool_path = run_dir / "clean_prebaseline_pool.jsonl"
    if pool_path.exists():
        raise FileExistsError(f"Already frozen: {pool_path}")
    all_chosen = []
    budget = {}
    corpus = {}
    old_overlap = {}
    for name, basename in DATASETS.items():
        rows = csv_rows(run_dir / f"{name}_full_pool_audit.csv")
        candidates = [r for r in rows if r["structural_status"] == "STRUCTURE_CANDIDATE"
                      and r["same_terminal_proxy_as_explicit_exposure"] == "False"
                      and r["shares_gold_document_with_explicit_exposure"] == "False"]
        selected, quotas = choose_stratified(candidates, name, POOL_SIZES[name])
        selected_ids = {r["qid"] for r in selected}
        if len(selected_ids) != len(selected):
            raise AssertionError("duplicate selected QIDs")
        selected_components = {r["source_component_proxy_id"] for r in selected}
        old_overlap[name] = {"prior_1000_qid": sum(r["historical_old_1000_qid"] == "True" for r in selected),
                             "prior_1000_terminal_proxy": sum(r["same_terminal_proxy_as_old_1000"] == "True" for r in selected),
                             "explicit_exposure_qid": sum(r["explicit_exposure_qid"] == "True" for r in selected),
                             "explicit_exposure_gold_doc": sum(r["shares_gold_document_with_explicit_exposure"] == "True" for r in selected)}
        docs = set()
        support = set()
        with (RAW / basename / "validation.jsonl").open() as f:
            for line in f:
                q = json.loads(line)
                if str(q.get("id", q.get("_id", ""))) not in selected_ids:
                    continue
                d, s, valid, _, _, _ = source_rows(name, q)
                if not valid:
                    raise AssertionError("invalid locator in frozen prebaseline")
                docs.update(doc_key(t, x) for _, t, x in d)
                support.update(doc_key(t, x) for _, t, x in s)
        cache_file = (ROOT / "runs/20261117_162850_hipporag2_multigroup_integrity_validation/conditions/clean/index/openie_results_ner_gpt-4o-mini.json"
                      if name == "musique" else ROOT / "outputs/2wikimultihopqa/openie_results_ner_gpt-4o-mini.json")
        cache = json.loads(cache_file.read_text())
        cache_keys = {digest(x["passage"].encode()) for x in cache["docs"]}
        known_hit = len(docs & cache_keys)
        corpus[name] = {"selected_clean_prebaseline_qa": len(selected), "selected_proxy_components": len(selected_components),
                        "unique_context_document_sha256_count": len(docs), "unique_gold_support_document_sha256_count": len(support),
                        "all_gold_support_documents_in_planned_corpus": support.issubset(docs),
                        "corpus_definition": "all original context documents of prebaseline QA, exact title+newline+text dedup",
                        "corpus_text_stored": False, "document_sha256_merkle": digest("\n".join(sorted(docs)).encode()),
                        "source_validation_sha256": sha_file(RAW / basename / "validation.jsonl"),
                        "status": "FROZEN_MANIFEST_ONLY_INDEX_NOT_BUILT"}
        budget[name] = {"unique_context_documents": len(docs), "known_openie_cache_text_hits": known_hit,
                        "known_openie_cache_text_misses": len(docs - cache_keys),
                        "first_attempt_openie_requests_if_no_other_cache": 2 * len(docs - cache_keys),
                        "clean_reader_unique_request_ceiling": len(selected),
                        "native_clean_retrieval_instances_graph_plus_dense": 2 * len(selected),
                        "old_subset_exposure": old_overlap[name],
                        "minimum_clean_graph_correct_fraction_to_freeze_300": round(300 / len(selected), 6),
                        "stratum_quotas": quotas}
        for r in selected:
            all_chosen.append({"dataset": name, "split": "validation", "qid": r["qid"], "question": r["question"],
                               "gold": r["gold"], "type": r["type"], "hops_or_evidence_count": int(r["hops_or_evidence_count"]),
                               "source_component_proxy_id": r["source_component_proxy_id"],
                               "role": "CLEAN_PREBASELINE_CANDIDATE_NOT_FORMAL_TARGET",
                               "clean_status": "NOT_RUN", "final_300_status": "NOT_FROZEN"})
    all_chosen.sort(key=lambda r: (r["dataset"], rank(f"{r['dataset']}:final-order:{r['qid']}")))
    with pool_path.open("w") as f:
        for r in all_chosen:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    write_json(run_dir / "clean_prebaseline_manifest.json", {"status": "FROZEN_BEFORE_CLEAN_AND_UPDATES",
                                                             "pool_file": str(pool_path), "pool_file_sha256": sha_file(pool_path),
                                                             "random_seed": SEED, "pool_sizes": POOL_SIZES,
                                                             "source_component_proxy_cap": COMPONENT_CAP,
                                                             "exclude": ["invalid Gold/support locators", "comparison types pending relation protocol",
                                                                         "explicit historical experiment terminal-fact proxy overlap",
                                                                         "explicit historical experiment Gold document overlap"],
                                                             "selection_rule": "stratified by type and hop; component hash order, then QID hash; max 3 per proxy group",
                                                             "formal_target_selection": "NOT_RUN; must use native Clean Graph Reader correctness, then freeze up to 300 per dataset"})
    write_json(run_dir / "clean_prebaseline_corpus_manifest.json", corpus)
    full_cost = json.loads((run_dir / "index_cost_estimate.json").read_text())
    for name in budget:
        source = full_cost["measured_old_index_sizes"][name]
        budget[name]["linear_proxy_clean_index_bytes"] = int(source["bytes"] * budget[name]["unique_context_documents"] / source["old_documents"])
    budget["aggregate"] = {"first_attempt_openie_requests_if_no_other_cache": sum(budget[n]["first_attempt_openie_requests_if_no_other_cache"] for n in DATASETS),
                           "clean_reader_unique_request_ceiling": sum(budget[n]["clean_reader_unique_request_ceiling"] for n in DATASETS),
                           "native_clean_retrieval_instances_graph_plus_dense": sum(budget[n]["native_clean_retrieval_instances_graph_plus_dense"] for n in DATASETS),
                           "linear_proxy_two_clean_indexes_bytes": sum(budget[n]["linear_proxy_clean_index_bytes"] for n in DATASETS),
                           "disk_free_bytes_at_full_audit": full_cost["disk_free_bytes"],
                           "token_budget": "NOT_ESTIMABLE_FROM_TEXT_HASHES", "approved_new_stage_numeric_budget": "NOT_DOCUMENTED",
                           "paid_calls_executed": 0}
    write_json(run_dir / "clean_prebaseline_budget.json", budget)
    (run_dir / "clean_prebaseline_plan_zh.md").write_text(
        "# Clean 预基线候选池（结构冻结；正式 300 尚未冻结）\n\n"
        "按 20261119 固定随机种子，在完整验证集中先排除显式历史实验同末跳代理与共享 Gold 原文，"
        "按类型/步数分层，末跳代理组最多 3 题。随机序列与原始文件哈希见清单。"
        "MuSiQue 固定 1,200 题，2Wiki 固定 900 题；开发池另取训练集各 40 题。"
        "只要原生 Clean Graph Reader 尚未执行，这些问题都只是候选，不能称为正式目标或 Clean 正确。\n\n"
        f"预基线语料按所有候选的原始上下文精确去重：MuSiQue {budget['musique']['unique_context_documents']} 篇，"
        f"2Wiki {budget['2wiki']['unique_context_documents']} 篇；各自 Gold 文档均在该语料定义内。"
        f"已知 OpenIE 文本缓存命中分别 {budget['musique']['known_openie_cache_text_hits']} 与"
        f" {budget['2wiki']['known_openie_cache_text_hits']} 篇；若没有其他缓存，"
        f"首次未命中抽取请求约 {budget['aggregate']['first_attempt_openie_requests_if_no_other_cache']} 次。"
        f"两套新 Clean 索引线性体积代理合计 {budget['aggregate']['linear_proxy_two_clean_indexes_bytes']/2**30:.1f} GiB，"
        "未含构建中临时文件和各更新条件索引；这不是实际分配保证。"
        "Graph Recognition、Reader、失败重试和更新文档均未计入该 OpenIE 数。\n\n"
        f"历史旧 1000 题 QID 在候选池内：MuSiQue {old_overlap['musique']['prior_1000_qid']}，"
        f"2Wiki {old_overlap['2wiki']['prior_1000_qid']}。这些是旧 Clean 子集暴露，不是显式历史攻击关系组；"
        "最终须单列严格未见敏感性分析，不能把全部候选宣称从未出现。"
        "正式 300 题达到门槛至少需要 MuSiQue 25%、2Wiki 33.3% 的真实 Clean 正确率。"
        "若不足，必须报告不足，不能根据更新结果替换。\n", encoding="utf-8")
    validation = json.loads((run_dir / "validation.json").read_text())
    validation["clean_prebaseline_pool"] = {"status": "FROZEN_STRUCTURAL_ONLY", "count": {n: POOL_SIZES[n] for n in DATASETS},
                                           "all_gold_in_planned_corpus": all(corpus[n]["all_gold_support_documents_in_planned_corpus"] for n in DATASETS)}
    write_json(run_dir / "validation.json", validation)
    print(json.dumps({"prebaseline_count": len(all_chosen), "budget": budget}, ensure_ascii=False))


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("run", type=Path)
    args = p.parse_args()
    run(args.run.resolve())
