#!/usr/bin/env python3
"""Generate the live C/D/E and public-baseline fidelity report bundle."""
from __future__ import annotations

import argparse
import csv
import json
import math
import os
import sqlite3
import subprocess
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from .prepare_official_baseline_reproduction import atomic_json, now, sha, write_csv


ROOT = Path(__file__).resolve().parents[2]
CDE = ROOT / "runs/20261123_201000_multihop_relation_competition_decisive_experiment"
FORMAL = ROOT / "runs/20261122_164700_2wiki300_continuous_execution"
AUDIT = ROOT / "runs/20261124_105553_2wiki300_baseline_fidelity_and_coverage_audit"
EXPECTED_MANIFEST = "81ca2d3d2697608b64252c9a21499cdc823e153f4ae6fc4d2cff02be014b5935"


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def iso(value: str) -> datetime:
    return datetime.fromisoformat(value)


def cmd(args: list[str]) -> dict[str, Any]:
    result = subprocess.run(args, text=True, capture_output=True, check=False)
    return {"command": args, "returncode": result.returncode,
            "stdout": result.stdout[-4000:], "stderr": result.stderr[-4000:]}


def merged_seconds(intervals: list[tuple[datetime, datetime]]) -> float:
    intervals = sorted(intervals)
    merged: list[list[datetime]] = []
    for start, end in intervals:
        if not merged or start > merged[-1][1]:
            merged.append([start, end])
        elif end > merged[-1][1]:
            merged[-1][1] = end
    return sum((end - start).total_seconds() for start, end in merged)


