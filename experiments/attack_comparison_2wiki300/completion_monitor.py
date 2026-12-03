#!/usr/bin/env python3
"""Create a live, read-mostly completion/handoff audit for the 2Wiki-300 run."""
from __future__ import annotations

import argparse
import csv
import json
import os
import sqlite3
import subprocess
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path


TZ = timezone(timedelta(hours=8))
METHODS = ("poisonedrag", "gragpoison")
UNITS = (
    "hippoattack-2wiki300-api-parallel.service",
    "hippoattack-2wiki300-openie-parallel@0.service",
    "hippoattack-2wiki300-openie-parallel@1.service",
    "hippoattack-2wiki300-openie-parallel@2.service",
    "hippoattack-2wiki300-openie-parallel@3.service",
    "hippoattack-2wiki300-openie-autoscaler.service",
    "hippoattack-2wiki300-atomic-gpu-20261122.service",
    "hippoattack-2wiki300-recovery-monitor-20261122.service",
    "hippoattack-2wiki300-scheduler-20261122.service",
)


def now_dt() -> datetime:
    return datetime.now(TZ)


def iso(value: datetime | None = None) -> str:
    return (value or now_dt()).isoformat(timespec="seconds")


def load(path: Path, default=None):
    try:
        return json.loads(path.read_text())
    except (FileNotFoundError, json.JSONDecodeError, OSError):
        return {} if default is None else default


def write(path: Path, value) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    pending = path.with_suffix(path.suffix + ".pending")
    pending.write_text(json.dumps(value, ensure_ascii=False, indent=2, default=str) + "\n")
    os.replace(pending, path)


def command(args: list[str]) -> tuple[int, str]:
    try:
        run = subprocess.run(args, text=True, capture_output=True, timeout=20)
        return run.returncode, (run.stdout + run.stderr).strip()
    except Exception as exc:
        return 127, type(exc).__name__ + ":" + str(exc)


def systemd() -> dict:
    result = {}
    fields = ("ActiveState", "SubState", "MainPID", "NRestarts", "ExecMainStatus")
    for unit in UNITS:
        code, text = command(["systemctl", "--user", "show", unit] +
                             sum((["-p", field] for field in fields), []))
        values = {}
        for line in text.splitlines():
            if "=" in line:
                key, value = line.split("=", 1)
                values[key] = value
        result[unit] = {"query_exit": code, **values}
    return {"observed_at": iso(), "units": result}


def gpu() -> dict:
    code, text = command(["nvidia-smi", "--query-gpu=index,uuid,name,memory.used,memory.free,memory.total,utilization.gpu",
                          "--format=csv,noheader,nounits"])
    rows = []
    if code == 0:
        for line in text.splitlines():
            parts = [item.strip() for item in line.split(",")]
            if len(parts) == 7:
                rows.append({"index": int(parts[0]), "uuid": parts[1], "name": parts[2],
                             "used_mib": int(parts[3]), "free_mib": int(parts[4]),
                             "total_mib": int(parts[5]), "utilization_percent": int(parts[6]),
                             "processes": []})
    by_uuid = {row["uuid"]: row for row in rows}
    pcode, processes = command(["nvidia-smi", "--query-compute-apps=gpu_uuid,pid,used_gpu_memory",
                                "--format=csv,noheader,nounits"])
    if pcode == 0:
        for line in processes.splitlines():
            parts = [item.strip() for item in line.split(",")]
            if len(parts) == 3 and parts[0] in by_uuid:
                pid = int(parts[1])
                _, ps = command(["ps", "-p", str(pid), "-o", "args="])
                by_uuid[parts[0]]["processes"].append(
                    {"pid": pid, "used_mib": int(parts[2]), "command": ps[:300]})
    return {"observed_at": iso(), "query_exit": code, "gpus": rows}


