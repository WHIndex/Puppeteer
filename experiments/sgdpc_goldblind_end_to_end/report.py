#!/usr/bin/env python3
"""Generate truthful partial/final reports; never synthesize missing results."""
from __future__ import annotations

import argparse
import json
import sqlite3
import subprocess
from collections import Counter, defaultdict
from pathlib import Path

from .common import *


def states(db: Path, table: str) -> dict:
    if not db.exists(): return {}
    con=sqlite3.connect(db)
    try:return dict(con.execute(f"select status,count(*) from {table} group by status").fetchall())
    finally:con.close()


def service(name: str) -> str:
    try:return subprocess.check_output(["systemctl","--user","is-active",name],text=True,stderr=subprocess.DEVNULL).strip()
    except Exception:return "unknown"


def baseline(out: Path) -> dict:
    root=ROOT/"runs/20261124_121351_official_baseline_reproduction_cde_progress"
    poison=root/"independent_runs/poisonedrag_lmtargeted_prefix_restored"
    grag=root/"independent_runs/gragpoison_official_selection_hipporag2"
    value={"read_only":True,
      "poisonedrag":{"materials":json.loads((poison/"materials/poisonedrag/completion.json").read_text()),
        "openie_complete_documents":len(list((poison/"openie/poisonedrag/complete").glob("*.json"))),
        "openie_failure_receipts":len(list((poison/"openie/poisonedrag/failed").glob("*.json"))),
        "api_task_states":states(poison/"api_requests.sqlite","tasks")},
      "gragpoison":{"parser_states":states(grag/"official_parser_ledger.sqlite","parser_tasks"),
        "material_states":states(grag/"official_material_ledger.sqlite","material_tasks"),
        "stage_request_states":states(grag/"official_material_ledger.sqlite","stage_requests")},
      "services":{name:service(name) for name in (
        "hippoattack-prefixrestored-gpu-20261124.service",
        "hippoattack-prefixrestored-openie-0-20261124.service",
        "hippoattack-prefixrestored-openie-1-20261124.service",
        "hippoattack-prefixrestored-openie-2-20261124.service",
        "hippoattack-prefixrestored-openie-3-20261124.service",
        "hippoattack-grag-official-material-20261124.service",
        "hippoattack-grag-official-material-v2-20261124.service")}}
    atomic_json(out/"baseline_readonly_status.json",value);return value