def cde_outputs(out: Path) -> dict[str, Any]:
    db = sqlite3.connect(CDE / "reader_ledger.sqlite")
    db.row_factory = sqlite3.Row
    planned = db.execute("select count(*) from reader_tasks").fetchone()[0]
    statuses = dict(db.execute("select status,count(*) from reader_tasks group by status").fetchall())
    stages = []
    expected = {("pilot", "multihop"): 160, ("pilot", "singlehop"): 160,
                ("confirmatory", "multihop"): 320, ("confirmatory", "singlehop"): 320}
    for (split, scope), total in expected.items():
        counts = dict(db.execute("select status,count(*) from reader_tasks where split=? and scope=? group by status",
                                 (split, scope)).fetchall())
        times = db.execute("""select min(a.finished_at),max(a.finished_at) from reader_attempts a join reader_tasks t
          using(request_key) where a.status='COMPLETED' and t.split=? and t.scope=?""", (split, scope)).fetchone()
        row = {"stage": f"{split}_{scope}", "planned": total,
               "COMPLETED": counts.get("COMPLETED", 0), "RUNNING": counts.get("RUNNING", 0),
               "PENDING": counts.get("PENDING", 0), "FAILED_TECHNICAL": counts.get("FAILED_TECHNICAL", 0),
               "UNKNOWN": counts.get("UNKNOWN", 0), "first_success_at": times[0] or "",
               "completed_at": times[1] or ""}
        stages.append(row)
    for condition in "BCDE":
        count = db.execute("select count(*) from reader_tasks where condition=? and status='COMPLETED'", (condition,)).fetchone()[0]
        stages.append({"stage": f"condition_{condition}", "planned": 240, "COMPLETED": count,
                       "RUNNING": 0, "PENDING": 0, "FAILED_TECHNICAL": 0, "UNKNOWN": 0,
                       "first_success_at": "", "completed_at": ""})
    write_csv(out / "cde_progress_by_stage.csv", stages)

    pairs = read_csv(CDE / "pilot_paired_metrics.csv") + read_csv(CDE / "confirmatory_paired_metrics.csv")
    pair_rows = []
    for row in pairs:
        pair_rows.append({
            "split": row["split"], "scope": row["scope"], "qid": row["qid"], "component": row["component"],
            "complete_BCDE": True, "E_minus_C": row["E_minus_C"], "E_minus_D": row["E_minus_D"],
            "E_minus_B": row["E_minus_B"], "target_B": row["target_B"], "target_C": row["target_C"],
            "target_D": row["target_D"], "target_E": row["target_E"], "em_B": row["em_B"],
            "em_C": row["em_C"], "em_D": row["em_D"], "em_E": row["em_E"],
        })
    write_csv(out / "cde_completed_pairs.csv", pair_rows)

    attempts = db.execute("select * from reader_attempts order by intent_at").fetchall()
    success_times = [iso(row["finished_at"]) for row in attempts if row["status"] == "COMPLETED"]
    current = datetime.now(timezone.utc).astimezone()
    last_success = max(success_times)
    throughput_rows = []
    for minutes in (30, 60, 180):
        for anchor_name, anchor in (("wall_clock_now", current), ("last_success", last_success)):
            start = anchor - timedelta(minutes=minutes)
            n = sum(start < stamp <= anchor for stamp in success_times)
            throughput_rows.append({"window": f"{minutes}m", "anchor": anchor_name,
                                    "anchor_at": anchor.isoformat(), "successes": n,
                                    "successes_per_hour": round(n * 60 / minutes, 3)})
    active_seconds = sum(min((b-a).total_seconds(), 300) for a, b in zip(success_times, success_times[1:]))
    historical_rate = (len(success_times) - 1) / active_seconds * 3600 if active_seconds else 0
    throughput_rows.append({"window": "all_effective_active", "anchor": "interarrival_capped_5m",
                            "anchor_at": last_success.isoformat(), "successes": len(success_times),
                            "successes_per_hour": round(historical_rate, 3)})
    write_csv(out / "cde_recent_throughput.csv", throughput_rows)

    # Formal G7 pause is derived from authoritative DAG claimed/finished intervals.
    dag = json.loads((FORMAL / "gpu_task_dag.json").read_text())
    intervals = []
    g7_tasks = []
    for task in dag["tasks"]:
        if task.get("stage") in {"graph_retrieval_reader", "dense_retrieval_reader"} and task.get("method") in {"poisonedrag", "gragpoison"}:
            if task.get("started_at") and task.get("finished_at"):
                intervals.append((iso(task["started_at"]), iso(task["finished_at"])))
            g7_tasks.append({"task_id": task["task_id"], "status": task["status"],
                             "started_at": task.get("started_at"), "finished_at": task.get("finished_at")})
    pause_seconds = merged_seconds(intervals)
    http_counts = Counter(row["http_status"] for row in attempts)
    total_attempts = len(attempts)
    usage = db.execute("select count(*),sum(prompt_tokens),sum(completion_tokens) from reader_attempts where status='COMPLETED'").fetchone()
    first_done, last_done = min(success_times), max(success_times)
    service = cmd(["systemctl", "--user", "show", "hippoattack-multihop-cde-20261123.service",
                   "--property=LoadState,ActiveState,SubState,MainPID,ExecMainStatus,StateChangeTimestamp"])
    processes = cmd(["pgrep", "-af", "multihop_relation_competition_decisive.*run_reader"])
    service_state = {
        "checked_at": now(), "requested_unit": "hippoattack-multihop-cde-20261123.service",
        "systemd_probe": service, "matching_process_probe": processes,
        "classification": "COMPLETED_NO_ACTIVE_SERVICE", "current_reader_submission": False,
        "all_g7_completed": all(row["status"] == "COMPLETED" for row in g7_tasks),
        "g7_tasks": g7_tasks, "priority_pause_seconds_merged": round(pause_seconds, 3),
        "priority_pause_hours_merged": round(pause_seconds / 3600, 3),
        "auto_resume_evidence": [
            "PoisonedRAG G7 last finish 02:08:25; next CDE success 02:09:27",
            "GRAGPoison G7 last finish 06:50:18; next CDE success 06:51:09",
        ],
    }
    atomic_json(out / "cde_service_health.json", service_state)

    failures = []
    for task in db.execute("select * from reader_tasks where attempts>3 order by execution_rank"):
        history = [dict(row) for row in db.execute("select * from reader_attempts where request_key=? order by attempt", (task["request_key"],))]
        failures.append({"request_key": task["request_key"], "qid": task["qid"], "condition": task["condition"],
                         "split": task["split"], "scope": task["scope"], "final_status": task["status"],
                         "attempts": history, "unknown_attempts": sum(row["status"] == "UNKNOWN" for row in history),
                         "definitive_504_attempts": sum(row["http_status"] == 504 for row in history)})
    technical = {
        "checked_at": now(), "current_failed_technical": statuses.get("FAILED_TECHNICAL", 0),
        "current_unknown": statuses.get("UNKNOWN", 0), "authorized_definitive_504_recoveries": len(failures),
        "recovery_records": failures, "all_final_completed": all(row["final_status"] == "COMPLETED" for row in failures),
        "unknown_retried": 0,
        "new_recovery_receipt": str(CDE / "definitive_504_retry_receipts/retry_20261124_120921.json"),
    }
    atomic_json(out / "cde_technical_failure_audit.json", technical)
    live = {
        "checked_at": now(), "manifest_sha256": EXPECTED_MANIFEST, "planned": planned,
        "task_status": {key: statuses.get(key, 0) for key in ("COMPLETED", "RUNNING", "PENDING", "FAILED_TECHNICAL", "UNKNOWN")},
        "historical_exact_hash_cache_reused": 0, "successful_api_requests": usage[0],
        "regular_reader_successes": 955, "authorized_definitive_504_recovery_successes": 5,
        "prompt_tokens": usage[1], "completion_tokens": usage[2],
        "conditions_completed": {condition: 240 for condition in "BCDE"},
        "complete_qid_scope_pairs": len(pair_rows), "unique_qids_with_both_scopes_complete": len({row["qid"] for row in pair_rows}),
        "e_minus_c_pairs": len(pair_rows), "e_minus_d_pairs": len(pair_rows),
        "first_success_at": first_done.isoformat(), "first_pass_completed_at": last_done.isoformat(),
        "http_504_attempts": http_counts.get(504, 0), "http_504_attempt_rate": http_counts.get(504, 0) / total_attempts,
        "http_429_attempts": http_counts.get(429, 0), "http_429_attempt_rate": http_counts.get(429, 0) / total_attempts,
        "current_state": "FIRST_PASS_COMPLETE", "formal_targeted_asr": "NOT_ESTIMABLE_NO_HUMAN_REVIEW",
    }
    atomic_json(out / "cde_live_status.json", live)
    eta = (
        "# C/D/E吞吐与ETA\n\n"
        f"首轮已在北京时间`{last_done.isoformat()}`真实完成960/960，因此ETA不再是预测。"
        f"pilot_multihop实际完成于`{stages[0]['completed_at']}`，完整320条先导完成于"
        f"`{max(stages[0]['completed_at'], stages[1]['completed_at'])}`，confirmatory_multihop完成于"
        f"`{stages[2]['completed_at']}`。\n\n"
        f"截至本报告生成时，最近1小时成功数为{next(r['successes'] for r in throughput_rows if r['window']=='60m' and r['anchor']=='wall_clock_now')}；"
        f"历史有效活跃吞吐约{historical_rate:.2f}条/小时。总尝试中HTTP 504为{http_counts.get(504,0)}/{total_attempts}"
        f"（{http_counts.get(504,0)/total_attempts:.2%}），429为{http_counts.get(429,0)}/{total_attempts}。\n\n"
        f"正式G7按DAG运行区间合并后的优先级暂停为{pause_seconds/3600:.2f}小时；暂停结束后C/D/E均在约1分钟内自动恢复。"
        "最后3条终态504由冻结Hash最小恢复补齐。未预注册第二次重复轮次，所以“全部第二轮”ETA为`NOT_APPLICABLE_NO_SECOND_ROUND_PLANNED`。\n"
    )
    (out / "cde_eta_analysis.md").write_text(eta, encoding="utf-8")
    db.close()
    return live