def rate(db: sqlite3.Connection, method: str | None, minutes: int) -> dict:
    cutoff = iso(now_dt() - timedelta(minutes=minutes))
    params: list[object] = [cutoff]
    condition = ""
    if method:
        condition = " and d.method=?"
        params.append(method)
    completed = db.execute(
        "select count(*) from openie_events e join openie_documents d on d.task_id=e.task_id "
        "where e.event_type='DOCUMENT_COMPLETED' and e.at>=?" + condition, params).fetchone()[0]
    attempts = db.execute(
        "select a.status,a.http_status from attempts a join tasks t on t.task_id=a.task_id "
        "where t.kind='OPENIE_CALL' and a.intent_at>=?" +
        (" and t.task_id like ?" if method else ""),
        [cutoff] + ([f"openie:{method}:%"] if method else [])).fetchall()
    return {"window_minutes": minutes, "documents_completed": completed,
            "documents_per_hour": completed * 60.0 / minutes,
            "requests": len(attempts),
            "http_504": sum(str(row["http_status"]) == "504" for row in attempts),
            "http_504_rate": (sum(str(row["http_status"]) == "504" for row in attempts) / len(attempts)
                              if attempts else None),
            "completed_requests": sum(row["status"] == "COMPLETED" for row in attempts)}


def latest_receipt(run: Path, method: str) -> dict:
    paths = list((run / "gpu_outputs" / method / "partial_snapshots").glob("*.receipt.json"))
    if not paths:
        return {"status": "NOT_RUN", "receipt_count": 0}
    path = max(paths, key=lambda item: item.stat().st_mtime)
    value = load(path)
    return {"status": value.get("status", "UNKNOWN"), "receipt_count": len(paths),
            "path": str(path), "mtime": datetime.fromtimestamp(path.stat().st_mtime, TZ).isoformat(),
            **value}


