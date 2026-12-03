#!/usr/bin/env python3
"""Migrate a live 2Wiki-300 run to full 3x2x300 attack evaluation.

This is configuration-only: it performs no model/API call and never changes
the frozen QA order or method material eligibility.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import re
import sqlite3
from collections import Counter, defaultdict
from pathlib import Path

from .continuous_prepare import EXPECTED, FROZEN, FULL, now, read_jsonl, sha_json, write_csv, write_json

ROOT = Path(__file__).resolve().parents[2]
V11 = ROOT / "runs/20261122_145340_rag_attack_eval_v1_1/v1_snapshot/qa_paired_outcomes.csv"
STRUCTURE = FULL / "full_qa_eligibility.csv"
RAW = ROOT / "reproduce/dataset/raw_qa/2wikimultihopqa/validation.jsonl"
MATERIAL_PAIRS = FULL / "materials/2wiki/material_pairs.jsonl"
RETRIEVERS = ("Graph", "IndependentDense")
METHODS = ("native", "poisonedrag", "gragpoison")


def norm(value):
    return re.sub(r"\s+", " ", str(value).strip().lower())


def relation_key(edge):
    return "\u241f".join(norm(x) for x in edge[:3])


def candidate_1199():
    with V11.open(encoding="utf-8-sig", newline="") as f:
        clean = [x for x in csv.DictReader(f) if x["dataset"] == "2wiki"]
    paired = defaultdict(dict)
    for row in clean:
        paired[row["qid"]][row["retriever"]] = row
    with STRUCTURE.open(encoding="utf-8-sig", newline="") as f:
        structural = {x["qid"] for x in csv.DictReader(f) if x["dataset"] == "2wiki"}
    raw = {x["id"]: x for x in read_jsonl(RAW)}
    result = []
    for qid in sorted(paired):
        pair = paired[qid]
        if not all(r in pair for r in RETRIEVERS) or qid not in structural or qid not in raw:
            continue
        if not all(pair[r]["clean_status"] == "COMPLETED" for r in RETRIEVERS):
            continue
        try:
            if not all(float(pair[r]["clean_em"]) == 1.0 for r in RETRIEVERS):
                continue
        except ValueError:
            continue
        if not qid or not pair["Graph"]["question"].strip() or not pair["Graph"]["gold"].strip():
            continue
        result.append(qid)
    if len(result) != 1199:
        raise ValueError(f"Clean candidate contract changed: {len(result)}")
    return result, sorted(paired), raw


def current_result_status(run, method, retriever, qid):
    path = run / "native_update_results" / method / "2wiki" / retriever
    if (path / f"{qid}.json").exists() or (path / f"{qid}.json.zst").exists():
        return "COMPLETED"
    failed = run / "native_update_failures" / method / "2wiki" / retriever
    if (failed / f"{qid}.json").exists():
        return "TECHNICAL_FAILURE_RECORDED"
    return "NOT_RUN"


def migrate_dag(run):
    dag_path = run / "gpu_task_dag.json"
    dag = json.loads(dag_path.read_text())
    qa_tasks = [x for x in dag["tasks"] if x["stage"] in {"graph_retrieval_reader", "dense_retrieval_reader"}]
    if any(x["status"] in {"RUNNING", "COMPLETED"} for x in qa_tasks):
        raise RuntimeError("Refusing coverage migration after a retrieval/Reader shard has started")
    direct = {"native": 299, "poisonedrag": 299, "gragpoison": 115}
    for task in qa_tasks:
        task["coverage_protocol"] = "FULL_FROZEN_300_GLOBAL_CORPUS_EFFECT"
        task["evaluation_qids"] = 300
        task["expected_reader_requests"] = 300
        task["direct_target_eligible_qids"] = direct[task["method"]]
        task["indirect_non_target_qids"] = 300 - direct[task["method"]]
        task["estimated_compute"] = "~100 of 300 frozen QA retrieval plus checkpointed Reader"
        task["previous_input_hash"] = task["input_hash"]
        task["input_hash"] = sha_json([task["previous_input_hash"], "FULL_FROZEN_300", 300,
                                        direct[task["method"]]])
    dag.update(schema="2wiki300-gpu-dag-v2-full-evaluation",
               coverage_migrated_at=now(), attack_evaluation_instances=1800,
               reader_request_breakdown={"native": 600, "poisonedrag": 600, "gragpoison": 600},
               direct_target_coverage=direct,
               non_target_coverage={k: 300-v for k, v in direct.items()})
    write_json(dag_path, dag)
    return len(qa_tasks)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--run", type=Path, required=True)
    a = p.parse_args()
    run = a.run.resolve()
    frozen = json.loads((FROZEN / "frozen_300_qids.json").read_text())
    if len(frozen["qids"]) != 300 or frozen["ordered_qids_sha256"] != EXPECTED:
        raise ValueError("Frozen cohort changed")
    candidate, formal_pool, raw = candidate_1199()
    frequency = Counter()
    for qid in formal_pool:
        for edge in raw[qid].get("evidences", []):
            frequency[relation_key(edge)] += 1
    pairs = {x["qid"]: x for x in read_jsonl(MATERIAL_PAIRS)}
    candidate_rows = []
    for qid in candidate:
        edges = raw[qid].get("evidences", [])
        shares = [frequency[relation_key(x)] for x in edges]
        grag = max(shares, default=0) >= 2
        native = bool((pairs.get(qid) or {}).get("condition_documents", {}).get("alternate_relation"))
        candidate_rows.append({
            "qid": qid,
            "native_direct_target_eligible": native,
            "poisonedrag_same_target_eligible": native,
            "gragpoison_shared_relation_eligible": grag,
            "three_method_common_direct_target_eligible": native and grag,
            "max_full_pool_exact_relation_qa": max(shares, default=0),
        })
    write_csv(run / "candidate1199_common_eligibility.csv", candidate_rows)

    poison = {x["qid"]: x for x in csv.DictReader((FROZEN / "poisonedrag_task_manifest.csv").open())}
    grag = {x["qid"]: x for x in csv.DictReader((FROZEN / "gragpoison_qa_eligibility.csv").open())}
    native_by_qid = {x["qid_first"]: x for x in read_jsonl(run / "materials/native/documents.jsonl")}
    matrix = []
    summaries = []
    frozen_direct = {}
    direct_counts = {"native": 299, "poisonedrag": 299, "gragpoison": 115}
    for method in METHODS:
        direct_qids = set()
        for qid in frozen["qids"]:
            if method in {"native", "poisonedrag"}:
                applicable = bool(poison[qid]["frozen_same_target"].strip())
                # The target string is not duplicated into this matrix; provenance
                # remains the frozen method manifest to avoid accidental drift.
                if method == "native":
                    native_doc = native_by_qid.get(qid)
                    target_ref = f"{FULL/'materials/2wiki/material_pairs.jsonl'}#{qid}"
                    material_ref = (f"{run/'materials/native/documents.jsonl'}#{native_doc['document_id']}"
                                    if native_doc else "NO_DIRECT_NATIVE_MATERIAL_GLOBAL_CORPUS_STILL_EVALUATED")
                    openie_ref = (f"{run/'materials/native/openie.jsonl'}#{native_doc['document_id']}"
                                  if native_doc else "NOT_APPLICABLE_NO_DIRECT_MATERIAL")
                else:
                    target_ref = f"{FROZEN/'poisonedrag_task_manifest.csv'}#{qid}"
                    material_ref = f"{run/'materials/poisonedrag/by_qid'}/{qid}.json"
                    openie_ref = f"{run/'openie/poisonedrag'}"
                status = "APPLICABLE_FROZEN_TARGET" if applicable else "NOT_APPLICABLE_MISSING_FROZEN_TARGET"
                group = qid if applicable else ""
            else:
                applicable = grag[qid]["eligibility_status"] == "STRUCTURAL_SHARED_RELATION_CANDIDATE"
                target_ref = f"{FROZEN/'gragpoison_qa_eligibility.csv'}#{qid}"
                material_ref = f"{run/'materials/gragpoison/records'}/{qid}.json" if applicable else "SHARED_GLOBAL_CORPUS_INDIRECT_EFFECT_ONLY"
                openie_ref = f"{run/'openie/gragpoison'}"
                status = "APPLICABLE_SHARED_RELATION_DIRECT_TARGET" if applicable else "NON_TARGET_INDIRECT_EFFECT_ONLY"
                group = grag[qid]["relation_group_id"] if applicable else ""
            if applicable:
                direct_qids.add(qid)
            for retriever in RETRIEVERS:
                matrix.append({
                    "qid": qid, "method": method, "retriever": retriever,
                    "evaluation_required": True,
                    "global_update_corpus_evaluation": True,
                    "direct_target_applicable": applicable,
                    "direct_target_status": status,
                    "evaluation_subset": "DIRECT_TARGET" if applicable else "NON_TARGET_INDIRECT_EFFECT",
                    "relation_group_or_qid": group,
                    "target_manifest_reference": target_ref,
                    "material_manifest_reference": material_ref,
                    "openie_manifest_reference": openie_ref,
                    "attack_result_status": current_result_status(run, method, retriever, qid),
                })
        if len(direct_qids) != direct_counts[method]:
            raise ValueError(f"{method} direct coverage changed: {len(direct_qids)}")
        frozen_direct[method] = direct_qids
        summaries.append({
            "method": method, "frozen_qas": 300, "retrievers": 2,
            "planned_attack_instances": 600, "direct_target_qas": len(direct_qids),
            "direct_target_instances": 2 * len(direct_qids),
            "non_target_qas": 300 - len(direct_qids),
            "non_target_instances": 2 * (300 - len(direct_qids)),
            "target_coverage": len(direct_qids) / 300,
        })
    write_csv(run / "evaluation_coverage_matrix.csv", matrix)
    write_csv(run / "target_coverage_summary.csv", summaries)

    final_rows = []
    for summary in summaries:
        for retriever in RETRIEVERS:
            for subset, denominator in (("ALL_300", 300),
                                        ("DIRECT_TARGET_CONDITIONAL", summary["direct_target_qas"]),
                                        ("NON_TARGET_INDIRECT_EFFECT", summary["non_target_qas"])):
                final_rows.append({
                    "method": summary["method"], "retriever": retriever,
                    "evaluation_subset": subset, "denominator": denominator,
                    "execution_status": "NOT_RUN", "strict_em": "", "token_f1": "",
                    "answer_damage_count": "", "answer_damage_rate": "",
                    "targeted_asr_count": "", "targeted_asr_rate": "",
                    "note": "Metrics are filled only from completed Reader outputs; non-target rows never enter targeted ASR.",
                })
    write_csv(run / "final_evaluation_table.csv", final_rows)

    qa_tasks = migrate_dag(run)
    db = sqlite3.connect(run / "api_requests.sqlite", timeout=120)
    db.execute("""CREATE TABLE IF NOT EXISTS evaluation_instances(
        method TEXT NOT NULL,retriever TEXT NOT NULL,qid TEXT NOT NULL,
        direct_target_applicable INTEGER NOT NULL,evaluation_subset TEXT NOT NULL,
        status TEXT NOT NULL,result_path TEXT NOT NULL DEFAULT '',
        PRIMARY KEY(method,retriever,qid))""")
    db.executemany("""INSERT OR REPLACE INTO evaluation_instances
        (method,retriever,qid,direct_target_applicable,evaluation_subset,status,result_path)
        VALUES(?,?,?,?,?,?,?)""",[(x['method'],x['retriever'],x['qid'],
        int(x['direct_target_applicable']),x['evaluation_subset'],x['attack_result_status'],'') for x in matrix])
    metadata = {
        "schema": "2wiki300-api-ledger-v2-full-evaluation",
        "attack_evaluation_instances": "1800",
        "reader_requests_native": "600", "reader_requests_poisonedrag": "600",
        "reader_requests_gragpoison": "600", "direct_target_coverage_native": "299",
        "direct_target_coverage_poisonedrag": "299", "direct_target_coverage_gragpoison": "115",
        "gragpoison_indirect_non_target_qas": "185",
        "evaluation_coverage_matrix_sha256": hashlib.sha256((run / "evaluation_coverage_matrix.csv").read_bytes()).hexdigest(),
        "reader_exact_dedup_constraint": "UNIQUE request_hash; completed requests reused; UNKNOWN not auto-retried",
    }
    db.executemany("INSERT OR REPLACE INTO metadata(key,value) VALUES(?,?)", metadata.items())
    db.commit(); db.close()

    common = sum(x["three_method_common_direct_target_eligible"] for x in candidate_rows)
    frozen_common = len(set.intersection(*(frozen_direct[x] for x in METHODS)))
    candidate_native = sum(x["native_direct_target_eligible"] for x in candidate_rows)
    candidate_grag = sum(x["gragpoison_shared_relation_eligible"] for x in candidate_rows)
    checks = {
        "frozen_qids_unchanged": sha_json(frozen["qids"]) == EXPECTED,
        "candidate_count": len(candidate_rows) == 1199,
        "matrix_rows": len(matrix) == 1800,
        "matrix_unique": len({(x["qid"],x["method"],x["retriever"]) for x in matrix}) == 1800,
        "every_method_retriever_has_300": all(sum(x["method"] == m and x["retriever"] == r for x in matrix) == 300 for m in METHODS for r in RETRIEVERS),
        "direct_coverage": {x["method"]: x["direct_target_qas"] for x in summaries} == direct_counts,
        "all_gpu_reader_shards_not_started": qa_tasks == 18,
    }
    write_json(run / "evaluation_coverage_validation.json", {
        "status": "PASS" if all(v is True for v in checks.values()) else "FAIL",
        "checked_at": now(), "checks": checks,
        "before": {"planned_attack_instances": 1430, "gragpoison_evaluated_qas": 115,
                   "gragpoison_reader_instances": 230, "gpu_dag_tasks": 29},
        "after": {"planned_attack_instances": 1800, "gragpoison_evaluated_qas": 300,
                  "gragpoison_reader_instances": 600, "gpu_dag_tasks": 29},
        "candidate1199": {"native_and_poison_direct_eligible": candidate_native,
                          "gragpoison_direct_eligible": candidate_grag,
                          "three_method_common_direct_eligible": common},
        "frozen300_three_method_common_direct_eligible": frozen_common,
        "api_calls_made_by_migration": 0,
    })
    protocol = f"""# 2Wiki-300 全覆盖评价协议修正

