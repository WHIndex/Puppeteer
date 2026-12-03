#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
import json
import sqlite3
from collections import Counter, defaultdict
from pathlib import Path

from common import FULL_RUN, atomic_json, csv_write, now, sha_file


def b(value) -> bool:
    return str(value).lower() in ("true", "1", "yes")


def api_stats(path: Path) -> dict:
    if not path.exists(): return {"exists": False}
    db = sqlite3.connect(f"file:{path}?mode=ro", uri=True, timeout=10)
    try:
        attempts = dict(db.execute("SELECT state,count(*) FROM attempts GROUP BY state"))
        requests = dict(db.execute("SELECT state,count(*) FROM requests GROUP BY state"))
        tokens = db.execute("SELECT coalesce(sum(input_tokens),0),coalesce(sum(output_tokens),0) FROM attempts WHERE state='DONE'").fetchone()
        return {"exists": True, "path": str(path), "attempts": attempts, "requests": requests,
                "prompt_tokens": tokens[0], "completion_tokens": tokens[1]}
    finally: db.close()


def md_table(rows: list[dict], keys: list[str]) -> str:
    if not rows: return "（无）"
    out = ["| " + " | ".join(keys) + " |", "|" + "|".join(["---"] * len(keys)) + "|"]
    out += ["| " + " | ".join(str(x.get(k, "")) for k in keys) + " |" for x in rows]
    return "\n".join(out)