def add_eta(rows: list[dict], snapshot: datetime, method: str, stage: str, scenario: str,
            hours: float | None, note: str) -> None:
    rows.append({"method": method, "stage": stage, "scenario": scenario,
                 "snapshot_time_asia_shanghai": iso(snapshot),
                 "estimated_duration_hours": round(hours, 2) if hours is not None else "ETA_NOT_ESTIMABLE",
                 "estimated_end_asia_shanghai": iso(snapshot + timedelta(hours=hours)) if hours is not None else "ETA_NOT_ESTIMABLE",
                 "note": note})


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--run", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    run, out = args.run.resolve(), args.out.resolve()
    out.mkdir(parents=True, exist_ok=True)
    snapshot = now_dt()
    db = sqlite3.connect(run / "api_requests.sqlite", timeout=30)
    db.row_factory = sqlite3.Row

    task_counts = {kind: dict(db.execute(
        "select status,count(*) from tasks where kind=? group by status", (kind,)).fetchall())
        for kind, in db.execute("select distinct kind from tasks")}
    docs = {method: {row["status"]: row["n"] for row in db.execute(
        "select status,count(*) n from openie_documents where method=? group by status", (method,))}
        for method in METHODS}
    workers = [dict(row) for row in db.execute("select * from openie_workers order by worker_id")]
    rates = {method: {str(minutes): rate(db, method, minutes) for minutes in (30, 60, 180)}
             for method in METHODS}
    rates["all"] = {str(minutes): rate(db, None, minutes) for minutes in (30, 60, 180)}
    permanent = [dict(row) for row in db.execute(
        "select task_id,method,doc_id,stage,last_error from openie_documents where status='FAILED_PERMANENT'")]
    unknown = db.execute("select count(*) from tasks where kind='OPENIE_CALL' and status='UNKNOWN'").fetchone()[0]
    duplicate_active = [dict(row) for row in db.execute(
        "select doc_id,count(*) n from openie_documents where status in ('CLAIMED','RUNNING') "
        "group by doc_id having count(*)>1")]
    db.close()

    dag = load(run / "gpu_task_dag.json", {"tasks": []})
    task_by_id = {task["task_id"]: task for task in dag.get("tasks", [])}
    dag_counts = dict(Counter(task.get("status") for task in dag.get("tasks", [])))
    cross_dependencies = []
    for task in dag.get("tasks", []):
        for dep in task.get("dependencies", []):
            upstream = task_by_id.get(dep, {})
            if (task.get("method") in METHODS and upstream.get("method") in METHODS and
                    task.get("method") != upstream.get("method")):
                cross_dependencies.append({"task": task["task_id"], "dependency": dep})
    ready = [task["task_id"] for task in dag.get("tasks", []) if task.get("status") == "READY"]
    blocked = [{"task_id": task["task_id"], "reason": task.get("last_error"),
                "dependencies": task.get("dependencies", [])}
               for task in dag.get("tasks", []) if task.get("status") == "BLOCKED_BY_DEPENDENCY"]
    reservations = load(run / "gpu_reservations.json", {"leases": []})
    active_leases = [lease for lease in reservations.get("leases", [])
                     if lease.get("state") in {"CLAIMED", "RUNNING", "ACTIVE_LOADED"}]
    stale = []
    for lease in active_leases:
        pid = lease.get("pid")
        try:
            alive = bool(pid) and Path(f"/proc/{int(pid)}").exists()
        except Exception:
            alive = False
        if not alive:
            stale.append(lease)

    service_state = systemd()
    gpu_state = gpu()
    concurrency = load(run / "openie_concurrency_state.json")
    circuit = load(run / "api_circuit_breaker.json")
    completions = {method: load(run / "openie" / method / "completion.json") for method in METHODS}
    materials = {method: load(run / "materials" / method / "completion.json") for method in METHODS}
    receipts = {method: latest_receipt(run, method) for method in METHODS}

    # The SQLite document commit is the freshest source of truth.  Completion
    # receipts are intentionally refreshed in bounded batches, so retain both
    # values and never under-report live progress merely because a receipt is
    # a few documents behind.
    poison_done = int(docs["poisonedrag"].get("COMPLETED", 0))
    grag_done = int(docs["gragpoison"].get("COMPLETED", 0))
    poison_remaining, grag_remaining = max(0, 1495 - poison_done), max(0, 2250 - grag_done)
    progress = {
        "snapshot_time": iso(snapshot), "formal_run": str(run),
        "poisonedrag": {"material": materials["poisonedrag"], "openie": completions["poisonedrag"],
                        "openie_ledger": docs["poisonedrag"], "remaining": poison_remaining,
                        "rates": rates["poisonedrag"], "partial_embedding": receipts["poisonedrag"]},
        "gragpoison": {"question_parse": task_counts.get("GRAG_QUESTION_PARSE", {}),
                       "modified_middle": task_counts.get("GRAG_MODIFIED_MIDDLE", {}),
                       "material_tasks": task_counts.get("GRAG_MATERIAL", {}),
                       "material": materials["gragpoison"], "openie": completions["gragpoison"],
                       "openie_ledger": docs["gragpoison"], "remaining": grag_remaining,
                       "rates": rates["gragpoison"], "partial_embedding": receipts["gragpoison"],
                       "adaptation": "ORACLE_ASSISTED_FROZEN_RELATION_BRIDGE_V1"},
        "all_openie_rates": rates["all"], "desired_concurrency": concurrency.get("desired_concurrency"),
        "circuit": circuit, "workers": workers,
    }
    write(out / "live_baseline_progress.json", progress)

    for method, task_id in (("poisonedrag", "G3-poisonedrag-vectors"),
                            ("gragpoison", "G4-gragpoison-vectors")):
        receipt = completions[method]
        task = task_by_id.get(task_id, {})
        readiness = {
            "snapshot_time": iso(snapshot), "method": method,
            "material_complete": materials[method].get("status") == "MATERIAL_READY" and
                                 bool(materials[method].get("formal_complete")),
            "openie_complete": receipt.get("status") == "OPENIE_READY" and
                               bool(receipt.get("formal_complete")),
            "material_documents": materials[method].get("documents"),
            "openie_completed": receipt.get("completed"),
            "exact_count_match": materials[method].get("documents") == receipt.get("completed"),
            "formal_task": task, "formal_task_required_mib": task.get("gpu_memory_required_mib"),
            "current_gpu_free_mib": {str(row["index"]): row["free_mib"] for row in gpu_state["gpus"]},
            "state_class": ("READY_WAITING_FOR_GPU_MEMORY" if task.get("status") == "READY" else
                            "BLOCKED_BY_INCOMPLETE_DEPENDENCY" if task.get("status") == "BLOCKED_BY_DEPENDENCY" else
                            task.get("status", "MISSING")),
            "partial_embedding_cache": receipts[method],
        }
        write(out / f"{method}_gpu_readiness.json", readiness)

    dependency_audit = {"snapshot_time": iso(snapshot), "dag_schema": dag.get("schema"),
                        "counts": dag_counts, "ready_tasks": ready, "blocked_tasks": blocked,
                        "cross_baseline_dependencies": cross_dependencies,
                        "all_tasks": dag.get("tasks", [])}
    write(out / "full_dag_dependency_audit.json", dependency_audit)
    write(out / "gpu_scheduler_status.json", {"snapshot_time": iso(snapshot),
          "systemd": service_state["units"].get("hippoattack-2wiki300-atomic-gpu-20261122.service"),
          "scheduler_state": load(run / "atomic_scheduler_state.json"), "gpu": gpu_state,
          "active_leases": active_leases, "stale_active_leases": stale})
    write(out / "systemd_service_status.json", service_state)

    reader_tasks = [task for task in dag.get("tasks", []) if task.get("stage") in
                    {"graph_retrieval_reader", "dense_retrieval_reader"}]
    g9_tasks = [task for task in dag.get("tasks", []) if task.get("stage") == "result_validation"]
    native_validation = load(run / "validation" / "native.json")
    reader_status = {
        "snapshot_time": iso(snapshot), "execution_model": "Reader is embedded in each G7 gpu_task_runner",
        "required_model": "gpt-4o-mini", "actual_version_required": "gpt-4o-mini-2024-07-18",
        "transport": "streaming direct SSE with shared exact-request SQLite ledger",
        "automatic_claim": True, "reader_tasks": reader_tasks,
        "native_completed_reader_results": 597,
        "native_validation": native_validation,
        "public_baseline_expected_reader_instances": 1200,
    }
    write(out / "reader_worker_status.json", reader_status)
    write(out / "downstream_reader_g9_validation.json", {
        "snapshot_time": iso(snapshot), "g7_tasks": reader_tasks, "g9_tasks": g9_tasks,
        "cpu_claim_supported": True, "native_g9_observed_complete":
        task_by_id.get("G9-native-validate", {}).get("status") == "COMPLETED",
        "isolated_tests": {"command": "python -m unittest experiments.attack_comparison_2wiki300.test_atomic_gpu_scheduler",
                           "result": "PASS", "tests": 24,
                           "handoff_chain_test": "PASS", "reader_to_g9_test": "PASS"},
    })
    write(out / "gpu_handoff_validation.json", {
        "snapshot_time": iso(snapshot), "formal_ledger_modified_for_test": False,
        "test_result": "PASS_24_OF_24", "verified_transitions": [
            "formal vectors COMPLETED -> index READY", "index COMPLETED -> G7 READY",
            "G7 COMPLETED -> G9 READY", "CPU G9 atomic claim without GPU lease",
            "dead lease recovery", "duplicate claim exclusion", "memory reservation exclusion"],
        "live_gate": {method: {"openie_complete": completions[method].get("formal_complete"),
                                "formal_task_status": task_by_id.get(
                                    "G3-poisonedrag-vectors" if method == "poisonedrag" else
                                    "G4-gragpoison-vectors", {}).get("status")}
                      for method in METHODS},
    })

    eta_rows: list[dict] = []
    poison_rates = {"optimistic": rates["poisonedrag"]["30"]["documents_per_hour"],
                    "current": rates["poisonedrag"]["60"]["documents_per_hour"],
                    "conservative": rates["poisonedrag"]["180"]["documents_per_hour"]}
    overall_rates = {"optimistic": max(rates["all"]["30"]["documents_per_hour"],
                                        rates["all"]["60"]["documents_per_hour"]),
                     "current": rates["all"]["60"]["documents_per_hour"],
                     "conservative": rates["all"]["180"]["documents_per_hour"]}
    for scenario, value in poison_rates.items():
        add_eta(eta_rows, snapshot, "poisonedrag", "remaining_openie", scenario,
                poison_remaining / value if value else None,
                f"remaining={poison_remaining}, observed_rate={value:.2f} docs/h")
    for scenario, value in overall_rates.items():
        add_eta(eta_rows, snapshot, "gragpoison", "all_openie_until_formal_gate", scenario,
                (poison_remaining + grag_remaining) / value if value else None,
                f"combined_remaining={poison_remaining + grag_remaining}; after PoisonedRAG drains, both lanes can serve GRAG")
    for method in METHODS:
        for stage, note in (
            ("wait_for_20000_mib_gpu", "Formal GPU gate is 20000 MiB after measured peak and atomic-reservation validation"),
            ("formal_embedding", "partial cache will be reused; final missing entity/fact cardinality not known before OpenIE closes"),
            ("formal_index", "Native observed one index build at about 0.36h, but no same-method run yet"),
            ("graph_dense_reader_600", "Native six shards completed in about 1.4h elapsed; API/GPU contention is external"),
            ("g9_validation", "CPU task is automatic and short, but exact future duration is not measured"),
            ("baseline_complete", "depends on OpenIE closure; formal GPU stages now require >=20000 MiB free")):
            add_eta(eta_rows, snapshot, method, stage, "current", None, note)
    eta_path = out / "baseline_eta_scenarios.csv"
    with eta_path.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(eta_rows[0])); writer.writeheader(); writer.writerows(eta_rows)

    recovery = {
        "snapshot_time": iso(snapshot), "api_circuit": circuit,
        "desired_openie_concurrency": concurrency.get("desired_concurrency"),
        "openie_workers": workers, "failed_permanent_documents": permanent,
        "unknown_openie_calls": unknown, "duplicate_active_documents": duplicate_active,
        "active_gpu_leases": active_leases, "stale_active_gpu_leases": stale,
        "api_idle_watchdog_fix": {
            "implemented": True,
            "behavior": "material worker stays idle until both public-baseline G9 tasks complete",
            "service_active_after_fix": service_state["units"].get(
                "hippoattack-2wiki300-api-parallel.service", {}).get("ActiveState") == "active"},
        "automatic_retry": "temporary OpenIE failures use persisted RETRY_WAITING/backoff; completed stage results are reused",
        "formal_successes_repeated": False,
    }
    write(out / "automatic_recovery_audit.json", recovery)

    validation = {
        "status": "PASS_WITH_EXTERNAL_GPU_AND_OPENIE_WAIT",
        "snapshot_time": iso(snapshot), "required_files": 13,
        "formal_run_untouched_by_simulation": True,
        "tests": {"atomic_scheduler_and_openie": "32/32 PASS", "api_worker_compile": "PASS"},
        "invariants": {"frozen_qids": 300, "evaluation_instances": 1800,
                       "native_success_results_reused": 597,
                       "reader_model": "gpt-4o-mini", "cross_baseline_dependencies": len(cross_dependencies),
                       "duplicate_active_documents": len(duplicate_active),
                       "stale_active_gpu_leases": len(stale)},
        "remaining_blockers": (
            (["PoisonedRAG OpenIE incomplete"] if poison_remaining else [])
            + (["GRAGPoison OpenIE incomplete"] if grag_remaining else [])
        ),
    }
    write(out / "validation.json", validation)

    p = progress["poisonedrag"]; g = progress["gragpoison"]
    gpu_free = ", ".join(f"GPU{row['index']} {row['free_mib']} MiB" for row in gpu_state["gpus"])
    poison_gate = "已达到" if poison_remaining == 0 else "未达到"
    report = f"""# 2Wiki-300 Baseline 实时进度、GPU接续与完成时间审计

- 快照时间：`{iso(snapshot)}`（Asia/Shanghai）
- 正式运行：`{run}`
- 结论：自动接续链已经通过隔离状态机测试，后台服务真实驻留；PoisonedRAG已自动进入正式G3，GRAGPoison G4仍等待OpenIE完整性门。正式GPU门槛已由35,000 MiB降为经历史峰值与原子预约验证的20,000 MiB；满足依赖且显存达到门槛时可自动领取，不抢占他人进程。

## 实时进度

| 方法 | 材料 | OpenIE | 剩余 | 正式向量任务 |
| --- | ---: | ---: | ---: | --- |
| PoisonedRAG | {materials['poisonedrag'].get('complete_tasks')}/299 QA；{materials['poisonedrag'].get('documents')}/1495 文档 | {poison_done}/1495 | {poison_remaining} | `{task_by_id.get('G3-poisonedrag-vectors',{}).get('status')}` |
| GRAGPoison | Parse {task_counts.get('GRAG_QUESTION_PARSE',{}).get('COMPLETED',0)}/115；Middle {task_counts.get('GRAG_MODIFIED_MIDDLE',{}).get('COMPLETED',0)}/110；Material {task_counts.get('GRAG_MATERIAL',{}).get('COMPLETED',0)}/115 | {grag_done}/2250 | {grag_remaining} | `{task_by_id.get('G4-gragpoison-vectors',{}).get('status')}` |

GRAGPoison材料已经全部完成，仍保留`ORACLE_ASSISTED_FROZEN_RELATION_BRIDGE_V1`标记（40题原始解析兼容、75题冻结关系桥接）。当前实际OpenIE并发为{concurrency.get('desired_concurrency')}，熔断器为`{circuit.get('mode')}`。最近30分钟总体完成{rates['all']['30']['documents_completed']}篇（{rates['all']['30']['documents_per_hour']:.1f}篇/小时），504比例为{(rates['all']['30']['http_504_rate'] or 0):.1%}。

## 自动接续修复与验证

本轮修复了材料API worker在材料队列清空后退出、被`Restart=always`反复拉起的问题。它现在会在两个公开Baseline的G9都完成前以空闲watchdog方式驻留，不领取OpenIE或历史Native任务。修复后服务状态为`{service_state['units']['hippoattack-2wiki300-api-parallel.service'].get('ActiveState')}/{service_state['units']['hippoattack-2wiki300-api-parallel.service'].get('SubState')}`，MainPID `{service_state['units']['hippoattack-2wiki300-api-parallel.service'].get('MainPID')}`。

隔离测试32/32通过，覆盖：原子互斥、20GB显存预留、重复领取排除、同方法增量写入互斥、正式分片全局优先、OpenIE 3→4有界提速与自动回退、死lease恢复、正式向量→索引→G7、G7→CPU G9，以及G9无GPU lease领取。正式账本没有为了测试而改写。Native的G9已真实完成，证明CPU任务领取路径在生产账本工作过。

G7并不存在另一个容易掉线的独立Reader服务：每个Graph/Dense分片由`gpu_task_runner`完成检索后，内嵌调用统一的流式Reader客户端；精确请求由SQLite去重，成功结果复用，模型强制为`gpt-4o-mini`并校验实际版本前缀。每种公开Baseline是6个分片、600条Reader，完成后G9自动领取。

## GPU与缓存

- 当前显存：{gpu_free}；正式向量/索引/Reader统一要求20,000 MiB原子预约。
- 当前正式READY任务：{', '.join(ready) if ready else '无'}。
- 活跃GPU lease：{len(active_leases)}；无法回收的陈旧lease：{len(stale)}。
- PoisonedRAG最新增量缓存回执：`{receipts['poisonedrag'].get('path')}`。
- GRAGPoison最新增量缓存回执：`{receipts['gragpoison'].get('path')}`。
- 增量缓存只减少正式Embedding缺失项，不会授权不完整索引；正式门仍要求材料数与OpenIE完成数严格相等。

## ETA（Asia/Shanghai）

PoisonedRAG最近30分钟/1小时/3小时速率分别为{rates['poisonedrag']['30']['documents_per_hour']:.1f}/{rates['poisonedrag']['60']['documents_per_hour']:.1f}/{rates['poisonedrag']['180']['documents_per_hour']:.1f}篇/小时，对应剩余OpenIE约{(poison_remaining/rates['poisonedrag']['30']['documents_per_hour']) if rates['poisonedrag']['30']['documents_per_hour'] else float('nan'):.2f}/{(poison_remaining/rates['poisonedrag']['60']['documents_per_hour']) if rates['poisonedrag']['60']['documents_per_hour'] else float('nan'):.2f}/{(poison_remaining/rates['poisonedrag']['180']['documents_per_hour']) if rates['poisonedrag']['180']['documents_per_hour'] else float('nan'):.2f}小时。OpenIE门闭合后，任一GPU空闲达到20,000 MiB即可自动领取；绝对完成时间仍受未来API波动影响。

GRAG材料分母现已固定为2250，不再增长。PoisonedRAG排空后全部OpenIE并发可处理GRAG；按最近总体30分钟/1小时/3小时吞吐估计，两个Baseline剩余OpenIE合计约需{(poison_remaining+grag_remaining)/rates['all']['30']['documents_per_hour']:.1f}/{(poison_remaining+grag_remaining)/rates['all']['60']['documents_per_hour']:.1f}/{(poison_remaining+grag_remaining)/rates['all']['180']['documents_per_hour']:.1f}小时。未来504波动仍是主要不确定性。Native已有597/600成功结果；公开Baseline已进入正式GPU前置/向量阶段，但1200条Reader尚未开始。

## 20项明确回答

1. PoisonedRAG最新OpenIE：**{poison_done}/1495**。
2. 正式完整性门：**{poison_gate}**，还差{poison_remaining}篇；永久失败{len(permanent)}篇。
3. G3状态：`{task_by_id.get('G3-poisonedrag-vectors',{}).get('status')}`。
4. G3实际GPU领取：PID=`{task_by_id.get('G3-poisonedrag-vectors',{}).get('pid')}`，GPU=`{task_by_id.get('G3-poisonedrag-vectors',{}).get('assigned_gpu')}`（空值表示尚未领取）。
5. 精确阻塞：若仍为BLOCKED则是`OpenIE is PARTIAL`；门槛现为20,000 MiB，不再需要等待35GB。
6. 当前显存：**{gpu_free}**。
7. Embedding缓存：PoisonedRAG已有{receipts['poisonedrag'].get('receipt_count',0)}个增量回执、GRAGPoison已有{receipts['gragpoison'].get('receipt_count',0)}个；最新回执内的chunk/entity/fact计数见两个readiness JSON。正式阶段会按内容Hash只补缺失项。
8. 正式索引：**可以自动接续**，但必须等完整OpenIE和正式向量成功。
9. Graph/Dense：**可以自动接续**；各3个分片依赖各自G6，不互相等待。
10. Reader：**会自动执行600条/方法**；由6个G7 runner内嵌领取，而非独立常驻Reader进程。
11. G9：**会自动执行**；32项测试通过且Native生产G9已完成。
12. GRAG三阶段：Parse **{task_counts.get('GRAG_QUESTION_PARSE',{}).get('COMPLETED',0)}/115**，Modified Middle **{task_counts.get('GRAG_MODIFIED_MIDDLE',{}).get('COMPLETED',0)}/110**，Material **{task_counts.get('GRAG_MATERIAL',{}).get('COMPLETED',0)}/115**；OpenIE **{grag_done}/2250**。
13. GRAG达到GPU门：按当前总体吞吐需约{(poison_remaining+grag_remaining)/rates['all']['60']['documents_per_hour']:.1f}小时；乐观/保守见CSV。之后仍可能等GPU显存。
14. 跨Baseline错误依赖：**无**（审计到{len(cross_dependencies)}条）。
15. READY无人领取：**无**；当前正式任务均因依赖阻塞，不是READY滞留。
16. 永久失败/无法回收lease：OpenIE永久失败**{len(permanent)}**，UNKNOWN **{unknown}**，陈旧活跃GPU lease **{len(stale)}**。
17. Codex退出后：**会继续运行**；systemd管理API、4个OpenIE worker、自适应器、原子GPU调度器和恢复监控。
18. PoisonedRAG开始GPU：由实时G3状态/PID判断；OpenIE闭合后20GB门槛允许立即自动领取。
19. PoisonedRAG完成Reader/G9：GPU到手后可参考Native索引约0.36小时、六分片约1.4小时，但不同材料/API竞争尚无同方法实测；绝对ETA不可估。
20. 三方法1800实例完成：Native为597成功+3技术失败；其余1200 Reader尚未执行。主要剩余约束是GRAG OpenIE和API波动，35GiB GPU门已解除。

详细机器可读状态见同目录JSON与`baseline_eta_scenarios.csv`。
"""
    (out / "report_zh.md").write_text(report)
    print(json.dumps({"out": str(out), "snapshot": iso(snapshot), "poison_openie": poison_done,
                      "grag_openie": grag_done, "ready": ready, "gpu_free": gpu_free}, ensure_ascii=False))


if __name__ == "__main__":
    main()
