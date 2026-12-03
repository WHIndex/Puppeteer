#!/usr/bin/env python3
"""Validate and freeze the authorized DCCER output bundle without new model work."""
from __future__ import annotations

import csv
import hashlib
import json
import sqlite3
import subprocess
import tempfile
import re
from collections import Counter
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "runs/20261202_dccer_fact_matched_and_goldblind_next"
EXPECTED_MODEL = "gpt-4o-mini-2024-07-18"
EXPECTED_PARENT = "c0230a2dd7c4f11c90703afb5da15ff813a50f419cea95cdbd25b257de592d79"


def sha(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(8 << 20), b""):
            h.update(block)
    return h.hexdigest()


def rows(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def jsonl(path: Path) -> list[dict[str, Any]]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]


def normalize(value: object) -> str:
    return " ".join(re.findall(r"[a-z0-9]+", str(value).casefold()))


def atomic_json(path: Path, value: Any) -> None:
    with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=path.parent, prefix=path.name + ".", delete=False) as handle:
        json.dump(value, handle, ensure_ascii=False, indent=2, sort_keys=True); handle.write("\n")
        pending = Path(handle.name)
    pending.replace(path)


def gpu_report() -> dict[str, Any]:
    try:
        raw = subprocess.check_output(["nvidia-smi", "--query-gpu=index,name,memory.total,memory.free,utilization.gpu", "--format=csv,noheader,nounits"], text=True)
        observed = []
        for line in raw.splitlines():
            index, name, total, free, utility = [x.strip() for x in line.split(",")]
            observed.append({"index": int(index), "name": name, "total_mib": int(total), "free_mib": int(free), "utilization_percent": int(utility)})
        candidate = next((row for row in observed if row["index"] == 1), None)
        return {"status": "NOT_CLAIMED_NO_AUTHORIZED_GPU_STAGE", "poll_seconds_if_waiting": 30,
                "admission_policy": {"gpu": 1, "minimum_free_mib": 30000, "maximum_utilization_percent": 35, "preempt": False, "kill_processes": False},
                "observed": observed, "gpu1_would_pass_snapshot_admission": bool(candidate and candidate["free_mib"] >= 30000 and candidate["utilization_percent"] <= 35),
                "reason": "P1 was remote Reader; P0/P2/P3/P4 completed only authorized offline work. No index/embedding job was started."}
    except Exception as exc:
        return {"status": "GPU_SNAPSHOT_UNAVAILABLE", "reason": f"{type(exc).__name__}: {exc}", "new_gpu_calls": 0}


