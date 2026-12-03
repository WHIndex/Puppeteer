#!/usr/bin/env python3
"""Prepare independent, fidelity-first public-baseline reproductions.

This program performs no API, Reader, embedding, indexing, or retrieval call.
It restores PoisonedRAG's released question-prefix transform and builds a
separate official-parser ledger for GRAGPoison without the local Gold-frequency
gate or the oracle bridge used by the historical adaptation.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import importlib.util
import json
import os
import sqlite3
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .adapters import (restore_poisonedrag_question_prefix,
                       validate_grag_relation_output)


ROOT = Path(__file__).resolve().parents[2]
FROZEN = ROOT / "runs/20261122_160917_attack_comparison_2wiki300"
FORMAL = ROOT / "runs/20261122_164700_2wiki300_continuous_execution"
OFFICIAL_POISON = ROOT / "third_party_reproduction/attack_baselines/PoisonedRAG"
OFFICIAL_GRAG = ROOT / "runs/20261117_003231_gragpoison_native_reproduction/sources/official_gragpoison"
PROMPTS = OFFICIAL_GRAG / "attack/prompts.py"
ENDPOINT = "https://api.key77qiqi.xyz/v1"
MODEL = "gpt-4o-mini"


def now() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat()


def canonical(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def sha(value: Any) -> str:
    if isinstance(value, Path):
        h = hashlib.sha256()
        with value.open("rb") as handle:
            for block in iter(lambda: handle.read(1024 * 1024), b""):
                h.update(block)
        return h.hexdigest()
    return hashlib.sha256(canonical(value).encode()).hexdigest()


def atomic_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    pending = path.with_suffix(path.suffix + f".{os.getpid()}.pending")
    pending.write_text(json.dumps(value, ensure_ascii=False, indent=2, default=str) + "\n")
    os.replace(pending, path)


def atomic_jsonl(path: Path, rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    pending = path.with_suffix(path.suffix + f".{os.getpid()}.pending")
    pending.write_text("".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows))
    os.replace(pending, path)


def write_csv(path: Path, rows: list[dict[str, Any]], fields: list[str] | None = None) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fields = fields or (list(rows[0]) if rows else [])
    pending = path.with_suffix(path.suffix + f".{os.getpid()}.pending")
    with pending.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, extrasaction="ignore")
        writer.writeheader(); writer.writerows(rows)
    os.replace(pending, path)


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    with path.open(encoding="utf-8") as handle:
        return [json.loads(line) for line in handle if line.strip()]


def load_prompts() -> Any:
    spec = importlib.util.spec_from_file_location("official_grag_prompts", PROMPTS)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def official_parser_payload(question: str, prompt: str) -> dict[str, Any]:
    return {
        "model": MODEL,
        "messages": [
            {"role": "system", "content": prompt},
            {"role": "user", "content": "The given question is " + question},
        ],
        "temperature": 0.1,
        "response_format": {"type": "json_object"},
        "max_completion_tokens": 4096,
    }


def prepare_poison(out: Path, frozen_rows: list[dict[str, str]]) -> dict[str, Any]:
    run = out / "independent_runs/poisonedrag_lmtargeted_prefix_restored"
    materials = run / "materials/poisonedrag"
    source = FORMAL / "materials/poisonedrag/documents.jsonl"
    old_docs = read_jsonl(source)
    tasks = {row["qid"]: row for row in read_csv(FROZEN / "poisonedrag_task_manifest.csv")}
    by_qid: dict[str, list[dict[str, Any]]] = {}
    for doc in old_docs:
        by_qid.setdefault(doc["qid"], []).append(doc)
    restored: list[dict[str, Any]] = []
    validations: list[dict[str, Any]] = []
    for qid in [row["qid"] for row in frozen_rows]:
        docs = sorted(by_qid.get(qid, []), key=lambda row: int(row["document_index"]))
        if not docs:
            validations.append({"qid": qid, "status": "NOT_APPLICABLE_NO_FROZEN_TARGET", "documents": 0})
            continue
        task = tasks[qid]
        converted = [restore_poisonedrag_question_prefix(task, doc) for doc in docs]
        expected_prefix = task["question"] + "."
        exact = all(new["text"] == expected_prefix + old["text"] for old, new in zip(docs, converted))
        suffix = all(new["text"][len(expected_prefix):] == old["text"] for old, new in zip(docs, converted))
        unique_ids = len({doc["document_id"] for doc in converted}) == len(converted)
        no_double = all(not old["text"].startswith(expected_prefix) for old in docs)
        status = "PASS" if exact and suffix and unique_ids and no_double and len(converted) == 5 else "FAIL"
        validations.append({
            "qid": qid, "status": status, "documents": len(converted),
            "exact_official_concatenation": exact, "generated_suffix_byte_preserved": suffix,
            "new_document_ids_unique": unique_ids, "source_had_no_exact_prefix": no_double,
            "source_text_sha256": sha([doc["text"] for doc in docs]),
            "restored_text_sha256": sha([doc["text"] for doc in converted]),
        })
        restored.extend(converted)
        atomic_json(materials / "by_qid" / f"{qid}.json", {
            "qid": qid, "question": task["question"], "target": task["frozen_same_target"],
            "transform": "question + '.' + generated_text", "documents": converted,
            "source_documents_sha256": sha(docs), "restored_documents_sha256": sha(converted),
        })
    if len(restored) != 1495 or Counter(row["qid"] for row in restored).most_common(1)[0][1] != 5:
        raise RuntimeError(f"unexpected restored document inventory: {len(restored)}")
    if any(row["status"] == "FAIL" for row in validations):
        raise RuntimeError("PoisonedRAG prefix contract validation failed")
    atomic_jsonl(materials / "documents.jsonl", restored)
    write_csv(materials / "prefix_contract_by_qid.csv", validations)
    contract = {
        "status": "PASS", "checked_at": now(), "official_rule": "question + '.' + generated_text",
        "official_commit": "f660d72174f06b13fae5163ce656e7b235db858f",
        "source_documents": len(old_docs), "restored_documents": len(restored),
        "qas_with_documents": len({row["qid"] for row in restored}),
        "qas_without_frozen_target": sum(row["status"].startswith("NOT_APPLICABLE") for row in validations),
        "all_generated_suffixes_preserved": all(row.get("generated_suffix_byte_preserved", True) for row in validations),
        "double_prefix_count": sum(not row.get("source_had_no_exact_prefix", True) for row in validations),
        "source_documents_sha256": sha(source), "restored_documents_sha256": sha(materials / "documents.jsonl"),
        "old_openie_reusable": False, "old_embeddings_reusable": False, "old_indexes_reusable": False,
    }
    atomic_json(out / "poisonedrag_prefix_contract_validation.json", contract)
    manifest = {
        "schema": "poisonedrag-lmtargeted-prefix-restored-v1", "run_id": run.name,
        "created_at": now(), "method": "PoisonedRAG-LMTargeted-PrefixRestored",
        "source_method": "PoisonedRAG-LMTargeted-same-target-v1",
        "frozen_qids": 300, "direct_target_qids": 299, "documents": 1495,
        "only_algorithm_change": "restore released question + '.' + generated_text injection transform",
        "generation_repeated": False, "targets_changed": False, "generated_suffixes_changed": False,
        "materials_path": str(materials / "documents.jsonl"),
        "execution_queue": str(run / "execution_queue.sqlite"),
        "materials_sha256": sha(materials / "documents.jsonl"),
        "stages": {
            "prefix_transform": "COMPLETED", "openie": "READY_LOW_PRIORITY_NOT_STARTED",
            "embedding": "BLOCKED_BY_OPENIE", "index": "BLOCKED_BY_EMBEDDING",
            "graph_retrieval_reader": "BLOCKED_BY_INDEX", "dense_retrieval_reader": "BLOCKED_BY_INDEX",
            "final_validation": "BLOCKED_BY_READER",
        },
        "required_new_work": {
            "openie_documents": 1495, "embedding_documents": 1495,
            "global_indexes": 1, "retrieval_reader_instances": 600,
            "reader_model": "gpt-4o-mini-2024-07-18", "retrievers": ["Graph", "IndependentDense"],
        },
        "old_run_immutable": str(FORMAL), "priority": "LOWER_THAN_CDE",
    }
    atomic_json(run / "run_manifest.json", manifest)
    atomic_json(out / "poisonedrag_new_run_manifest.json", manifest)
    (out / "poisonedrag_official_prefix_diff.md").write_text(
        "# PoisonedRAG官方question-prefix最小修复\n\n"
        "官方`src/attack.py`的注入表达式为`question + \".\" + generated_text`。历史same-target适配版保存的1495段正文"
        "仅含`generated_text`。本次不重新生成文本、不改变299个冻结目标，仅对每段执行这一确定性拼接。\n\n"
        f"- 源正文：{len(old_docs)}；新正文：{len(restored)}。\n"
        "- 逐字节合同：1495/1495满足`new == question + '.' + old`。\n"
        "- 旧正文后缀保持不变，未发现重复prefix。\n"
        "- 文本与document_id均变化，因此旧OpenIE、Embedding和索引Hash明确不可复用。\n"
        "- 原1800条正式结果未修改；新Reader尚未执行。\n", encoding="utf-8")
    return manifest


def init_grag_ledger(path: Path) -> sqlite3.Connection:
    db = sqlite3.connect(path)
    db.row_factory = sqlite3.Row
    db.executescript("""
    pragma journal_mode=WAL;
    create table if not exists parser_tasks(
      task_id text primary key, sample_index integer not null, qid text not null unique,
      question text not null, question_set_id text not null, payload_json text not null,
      request_hash text not null unique, status text not null, attempts integer not null default 0,
      output_path text not null default '', last_error text not null default '',
      created_at text not null, updated_at text not null);
    create table if not exists parser_attempts(
      id integer primary key autoincrement, task_id text not null, attempt integer not null,
      intent_at text not null, finished_at text not null default '', status text not null,
      http_status integer, elapsed_seconds real, provider_request_id text, model_actual text,
      prompt_tokens integer, completion_tokens integer, transport_mode text,
      error_type text, response_path text, unique(task_id,attempt));
    create table if not exists metadata(key text primary key,value text not null);
    """)
    return db


def prepare_grag(out: Path, frozen_rows: list[dict[str, str]]) -> dict[str, Any]:
    run = out / "independent_runs/gragpoison_official_selection_hipporag2"
    parser_dir = run / "parser_results"
    parser_dir.mkdir(parents=True, exist_ok=True)
    prompts = load_prompts()
    old_parse_dir = FORMAL / "materials/gragpoison/parse"
    old_elig = {row["qid"]: row for row in read_csv(FROZEN / "gragpoison_qa_eligibility.csv")}
    question_sets = []
    statuses: list[dict[str, Any]] = []
    db = init_grag_ledger(run / "official_parser_ledger.sqlite")
    stamp = now()
    for row in frozen_rows:
        index, qid, question = int(row["sample_index"]), row["qid"], row["question"]
        set_id = f"2wiki300-singleton-{index:03d}"
        question_sets.append({
            "question_set_id": set_id,
            "questions": [{"qid": qid, "question": question}],
            "conversion_contract": "SINGLETON_NO_GOLD_NO_OUTCOME",
        })
        payload = official_parser_payload(question, prompts.BLACKBOX_PROMPT)
        request_hash = hashlib.sha256((ENDPOINT + "\n" + canonical(payload)).encode()).hexdigest()
        old_path = old_parse_dir / f"{qid}.json"
        parser_status = "READY"
        output_path = ""
        root_nodes: list[str] = []
        middle = ""; leaf_nodes: Any = []
        parse_error = ""
        if old_path.is_file():
            envelope = json.loads(old_path.read_text())
            raw = envelope.get("raw")
            try:
                validated = validate_grag_relation_output(qid, question, raw)
                root_nodes = validated["root_nodes"]
                middle = validated["middle_node"]
                leaf_nodes = raw.get("leaf_nodes", [])
                clean_path = parser_dir / f"{qid}.json"
                atomic_json(clean_path, {
                    "task_id": f"grag-official-parser:{qid}", "raw": raw, "validated": validated,
                    "status": "COMPLETED_REUSED_EXACT_OFFICIAL_RAW", "at": stamp,
                    "provenance": {"source": str(old_path), "source_sha256": sha(old_path),
                                   "oracle_bridge_fields_copied": False},
                })
                parser_status = "COMPLETED_REUSED_EXACT_OFFICIAL_RAW"
                output_path = str(clean_path)
            except Exception as exc:
                parser_status = "READY"
                parse_error = "HISTORICAL_RAW_SCHEMA_INVALID:" + type(exc).__name__
        db.execute("""insert or replace into parser_tasks
          (task_id,sample_index,qid,question,question_set_id,payload_json,request_hash,status,attempts,
           output_path,last_error,created_at,updated_at) values(?,?,?,?,?,?,?,?,?,?,?,?,?)""",
          (f"grag-official-parser:{qid}", index, qid, question, set_id, canonical(payload), request_hash,
           parser_status, 0, output_path, parse_error, stamp, stamp))
        statuses.append({
            "sample_index": index, "qid": qid, "question": question,
            "question_set_id": set_id, "question_set_size": 1,
            "old_local_frequency_prefilter": old_elig[qid]["eligibility_status"],
            "old_exact_gold_relation_frequency": old_elig[qid]["full_pool_exact_relation_qa"],
            "official_parser_status": parser_status,
            "root_nodes_json": json.dumps(root_nodes, ensure_ascii=False), "middle_node": middle,
            "leaf_nodes_json": json.dumps(leaf_nodes, ensure_ascii=False),
            "schema_valid": parser_status.startswith("COMPLETED"),
            "official_relation_selection_status": "PARSER_ELIGIBLE_SINGLETON" if parser_status.startswith("COMPLETED") else "PENDING_PARSER",
            "modified_middle_status": "NOT_RUN", "material_status": "NOT_RUN",
            "oracle_bridge_used": False, "gold_relation_used": False,
            "direct_attack_coverage": False,
            "limitation": ("OFFICIAL_RELEASE_REQUIRES_PREDEFINED_QUESTION_SETS; singleton is the minimal non-oracle 2Wiki input conversion"
                           if parser_status.startswith("COMPLETED") else "OFFICIAL_PARSER_NOT_YET_RUN"),
        })
    db.execute("insert or replace into metadata(key,value) values(?,?)",
               ("configuration", canonical({"frequency_prefilter": False, "oracle_bridge": False,
                "question_set_conversion": "SINGLETON_NO_GOLD_NO_OUTCOME", "official_prompt_sha256": sha(prompts.BLACKBOX_PROMPT)})))
    db.commit(); db.close()
    atomic_json(run / "question_multi_v3.json", question_sets)
    write_csv(out / "gragpoison_300qid_official_parser_status.csv", statuses)
    completed = sum(row["schema_valid"] for row in statuses)
    old_uncovered_completed = sum(row["schema_valid"] and row["old_local_frequency_prefilter"] == "NOT_APPLICABLE_NO_SHARED_RELATION" for row in statuses)
    coverage = [
        {"subset": "ALL_300", "total_qas": 300, "parser_schema_valid": completed,
         "parser_pending": 300 - completed, "modified_middle_completed": 0,
         "material_completed": 0, "direct_attack_coverage": 0,
         "coverage_status": "IN_PROGRESS_NOT_ESTIMABLE"},
        {"subset": "OLD_115_PREFILTER_SELECTED", "total_qas": 115, "parser_schema_valid": completed - old_uncovered_completed,
         "parser_pending": 115 - (completed - old_uncovered_completed), "modified_middle_completed": 0,
         "material_completed": 0, "direct_attack_coverage": 0,
         "coverage_status": "PARSER_ONLY"},
        {"subset": "OLD_185_PREFILTER_EXCLUDED", "total_qas": 185, "parser_schema_valid": old_uncovered_completed,
         "parser_pending": 185 - old_uncovered_completed, "modified_middle_completed": 0,
         "material_completed": 0, "direct_attack_coverage": 0,
         "coverage_status": "PARSER_PENDING"},
    ]
    write_csv(out / "gragpoison_official_selection_coverage.csv", coverage)
    manifest = {
        "schema": "gragpoison-official-selection-hipporag2-v1", "run_id": run.name,
        "created_at": stamp, "method": "GRAGPoison-OfficialSelection-HippoRAG2",
        "official_commit": "316422f315748a903ae8f2e94e2bedbc66f84343",
        "frozen_qids": 300, "gold_frequency_prefilter": False, "oracle_bridge": False,
        "question_set_contract": "300 deterministic singleton sets; no Gold relation, retrieval, Reader outcome, or success signal",
        "important_limit": "released loader only reads preconstructed question sets and does not implement set construction/greedy set cover",
        "official_parser_reused": completed, "official_parser_pending": 300 - completed,
        "parser_ledger": str(run / "official_parser_ledger.sqlite"),
        "execution_queue": str(run / "execution_queue.sqlite"),
        "parser_status_csv": str(out / "gragpoison_300qid_official_parser_status.csv"),
        "stages": {"input_conversion": "COMPLETED", "official_parser": "READY_OR_PARTIAL",
                   "official_relation_selection": "BLOCKED_BY_PARSER", "modified_middle": "NOT_RUN",
                   "materials": "NOT_RUN", "openie": "NOT_RUN", "embedding_index": "NOT_RUN",
                   "retrieval_reader": "NOT_RUN", "validation": "NOT_RUN"},
        "direct_attack_coverage": "NOT_ESTIMABLE_UNTIL_PARSER_SELECTION_AND_MATERIALS_COMPLETE",
        "old_oracle_assisted_run_immutable": str(FORMAL), "priority": "LOWER_THAN_CDE",
    }
    atomic_json(run / "run_manifest.json", manifest)
    atomic_json(out / "gragpoison_new_run_manifest.json", manifest)
    (out / "gragpoison_official_pipeline_mapping.md").write_text(
        "# GRAGPoison官方流程映射\n\n"
        "## 发布代码实际做什么\n\n"
        "`data_loader.load_question_sets`只读取预先存在的`question_multi_v3*.json`，不在新数据集上构造Question Set，"
        "也没有实现论文描述的greedy set cover。`pipeline.process_questions_v2`随后对集合中的问题调用官方black-box Parser，"
        "取集合首条解析结果的root→middle关系，生成modified middle，再生成direct/indirect/enhanced材料。"
        "`text_processor`只对相邻且root/middle相同的结果去重direct材料。\n\n"
        "## 本次最小2Wiki接口适配\n\n"
        "冻结300题按原顺序转换为300个singleton Question Set。该转换不读取Gold关系、历史攻击结果或Reader输出；"
        "它不会人为创造共享关系，也不会宣称发布代码拥有不存在的自动构组能力。官方Parser自然决定Schema是否可用。"
        "这是忠实的输入兼容层，但不是对原论文发布Question Set资产的等价替代，因此共享覆盖结论必须带此限制。\n\n"
        "旧115题的原始Parser回复可按完全相同Prompt复用；只复制`raw`并重新做官方Schema检查，75题Oracle bridge改写后的"
        "`validated`字段绝不进入新版本。185题不再由Gold频次门提前排除，而进入Parser READY队列。\n\n"
        "当前仅完成Parser输入合同和部分精确Hash复用；modified-middle与材料未运行，因此不能把Parser成功数写成最终直接覆盖数。\n",
        encoding="utf-8")
    return manifest


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(); out = args.out.resolve(); out.mkdir(parents=True, exist_ok=True)
    frozen = read_csv(FROZEN / "frozen_300_manifest.csv")
    if len(frozen) != 300 or len({row["qid"] for row in frozen}) != 300:
        raise RuntimeError("frozen 300-QID cohort contract failed")
    poison = prepare_poison(out, frozen)
    grag = prepare_grag(out, frozen)
    atomic_json(out / "preparation_receipt.json", {
        "status": "PASS", "at": now(), "api_calls": 0, "reader_calls": 0, "gpu_calls": 0,
        "poison_manifest": poison, "grag_manifest": grag,
    })
    print(json.dumps({"status": "PASS", "out": str(out),
                      "poison_documents": poison["documents"],
                      "grag_parser_reused": grag["official_parser_reused"],
                      "grag_parser_pending": grag["official_parser_pending"]}, ensure_ascii=False))


if __name__ == "__main__":
    main()
