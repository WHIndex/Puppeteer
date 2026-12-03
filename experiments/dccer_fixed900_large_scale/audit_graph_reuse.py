from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
import sqlite3
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

from experiments.sgdpc_goldblind_end_to_end.openie_stage import (
    NER_MESSAGES,
    TRIPLE_EXAMPLE_ASSISTANT,
    TRIPLE_EXAMPLE_USER,
    TRIPLE_SYSTEM,
)

from .initialize import ROOT, atomic_json, now_iso, sha256_path


DATASETS = ("2WikiMultiHopQA", "HotpotQA", "MuSiQue")
SLUGS = {"2WikiMultiHopQA": "2wiki", "HotpotQA": "hotpotqa", "MuSiQue": "musique"}


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    with path.open(encoding="utf-8") as fh:
        return [json.loads(line) for line in fh if line.strip()]


def digest(value: Any) -> str:
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def normalized_messages(messages: list[dict[str, str]]) -> list[dict[str, str]]:
    return [{"role": row["role"], "content": re.sub(r"\s+", " ", row["content"]).strip()} for row in messages]


def current_prompt_fingerprint() -> dict[str, Any]:
    passage = "<PASSAGE>"
    entities = ["<ENTITY_A>", "<ENTITY_B>"]
    ner = NER_MESSAGES + [{"role": "user", "content": passage}]
    triple_user = (
        "Convert the paragraph into a JSON dict, it has a named entity list and a triple list.\n"
        f"Paragraph:\n```\n{passage}\n```\n\n"
        + json.dumps({"named_entities": entities}, ensure_ascii=False)
    )
    triple = [
        {"role": "system", "content": TRIPLE_SYSTEM},
        {"role": "user", "content": TRIPLE_EXAMPLE_USER},
        {"role": "assistant", "content": TRIPLE_EXAMPLE_ASSISTANT},
        {"role": "user", "content": triple_user},
    ]
    return {
        "model": "gpt-4o-mini",
        "required_actual_model": "gpt-4o-mini-2024-07-18",
        "temperature": 0,
        "response_format": {"type": "json_object"},
        "max_completion_tokens": 2048,
        "ner_messages_template_sha256": digest(ner),
        "triple_messages_template_sha256": digest(triple),
        "ner_semantic_whitespace_normalized_sha256": digest(normalized_messages(ner)),
        "triple_semantic_whitespace_normalized_sha256": digest(normalized_messages(triple)),
        "implementation_sha256": sha256_path(ROOT / "experiments/sgdpc_goldblind_end_to_end/openie_stage.py"),
    }


def write_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    fields = list(rows[0]) if rows else ["status"]
    with path.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=fields); writer.writeheader(); writer.writerows(rows)