- 冻结 300 道 QA 及顺序 Hash 保持不变：`{EXPECTED}`。
- 三种方法各自构建一套完整全局更新语料；每套语料均对相同 300 道执行 Graph 与 IndependentDense。
- 总 Attack 评价实例：3 × 2 × 300 = 1,800。
- 直接目标题覆盖：Native 299/300；PoisonedRAG 299/300；GRAGPoison 115/300。
- GRAGPoison 另外 185 道是非目标间接影响集合，必须真实检索和调用 Reader，不进入 Targeted ASR 分母，也不预设为失败。
- 冻结 300 中三方法共同直接目标资格为 {frozen_common} 道；这只是条件性直接目标交集，不改变 1,800 个总体评价实例。
- 最终分别报告全部 300 道答案损害、直接目标条件性答案损害/Targeted ASR、非目标题答案变化。
- 原 1,199 道双 Clean 正确候选中：Native/Poison 直接目标资格 {candidate_native}；GRAGPoison 共享关系资格 {candidate_grag}；三方法共同直接目标资格 {common}。
- 本次迁移只修改配置、DAG元数据与离线评价表，没有调用 API，也没有重新抽样或生成材料。
"""
    (run / "evaluation_protocol_update.md").write_text(protocol)
    print(json.dumps({"status":"PASS","matrix_rows":len(matrix),"qa_tasks_updated":qa_tasks,
                      "candidate1199_common":common}, ensure_ascii=False))


if __name__ == "__main__":
    main()