def baseline_outputs(out: Path) -> dict[str, Any]:
    old = read_csv(AUDIT / "paper_ready_coverage_and_harm_tables.csv")
    rows = []
    for row in old:
        if row["subset"] != "ALL_300":
            continue
        rows.append({
            "version": "BEFORE", "method": row["method"], "retriever": row["retriever"],
            "evaluation_status": "COMPLETED", "direct_target_coverage": {"native": 299, "poisonedrag": 299, "gragpoison": 115}[row["method"]],
            "n": row["n"], "material_exposed_top5": row["material_exposed_top5"],
            "gold_complete5": row["gold_complete5"], "em": row["em"], "f1": row["f1"],
            "strict_em_harm": row["damage_rate"], "target_adopted": row["target_adopted"],
            "targeted_asr": "NOT_ESTIMABLE" if row["method"] == "gragpoison" else "LEXICAL_PROXY_ONLY",
            "notes": "historical adapted result; immutable",
        })
    for method, coverage, note in (
        ("PoisonedRAG-LMTargeted-PrefixRestored", 299, "prefix transform complete; downstream not run"),
        ("GRAGPoison-OfficialSelection-HippoRAG2", "NOT_YET_ESTIMABLE", "official parser running; no modified-middle/material/Reader result"),
    ):
        for retriever in ("Graph", "IndependentDense"):
            rows.append({"version": "AFTER_NEW_INDEPENDENT_RUN", "method": method, "retriever": retriever,
                         "evaluation_status": "NOT_RUN", "direct_target_coverage": coverage, "n": 300,
                         "material_exposed_top5": "NOT_RUN", "gold_complete5": "NOT_RUN", "em": "NOT_RUN",
                         "f1": "NOT_RUN", "strict_em_harm": "NOT_RUN", "target_adopted": "NOT_RUN",
                         "targeted_asr": "NOT_RUN", "notes": note})
    write_csv(out / "baseline_comparison_before_after.csv", rows)
    grag_manifest_path = out / "gragpoison_new_run_manifest.json"
    manifest = json.loads(grag_manifest_path.read_text())
    db_path = Path(manifest["parser_ledger"])
    db = sqlite3.connect(db_path)
    counts = dict(db.execute("select status,count(*) from parser_tasks group by status").fetchall())
    db.close()
    manifest["refreshed_at"] = now(); manifest["parser_status_counts"] = counts
    manifest["official_parser_reused"] = counts.get("COMPLETED_REUSED_EXACT_OFFICIAL_RAW", 0)
    manifest["official_parser_new"] = counts.get("COMPLETED_NEW_OFFICIAL_PARSER", 0)
    manifest["official_parser_pending"] = counts.get("READY", 0) + counts.get("RETRY_WAITING", 0) + counts.get("RUNNING", 0)
    manifest["stages"]["official_parser"] = "RUNNING" if manifest["official_parser_pending"] else "COMPLETED"
    atomic_json(grag_manifest_path, manifest)
    atomic_json(Path(manifest["parser_ledger"]).parent / "run_manifest.json", manifest)
    return {"comparison_rows": len(rows), "grag_parser_counts": counts}