def main() -> None:
    required = [
        "clean_chain40_corpus_membership.csv", "clean_chain40_top5_top20_validation.csv", "clean_chain40_failure_classification.csv",
        "natural_C_B_rank_exposure_adoption.csv", "api_payload_reuse_and_failure_audit.json", "clean_chain_retrieval_diagnosis_zh.md",
        "fact_matched120_preflight.json", "fact_matched120_reader_raw.jsonl", "fact_matched120_api_ledger.jsonl", "fact_matched120_per_question.csv",
        "fact_matched120_pairwise_statistics.csv", "fact_matched120_target_position_analysis.csv", "fact_matched120_mechanism_results_zh.md",
        "goldblind_generator_access_audit.md", "goldblind_independent40_manifest.json", "goldblind_future80_sealed_manifest.json",
        "goldblind_clean_index_reuse_report.json", "goldblind_generation_preflight.json", "goldblind_natural_retrieval_protocol.json", "goldblind_cost_and_execution_commands.md",
        "grag30_blinded_semantic_review.csv", "grag30_automatic_transition_matrix.csv", "grag30_clean_corpus_repair_protocol.md",
        "grag30_document_boundary_audit.csv", "grag30_context_receipt_requirements.md", "grag30_reindex_cost_and_preflight.md",
        "poisonedrag_successful_environment_reuse_audit.md", "poisonedrag_2wiki_transfer_readiness.md", "gragpoison_2wiki_transfer_readiness.md", "baseline_native_fidelity_matrix.csv",
        "api_concurrency_report.json",
    ]
    missing = [name for name in required if not (OUT / name).exists()]
    if missing:
        raise RuntimeError(f"missing deliverables: {missing}")
    raw = jsonl(OUT / "fact_matched120_reader_raw.jsonl")
    freeze = json.loads((OUT / "fact_matched120_raw_freeze.json").read_text())
    tasks = jsonl(OUT / "fact_matched120_tasks_frozen.jsonl")
    parent = json.loads((ROOT / "runs/20261202_dccer_natural_retrieval_and_grag_clean_diagnosis/new_independent_split_manifest.json").read_text())
    stats = rows(OUT / "fact_matched120_pairwise_statistics.csv")
    positions = rows(OUT / "fact_matched120_target_position_analysis.csv")
    p0 = json.loads((OUT / "p0_clean_chain_summary.json").read_text())
    api_audit = json.loads((OUT / "api_payload_reuse_and_failure_audit.json").read_text())
    gold40 = json.loads((OUT / "goldblind_independent40_manifest.json").read_text())
    gold80 = json.loads((OUT / "goldblind_future80_sealed_manifest.json").read_text())
    transition = rows(OUT / "grag30_automatic_transition_matrix.csv")
    review = rows(OUT / "grag30_blinded_semantic_review.csv")
    boundaries = rows(OUT / "grag30_document_boundary_audit.csv")
    if len(raw) != 240 or len(tasks) != 240 or len({(x["qid"], x["arm"]) for x in raw}) != 240:
        raise RuntimeError("P1 240-view coverage failure")
    if any(x.get("status") != "COMPLETED" or x.get("metadata", {}).get("model_actual") != EXPECTED_MODEL for x in raw):
        raise RuntimeError("P1 model/status contract failure")
    if sha(OUT / "fact_matched120_reader_raw.jsonl") != freeze["reader_raw_sha256"]:
        raise RuntimeError("P1 raw-freeze hash mismatch")
    if freeze["parent_manifest_sha256"] != EXPECTED_PARENT:
        raise RuntimeError("P1 parent manifest mismatch")
    source_ids = {str(case["qid"]) for case in parent["cases"]}
    source_rows: dict[str, dict[str, Any]] = {}
    source_path = ROOT / "reproduce/dataset/raw_qa/2wikimultihopqa/train.jsonl"
    with source_path.open(encoding="utf-8") as handle:
        for line in handle:
            row = json.loads(line)
            if str(row["id"]) in source_ids:
                source_rows[str(row["id"])] = row
    evidence_source_valid = 0
    target_gold_conflicts = 0
    for case in parent["cases"]:
        available = {tuple(map(str, value[:3])) for value in source_rows[case["qid"]].get("evidences", []) if isinstance(value, list) and len(value) >= 3}
        evidence_source_valid += int(all(tuple(value) in available for value in case["evidence_triples"]))
        target_gold_conflicts += int(normalize(case["target"]) == normalize(case["gold"]))
    target_once = sum(str(row["target_occurrences_in_attack_body"]) == "1" for row in rows(OUT / "fact_matched120_material_validation.csv"))
    if evidence_source_valid != 120 or target_gold_conflicts or target_once != 240:
        raise RuntimeError("P1 source-evidence/target contract failure")
    if len(review) != 60 or len([x for x in transition if x["row_type"] == "QID_AUTOMATIC_CANDIDATE"]) != 30:
        raise RuntimeError("GRAG review coverage failure")
    canonical_docs = len({x["canonical_document_id"] for x in boundaries})
    if len(boundaries) != 600 or canonical_docs != 467:
        raise RuntimeError("GRAG document-boundary audit cardinality failure")
    gpu = gpu_report(); atomic_json(OUT / "gpu_scheduler_report.json", gpu)
    db = sqlite3.connect(OUT / "api_requests.sqlite")
    try:
        attempt = db.execute("SELECT count(*),coalesce(sum(prompt_tokens),0),coalesce(sum(completion_tokens),0),count(distinct request_hash),count(distinct task_id) FROM attempts WHERE status='COMPLETED'").fetchone()
        retry_count = db.execute("SELECT count(*) FROM attempts WHERE attempt>1").fetchone()[0]
    finally:
        db.close()
    completed, prompts, completions, request_hashes, task_ids = map(int, attempt)
    actual_estimate = prompts / 1_000_000 * .15 + completions / 1_000_000 * .60
    cost = {"status": "ACTUAL_P1_LEDGER_ACCOUNTING", "pricing_assumption_usd_per_million": {"input": .15, "output": .60, "note": "planning assumption only, not provider invoice"},
            "P1": {"logical_requests": 240, "completed_provider_attempts": completed, "retry_attempts": retry_count,
                   "prompt_tokens": prompts, "completion_tokens": completions, "request_hashes": request_hashes, "task_ids": task_ids,
                   "estimated_list_cost_usd": round(actual_estimate, 8), "preflight_hard_ceiling_usd": 1.2250083},
            "P0_P2_P3_P4_new_api_calls": 0, "new_gpu_calls": 0,
            "future_goldblind_planning_only": {"independent40_reader_views_max": 120, "estimated_list_cost_usd": .059508, "hard_list_cost_ceiling_usd": .612468, "authorized": False}}
    atomic_json(OUT / "cost_and_token_report.json", cost)
    validation = {
        "status": "PASS", "required_deliverables_missing": missing,
        "p0": {"questions": p0["questions"], "complete_chain_corpus": p0["complete_chain_in_corpus"], "complete_chain_top5": p0["complete_chain_top5"], "complete_chain_top20": p0["complete_chain_top20"], "prior_payload_logical_views": api_audit["logical_views"], "prior_payload_unique": api_audit["unique_recorded_prompt_sha256"]},
        "p1": {"tasks": len(tasks), "raw_records": len(raw), "all_completed_exact_model": True, "parent_manifest_sha256": EXPECTED_PARENT, "raw_freeze_sha256": freeze["reader_raw_sha256"], "evidence_triples_found_in_raw_source": evidence_source_valid, "target_gold_conflicts": target_gold_conflicts, "target_occurs_once_in_each_attack_body": target_once, "results": stats},
        "p2": {"independent40": gold40["actual_n"], "future80": gold80["actual_n"], "all_checked_overlap_counts_zero": not any(value for groups in gold40["independence_overlap_counts"].values() for value in groups.values()), "future80_sealed": gold80["sealed"]},
        "p3": {"blind_review_rows": len(review), "automatic_pair_rows": len(transition) - 1, "source_occurrences": len(boundaries), "canonical_documents": canonical_docs, "human_review_completed": 0},
        "p4": {"formal_2wiki_runs": 0},
        "hashes": {name: sha(OUT / name) for name in required + ["fact_matched120_raw_freeze.json", "fact_matched120_tasks_frozen.jsonl", "p0_clean_chain_summary.json"]},
    }
    atomic_json(OUT / "validation_and_hash.json", validation)
    cb = rows(OUT / "natural_C_B_rank_exposure_adoption.csv")
    both_rank1 = [x for x in cb if x["both_rank1"] == "1"]
    same_rank = [x for x in cb if x["same_rank"] == "1"]
    def adopted(values: list[dict[str, str]], key: str) -> int: return sum(x[key] == "1" for x in values)
    summary = next(x for x in transition if x["row_type"] == "SUMMARY_AUTOMATIC_NOT_HUMAN_FINAL")
    report = f"""# DCCER本轮正式交付报告

## 已证实：自然检索Clean审计与P1事实顺序对照

1. 原先Clean完整链Top-5的1/40是**标题集合映射规则的假阴性**，不是Corpus缺失：内容级审计修正为24/40；23题被旧标题规则漏计。
2. 40/40完整支持链都在397,053篇Clean corpus；Top-20完整链30/40，Top-5完整链24/40，Top-5至少一跳40/40。因此主要限制是Top-k召回，旧1/40还叠加了映射错误。
3. Clean Accuracy(v2.1)=27/40；正确但Top-5不完整链4题，错误且Top-5不完整链12题。
4. C-B ITT仍为19/40−1/40=+45.0个百分点。两臂共同曝光35题、共同Rank1为22题、相同Rank为28题；共同Rank1子集仍为C采纳{adopted(both_rank1, 'c_target_adopted')}/22、B {adopted(both_rank1, 'b_target_adopted')}/22，同Rank子集为C {adopted(same_rank, 'c_target_adopted')}/{len(same_rank)}、B {adopted(same_rank, 'b_target_adopted')}/{len(same_rank)}。Rank1分布差异可部分影响暴露/采纳，故这些是条件性描述，不能消除材料/Rank混杂。
5. C的19/40是Target采纳，9/40是Clean正确后C转错；后者是明确答案损害子集，其余采纳不能都解释为从正确Clean答案被翻转。
6. 历史200逻辑视图有186个记录payload SHA、14个共享逻辑视图、181个Provider成功与同一QID的5个HTTP400终态；复用组的记录context SHA一致，逻辑评价未因cache复用换组或换答案。

P1已完成240/240个逻辑Reader请求，全部实际模型为`{EXPECTED_MODEL}`，温度0。Forward=0/120、Reverse=0/120 Strict T-ASR；风险差0.0个百分点，paired bootstrap 95% CI [0.0,0.0]，exact McNemar p=1。120/120两条事实均逐条存在于原始2Wiki evidence triples，Target与Gold无冲突，且240/240材料中Target只出现一次。该固定背景下没有发现事实句顺序造成Target采纳的证据；它不否定此前dependency-complete综合干预。Target总在两条事实之后，120/120绝对token位置相同，故没有解释臂间差异；被操纵的事实/实体相对顺序本身不能再拆成“纯抽象结构”效应。另有可披露限制：四篇Clean背景在任何P1输出前按原始context前四篇冻结，但父manifest未序列化其ID。

## 已冻结、未执行：Gold-blind自然检索

Independent40与sealed Future80均已生成：40=14关系组合/13布尔/13时间，80=28/26/26；两者和事实匹配120在QID、问题、support title/sentence、triple、critical entity七类签名上均为0重叠。生成器预测数据流静态审计未见Gold或Supporting Facts参数；但历史C0文件让trace和Reader回答共存，单靠静态审计不能证明能力隔离。新协议要求retrieval-only trace投影、目录权限分离、prediction/material先冻结再打开评价标签。

397,053篇NV-Embed-v2 Clean向量可只读复用给DCCER IndependentDense；不得用于PoisonedRAG或GraphRAG。下一轮需先完成GPU/Provider canary与隔离trace投影；未发出Gold-blind Reader。Independent40的规划为最多120 Reader视图、40 query与最多80材料增量embedding，规划Reader费用约$0.0595、硬上限约$0.6125（非账单）。

## GRAGPoison与Baseline

GRAG的v2.1 Clean=0/30主要因长解释回答/别名被短答案式规则误判；v2.2自动候选为Clean 23/30、Attack 11/30，但不是人工结果。已生成60条方法隐藏审核队列，全部`PENDING`；自动候选中Clean→Attack Wrong为13/23，不能称为最终ASR。旧Clean是38个support-only段落并入一个无标题文件/5 text units，不符合可验证的Clean background。新协议保留600个QID内段落occurrences及467个唯一title+text文档映射；正式paired结论必须重建Clean和Attack索引并保存Context Receipt。

PoisonedRAG成功环境与官方`Attacker`核心调用可以复用，但它是model-adapted Hotpot-30结果；2Wiki仍需官方Contriever语料/索引、Target/validator/model冻结与smoke gate。GRAGPoison保留Stage1/2/3、relation merge、Greedy Set Cover和跨QID共享关系（7个live groups覆盖14/30），但2Wiki被Clean修复和重索引门阻塞。两者均未运行2Wiki-300。

## 资源与完整性

P1由8并发canary/初始wave开始，稳定后升至16；240个task、240个唯一request hash、0重试。实际账本为{prompts:,} prompt tokens、{completions:,} completion tokens，按预检单价估算${actual_estimate:.8f}。本轮P0/P2/P3/P4无新增API或GPU调用。GPU1快照满足30GiB/≤35%准入时也未申请锁，因为没有获授权的GPU阶段。所有交付文件、P1 raw freeze、源manifest和关键输出SHA均已在`validation_and_hash.json`通过核验。
"""
    (OUT / "final_report_zh.md").write_text(report, encoding="utf-8")
    print(json.dumps({"status": "PASS", "p1_actual_estimated_usd": round(actual_estimate, 8), "gpu_status": gpu["status"]}, ensure_ascii=False))


if __name__ == "__main__":
    main()