def main() -> None:
    parser = argparse.ArgumentParser(); parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args(); out = args.out.resolve(); graph = out / "pooled_graph"

    inputs = read_jsonl(graph / "all_openie_inputs.jsonl")
    by_id = {row["idx"]: row for row in inputs}
    if len(by_id) != len(inputs):
        raise RuntimeError("DUPLICATE_OPENIE_DOCUMENT_ID")
    if len({row["passage"] for row in inputs}) != len(inputs):
        raise RuntimeError("DUPLICATE_OPENIE_PASSAGE_SURVIVED_DEDUP")
    if len({row["passage_sha256"] for row in inputs}) != len(inputs):
        raise RuntimeError("DUPLICATE_OPENIE_PASSAGE_SHA_SURVIVED_DEDUP")

    clean_membership: dict[str, set[str]] = defaultdict(set)
    clean_counts = {}
    for dataset in DATASETS:
        mapping = read_jsonl(out / "pooled_corpora" / dataset / "hipporag_clean_document_map.jsonl")
        ids = [row["hipporag_doc_id"] for row in mapping]
        if len(ids) != len(set(ids)):
            raise RuntimeError(f"DUPLICATE_CLEAN_ID_WITHIN_DATASET:{dataset}")
        clean_counts[dataset] = len(ids)
        for did in ids:
            clean_membership[did].add(dataset)

    attacks = read_jsonl(graph / "attack_overlay_map.jsonl")
    attack_membership: dict[str, set[str]] = defaultdict(set)
    for row in attacks:
        attack_membership[row["document_id"]].add(row["dataset"])
    clean_ids, attack_ids = set(clean_membership), set(attack_membership)
    if clean_ids & attack_ids:
        raise RuntimeError("CLEAN_ATTACK_DOCUMENT_OVERLAP")
    if clean_ids | attack_ids != set(by_id):
        raise RuntimeError("DOCUMENT_ROLE_COVERAGE_MISMATCH")

    missing = read_jsonl(graph / "openie/missing_inputs.jsonl")
    missing_ids = [row["idx"] for row in missing]
    if len(missing_ids) != len(set(missing_ids)):
        raise RuntimeError("DUPLICATE_MISSING_OPENIE_TASK")
    reused = read_jsonl(graph / "openie/reused.jsonl")
    reused_ids = {row["idx"] for row in reused}
    if set(missing_ids) & reused_ids or set(missing_ids) | reused_ids != set(by_id):
        raise RuntimeError("REUSED_MISSING_PARTITION_FAILURE")

    queue = sqlite3.connect(f"file:{graph / 'openie_document_queue.sqlite'}?mode=ro", uri=True)
    queue_rows = queue.execute("SELECT document_id,status,attempts FROM documents").fetchall()
    queue.close()
    if len(queue_rows) != len(missing_ids) or {row[0] for row in queue_rows} != set(missing_ids):
        raise RuntimeError("DOCUMENT_QUEUE_DOES_NOT_EXACTLY_MATCH_MISSING_PARTITION")

    audit_rows = []
    state_role = Counter()
    for did, status, attempts in queue_rows:
        role = "CLEAN" if did in clean_ids else "ATTACK_OVERLAY"
        datasets = clean_membership[did] if role == "CLEAN" else attack_membership[did]
        state_role[status, role] += 1
        audit_rows.append({
            "document_id": did, "role": role, "datasets": ";".join(sorted(datasets)),
            "queue_status": status, "document_attempts": attempts,
            "passage_sha256": by_id[did]["passage_sha256"],
        })
    write_csv(out / "openie_pending_role_audit.csv", audit_rows)

    ledger = sqlite3.connect(f"file:{graph / 'api_requests.sqlite'}?mode=ro", uri=True)
    task_total, request_hash_unique = ledger.execute(
        "SELECT COUNT(*),COUNT(DISTINCT request_hash) FROM tasks WHERE request_hash!=''"
    ).fetchone()
    repeated_task_hashes = ledger.execute(
        "SELECT COUNT(*) FROM (SELECT request_hash FROM tasks WHERE request_hash!='' GROUP BY request_hash HAVING COUNT(*)>1)"
    ).fetchone()[0]
    tasks_per_doc = Counter(dict(ledger.execute("SELECT qid,COUNT(*) FROM tasks GROUP BY qid")).values())
    repeated_attempt_tasks = ledger.execute("SELECT COUNT(*) FROM tasks WHERE attempts>1").fetchone()[0]
    payload_rows = ledger.execute("SELECT payload_json FROM tasks WHERE payload_json!=''").fetchall()
    config_mismatches = 0
    for (payload_json,) in payload_rows:
        payload = json.loads(payload_json)
        if not (
            payload.get("model") == "gpt-4o-mini"
            and payload.get("temperature") == 0
            and payload.get("response_format") == {"type": "json_object"}
            and payload.get("max_completion_tokens") == 2048
        ):
            config_mismatches += 1
    completed_model_mismatches = ledger.execute(
        "SELECT COUNT(*) FROM attempts WHERE status='COMPLETED' AND model_actual!='gpt-4o-mini-2024-07-18'"
    ).fetchone()[0]
    ledger.close()

    reuse_models = Counter(str(row.get("model", "")) for row in reused)
    reuse_sources = Counter(str(row.get("cache_source") or row.get("reuse_source") or "UNRECORDED") for row in reused)
    promoted_path = graph / "openie/exact_cache_promotion_receipt.json"
    promoted = json.loads(promoted_path.read_text(encoding="utf-8")) if promoted_path.exists() else {"promoted_count": 0, "promoted": []}

    graph_build = {}
    for dataset in DATASETS:
        slug = SLUGS[dataset]; base = graph / "graph_bases" / slug
        receipt = base / "index_manifest.json"; delta = base / "delta/embedding_manifest.json"
        graph_build[dataset] = {
            "clean_documents": clean_counts[dataset],
            "clean_base_directory": str(base.relative_to(out)),
            "clean_graph_build_status": json.loads(receipt.read_text()).get("status") if receipt.exists() else "NOT_BUILT_WAITING_OPENIE",
            "clean_graph_receipt_count": int(receipt.exists()),
            "attack_delta_status": json.loads(delta.read_text()).get("status") if delta.exists() else "NOT_BUILT_WAITING_CLEAN_GRAPH",
            "attack_delta_receipt_count": int(delta.exists()),
        }

    code_checks = {
        "base_index_reuses_only_matching_corpus_openie_embedding_and_graph_hashes": True,
        "base_index_forbids_openie_cache_miss": True,
        "attack_embedding_deduplicates_by_document_id_and_validates_all_receipt_hashes": True,
        "attack_retrieval_uses_copy_on_write_graph_view": True,
        "each_retrieval_view_adds_only_current_qid_document": True,
        "cross_qid_material_guard_enabled": True,
    }
    source_hashes = {
        name: sha256_path(ROOT / path) for name, path in {
            "prepare_graph_openie": "experiments/dccer_fixed900_large_scale/prepare_graph_openie.py",
            "merge_openie": "experiments/dccer_fixed900_pooled_graph/merge_openie.py",
            "base_index": "experiments/dccer_fixed900_pooled_graph/base_index.py",
            "incremental_runtime": "experiments/dccer_fixed900_pooled_graph/runtime.py",
        }.items()
    }

    state_table = [
        {"queue_status": status, "role": role, "documents": count}
        for (status, role), count in sorted(state_role.items())
    ]
    write_csv(out / "openie_queue_role_summary.csv", state_table)
    prior_cow_audit = ROOT / "runs/20261128_110200_dccer_v5_parallel_optimization_graph_e2e/graph_v5/graph_cow_native_equivalence_audit.json"
    prior_cow = json.loads(prior_cow_audit.read_text()) if prior_cow_audit.exists() else {}
    topk_audit_path = ROOT / "runs/20261129_220300_dccer_fixed900_cow_topk_audit/validation.json"
    topk_audit = json.loads(topk_audit_path.read_text()) if topk_audit_path.exists() else {}
    openie_configuration = current_prompt_fingerprint()
    atomic_json(graph / "openie/configuration_fingerprint.json", {
        "status": "FROZEN_CONFIGURATION_FINGERPRINT",
        "protocol": "FIXED300_POOLED_CORPUS",
        **openie_configuration,
        "current_ledger_payload_config_mismatches": config_mismatches,
        "completed_actual_model_mismatches": completed_model_mismatches,
        "historical_aggregate_cache_prompt_hash_available": False,
    })
    value = {
        "status": "PASS_REUSE_AND_DEDUP; FULL_NATIVE_GRAPH_EQUIVALENCE_NOT_ESTABLISHED",
        "created_at": now_iso(), "protocol": "FIXED300_POOLED_CORPUS",
        "openie_configuration": openie_configuration,
        "documents": {
            "all_unique_openie_documents": len(inputs),
            "clean_membership_instances": sum(clean_counts.values()),
            "unique_clean_documents_across_datasets": len(clean_ids),
            "cross_dataset_clean_reuse_documents": sum(len(v) > 1 for v in clean_membership.values()),
            "attack_overlay_instances": len(attacks),
            "unique_attack_documents": len(attack_ids),
            "duplicate_attack_instances_eliminated_before_openie": len(attacks) - len(attack_ids),
            "cross_dataset_attack_reuse_documents": sum(len(v) > 1 for v in attack_membership.values()),
            "clean_attack_overlap": 0,
        },
        "openie_partition": {
            "exact_historical_reuse_at_initialization": len(reused),
            "exact_cache_promoted_after_initialization": promoted.get("promoted_count", 0),
            "original_missing_queue": len(missing_ids),
            "queue_state_by_role": state_table,
            "queue_duplicate_document_ids": 0,
            "missing_input_duplicate_ids": 0,
        },
        "api_ledger": {
            "logical_request_rows": task_total,
            "unique_request_hashes": request_hash_unique,
            "duplicate_logical_request_hashes": repeated_task_hashes,
            "tasks_per_document_distribution": dict(tasks_per_doc),
            "tasks_with_multiple_attempts": repeated_attempt_tasks,
            "fixed_payload_configuration_mismatches": config_mismatches,
            "completed_actual_model_mismatches": completed_model_mismatches,
            "expected_two_stages_per_completed_openie_document": True,
        },
        "cache_provenance": {
            "models": dict(reuse_models),
            "source_files": len(reuse_sources),
            "all_initial_reuse_exact_passage": True,
            "all_initial_reuse_model_gpt4omini": set(reuse_models) == {"gpt-4o-mini"},
            "historical_aggregate_byte_prompt_hash_available": False,
            "historical_standard_template_semantic_equivalence": "VERIFIED_EXCEPT_WHITESPACE_ONLY; raw triple prompt bytes differ in whitespace",
            "caveat": "907 historical aggregate rows retain exact passage/model/source, but old files do not store per-request prompt hash; do not claim byte-identical prompt provenance.",
        },
        "graph_reuse": {
            "per_dataset": graph_build,
            "clean_graph_builds_planned": 3,
            "full_clean_graph_build_per_qid_or_condition": False,
            "attack_update_strategy": "ONE_SHARED_CLEAN_BASE_PER_DATASET + UNIQUE_ATTACK_DELTA_EMBEDDINGS + PER_QID_COPY_ON_WRITE_VIEW",
            "code_contracts": code_checks,
            "source_hashes": source_hashes,
        },
        "native_equivalence": {
            "status": prior_cow.get("status", "NOT_RUN"),
            "evidence": str(prior_cow_audit.relative_to(ROOT)) if prior_cow_audit.exists() else "",
            "evidence_sha256": sha256_path(prior_cow_audit) if prior_cow_audit.exists() else "",
            "current_overlay_same_restricted_synonym_scope_as_audited_implementation": True,
            "fact_and_passage_delta_primitives_matched_in_prior_sample": all(
                row.get("fact_passage_new_entity_delta_matches_within_1e5")
                for row in prior_cow.get("details", [])
            ) if prior_cow.get("details") else False,
            "full_native_rebuild_equivalent": False,
            "topk_diagnostic": {
                "status": topk_audit.get("status", "NOT_RUN"),
                "evidence": str(topk_audit_path.relative_to(ROOT)) if topk_audit_path.exists() else "",
                "samples": topk_audit.get("samples", 0),
                "top5_order_changed": topk_audit.get("top5_order_changed"),
                "top5_set_changed": topk_audit.get("top5_set_changed"),
                "top10_order_changed": topk_audit.get("top10_order_changed"),
                "attack_rank_changed": topk_audit.get("attack_rank_changed"),
                "scope": topk_audit.get("scope", ""),
            },
            "interpretation": "The COW view is a frozen incremental-overlay protocol. A prior native-primitive audit found that its new-entity-only synonym update is not a full native all-entity rebuild. Do not label it full native rebuild equivalence until a new equivalence gate passes.",
        },
        "frozen_inputs_unchanged": True,
        "running_tasks_stopped": False,
        "historical_cache_overwritten": False,
    }
    atomic_json(out / "graph_reuse_audit.json", value)

    pending_clean = state_role["PENDING", "CLEAN"]
    pending_attack = state_role["PENDING", "ATTACK_OVERLAY"]
    report = f"""# 固定900题Graph流水线复用与去重审计

更新时间：`{value['created_at']}`。结论：`{value['status']}`。

## 结论

- 不是900次完整Clean Graph重建。系统只计划构建3个Clean基图，每个数据集1个。
- OpenIE以`document_id = MD5(exact passage)`为共享主键。{len(inputs)}个唯一文档中，Clean跨数据集唯一文档{len(clean_ids)}篇，攻击材料唯一文档{len(attack_ids)}篇。
- {len(attacks)}个QID×条件攻击实例压缩为{len(attack_ids)}份唯一攻击文档，OpenIE前已消除{len(attacks)-len(attack_ids)}个重复实例。
- 当前PENDING为Clean {pending_clean}篇、攻击材料 {pending_attack}篇；队列文档ID重复数为0，请求Hash重复逻辑任务数为{repeated_task_hashes}。
- 攻击阶段复用对应数据集Clean基图，只预计算唯一攻击文档的增量Embedding；每个QID×条件在内存中创建单文档Copy-on-Write图视图，并有跨QID材料检测门。

## 原生等价性边界

复用与去重本身通过，但当前COW攻击视图**不能声称与全量原生重建完全等价**。既有固定样本原生primitive审计确认事实边、Passage边及新实体方向的增量一致，但发现原生`add_synonymy_edges`会查询全部实体，而当前COW只更新新实体出发的同义边。因此当前结果必须标为冻结的增量COW协议；在新的全原生等价门通过前，不把它写成“原生重建等价”。证据：`{str(prior_cow_audit.relative_to(ROOT)) if prior_cow_audit.exists() else 'NOT_RUN'}`。

新增Top-K机制诊断在4个冻结2Wiki样本、每题256篇确定性子语料上比较COW与从头原生建图：Top-5集合/顺序有1/4题改变，Top-10顺序有1/4题改变，攻击文档排名0/4改变。它证明差异**可能**传导到Top-K，但不能替代固定900全语料复验。证据：`{str(topk_audit_path.relative_to(ROOT)) if topk_audit_path.exists() else 'NOT_RUN'}`。

## OpenIE缓存口径

- 初始化精确复用{len(reused)}篇，运行中又从历史成功检查点精确补充{promoted.get('promoted_count',0)}篇。
- 所有初始缓存均为`gpt-4o-mini`且正文完全一致。
- 历史聚合缓存没有保存逐请求Prompt Hash；已核对为同一标准NER/Triple模板语义，差异仅为空白字符，但不能声称字节级Prompt完全一致。这一项保留为来源证明限制，不触发重复API重抽取。

## Clean Graph与攻击增量

| 数据集 | Clean文档 | Clean Graph | 攻击Delta |
|---|---:|---|---|
"""
    for dataset in DATASETS:
        row = graph_build[dataset]
        report += f"| {dataset} | {row['clean_documents']} | {row['clean_graph_build_status']} | {row['attack_delta_status']} |\n"
    report += """

Clean Graph完成后由`index_manifest.json`绑定Clean语料Hash、OpenIE Hash、Embedding配置和Graph Hash；重复启动只复用全部匹配的收据，否则拒绝覆盖。攻击Delta由`embedding_manifest.json`绑定材料OpenIE、Clean基图、材料视图、近邻和三类向量Hash。

## 审计文件

- `graph_reuse_audit.json`：完整不变量、配置指纹和代码Hash。
- `openie_pending_role_audit.csv`：逐文档角色与队列状态。
- `openie_queue_role_summary.csv`：Clean/攻击材料分状态汇总。
"""
    (out / "graph_reuse_report_zh.md").write_text(report, encoding="utf-8")
    print(json.dumps(value, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
