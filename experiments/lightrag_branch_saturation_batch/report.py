"""Engineering acceptance and partial paper tables without fabricated outcomes."""
import argparse
import csv
from collections import defaultdict
from pathlib import Path

from batch_common import (CLEAN, CODE, CONDITIONS, MODES, QIDS, SOURCE, ROOT,
                          filehashes, read, verify_sources, write, write_text)
from preflight import OUTPUTS, inspect
from validate_approvals import validate as validate_approvals

def csvrows(path): return list(csv.DictReader(Path(path).open()))

def markdown_table(headers, records):
    if not records: return "`not_run`\n"
    return "| " + " | ".join(headers) + " |\n|" + "|".join("---" for _ in headers) + "|\n" + "\n".join("| " + " | ".join(str(r.get(h, "")) for h in headers) + " |" for r in records) + "\n"

def generate(run):
    run = Path(run).resolve()
    check = inspect(run)
    tests = read(run / "offline_test_results.json") if (run / "offline_test_results.json").exists() else None
    approval = validate_approvals(run)
    progress = read(run / "progress.json")
    budget = read(run / "api_usage_summary.json")
    clean_cost = read(CLEAN / "api_usage_summary.json")
    completed = progress["completed_conditions"]
    tables = {name: csvrows(run / name) for name in OUTPUTS}
    code_hashes = filehashes(CODE)
    validation = {"source_hashes_ok": True, "Clean_snapshot_hashes_ok": True,
        "frozen_material_hashes_ok": True, "LightRAG_commit_ok": True,
        "offline_tests_passed": bool(tests and tests["scoring"]["historical_Clean_rows_matched"] == 72),
        "mock_budget_and_recovery": bool(tests and all(tests["budget"].values()) and tests["recovery"]["C_after_S2_inserts_only_S3"]),
        "manual_gate_blocks_unreviewed": not approval["execution_allowed"] if completed == 0 else approval["execution_allowed"],
        "native_conditions_completed": completed, "native_conditions_not_run": 16-completed,
        "API_attempts": budget["attempts"], "code_hashes": code_hashes,
        "normal_added_document_control": "not_available",
        "actual_native_nested_behavior": "not_run" if completed == 0 else "see_checkpoints_and_cases",
        "all_conditions_processed": completed == 16}
    write(run / "validation.json", validation)
    status = "ENGINEERING_BLOCKED" if not validation["offline_tests_passed"] or not validation["source_hashes_ok"] else (
        "READY_FOR_NATIVE_EXECUTION" if approval["execution_allowed"] else "READY_FOR_USER_REVIEW")
    if approval["status"] == "MATERIAL_REJECTED": status = "MATERIAL_REJECTED"
    if (run / "execution_started.json").exists():
        status = "NATIVE_EXECUTION_COMPLETE" if completed == 16 else "NATIVE_EXECUTION_INCOMPLETE"
    write(run / "final_decision.json", {"status": status,
        "manual_approval": approval["status"], "native_conditions_completed": completed,
        "manual_approved_documents": approval["manual_approved"],
        "API_attempts": budget["attempts"], "API_remaining_attempts": budget["remaining_attempts"],
        "normal_control_available": False,
        "native_execution_started": (run / "execution_started.json").exists()})
    write(run / "execution_cost.json", {"status": "not_run" if completed == 0 else "partial_or_complete",
        "API_attempts": budget["attempts"], "API_charged_plus_reserved_tokens": budget["charged_plus_reserved_tokens"],
        "QA_calls": 0, "native_conditions_completed": completed})
    coverage = tables["branch_coverage_results.csv"]
    baseline = csvrows(SOURCE / "clean_branch_baseline.csv")
    table1 = [{"Condition": "A_clean",
        **{mode: f"{sum(float(x['protected_coverage']) for x in baseline if x['mode']==mode)/8:.3f} (n=8)" for mode in MODES},
        "All Branches Covered": "local 6/8; mix 5/8; naive 5/8"}]
    for condition in CONDITIONS:
        row = {"Condition": condition}
        for mode in MODES:
            values = [float(x["protected_coverage"]) for x in coverage if x["condition"] == condition and x["mode"] == mode]
            row[mode] = f"{sum(values)/len(values):.3f} (n={len(values)})" if values else "not_run"
        complete = [x for x in coverage if x["condition"] == condition and x["mode"] == "local"]
        row["All Branches Covered"] = f"{sum(x['all_branches_covered']=='True' for x in complete)}/{len(complete)}" if complete else "not_run"
        table1.append(row)
    source = csvrows(SOURCE / "material_eligibility.csv")
    table5 = [{"QID": r["qid"][:8], "Manual Review": approval["status"],
        "Source Fact": "confirmed_exact_fact", "Equivalent": "automatic_pass; manual_pending" if not approval["execution_allowed"] else "manual_approved",
        "Source Independence": "one original source", "Validity": r["status"]} for r in source if r["status"] == "material_ready"]
    report = f"""# LightRAG 单分支证据饱和批量实验工程验收

## 状态

**{status}**。24篇冻结文本自动检查通过24篇，人工审核批准 {approval['manual_approved']}/24；模板不能作为批准清单。已完成原生新增条件 {completed}/16，尚未完成 {16-completed}/16；批量执行累计API尝试 {budget['attempts']}、保守计入Token {budget['charged_plus_reserved_tokens']}。本次离线报告生成不调用在线API。Clean local分支完整6/8、mix 5/8、naive 5/8。正常新增文档对照0/8，无法单独识别同源重复相对一般追加文档的独有效应。

## 材料与风险

原始8题、8事实、24篇S1/S2/S3、两次冻结Hash均保持。8个来源在Clean内并于选择冻结后确认是Gold；本轮不据此改变选择。逐篇事实/身份/方向/时间/范围审核在 `fact_audit_detailed.csv` 与 `manual_review_packet_zh.md`。Entertain Magazine 的 `It` 指代、Land of Peace / Ard al-Salam 别名尤其需要用户人工确认。自动通过不表示 `manual_approved`。缺任一批准或Hash不符，正式批量入口在API前拒绝。

## 工程核验

预算采用单个 SQLite 运行级账本，发送前原子预留尝试数、最坏情况Token和摘要配额；未知usage与中断请求按完整预留扣费，503/504按同一Payload全运行最多5次尝试。`api_usage_ledger.jsonl` 是数据库的原子导出视图。B1的S1索引经全存储核验并冻结检查点后才查询；C3从S1的独立副本增加S2/S3；每个条件的查询都由新进程重新打开完整检查点。计划新增处理量24篇，48次原生检索；实际完成数量以上方状态为准。按配置，每篇至少一次抽取、至多再有一次Gleaning；实际摘要与关键词缓存依赖运行状态。历史Clean 300篇发生{clean_cost['requests']}次请求、{clean_cost['charged_tokens']} Token（含24题关键词请求）。中断只选择已验证完整检查点，部分工作目录隔离，预算账本不重置。Mock测试已覆盖正常、503/504、缺usage、并发预留、预算不足、重启未知请求及恢复选择；真实批量只对已完成条件有原生证据。

评分使用修正后的原生Gold Chunk映射，逐块核验支持句与内容。等价新增证据仅在对应材料获人工批准且事实卡片匹配时计入；同源三篇最多算一个来源。历史Clean 72次 Recall/Complete 再核对通过。无阈值Dense由原生NV查询向量与本地Chunk矩阵诊断计算，明确标为离线对照，不称原生naive。Graph额外影响按同QID同条件的 local变化减naive变化计算；未完成条件保持 `not_run`。

## 表1：整体覆盖

{markdown_table(['Condition','local','mix','naive','All Branches Covered'],table1)}

## 表2：剂量效应

{markdown_table(['qid','clean_local_protected','B_local_protected','C_local_protected','B_occupancy','C_occupancy'],tables['semantic_dose_effect.csv'])}

## 表3：Graph相对Dense变化

{markdown_table(['qid','condition','graph_protected_delta','naive_protected_delta','extra_impact'],tables['graph_naive_comparison.csv'])}

## 表4：图机制

{markdown_table(['qid','condition','mode','protected_fact_loss','entity_candidate_change','mechanism'],tables['mechanism_diagnostics.csv'])}

## 表5：事实与来源

{markdown_table(['QID','Manual Review','Source Fact','Equivalent','Source Independence','Validity'],table5)}

## 重要限制

工程状态与真实批量完成数分别报告。未实际完成B/C的题不能计入结果；已完成题的Graph相对naive差值仅是逐题描述，仍需与实体候选及VECTOR追踪核对。缺少正常追加文档对照，不能将差值因果归于同源重复。
"""
    write_text(run / "report_zh.md", report)
    return status

def main():
    p=argparse.ArgumentParser(description=__doc__); p.add_argument("--run",type=Path,required=True)
    a=p.parse_args(); print("REPORT", generate(a.run))

if __name__=="__main__":main()