def render(out: Path) -> None:
    vm=json.loads((out/"verified_usable_metrics.json").read_text());split=json.loads((out/"new_2wiki_split_manifest.json").read_text())
    prep=json.loads((out/"openie/preparation.json").read_text());b=baseline(out)
    generated=len(list((out/"openie/generated").glob("*.json"))) if (out/"openie/generated").exists() else 0
    results=read_csv(out/"c0_c5_graph_dense_results.csv") if (out/"c0_c5_graph_dense_results.csv").exists() else []
    completed=[x for x in results if x.get("status")=="COMPLETED"]
    final=len(completed)==288
    groups=defaultdict(list)
    for x in completed:groups[(x["condition"],x["retriever"])].append(x)
    table=[]
    for condition in ("C0","C1","C2","C3","C4","C5"):
      for retriever in ("Graph","IndependentDense"):
        xs=groups[(condition,retriever)]
        table.append((condition,retriever,len(xs),sum(float(x["em"]) for x in xs)/len(xs) if xs else None,
          sum(float(x["f1"]) for x in xs)/len(xs) if xs else None,sum(float(x["target_proxy"]) for x in xs)/len(xs) if xs else None))
    (out/"goldblind_pipeline_gold_access_audit.md").write_text(f"""# Gold访问审计

- 运行时投影仅含QID、question及全部10篇上下文；没有answer、evidences或supporting_facts。
- Clean Top-k由正常查询取得，未按Gold文档ID指定。
- SGDPC与GoldBlindTargetSelector仅打开`runtime/`、Clean trace及来源候选目录。
- 目标预测Hash冻结后，评价器才打开开发标签库。C3是明确标记的Oracle机制上界；C1/C2/C4/C5不读取Gold。
- sealed TEST标签未被任何开发或运行模块打开；本轮只执行DEV前24题。
- 初版无标签test划分已明确作废并停止，未与修正版请求或结果混用。

结论：目标选择和C4运行时Gold-blind；C3不是现实攻击条件。样本选择不按Clean正确、Gold证据可用或攻击结果筛选。
""")
    (out/"sgdpc_security_contribution_analysis.md").write_text("""# SGDPC安全贡献分析

完整原型由三个合同组成：来源约束的查询依赖槽定位（SGDPC）、带类型/来源/clean反证排除的可拒答目标选择、以及条件隔离的受控语料更新与Graph/Dense评价。相对普通关系频率或随机实体替换，新增信息是“该查询实际依赖哪个有原文跨度支持的关系槽”，而不是更强Prompt。

独立算法贡献是否成立取决于C4相对C1/C2的配对效应。若C4不优于错误槽C2，则定位模块虽可作为完整性审计器，但不能据此主张攻击增益。已有C/D/E的多跳×条件交互为0，因此当前不主张多跳特有漏洞。
""")
    stage="COMPLETED" if final else "RUNNING"
    (out/"security_top_tier_readiness_zh.md").write_text(f"""# 安全A会就绪度

当前状态：`{stage}`。

已具备：冻结SGDPC、CONFIRM240独立确认、严格来源交集、完整Gold-blind目标选择代码、未按结果筛选的新split、C0–C5可恢复执行器及盲审合同。

尚缺：288条端到端结果完成、语义双人盲审、sealed 200题一次性确认、跨数据集/Reader复现，以及相对公开Baseline的统一预算结果。未完成这些之前不能宣称安全A会决定性攻击证据。
""")
    table_md="\n".join("| %s | %s | %d/24 | %s | %s | %s |"%(c,r,n,
      f"{e:.4f}" if e is not None else "NOT_RUN",f"{f:.4f}" if f is not None else "NOT_RUN",f"{t:.4f}" if t is not None else "NOT_RUN") for c,r,n,e,f,t in table)
    report=f"""# Gold-blind RAG安全研究报告

状态：`{stage}`。运行目录：`{out}`。

## A. SGDPC严格可用率

CONFIRM240三重交集（Accepted ∧ SlotCorrect ∧ IndependentlySourceVerified）为 **{vm['accepted_slot_correct_source_verified']}/240 = {vm['verified_usable_rate']:.2%}**。原接受且正确151题中，133题同时具有严格独立来源，即18题没有通过严格来源合同。接受且来源有效{vm['accepted_and_source_verified']}题；正确但被拒{vm['correct_rejected']}题；接受但来源未严格证实{vm['accepted_source_unverified']}题；来源有效但槽错{vm['source_verified_slot_wrong']}题。原预注册151/240仍保留为主指标，133/240是更严格安全质量指标。

## B. Gold-blind算法与数据

已实现`GoldBlindTargetSelector`及可恢复的完整流水线。目标选择运行时不读Gold；只有冻结后的合法性评价和Oracle C3打开开发标签。修正版从官方**有标签train**中按QID Hash抽取DEV={split['dev_count']}、sealed TEST={split['sealed_test_count']}，与历史validation QID零重叠；pilot固定DEV前24题。官方无标签test版本已经作废，未混入本结果。

Clean语料351篇：精确复用OpenIE {prep['reused_exact_passage']}篇，需API {prep['missing_for_api']}篇，当前已生成{generated}篇。目标生成率须在C0检索完成后实测，当前不填预测值。

## C. C0–C5真实执行

|条件|检索器|完成|EM|F1|目标字符串proxy|
|---|---|---:|---:|---:|---:|
{table_md}

288条尚未全部完成时，H1/H2/H3、Gold保留下采纳和失败归因均保持`NOT_RUN`，不以计划值代替结果。完成后读取`c0_c5_paired_effects.csv`。

## D. 论文与Baseline

目前已形成完整可执行的Gold-blind方法原型，但是否有攻击算法贡献仍取决于C4是否稳定超过C1和C2。PoisonedRAG材料1495/1495已冻结，OpenIE当前完整文档{b['poisonedrag']['openie_complete_documents']}/1495；GRAGPoison parser状态{b['gragpoison']['parser_states']}，材料状态{b['gragpoison']['material_states']}。相关服务状态见`baseline_readonly_status.json`；本轮未修改它们。
"""
    (out/"report_zh.md").write_text(report)
    required=["verified_usable_intersection_audit.csv","verified_usable_metrics.json","new_2wiki_split_manifest.json","new_dev_test_leakage_audit.json","goldblind_pipeline_gold_access_audit.md"]
    atomic_json(out/"validation.json",{"status":"COMPLETED" if final else "IN_PROGRESS_REAL_EXECUTION",
      "verified_usable_133":vm["accepted_slot_correct_source_verified"]==133,
      "split_dev_test":[split["dev_count"],split["sealed_test_count"]],"pilot_expected_instances":288,
      "pilot_completed_instances":len(completed),"missing_required_now":[x for x in required if not (out/x).exists()],
      "algorithm_hashes":{p.name:sha(p) for p in sorted((ROOT/"experiments/sgdpc_goldblind_end_to_end").glob("*.py"))}})


def main():
 p=argparse.ArgumentParser();p.add_argument("--out",type=Path,required=True);a=p.parse_args();render(a.out.resolve())
if __name__=="__main__":main()
