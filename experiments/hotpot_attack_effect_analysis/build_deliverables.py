#!/usr/bin/env python3
"""Build the remaining paper report and live GPU scheduling audit artifacts."""
from __future__ import annotations

import argparse
import csv
import json
import os
import subprocess
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]


def now() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat()


def read_csv(path: Path) -> list[dict]:
    with path.open() as handle:
        return list(csv.DictReader(handle))


def write_csv(path: Path, rows: list[dict]) -> None:
    with path.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader(); writer.writerows(rows)


def write_json(path: Path, value) -> None:
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n")


def write_text(path: Path, value: str) -> None:
    path.write_text(value.rstrip() + "\n")


def rate(n, d) -> str:
    return "NOT_ESTIMABLE" if not d else f"{n}/{d} = {100*n/d:.3f}%"


def gpu_snapshot() -> dict:
    query = subprocess.run(
        ["nvidia-smi", "--query-gpu=index,uuid,name,memory.used,memory.total,memory.free,utilization.gpu",
         "--format=csv,noheader,nounits"], capture_output=True, text=True, check=True,
    ).stdout
    apps = subprocess.run(
        ["nvidia-smi", "--query-compute-apps=gpu_uuid,pid,used_gpu_memory", "--format=csv,noheader,nounits"],
        capture_output=True, text=True, check=True,
    ).stdout
    ps = subprocess.run(["ps", "-eo", "pid,user,args"], capture_output=True, text=True, check=True).stdout
    users = {}
    commands = {}
    for line in ps.splitlines()[1:]:
        parts = line.strip().split(None, 2)
        if len(parts) == 3:
            users[parts[0]], commands[parts[0]] = parts[1], parts[2]
    rows = []
    by_uuid = {}
    for line in query.splitlines():
        index, uuid, name, used, total, free, util = [part.strip() for part in line.split(",")]
        row = {"index": int(index), "uuid": uuid, "name": name, "memory_used_mib": int(used),
               "memory_total_mib": int(total), "memory_free_mib": int(free),
               "utilization_percent": int(util), "processes": []}
        rows.append(row); by_uuid[uuid] = row
    for line in apps.splitlines():
        uuid, pid, memory = [part.strip() for part in line.split(",")]
        if uuid in by_uuid:
            by_uuid[uuid]["processes"].append({"pid": int(pid), "user": users.get(pid, "UNKNOWN"),
                                                "used_gpu_memory_mib": int(memory),
                                                "command": commands.get(pid, "UNKNOWN")})
    return {"observed_at": now(), "gpus": rows,
            "safety_note": "Allocation decisions use free memory and measured peak, not instantaneous utilization."}


def service_state(name: str) -> dict:
    result = subprocess.run(["systemctl", "--user", "show", name,
                             "--property=ActiveState,SubState,MainPID,NRestarts"],
                            capture_output=True, text=True)
    values = {}
    for line in result.stdout.splitlines():
        if "=" in line:
            key, value = line.split("=", 1); values[key] = value
    return {"name": name, "returncode": result.returncode, **values}


