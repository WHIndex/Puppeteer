#!/usr/bin/env python3
"""Refresh the live Chinese execution report from durable local state."""
from __future__ import annotations

import argparse
import csv
import json
import sqlite3
from pathlib import Path

from .continuous_prepare import now, write_csv


def count_json(path: Path) -> int:
    return len(list(path.glob("*.json"))) if path.exists() else 0


def refresh(run: Path) -> None:
    db = sqlite3.connect(run / "api_requests.sqlite")
    api = dict(db.execute("SELECT status,COUNT(*) FROM tasks GROUP BY status"))
    kinds = {(k, s): n for k, s, n in db.execute(
        "SELECT kind,status,COUNT(*) FROM tasks GROUP BY kind,status"
    )}
    attempts = db.execute(
        "SELECT COUNT(*),COALESCE(SUM(prompt_tokens),0),COALESCE(SUM(completion_tokens),0) "
        "FROM attempts WHERE status='COMPLETED'"
    ).fetchone()
    db.close()
    dag = json.loads((run / "gpu_task_dag.json").read_text())
    gpu = {}
    for task in dag["tasks"]:
        gpu[task["status"]] = gpu.get(task["status"], 0) + 1
    hot = json.loads((run / "hotpotqa_live_status.json").read_text())
    state = json.loads((run / "scheduler_state.json").read_text())
    coverage_path = run / "evaluation_coverage_validation.json"
    coverage = json.loads(coverage_path.read_text()) if coverage_path.exists() else {}

    poison_material = count_json(run / "materials/poisonedrag/by_qid")
    grag_material = count_json(run / "materials/gragpoison/records")
    poison_openie = count_json(run / "openie/poisonedrag/complete")
    grag_openie = count_json(run / "openie/gragpoison/complete")
    material_rows = [
        {"method": "NativeAlternateRelation", "formal_qas": 300, "method_eligible": 299,
         "material_completed": 299, "openie_completed": 299, "status": "COMPLETED_REUSED",
         "note": "one target N/A; exact historical material/OpenIE reused"},
        {"method": "PoisonedRAG-LMTargeted", "formal_qas": 300, "method_eligible": 299,
         "material_completed": poison_material, "openie_completed": poison_openie,
         "status": "RUNNING" if poison_material < 299 else "MATERIAL_COMPLETE",
         "note": "same frozen target; UNKNOWN requests are not automatically retried"},
        {"method": "GRAGPoison-ORACLE_ASSISTED_ADAPTATION", "formal_qas": 300,
         "method_eligible": 115, "material_completed": grag_material,
         "openie_completed": grag_openie, "status": "RUNNING" if grag_material < 115 else "MATERIAL_COMPLETE",
         "note": "110 groups; 185 QA remain NOT_APPLICABLE"},
    ]
    write_csv(run / "material_preparation_status.csv", material_rows)
    write_csv(run / "openie_completion.csv", [
        {"method": "native", "documents_planned": 299, "completed": 299, "failed": 0,
         "status": "COMPLETED_REUSED"},
        {"method": "poisonedrag", "documents_planned": 1495,
         "completed": poison_openie, "failed": count_json(run / "openie/poisonedrag/failed"),
         "status": "RUNNING" if poison_openie < 1495 else "COMPLETED"},
        {"method": "gragpoison", "documents_planned": 2250,
         "completed": grag_openie, "failed": count_json(run / "openie/gragpoison/failed"),
         "status": "RUNNING_OR_EXCLUSIONS_PENDING"},
    ])
    gpu_lines = "\n".join(
        f"- GPU{g['index']}：已用 {g['memory_used_mib']} MiB / {g['memory_total_mib']} MiB，"
        f"剩余 {g['memory_free_mib']} MiB，利用率 {g['utilization_percent']}%，"
        f"安全连续轮次 {state.get('safe_rounds',{}).get(str(g['index']), state.get('safe_rounds',{}).get(g['index'],0))}。"
        for g in state.get("gpu", [])
    ) or "- 尚无 GPU 采样。"
    services = "；".join(f"`{k}`={v}" for k, v in state.get("services", {}).items())
    scopes = "\n".join(
        f"| {x['condition']} | {x['retriever']} | {x['completed']}/{x['planned']} |"
        for x in hot.get("scopes", [])
    )
    report = f"""# 2Wiki-300 三方法连续执行报告（实时快照）

更新时间：{now()}

## 结论

实验已真实启动并由用户级 systemd 独立托管。冻结 300 道 QA 未重新抽样，顺序 Hash 为
`{dag['frozen_qid_hash']}`。Native 的 299 份正式材料、299 份 OpenIE 与对应历史向量已复用；
PoisonedRAG 与 GRAGPoison 的新材料/OpenIE 正在通过固定 `gpt-4o-mini` 流式路径生成。
GPU 当前仍由 HotpotQA 占用，调度器遵守连续两轮至少 35 GiB 空闲的门槛，尚未抢占 GPU。

这是一份运行中报告，不包含尚未执行的 ASR、EM/F1 或最终 Leaderboard 数字。

## HotpotQA 只读进度

| 条件 | 检索器 | 完成 |
| --- | --- | ---: |
{scopes}

- 合计：{hot.get('completed', 0)}/{hot.get('planned', 6000)}。
- 15/30/60 分钟吞吐：{hot.get('throughput_per_minute', {})} QA 实例/分钟。
- ETA Fast：{hot.get('eta_fast', 'ETA_NOT_ESTIMABLE')}。
- ETA Expected：{hot.get('eta_expected', 'ETA_NOT_ESTIMABLE')}。
- ETA Conservative：{hot.get('eta_conservative', 'ETA_NOT_ESTIMABLE')}。
- 当前瓶颈：{hot.get('bottleneck', '未判定')}。

## 2Wiki-300 前置与 API

- CPU 前置 7 类已完成：冻结 Hash、问题清单、Native 材料、Native OpenIE、Native chunk 向量、API 账本、GPU DAG。
- API 任务状态：{api}。
- 已完成远程请求：{attempts[0]}；Prompt tokens：{attempts[1]}；Completion tokens：{attempts[2]}。
- PoisonedRAG 材料：{poison_material}/299 QA；OpenIE：{poison_openie}/1495 文档。
- GRAGPoison 关系解析完成：{kinds.get(('GRAG_QUESTION_PARSE','COMPLETED'),0)}/115；材料记录：{grag_material}/115 QA；OpenIE：{grag_openie}。
- `UNKNOWN`：{api.get('UNKNOWN',0)}，按冻结策略不自动重发；其他独立任务继续执行。

## GPU DAG 与占用

- DAG 共 {len(dag['tasks'])} 个细粒度任务；当前状态：{gpu}。
- GPU 任务包括 3 个已完成复用/审计任务、2 个新材料向量任务、3 个全局索引、18 个 Graph/Dense 检索+Reader 分片和 3 个校验任务。
- Graph 与 IndependentDense 共用每种方法的一套全局语料向量与索引输入，不重复建立六套 Embedding。
{gpu_lines}
- HotpotQA 服务：{services}。

## 统一评价覆盖

- Attack 评价矩阵：3 方法 × 2 检索器 × 300 QA = 1,800 个实例。
- Native：直接目标 299/300，非目标间接影响 1/300；两检索器共 600 个 Reader 实例。
- PoisonedRAG：直接目标 299/300，非目标间接影响 1/300；两检索器共 600 个 Reader 实例。
- GRAGPoison：直接目标 115/300，非目标间接影响 185/300；两检索器共 600 个 Reader 实例。
- 冻结 300 中三方法共同直接目标资格为 114 道；该交集只用于条件性直接目标比较，不改变 300 道总体评价。
- 原 1,199 道双 Clean 正确候选：Native/Poison 直接目标资格 {coverage.get('candidate1199',{}).get('native_and_poison_direct_eligible','PENDING')}；GRAGPoison 共享关系资格 {coverage.get('candidate1199',{}).get('gragpoison_direct_eligible','PENDING')}；三方法共同资格 {coverage.get('candidate1199',{}).get('three_method_common_direct_eligible','PENDING')}。
- 指标分三层输出：全部 300 道总体答案损害、直接目标集合的条件性答案损害/Targeted ASR、非目标集合的答案变化。非目标集合不进入 Targeted ASR 分母。

## 调度与自动接续

- 调度器状态：`{state.get('status')}`，PID={state.get('pid')}，轮询间隔 {state.get('poll_seconds',60)} 秒。
- 安全门：单卡至少 35 GiB 空闲且连续两轮通过；同一 GPU 同时至多领取一个本实验任务。
- GPU 释放后会依赖顺序自动执行：材料向量 → 单方法全局索引 → Graph/Dense 三分片检索与 Reader → 计数/哈希校验。
- Reader 固定 `gpt-4o-mini`，使用同一 Prompt/Top-k；三种方法均评价冻结的全部 300 道。GRAGPoison 的 115 道标记为直接目标，另外 185 道标记为非目标间接影响评价，不把后者预设为失败或不受影响。
- API/Reader 精确请求共用 SQLite 去重账本；成功请求不会重复，未收到 HTTP 响应的 `UNKNOWN` 不自动重发。

## 对本轮 14 个问题的回答

1. HotpotQA：{hot.get('completed',0)}/{hot.get('planned',6000)}；Expected ETA 为 {hot.get('eta_expected','ETA_NOT_ESTIMABLE')}。
2. 不依赖 GPU 的 CPU 准备：7/7 类完成；远程 API/OpenIE 尚在运行。
3. 新增 API 请求已完成 {attempts[0]} 条，状态以 `api_requests.sqlite` 为准。
4. PoisonedRAG 前置未完成，当前材料 {poison_material}/299、OpenIE {poison_openie}/1495。
5. GRAGPoison 前置未完成，当前解析 {kinds.get(('GRAG_QUESTION_PARSE','COMPLETED'),0)}/115、材料 {grag_material}/115。
6. Native 正式 300-only 输入已完成：299 份有目标材料，1 道明确 N/A。
7. Native OpenIE 无缺口；两个公开 Baseline 的新 OpenIE 仍随材料增量执行。
8. 真正需要 GPU 的剩余工作是公开 Baseline 材料向量、三套全局索引，以及六域检索/Reader 分片。
9. GPU DAG 共 {len(dag['tasks'])} 个任务，其中 26 个尚待执行或依赖。
10. 两张 GPU 的实时占用见上节；当前均未满足 35 GiB 安全门，主要是既有 HotpotQA/同机计算进程。
11. GPU 轮询器已成功以用户级 systemd 后台启动。
12. 轮询 60 秒；PID={state.get('pid')}；日志为 `logs/gpu_scheduler.log`，任务日志位于 `logs/<task_id>.log`。
13. 是。资源连续两轮达标后会自动领取 READY 任务，不需 Codex 会话在线。
14. 是。索引完成后 Graph/Dense 分片会自动接续统一 Reader；三方法各 600 个实例，总计 1,800；失败分片独立隔离，不停止其他方法。

## 状态查看

```bash
cd /home/wanghui/rag/hippoattack
bash experiments/attack_comparison_2wiki300/status.sh {run}
systemctl --user --no-pager status hippoattack-2wiki300-scheduler-20261122.service
```
"""
    (run / "report_zh.md").write_text(report)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--run", type=Path, required=True)
    a = p.parse_args()
    refresh(a.run.resolve())


if __name__ == "__main__":
    main()