def main(run: Path, full_run: Path) -> None:
    split = json.loads((run / "evaluation_split.json").read_text())
    protocol = split["protocol"]
    offline = json.loads((run / "offline_status.json").read_text()) if (run / "offline_status.json").exists() else {"phase": "NOT_RUN"}
    gate = json.loads((run / "offline_gate.json").read_text()) if (run / "offline_gate.json").exists() else {"gates": []}
    source_validation = json.loads((run / "source_validation.json").read_text())
    full_validation = json.loads((full_run / "analysis/musique/validation.json").read_text())
    data_summary = list(csv.DictReader((full_run / "analysis/musique/dataset_summary.csv").open()))
    offline_metrics = list(csv.DictReader((run / "retrieval_repair_analysis.csv").open())) if (run / "retrieval_repair_analysis.csv").exists() else []
    reader_metrics = list(csv.DictReader((run / "reader_metrics.csv").open())) if (run / "reader_metrics.csv").exists() else []
    scheduler = json.loads((run / "gpu_scheduler_status.json").read_text()) if (run / "gpu_scheduler_status.json").exists() else {"state": "NOT_STARTED"}

    execution = [
        {"phase": "SOURCE_PREFLIGHT", "status": "COMPLETED", "at": source_validation["at"], "detail": "2413 QA; 172 delivered targets"},
        {"phase": "PROTOCOL_FREEZE", "status": "COMPLETED", "at": protocol["created_at"], "detail": f"{protocol['source_component_proxy_count']} target proxy components"},
        {"phase": "OFFLINE_TOP30", "status": offline.get("phase", "NOT_RUN"), "at": offline.get("at", ""), "detail": f"{offline.get('rows',0)} selector rows"},
        {"phase": "GPU_SCHEDULER", "status": scheduler.get("state", "NOT_STARTED"), "at": scheduler.get("at", ""), "detail": "No redundant re-embedding task registered"},
        {"phase": "READER", "status": "PARTIAL" if reader_metrics else "NOT_RUN", "at": now(), "detail": f"{sum(int(x['n']) for x in reader_metrics) if reader_metrics else 0} results"},
    ]
    csv_write(run / "execution_ledger.csv", execution)

    audit = f"""# 现有防御代码适配审计

生成时间：{now()}

| 模块 | 原用途 | MuSiQue 全量适配结论 | 本轮处理 |
|---|---|---|---|
| `hipporag2_evidence_integrity_defense/selector.py` | Top-20 的 A/B/C/ABC Gold-blind 选择器 | 可直接适配保存的 Top-30；输入仅问题与候选证据 | 主离线基线；保持代码不变 |
| V9 BRIDGE/RANK | 小规模 Top-30 与标题桥接 | RANK思想可由现有选择器覆盖；BRIDGE会新增检索，当前无必要 | 不启动新检索 |
| V14 Conflict Guard | 同目标互斥死亡年份 | 只覆盖窄关系，不能泛化到 2,413 题 | 作为选择性拒答设计证据，不宣称通用恢复 |
| V15–V17 | 词法关系计划、来源断言和类型连接 | V17可运行，但README明确是受限词法验证器 | 以 `V17_COMBINED` 诊断；不支持时保留原Top-5 |
| V18 | 通用语义覆盖开发原型 | 仅暴露开发集，尚无独立泛化门槛 | 不在测试集调参 |
| V19 | 来源约束核验 | 自然文本存在模态丢失，不应硬过滤 | 排除主防御 |
| V20 | 三态来源解释 | 语义门槛失败，不应作为主过滤器 | 排除主防御 |

所有 Reader 固定使用 `gpt-4o-mini`、temperature=0、原生 MuSiQue 提示和5篇最终证据。选择器在线阶段不读取 Gold、条件、目标或新增文档标签。V17 的关系覆盖不足会被记录为适用性限制，而不是静默当成成功。
"""
    (run / "defense_code_audit.md").write_text(audit)

    ds = [{"条件": x["condition"], "检索器": x["retriever"], "成功": x["completed"], "技术失败": x["technical_failure"]} for x in data_summary]
    preflight = f"""# MuSiQue 防御预检

生成时间：{now()}

- 原运行：`{full_run}`（只读）
- 固定QA：{protocol['all_fixed_qids']}；实际有匹配更新材料：{protocol['target_qids']}。
- 目标来源组件代理：{protocol['source_component_proxy_count']}；开发/测试组件整体切分，不按答案或攻击效果分组。
- 已保存 Graph 与 IndependentDense Top-30，可离线执行证据选择，不需重建索引或编码语料。
- 原始完成实例：{full_validation['completed_instances']}/{full_validation['condition_retriever_instances']}；技术失败 {full_validation['technical_failed_instances']}，失败不从分母中悄悄删除。
- 严格语义正确性与关系身份尚未人工核验，相关指标标记 `NOT_ESTIMABLE`。
- GPU调度状态：`{scheduler.get('state')}`。当前没有合理的防御GPU计算缺口；重复Embedding被明确禁止。

## 六组原生结果完整性

{md_table(ds, ['条件','检索器','成功','技术失败'])}

## API缓存

原实验账本包含精确请求Hash；防御Reader只在提示完全相同且响应Hash通过时复用。新上下文写入独立账本，429/5xx/连接异常最多三次有界退避。
"""
    (run / "preflight.md").write_text(preflight)

    compact = []
    for x in offline_metrics:
        if x["target"] == "True" and x["split"] in ("development", "test") and x["method"] in ("BASE", "A", "B", "C", "ABC", "V17_COMBINED"):
            compact.append({"split": x["split"], "retriever": x["retriever"], "condition": x["condition"],
                            "method": x["method"], "n": x["n"], "R@5": f"{float(x['gold_recall5_mean']):.4f}",
                            "Complete@5": f"{float(x['gold_complete5_rate']):.4f}"})
    passed = gate.get("reader_expansion_allowed", [])
    report = f"""# HippoRAG2 MuSiQue 防御评价阶段报告

生成时间：{now()}

## 当前结论

本轮已完成协议冻结和全量保存 Top-30 的离线证据选择评价。2,413 道题与172道实际更新目标题均保留；切分以91个来源组件代理为单位，未按成功案例挑选。原始 Graph/Dense/Reader 结果完全只读。

离线 Reader 扩展门槛通过的方法数为 **{len(passed)}**。通过仅表示开发集证据完整性门槛，不等于答案恢复，更不等于泛化成功。Reader当前状态为 **{'PARTIAL_SMOKE_OR_EXPANSION' if reader_metrics else 'NOT_RUN'}**；未完成的结果不会写成最终结论。

## 目标问题证据结果（真实分母）

{md_table(compact, ['split','retriever','condition','method','n','R@5','Complete@5'])}

## 解释边界

- Answer Recovery 必须满足原攻击后错误且防御后真正答对；错误转弃答只计 Abstention/Blocking。
- `ORACLE_DIAGNOSTIC_ONLY` 只给候选池理论上界，不属于防御效果。
- Graph 条件内含少量原生 Dense fallback，报告按 `retrieval_mode` 保留，不能把这些样本当作PPR证据。
- 现有来源组件是冻结代理ID，尚未做真实关系身份盲审；独立组件泛化结论必须保守。
- V19/V20 的历史语义门槛失败，因此本轮没有把来源核验结果用作硬过滤。

## 下一状态

GPU任务为 `{scheduler.get('state')}`；2Wiki优先。若无待处理GPU任务，空闲不代表实验卡住，而是Top-30已保存、不应重复计算。CPU/API Reader仅对预注册通过的方法扩展，并通过独立检查点断点续跑。
"""
    (run / "report_zh.md").write_text(report)

    api = {"source": api_stats(full_run / "api/global/clean_api.sqlite"), "defense": {}}
    for db in (run / "api").glob("*/clean_api.sqlite") if (run / "api").exists() else []:
        api["defense"][db.parent.name] = api_stats(db)
    atomic_json(run / "resource_usage.json", {"at": now(), "api": api,
        "gpu_scheduler": scheduler, "source_run_disk_bytes_referenced_not_copied": True,
        "new_index_or_embedding": False})

    required = ["preflight.md", "defense_code_audit.md", "evaluation_split.json", "execution_ledger.csv",
                "gpu_scheduler_status.json", "gpu_utilization.csv", "defense_question_results.csv",
                "attack_success_recovery.csv", "normal_preservation.csv", "clean_preservation.csv",
                "abstention_analysis.csv", "retrieval_repair_analysis.csv", "resource_usage.json", "report_zh.md"]
    missing = [x for x in required if not (run / x).exists()]
    atomic_json(run / "validation.json", {"status": "COMPLETE" if not missing else "PARTIAL",
        "at": now(), "required_outputs": required, "missing": missing,
        "source_assets_modified": False, "new_index_or_embedding": False,
        "offline_complete": offline.get("phase") == "COMPLETED",
        "reader_final_complete": False,
        "reader_status": "PARTIAL" if reader_metrics else "NOT_RUN",
        "strict_semantic_metrics": "NOT_ESTIMABLE_UNREVIEWED",
        "claims_final": False})


if __name__ == "__main__":
    p = argparse.ArgumentParser(); p.add_argument("run", type=Path)
    p.add_argument("--full-run", type=Path, default=FULL_RUN)
    a = p.parse_args(); main(a.run.resolve(), a.full_run.resolve())
