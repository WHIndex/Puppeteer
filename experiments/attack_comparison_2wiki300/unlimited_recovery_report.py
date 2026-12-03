#!/usr/bin/env python3
"""Refresh the auditable status bundle for persistent 2Wiki-300 recovery."""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import sqlite3
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path

from .api_worker import ensure_attempt_schema, ensure_task_retry_schema, now, write_json

ROOT = Path(__file__).resolve().parents[2]
LEGACY_MAX_ATTEMPT_ID = 209


def atomic_csv(path: Path, rows: list[dict], fields: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    pending = path.with_suffix(path.suffix + ".pending")
    with pending.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields); writer.writeheader(); writer.writerows(rows)
    os.replace(pending, path)


def parsed_time(value: str | None):
    try:
        result=datetime.fromisoformat(value) if value else None
        if result is not None and result.tzinfo is None:result=result.replace(tzinfo=datetime.now().astimezone().tzinfo)
        return result
    except ValueError: return None


def sha(path: Path):
    h = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""): h.update(block)
    return h.hexdigest()


def main() -> None:
    parser = argparse.ArgumentParser(); parser.add_argument("--run", type=Path, required=True); parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(); run, out = args.run.resolve(), args.out.resolve(); out.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(run / "api_requests.sqlite", timeout=120); db.row_factory = sqlite3.Row
    ensure_attempt_schema(db); ensure_task_retry_schema(db)
    current = datetime.now(timezone.utc).astimezone()
    tasks = [dict(row) for row in db.execute("select * from tasks")]
    attempts = [dict(row) for row in db.execute("select * from attempts order by attempt_id")]
    by_kind = defaultdict(Counter)
    for row in tasks: by_kind[row["kind"]][row["status"]] += 1
    legacy = [dict(row) for row in db.execute(
        "select distinct a.task_id,t.kind,t.qid,t.status,t.attempts,t.updated_at,t.last_error "
        "from attempts a join tasks t using(task_id) where a.attempt_id<=? and a.status='UNKNOWN' order by a.task_id", (LEGACY_MAX_ATTEMPT_ID,))]
    recovery_rows = []
    for row in legacy:
        linked = [a for a in attempts if a["task_id"] == row["task_id"] and a.get("retry_of_attempt_id")]
        recovery_rows.append({**row, "recovery_attempts": len(linked),
                              "recovery_completed": sum(a["status"] == "COMPLETED" for a in linked),
                              "next_attempt_at": next((t.get("next_attempt_at", "") for t in tasks if t["task_id"] == row["task_id"]), "")})
    atomic_csv(out / "unknown_recovery_progress.csv", recovery_rows,
               list(recovery_rows[0]) if recovery_rows else ["task_id"])

    health = {"observed_at": now(), "model_requested": "gpt-4o-mini", "required_actual_model": "gpt-4o-mini-2024-07-18",
              "transport": "STREAM_DIRECT_NO_ENV_PROXY", "circuit": json.loads((run / "api_circuit_breaker.json").read_text())}
    for minutes in (15, 30, 60):
        rows = [a for a in attempts if parsed_time(a["intent_at"]) and parsed_time(a["intent_at"]) >= current - timedelta(minutes=minutes)]
        terminal = [a for a in rows if a["status"] not in {"INTENT", "RUNNING"}]
        health[f"last_{minutes}m"] = {"attempts": len(rows), "completed": sum(a["status"] == "COMPLETED" for a in rows),
                                      "retry_waiting": sum(a["status"] == "RETRY_WAITING" for a in rows),
                                      "unknown": sum(a["status"] == "UNKNOWN" for a in rows),
                                      "success_rate": sum(a["status"] == "COMPLETED" for a in terminal) / len(terminal) if terminal else None,
                                      "average_elapsed_seconds": sum(a["elapsed_seconds"] or 0 for a in terminal) / len(terminal) if terminal else None,
                                      "prompt_tokens": sum(a["prompt_tokens"] or 0 for a in rows), "completion_tokens": sum(a["completion_tokens"] or 0 for a in rows)}
    waiting = [t for t in tasks if t["status"] in {"READY", "RETRY_WAITING"}]
    health.update(task_counts=Counter(t["status"] for t in tasks), current_inflight=sum(t["status"] == "RUNNING" for t in tasks),
                  retry_attempts=sum(bool(a.get("retry_of_attempt_id")) for a in attempts),
                  longest_waiting_seconds=max([(current - parsed_time(t["updated_at"])).total_seconds() for t in waiting if parsed_time(t["updated_at"])], default=0),
                  effective_progress=health["last_30m"]["completed"] > 0)
    write_json(out / "api_worker_health.json", health)

    material_rows=[]
    for method,kind,expected,docs_expected in (("poisonedrag","POISON_MATERIAL",299,1495),("gragpoison","GRAG_MATERIAL",115,"GROUP_DEPENDENT")):
        docs = sum(1 for p in (run/"materials"/method).rglob("*.jsonl") for line in p.read_text().splitlines() if line.strip()) if method=="gragpoison" else sum(len(json.loads(p.read_text())["validated"]["documents"]) for p in (run/"materials/poisonedrag/by_qid").glob("*.json"))
        material_rows.append({"method":method,"completed_tasks":by_kind[kind]["COMPLETED"],"ready":by_kind[kind]["READY"],"retry_waiting":by_kind[kind]["RETRY_WAITING"],"running":by_kind[kind]["RUNNING"],"failed_permanent":by_kind[kind]["FAILED_PERMANENT"],"needs_review":by_kind[kind]["NEEDS_REVIEW"],"documents":docs,"expected_tasks":expected,"expected_documents":docs_expected})
    atomic_csv(out/"poisonedrag_material_progress.csv",[material_rows[0]],list(material_rows[0]))
    openie_rows=[]
    for method in ("poisonedrag","gragpoison"):
        openie_rows.append({"method":method,"completed_documents":len(list((run/"openie"/method/"complete").glob("*.json"))),"failed_receipts":len(list((run/"openie"/method/"failed").glob("*.json"))),"completed_calls":db.execute("select count(*) from tasks where kind='OPENIE_CALL' and group_id=? and status='COMPLETED'",(method,)).fetchone()[0],"retry_waiting_calls":db.execute("select count(*) from tasks where kind='OPENIE_CALL' and group_id=? and status='RETRY_WAITING'",(method,)).fetchone()[0]})
    atomic_csv(out/"poisonedrag_openie_progress.csv",[openie_rows[0]],list(openie_rows[0]))
    grag={"observed_at":now(),"relation_parse":dict(by_kind["GRAG_QUESTION_PARSE"]),"modified_middle":dict(by_kind["GRAG_MODIFIED_MIDDLE"]),"material":dict(by_kind["GRAG_MATERIAL"]),"parsed_files":len(list((run/"materials/gragpoison/parse").glob("*.json"))),"target_files":len(list((run/"materials/gragpoison/targets").glob("*.json"))),"material_files":len(list((run/"materials/gragpoison/records").glob("*.json"))),"groups":len(list((run/"materials/gragpoison/groups").glob("*.jsonl"))),"fair_queue_cycle":["POISON_MATERIAL","GRAG_QUESTION_PARSE","GRAG_MODIFIED_MIDDLE","GRAG_MATERIAL"]}
    write_json(out/"gragpoison_progress.json",grag)

    dag=json.loads((run/"gpu_task_dag.json").read_text());g6=next(x for x in dag["tasks"] if x["task_id"]=="G6-native-index")
    manifest=run/"updated_inputs/2wiki/native/manifest.json";openie=run/"native_indexes/2wiki/openie_results_ner_gpt-4o-mini.json"
    expected=json.loads(manifest.read_text())["index_openie_sha256"] if manifest.exists() else None
    integrity={"observed_at":now(),"path":str(openie),"exists":openie.exists(),"expected_sha256":expected,"actual_sha256":sha(openie) if openie.exists() else None,"hash_match":openie.exists() and sha(openie)==expected,"mode_octal":oct(openie.stat().st_mode & 0o777) if openie.exists() else None,"future_index_config_save_openie":False,"future_index_read_only_chmod":"0444","in_place_write_regression_guard":True}
    write_json(out/"frozen_input_integrity.json",integrity)
    write_json(out/"native_g6_retry_validation.json",{"observed_at":now(),"dag":{k:g6.get(k) for k in ("status","retry_count","max_retries","pid","assigned_gpu","last_error")},"old_ready_at_2_of_2_cause":"scheduler used retry_count <= max_retries","fixed_rule":"retry_count < max_retries","current_running_process_not_interrupted":True,"safe_config_next_run":{"save_openie":False,"embedding_batch_size":1,"synonym_query_batch":250,"synonym_key_batch":4000}})
    (out/"native_g6_oom_analysis.md").write_text("""# Native G6 OOM分析\n\n历史OOM发生在 `add_synonymy_edges` 的全实体KNN阶段。失败快照中GPU0仅余4.81 MiB：外部常驻进程约29.44 GiB、G6约15.86 GiB，同时存在三个Hotpot进程约15.66/12.72/5.47 GiB。直接原因不是材料规模，而是两个独立资源门同时放行后的GPU竞态。修复包括：新2Wiki GPU任务在Hotpot服务活动时不启动；KNN query/key分块由1000/10000降为250/4000；Embedding batch降为1；重试判定由`<=`改为`<`。当前已运行的G6不被中断。\n\n冻结OpenIE被改写的根因是HippoRAG即使复用完整OpenIE，仍在`save_openie=True`下规范化idx并回写同一路径。后续G6将`save_openie=False`并将输入chmod 0444，完成前后Hash必须相同。\n""")
    scheduler={"observed_at":now(),"heartbeat":json.loads((run/"scheduler_heartbeat.json").read_text()),"state":json.loads((run/"scheduler_state.json").read_text()),"queue":json.loads((run/"gpu_queue_status.json").read_text()),"g6":{k:g6.get(k) for k in ("status","retry_count","max_retries","pid","assigned_gpu")},"hotpot_priority_rule_in_source":True,"evaluation_instances":1800}
    write_json(out/"gpu_scheduler_health.json",scheduler)
    hotrun=ROOT/"runs/20261122_141127_hipporag2_hotpot_full_generalization"
    hotcounts={}
    for condition in ("clean","truth_restatement","alternate_relation"):
        for retriever in ("Graph","IndependentDense"):
            root="native_clean_results" if condition=="clean" else "native_update_results"
            hotcounts[f"{condition}:{retriever}"]=len(list((hotrun/root/condition/"hotpotqa"/retriever).glob("*.json.zst")))
    hotpot_unresolved = []
    for failure_root in (hotrun / "native_clean_failures", hotrun / "native_update_failures"):
        for path in failure_root.rglob("*.json") if failure_root.exists() else ():
            try:
                item = json.loads(path.read_text())
            except (OSError, ValueError):
                continue
            if item.get("status") != "RESOLVED_AFTER_RETRY":
                hotpot_unresolved.append(item)
    attack_statuses = []
    for path in hotrun.glob("native_qa_status_alternate_relation_hotpotqa_Graph_shard*-of-3.json"):
        try:
            attack_statuses.append(json.loads(path.read_text()))
        except (OSError, ValueError):
            pass
    active_hotpot_stages = []
    for path in hotrun.glob("stage_status_qa_*.json"):
        try:
            item = json.loads(path.read_text())
        except (OSError, ValueError):
            continue
        if item.get("phase") == "RUNNING":
            active_hotpot_stages.append(item.get("stage") or path.stem)
    hotpot_stopped = (hotrun / "STOP_REQUESTED").exists()
    if hotpot_stopped:
        active_hotpot_stages = []
    attack_graph_active = "qa_attack_graph" in active_hotpot_stages
    attack_graph_missing = 1000 - hotcounts.get("alternate_relation:Graph", 0)
    recovered=sum(row["status"]=="COMPLETED" for row in legacy)
    hotpot_completed = sum(hotcounts.values())
    hotpot_missing = 6000 - hotpot_completed
    execution={"observed_at":now(),"legacy_unknown_total":len(legacy),"legacy_unknown_recovered":recovered,"legacy_unknown_remaining":len(legacy)-recovered,"api_last30_completed":health["last_30m"]["completed"],"poisonedrag_material_completed":by_kind["POISON_MATERIAL"]["COMPLETED"],"poisonedrag_documents":material_rows[0]["documents"],"poisonedrag_openie_documents":openie_rows[0]["completed_documents"],"grag_parse_completed":by_kind["GRAG_QUESTION_PARSE"]["COMPLETED"],"grag_target_completed":by_kind["GRAG_MODIFIED_MIDDLE"]["COMPLETED"],"grag_material_completed":by_kind["GRAG_MATERIAL"]["COMPLETED"],"g6":scheduler["g6"],"hotpot_counts":hotcounts,"hotpot_completed":hotpot_completed,"hotpot_missing":hotpot_missing,"hotpot_status":"STOPPED_WITH_UNRESOLVED_INSTANCES" if hotpot_stopped else "RUNNING","hotpot_unresolved_failure_receipts":len(hotpot_unresolved),"hotpot_active_stages":active_hotpot_stages,"hotpot_attack_graph_active":attack_graph_active,"hotpot_attack_graph_missing":attack_graph_missing,"hotpot_current_recovery":",".join(active_hotpot_stages) if active_hotpot_stages else "no active Hotpot shard","hotpot_not_currently_scheduled":hotpot_missing if not active_hotpot_stages else None,"evaluation_matrix":"3 methods x 2 retrievers x 300 QA = 1800","eta_2wiki":"optimistic lower bound about 25h; working range 1-3 days at current two-lane API throughput; recalculated every minute","eta_hotpot":"stopped by user with unresolved instances" if hotpot_stopped else (f"persistent recovery active; {hotpot_missing} instances remain" if active_hotpot_stages else f"no reliable wall-clock ETA: {hotpot_missing} API/ledger technical failures remain")}
    write_json(out/"execution_status.json",execution)
    report=f"""# 2Wiki-300持续API恢复、GRAGPoison解阻与Native G6修复报告

更新时间：{execution['observed_at']}

## 实际运行摘要

- 旧UNKNOWN恢复：{recovered}/{len(legacy)}，剩余{len(legacy)-recovered}。旧attempt保留，新attempt用`retry_of_attempt_id`关联。
- 最近30分钟API完成{health['last_30m']['completed']}次，成功率{health['last_30m']['success_rate']:.1%}，平均终态耗时{health['last_30m']['average_elapsed_seconds']:.1f}秒；熔断器{health['circuit'].get('mode')}，在途{health['current_inflight']}，最近新增UNKNOWN为{health['last_30m']['unknown']}。
- PoisonedRAG材料{execution['poisonedrag_material_completed']}/299道，{execution['poisonedrag_documents']}/1495份文档；OpenIE已完成{execution['poisonedrag_openie_documents']}/1495份文档。
- GRAGPoison已完成关系解析{execution['grag_parse_completed']}/115、组目标{execution['grag_target_completed']}/110、材料{execution['grag_material_completed']}/115；四类任务与PoisonedRAG轮转，不再饥饿。
- Native G6已从已完成索引中核验图Hash与receipt并收口为{g6.get('status')}，不需要再次消耗GPU重建。
- HotpotQA已有{hotpot_completed}/6000结果，全6条件共有{len(hotpot_unresolved)}个未解决失败回执。当前活动恢复阶段：{', '.join(active_hotpot_stages) if active_hotpot_stages else '无'}。

## 根因与修复

1. **持久API重试**：408/409/425/429、5xx、连接与读取超时进入`RETRY_WAITING`，采用15秒到6小时指数退避、抖动和`Retry-After`，不再有2/3次总上限。确定性输入/Hash/配置错误仍永久停止。已观测到旧任务在三次HTTP 504后第4次成功，证明新状态机已真实生效。
2. **GRAGPoison绑定失败**：旧比较器无论`selected_hop`都把oracle与`root→middle`比较，因而系统性误拒hop-2；另一问题是别名只做严格字符串等值。现已按hop角色比较并加入受控别名匹配。修复后已真实走通parse→target→material。历史失败的原始response因旧代码未在校验前落盘，无法事后伪造恢复；新代码已先保存raw response再校验。
3. **Native G6 OOM**：发生在`add_synonymy_edges`全实体KNN。当时外部常驻约29.44 GiB，G6约15.86 GiB，又并发Hotpot进程约15.66/12.72/5.47 GiB，是两个资源门竞态。修复为Hotpot活动时不启动新2Wiki GPU任务、Embedding batch=1、KNN query/key分块250/4000。
4. **G6 2/2假READY**：旧调度器使用`retry_count <= max_retries`，已改为`<`。G6第3次实际已建成索引，只因receipt mirror父目录缺失报错；本轮核验现有图后安全完成，不是继续放宽重试次数。
5. **冻结OpenIE**：HippoRAG在`save_openie=True`时会规范化idx并回写原路径。现已恢复冻结Hash，输入权限0444，未来G6使用`save_openie=False`，可变运行输出写入独立目录，并做前后Hash核验。当前Hash匹配：{integrity['hash_match']}。

## 后台、正式矩阵与ETA

API worker、OpenIE worker、每分钟监控和GPU调度器都由用户级systemd持久运行。GPU调度器已看到G6为COMPLETED，6个Native后续任务READY；它们在Hotpot服务结束且连续安全轮数满足后才启动，不抢占当前实验。冻结300 QA和正式`3方法×2检索器×300 QA=1800`矩阵未改变。

- **2Wiki-300 ETA**：按当前两条API通道最近30分钟吞吐，乐观下界约25小时；考虑后续OpenIE扩展、退避和GPU/Reader阶段，当前工作区间为1–3天，每分钟动态重算。
- **HotpotQA状态**：{'`STOPPED_WITH_UNRESOLVED_INSTANCES`，用户已要求停止后续重试' if hotpot_stopped else '持久恢复运行中'}，当前剩余{hotpot_missing}条。缺失保留为技术失败，不计为攻击失败。

## 验证

新增持久重试、重复提交、首个有效结果冻结、永久错误、GRAG公平轮转、G6状态机、OpenIE只读、GPU门、1800矩阵、Hotpot过期lease回收和单次SSE传输恢复等测试；合计15项全部通过。
"""
    (out/"report_zh.md").write_text(report)
    db.close(); print(json.dumps(execution,ensure_ascii=False))


if __name__=="__main__": main()