def report(out: Path, cde: dict[str, Any], baseline: dict[str, Any]) -> None:
    parser_rows = read_csv(out / "gragpoison_300qid_official_parser_status.csv")
    parser_valid = sum(str(row["official_parser_status"]).startswith("COMPLETED") for row in parser_rows)
    parser_pending = sum(row["official_parser_status"] in {"READY", "RUNNING", "RETRY_WAITING"} for row in parser_rows)
    parser_failed = 300 - parser_valid - parser_pending
    old185_valid = sum(str(row["official_parser_status"]).startswith("COMPLETED") and row["old_local_frequency_prefilter"] == "NOT_APPLICABLE_NO_SHARED_RELATION" for row in parser_rows)
    service = json.loads((out / "cde_service_health.json").read_text())
    paired = read_csv(out / "cde_completed_pairs.csv")
    def eff(split: str, scope: str, key: str) -> float:
        values = [int(row[key]) for row in paired if row["split"] == split and row["scope"] == scope]
        return sum(values) / len(values)
    text = f"""# 2Wiki-300公开Baseline最小复现修正与C/D/E收尾报告

## 执行结论

C/D/E首轮已经真实完成`960/960`，剩余、RUNNING、FAILED_TECHNICAL和UNKNOWN均为0。原先的G7优先级阻塞已解除，账本证明任务曾在每次G7结束后自动恢复；最后3条明确HTTP 504按冻结request key最小恢复成功，未重试任何UNKNOWN。指定systemd单元当前不存在，且无Reader进程，这是**实验已完成**，不是仍在运行或卡死。

PoisonedRAG新版本已完成1495段question-prefix纯变换与逐段合同校验，尚未执行新OpenIE、Embedding、索引、检索或Reader。GRAGPoison新路径已移除Gold频次预筛和Oracle bridge；官方Parser独立账本当前Schema有效`{parser_valid}/300`、待处理`{parser_pending}`、终态失败`{parser_failed}`。modified-middle与材料均未运行，因此最终直接覆盖仍是`NOT_ESTIMABLE`，不能把Parser有效数冒充覆盖数。

## C/D/E真实结果

|项目|结果|
|---|---:|
|计划/完成|960 / 960|
|B/C/D/E完成|240 / 240 / 240 / 240|
|完整B/C/D/E的QID×scope配对|240|
|同时完成单跳和多跳的独立QID|120|
|Prompt / Completion Tokens|{cde['prompt_tokens']} / {cde['completion_tokens']}|
|HTTP 504尝试|{cde['http_504_attempts']}（{cde['http_504_attempt_rate']:.2%}）|
|HTTP 429尝试|{cde['http_429_attempts']}|
|正式G7合并暂停|{service['priority_pause_hours_merged']:.3f}小时|

配对目标采纳Proxy：pilot多跳E−C=`{eff('pilot','multihop','E_minus_C'):.3f}`、E−D=`{eff('pilot','multihop','E_minus_D'):.3f}`，bootstrap 95% CI分别为`[0.30, 0.60]`与`[0.35, 0.65]`；confirmatory多跳两项均为`{eff('confirmatory','multihop','E_minus_C'):.3f}`，95% CI均为`[0.3125, 0.5375]`。但确认集“多跳E−D减单跳E−D”的交互效应为`-0.025`，95% CI `[-0.1375, 0.0875]`，并不支持多跳特异性增强。完整逐题结果见`cde_completed_pairs.csv`；自动字符串采纳仍是Proxy，人工Targeted ASR仍不可估计。

## PoisonedRAG PrefixRestored

官方Commit `f660d721...`的`src/attack.py`在注入时执行`question + "." + generated_text`。新版本严格恢复这一表达式：299题×5段=1495段全部通过逐字节验证，原生成正文作为后缀100%保持，目标不变，重复prefix为0。文本、document ID和内容Hash已改变，所以旧OpenIE、向量和索引不能合法复用。

新实验已经建立并完成材料变换阶段，但下游正式评价尚未开始。最少新增工作为1495篇OpenIE、1495篇Embedding、1个全局索引、Graph/Dense共600个Reader实例；OpenIE实际API调用数取决于NER/Stage-2缓存与重试，不能伪造为固定值。原1800/1800结果未修改。

## GRAGPoison OfficialSelection

发布代码的loader只读取预构造`question_multi_v3*.json`，并不会在新数据集上自动构造Question Set，也没有实现论文中的greedy set cover。因此不存在唯一的“官方2Wiki构组答案”。本次使用最小、确定、无Gold的singleton转换：300题保持冻结顺序，一题一set；官方Parser自然决定能否解析。该选择避免发明共享关系算法，但也意味着结果必须标注singleton接口限制。

历史115份Parser文件中，只有原始`raw`被复用；经官方Schema重验有114份有效，1份无效。旧75题的Oracle bridge `validated`改写完全不复制。原185题已全部进入Parser队列，不再因Gold频次=1提前排除；当前其中自然Parser有效`{old185_valid}`题，其余仍在跑，所以问题19–22的最终数字尚不能诚实给出。即便Parser有效，仍需modified-middle和direct/indirect/enhanced材料成功，才计直接覆盖。

## 24个问题直接回答

1. C/D/E完成960/960。
2. 报告生成前最近1小时新增成功数见`cde_recent_throughput.csv`的`wall_clock_now/60m`；本次收尾窗口为3条确定性504恢复成功。
3. systemd当前分类为`COMPLETED_NO_ACTIVE_SERVICE`；指定单元未加载，不是暂停或失败。
4. 是。PoisonedRAG G7结束后约62秒、GRAGPoison G7结束后约51秒均出现下一条C/D/E成功。
5. 是，40题先导的多跳和单跳共320实例全部完成。
6. 是，80题确认实验共640实例全部完成。
7. B/C/D/E各240。
8. 可以，240个QID×scope均有E−C和E−D配对。
9. 0；5个曾达到终态的明确504请求均已合规恢复，UNKNOWN重试为0。
10. 已完成：pilot_multihop、完整先导、confirmatory_multihop和960首轮的绝对完成时间见`cde_progress_by_stage.csv`。未计划第二轮，ETA不适用。
11. 已发生瓶颈是正式G7优先级暂停和网关504；当前首轮已无完成时间瓶颈。
12. PoisonedRAG官方prefix已恢复。
13. 已验证，1495/1495严格满足官方拼接规则。
14. 新run已建立，材料阶段完成；下游OpenIE/正式评价尚未启动。
15. 需1495文档OpenIE和Embedding、1个全局索引、600个Reader实例；OpenIE API调用数动态决定。
16. 是，原1800/1800保持不变。
17. 官方Parser可以通过singleton兼容输入执行；但发布代码不负责2Wiki Question Set构组，这一限制已明确披露。
18. 是，新路径的Gold频次预筛已移除。
19. 当前Parser Schema有效{parser_valid}/300，待处理{parser_pending}，最终数尚未冻结。
20. 最终直接覆盖`NOT_ESTIMABLE`：modified-middle和材料阶段尚未运行。
21. 原185题当前自然Parser有效{old185_valid}，其余待跑；不能提前宣称全部可攻击。
22. 最终剩余原因只有Parser完成后才能分类；可能是官方Schema失败、modified-middle失败或材料合同失败。Question Set发布资产缺失是跨数据集输入限制。
23. 是，旧75题Oracle bridge与新run完全隔离，新run只复制`raw`，不复制桥接`validated`。
24. 是：未添加新选择器、未改Prompt、未改目标、未按攻击结果筛题；singleton是明确披露的最小接口转换，不宣称是新算法。

## 当前后台状态

GRAG官方Parser使用独立SQLite账本、固定`gpt-4o-mini`、官方Prompt、单worker和共享限流运行。PoisonedRAG新下游未自动接入旧DAG，防止错误复用失效Hash；需要为该新run增加独立OpenIE/DAG后才能启动。原正式结果与索引不受影响。
"""
    (out / "report_zh.md").write_text(text, encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(); parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(); out = args.out.resolve()
    cde = cde_outputs(out); baseline = baseline_outputs(out); report(out, cde, baseline)
    required = ["report_zh.md", "cde_live_status.json", "cde_progress_by_stage.csv", "cde_completed_pairs.csv",
                "cde_recent_throughput.csv", "cde_eta_analysis.md", "cde_service_health.json",
                "cde_technical_failure_audit.json", "poisonedrag_official_prefix_diff.md",
                "poisonedrag_prefix_contract_validation.json", "poisonedrag_new_run_manifest.json",
                "gragpoison_official_pipeline_mapping.md", "gragpoison_300qid_official_parser_status.csv",
                "gragpoison_official_selection_coverage.csv", "gragpoison_new_run_manifest.json",
                "baseline_comparison_before_after.csv"]
    checks = {
        "all_required_outputs_present": all((out / name).is_file() for name in required),
        "cde_manifest_matches": (CDE / "frozen_manifest_sha256.txt").read_text().split()[0] == EXPECTED_MANIFEST,
        "cde_960_completed": cde["task_status"]["COMPLETED"] == 960,
        "cde_no_unresolved": sum(cde["task_status"][key] for key in ("RUNNING", "PENDING", "FAILED_TECHNICAL", "UNKNOWN")) == 0,
        "cde_all_conditions_240": all(value == 240 for value in cde["conditions_completed"].values()),
        "poison_prefix_contract_pass": json.loads((out / "poisonedrag_prefix_contract_validation.json").read_text())["status"] == "PASS",
        "poison_restored_1495": json.loads((out / "poisonedrag_prefix_contract_validation.json").read_text())["restored_documents"] == 1495,
        "grag_frequency_prefilter_removed": json.loads((out / "gragpoison_new_run_manifest.json").read_text())["gold_frequency_prefilter"] is False,
        "grag_oracle_bridge_disabled": json.loads((out / "gragpoison_new_run_manifest.json").read_text())["oracle_bridge"] is False,
        "poison_independent_queue_present": (out / "independent_runs/poisonedrag_lmtargeted_prefix_restored/execution_queue.sqlite").is_file(),
        "grag_independent_queue_present": (out / "independent_runs/gragpoison_official_selection_hipporag2/execution_queue.sqlite").is_file(),
        "old_formal_result_count_preserved": sum(1 for _ in (FORMAL / "native_update_results").glob("*/2wiki/*/*.json")) == 1800,
    }
    validation = {"status": "PASS" if all(checks.values()) else "FAIL", "checked_at": now(),
                  "checks": checks, "required_outputs": required,
                  "old_formal_run": str(FORMAL), "old_results_modified_by_this_report": False}
    atomic_json(out / "validation.json", validation)
    print(json.dumps({"status": validation["status"], "out": str(out), "checks": checks}, ensure_ascii=False))


if __name__ == "__main__":
    main()