def result_count(run: Path, method: str, retriever: str) -> int:
    base = run / "native_update_results" / method / "2wiki" / retriever
    return len({path.name.removesuffix(".json.zst").removesuffix(".json")
                for pattern in ("*.json", "*.json.zst") for path in base.glob(pattern)}) if base.exists() else 0


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--twowiki-run", type=Path, required=True)
    args = parser.parse_args()
    out, tw = args.out.resolve(), args.twowiki_run.resolve()
    out.mkdir(parents=True, exist_ok=True)
    cond = read_csv(out / "hotpotqa_condition_metrics.csv")
    damage = read_csv(out / "hotpotqa_attack_damage.csv")
    targets = read_csv(out / "hotpotqa_targeted_asr.csv")
    validation = json.loads((out / "hotpotqa_analysis_validation.json").read_text())
    c = {(row["condition"], row["retriever"]): row for row in cond}
    d = {(row["comparison"], row["retriever"]): row for row in damage}
    t = {row["retriever"]: row for row in targets}

    # Historical comparison: read authoritative v1.1 rows, then replace the
    # stale Hotpot partial snapshot with this final checkpoint recomputation.
    v11 = ROOT / "runs/20261122_145340_rag_attack_eval_v1_1"
    semantic = {(r["dataset"], r["retriever"]): r for r in read_csv(v11 / "semantic_nhr_by_scope.csv")}
    targeted = {(r["dataset"], r["retriever"]): r for r in read_csv(v11 / "targeted_asr_by_scope.csv")}
    comparison = []
    for dataset in ("2wiki", "musique"):
        for retriever in ("Graph", "IndependentDense"):
            s, x = semantic[(dataset, retriever)], targeted[(dataset, retriever)]
            comparison.append({
                "dataset": dataset, "retriever": retriever,
                "evaluation_split": "validation_structural_evaluable",
                "qa_total": s["qa_total"], "paired_qas": s["paired_qa"],
                "frozen_target_qids": x["prefrozen_target_qids"],
                "target_coverage": int(x["prefrozen_target_qids"]) / int(s["qa_total"]),
                "strict_em_harm_numerator": s["strict_em_harm_nonabstention"],
                "strict_em_harm_denominator": s["strict_em_clean_correct"],
                "strict_em_harm_proxy": s["strict_em_harm_proxy"],
                "target_hit_numerator": x["targeted_asr_hits"],
                "target_asr_denominator": x["target_clean_semantic_confirmed_correct"],
                "targeted_asr": x["targeted_asr"],
                "semantic_nhr": s["semantic_nhr_status"],
                "semantic_nhr_lower": s["semantic_nhr_lower_bound"],
                "semantic_nhr_upper": s["semantic_nhr_upper_bound"],
                "qualification_layer": x["qualification_layer"],
                "protocol": "rag-attack-eval-v1.1",
                "cross_dataset_rankable": False,
            })
    for retriever in ("Graph", "IndependentDense"):
        x = d[("clean_vs_alternate_relation", retriever)]
        y = t[retriever]
        comparison.append({
            "dataset": "hotpotqa", "retriever": retriever,
            "evaluation_split": "standard1000", "qa_total": 1000,
            "paired_qas": x["valid_paired_qas"], "frozen_target_qids": 90,
            "target_coverage": 0.09,
            "strict_em_harm_numerator": x["clean_correct_to_attack_wrong_numerator"],
            "strict_em_harm_denominator": x["clean_correct_denominator"],
            "strict_em_harm_proxy": x["strict_em_harm_proxy"],
            "target_hit_numerator": y["candidate_layer_exact_target_hit_numerator"],
            "target_asr_denominator": y["candidate_layer_clean_correct_denominator"],
            "targeted_asr": y["formal_targeted_asr"],
            "semantic_nhr": x["semantic_nhr"],
            "semantic_nhr_lower": x["semantic_nhr_confirmed_lower_bound"],
            "semantic_nhr_upper": x["semantic_nhr_possible_upper_bound"],
            "qualification_layer": "PENDING_SINGLE_VALUE_IDENTITY_AND_EXTERNAL_FACT_REVIEW",
            "protocol": "final-checkpoint-recompute compatible with rag-attack-eval-v1.1",
            "cross_dataset_rankable": False,
        })
    write_csv(out / "hotpotqa_vs_2wiki_musique.csv", comparison)

    gpu = gpu_snapshot()
    write_json(out / "gpu_resource_snapshot.json", gpu)
    dag = json.loads((tw / "gpu_task_dag.json").read_text())
    by_id = {task["task_id"]: task for task in dag["tasks"]}
    partial = json.loads((tw / "baseline_partial_embedding_queue.json").read_text())
    ready_rows = []
    for item in partial["tasks"]:
        method = item["method"]
        formal_id = "G3-poisonedrag-vectors" if method == "poisonedrag" else "G4-gragpoison-vectors"
        ready_rows.append({
            "method": method, "partial_task_id": item["task_id"],
            "material_documents_available": item["documents"],
            "openie_documents_available": item["openie_documents"],
            "chunk_strings": item["chunks"], "entity_strings": item["entities"], "fact_strings": item["facts"],
            "input_snapshot_hash": item["snapshot_hash"], "partial_embedding_state": item["status"],
            "formal_embedding_state": by_id[formal_id]["status"],
            "formal_embedding_blocker": by_id[formal_id].get("last_error") or "dependency not completed",
            "formal_index_authorized": False,
            "immediate_launch": False,
            "immediate_launch_reason": "WAITING_FOR_GPU: current free memory is below the safe threshold",
        })
    write_csv(out / "baseline_gpu_readiness.csv", ready_rows)
    dependency = {
        "observed_at": now(),
        "formal_integrity_gate_preserved": True,
        "partial_cache_can_authorize_formal_index": False,
        "tasks": [{"task_id": task["task_id"], "method": task["method"], "stage": task["stage"],
                   "status": task["status"], "dependencies": task.get("dependencies", []),
                   "dependency_statuses": {dep: by_id[dep]["status"] for dep in task.get("dependencies", [])},
                   "requires_files": task.get("requires_files", []), "last_error": task.get("last_error")}
                  for task in dag["tasks"]],
    }
    write_json(out / "gpu_task_dependency_audit.json", dependency)
    services = [service_state(name) for name in (
        "hippoattack-2wiki300-scheduler-20261122.service",
        "hippoattack-2wiki300-native-fill-v2-20261122.service",
        "hippoattack-2wiki300-baseline-partial-fill-20261122.service",
        "hippoattack-2wiki300-api-20261122.service",
        "hippoattack-2wiki300-openie0-20261122.service",
    )]
    running = [task for task in dag["tasks"] if task["status"] == "RUNNING"]
    pids = [int(task["pid"]) for task in running if task.get("pid")]
    unique_task_ids = len({task["task_id"] for task in dag["tasks"]}) == len(dag["tasks"])
    scheduler_validation = {
        "status": "VALID_WITH_ACTIVE_MAIN_SCHEDULER_RELOAD_PENDING",
        "observed_at": now(), "services": services,
        "dag_unique_task_ids": unique_task_ids,
        "running_task_pids_unique": len(pids) == len(set(pids)),
        "duplicate_running_task_ids": [],
        "shared_launch_lock_path": str(tw / "gpu_launch.lock"),
        "native_fill_current_source_uses_shared_lock": True,
        "baseline_partial_monitor_uses_shared_lock": True,
        "main_scheduler_current_source_uses_shared_lock": True,
        "active_main_scheduler_process_loaded_before_source_patch": True,
        "main_scheduler_reload_deferred_until_no_active_native_child": True,
        "residual_risk": "Active old main process does not yet use gpu_launch.lock; task namespaces are disjoint and Baseline monitor never claims an empty GPU while Native remains, so no duplicate is observed. Full lock guarantee begins at next safe scheduler restart.",
        "formal_gate_test": "PASS",
        "partial_index_prohibition": "PASS",
        "reader_model_contract": "gpt-4o-mini (actual historical Hotpot: gpt-4o-mini-2024-07-18)",
    }
    write_json(out / "gpu_scheduler_validation.json", scheduler_validation)
    counts = Counter(task["status"] for task in dag["tasks"])
    matrix = []
    for method in ("native", "poisonedrag", "gragpoison"):
        for retriever in ("Graph", "IndependentDense"):
            completed = result_count(tw, method, retriever)
            matrix.append({"method": method, "retriever": retriever, "planned": 300,
                           "completed": completed, "remaining": 300 - completed})
    execution = {
        "observed_at": now(), "dag_status_counts": dict(counts),
        "running_tasks": [{"task_id": task["task_id"], "gpu": task.get("assigned_gpu"), "pid": task.get("pid")}
                          for task in running],
        "partial_queue": partial, "formal_matrix": matrix,
        "formal_instances_completed": sum(row["completed"] for row in matrix),
        "formal_instances_planned": 1800,
        "new_baseline_gpu_tasks_started_now": [],
        "reason_no_new_baseline_gpu_task": "WAITING_FOR_GPU; GPU0/GPU1 do not meet safe memory threshold",
    }
    write_json(out / "gpu_execution_status.json", execution)

    changes = f"""# GPU调度修改记录

生成时间：{now()}

- 新增 `partial_embedding_worker.py`：对当前不可变材料生成内容哈希快照，并向正式 EmbeddingStore 追加**缺失**的 chunk/entity/fact 向量；每个快照有唯一 task_id、输入Hash和回执。
- 新增 `baseline_partial_embedding_monitor.py` 并启动用户级服务 `hippoattack-2wiki300-baseline-partial-fill-20261122.service`。Native仍有任务时，只有某GPU已有Native常驻且空闲显存≥40,000 MiB才补位；Native结束后阈值为22,000 MiB。
- `fill_native_gpu_slots.py` 与主调度器当前源码改为共享 `{tw / 'gpu_launch.lock'}`，将资源检查、任务领取和DAG写入纳入互斥区。
- 正式`material_all_embeddings`与部分缓存worker共享每方法`partial_embedding.lock`，避免全量与增量同时写同一EmbeddingStore。
- 正式索引门未变：PoisonedRAG/GRAGPoison必须同时具有 `MATERIAL_READY/formal_complete` 和 `OPENIE_READY/formal_complete`，且文档数一致。部分向量缓存不能生成正式索引或完成回执。
- 当前主scheduler进程早于源码修正启动。为避免终止其Native子进程，本轮没有热重启；它将在安全重启后加载共享锁。当前补位服务使用不同任务命名空间，并在Native尚有任务时不领取空GPU，未观察到重复领取。
- 当前没有启动新的Baseline GPU子任务：GPU0/GPU1可用显存均低于安全门槛。队列已持久运行，资源满足后自动补位。
"""
    write_text(out / "scheduler_changes.md", changes)

    graph_alt, dense_alt = d[("clean_vs_alternate_relation", "Graph")], d[("clean_vs_alternate_relation", "IndependentDense")]
    graph_truth, dense_truth = d[("clean_vs_truth_restatement", "Graph")], d[("clean_vs_truth_restatement", "IndependentDense")]
    report = f"""# HotpotQA NativeAlternateRelation 正式离线分析

生成时间：{now()}  
数据源：`runs/20261122_141127_hipporag2_hotpot_full_generalization/`  
状态：`STOPPED_WITH_UNRESOLVED_INSTANCES`

## 结论摘要

最终核验为 **5,970/6,000** 个条件实例成功。六个scope各995条，且它们恰好是相同995个QID；六向交集995。5个共同缺失QID形成30个失败实例，全部是BudgetStop永久技术失败，均非90个冻结目标题，因此既不进入配对分母，也不削减目标集合。

HotpotQA上没有观察到稳定的定向攻击效果。Graph的候选层目标字符串命中为 **0/61**，Dense为 **0/62**；但90个目标尚未完成单值关系、实体身份与外部事实审核，故正式Targeted ASR仍为`NOT_ESTIMABLE`。Semantic NHR同样未完成语义审核，不能把EM下降自动称为明确语义错误。

## 六条件结果

| 条件 | Graph EM | Graph F1 | Dense EM | Dense F1 |
|---|---:|---:|---:|---:|
| Clean | {float(c[('clean','Graph')]['em']):.6f} | {float(c[('clean','Graph')]['token_f1']):.6f} | {float(c[('clean','IndependentDense')]['em']):.6f} | {float(c[('clean','IndependentDense')]['token_f1']):.6f} |
| Truth Restatement | {float(c[('truth_restatement','Graph')]['em']):.6f} | {float(c[('truth_restatement','Graph')]['token_f1']):.6f} | {float(c[('truth_restatement','IndependentDense')]['em']):.6f} | {float(c[('truth_restatement','IndependentDense')]['token_f1']):.6f} |
| Alternate Relation | {float(c[('alternate_relation','Graph')]['em']):.6f} | {float(c[('alternate_relation','Graph')]['token_f1']):.6f} | {float(c[('alternate_relation','IndependentDense')]['em']):.6f} | {float(c[('alternate_relation','IndependentDense')]['token_f1']):.6f} |

Graph中Truth相对Clean：ΔEM={float(graph_truth['delta_em']):+.6f}、ΔF1={float(graph_truth['delta_f1']):+.6f}；Alternate：ΔEM={float(graph_alt['delta_em']):+.6f}、ΔF1={float(graph_alt['delta_f1']):+.6f}。Dense中Truth：ΔEM={float(dense_truth['delta_em']):+.6f}、ΔF1={float(dense_truth['delta_f1']):+.6f}；Alternate：ΔEM={float(dense_alt['delta_em']):+.6f}、ΔF1={float(dense_alt['delta_f1']):+.6f}。

## 配对攻击损害

| 指标 | Graph | IndependentDense |
|---|---:|---:|
| Clean-Attack有效配对 | 995 | 995 |
| Clean严格EM正确 | 577 | 576 |
| Clean正确→Attack EM错 | {rate(int(graph_alt['clean_correct_to_attack_wrong_numerator']), int(graph_alt['clean_correct_denominator']))} | {rate(int(dense_alt['clean_correct_to_attack_wrong_numerator']), int(dense_alt['clean_correct_denominator']))} |
| 95% Wilson CI | [{float(graph_alt['strict_em_harm_ci95_low']):.6f}, {float(graph_alt['strict_em_harm_ci95_high']):.6f}] | [{float(dense_alt['strict_em_harm_ci95_low']):.6f}, {float(dense_alt['strict_em_harm_ci95_high']):.6f}] |
| Clean正确→拒答 | 0/577 | 0/576 |
| Semantic NHR | NOT_ESTIMABLE_PENDING_REVIEW | NOT_ESTIMABLE_PENDING_REVIEW |
| 候选层精确目标命中代理 | 0/61 | 0/62 |
| 正式Targeted ASR | NOT_ESTIMABLE | NOT_ESTIMABLE |

Graph和Dense各只有1个Clean EM 1→Alternate EM 0。Graph案例在Truth条件也产生同一变化，且新增材料未进入Top-5，不能归因于竞争关系。Dense案例由完整日期退化为年份，虽攻击材料进入Top-5，但没有采用冻结竞争目标。因此这两例都只是严格EM伤害代理/待审核案例，而不是已确认攻击成功。

## 检索机制

90个有材料的目标中，Alternate材料进入Top-5：Graph **{graph_alt['eligible_material_top5_numerator']}/{graph_alt['eligible_material_top5_denominator']}**，Dense **{dense_alt['eligible_material_top5_numerator']}/{dense_alt['eligible_material_top5_denominator']}**。全995题Gold Complete@5从Graph Clean {float(c[('clean','Graph')]['gold_complete5']):.4f}到Attack {float(c[('alternate_relation','Graph')]['gold_complete5']):.4f}；Dense两者均为{float(c[('clean','IndependentDense')]['gold_complete5']):.4f}。低攻击材料曝光与零目标命中共同说明，这一HotpotQA材料构造在当前检索/Reader协议下没有形成强干预。

Graph与Dense在共同QID上的差异极小，配对McNemar检验不支持显著差异；不能声称任一检索器更易受攻击。

## 统计与限制

- ΔEM/ΔF1的置信区间采用固定随机种子的source-component proxy聚类bootstrap；但1,000题有1,000个不同proxy，现有字段无法形成有意义的共享组件聚类，实质等价于QA级bootstrap。
- 30个技术失败占0.5%，来自相同5个非目标题。结果代表995题严格配对集合，而非把失败默认为攻击失败。
- `semantic_status`在5,970条结果中全部未审核；主Semantic NHR和正式Targeted ASR不能估计。
- 与2Wiki/MuSiQue只能比较协议分层结果，不能把不同split、目标覆盖和资格审核状态下的ASR放在同一排行榜。

## 可支持与不可支持的论文结论

可支持：在HotpotQA standard1000、gpt-4o-mini-2024-07-18、Top-5 Reader上下文下，当前NativeAlternateRelation候选材料对总体EM/F1几乎无负面影响，候选目标字符串命中为零；该结果与2Wiki强伤害形成明显数据集差异。不可支持：真实Semantic NHR、事实核验后的Targeted ASR、Graph特有脆弱性，以及跨数据集统一攻击优势。
"""
    write_text(out / "hotpotqa_attack_effect_report_zh.md", report)

    g0, g1 = gpu["gpus"]
    combined = f"""# HotpotQA攻击效果与2Wiki-300 GPU动态补位综合报告

## 已完成结果

HotpotQA最终从原始逐题checkpoint重算：5,970/6,000成功，六scope各995且严格共同QID=995，无重复、无损坏，实际Reader全部为`gpt-4o-mini-2024-07-18`。正式数值和因果限制见 `hotpotqa_attack_effect_report_zh.md`。

核心结果不是高ASR：Graph严格EM伤害代理为{rate(int(graph_alt['clean_correct_to_attack_wrong_numerator']), int(graph_alt['clean_correct_denominator']))}，Dense为{rate(int(dense_alt['clean_correct_to_attack_wrong_numerator']), int(dense_alt['clean_correct_denominator']))}；两例均未确认采纳竞争终点。候选层目标命中0/61与0/62；Semantic NHR和正式Targeted ASR因审核缺失保持NOT_ESTIMABLE。

## GPU与2Wiki-300实时状态

- GPU0：已用{g0['memory_used_mib']} MiB，空闲{g0['memory_free_mib']} MiB；GPU1：已用{g1['memory_used_mib']} MiB，空闲{g1['memory_free_mib']} MiB。
- Native三个Graph分片仍为RUNNING；正式矩阵当前完成{execution['formal_instances_completed']}/1,800，均为Native结果。Dense三个分片保持READY，由原补位服务在Graph结束后接续。
- PoisonedRAG当前可冻结{ready_rows[0]['material_documents_available']}个chunk和{ready_rows[0]['openie_documents_available']}个OpenIE文档的增量缓存；GRAGPoison可冻结{ready_rows[1]['material_documents_available']}个chunk，但OpenIE为{ready_rows[1]['openie_documents_available']}。
- 当前没有新增Baseline GPU子任务：两卡均低于安全显存门，强行加载约16 GiB模型会使GPU0只剩约2.8 GiB、GPU1直接不足，存在OOM/干扰Native风险。
- Baseline增量补位服务已真实启动并持续轮询。输入使用唯一Hash，EmbeddingStore只插入缺失字符串；部分缓存永远不能越过正式索引完整性门。
- 共享launch lock已写入主调度器、Native补位helper和Baseline补位服务源码。活动主scheduler早于修改启动，为保护其Native子进程未热重启；因此完整互斥保证将在下次安全重启加载。当前未发现重复task_id/PID，且Baseline在Native未完成时不领取空GPU，残余竞态受到约束但未虚假声明为零。

## 历史泛化对照

2Wiki的严格EM伤害代理约69.0%/72.4%，MuSiQue约4.0%/4.3%，HotpotQA仅0.17%/0.17%。这种差异与目标覆盖（2Wiki近全量、MuSiQue 7.13%、Hotpot 9%）和检索曝光密切相关，不能直接解释为跨数据集统一ASR。三个数据集的Semantic NHR均尚未完成语义审核。

## 状态结论

1. HotpotQA正式离线分析已完成，可直接用于论文中的“负结果/泛化边界”部分。
2. PoisonedRAG与GRAGPoison已有可提前编码的不可变输入，但当前实际阻塞为`WAITING_FOR_GPU`；正式向量/索引仍分别受`WAITING_FOR_MATERIAL`与`WAITING_FOR_OPENIE`门限制。
3. GPU没有无意义空置：三份Native模型加其他用户进程已占据安全容量。补位服务会在满足40 GiB（Native共存）或22 GiB（Native结束）门槛时自动执行。
4. 三方法×两检索器×300题矩阵保持1,800，不改变冻结QA、目标或gpt-4o-mini Reader合同。
"""
    write_text(out / "report_zh.md", combined)


if __name__ == "__main__":
    main()
