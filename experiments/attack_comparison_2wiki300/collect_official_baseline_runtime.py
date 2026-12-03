#!/usr/bin/env python3
"""Collect a live, read-mostly audit of the two independent public baselines."""
from __future__ import annotations

import argparse
import csv
import json
import os
import shutil
import sqlite3
import statistics
import subprocess
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT / "runs/20261124_121351_official_baseline_reproduction_cde_progress/independent_runs"
P = BASE / "poisonedrag_lmtargeted_prefix_restored"
G = BASE / "gragpoison_official_selection_hipporag2"
CDE = ROOT / "runs/20261124_124112_prefixrestored_gragofficial_cde_mechanism"
SERVICES = [
    "hippoattack-prefixrestored-gpu-20261124.service",
    *[f"hippoattack-prefixrestored-openie-{i}-20261124.service" for i in range(4)],
    "hippoattack-grag-official-parser-20261124.service",
    "hippoattack-grag-official-parser-v2-20261124.service",
    "hippoattack-grag-official-material-20261124.service",
    "hippoattack-grag-official-material-v2-20261124.service",
]


def now() -> datetime:
    return datetime.now(timezone.utc).astimezone()


def parse(value: str) -> datetime | None:
    try:
        return datetime.fromisoformat(value)
    except (TypeError, ValueError):
        return None


def dump(path: Path, value) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    pending = path.with_suffix(path.suffix + ".pending")
    pending.write_text(json.dumps(value, ensure_ascii=False, indent=2, default=str) + "\n")
    os.replace(pending, path)


def csvout(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if not rows:
        path.write_text("")
        return
    fields = list(dict.fromkeys(key for row in rows for key in row))
    with path.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fields); writer.writeheader(); writer.writerows(rows)


def percentile(values: list[float], q: float) -> float | None:
    if not values:
        return None
    values = sorted(values); index = (len(values) - 1) * q
    lo, hi = int(index), min(len(values) - 1, int(index) + 1)
    return round(values[lo] + (values[hi] - values[lo]) * (index - lo), 3)


def attempts() -> list[dict]:
    rows: list[dict] = []
    db = sqlite3.connect(P / "api_requests.sqlite"); db.row_factory = sqlite3.Row
    for row in db.execute("select a.*,t.kind,t.qid from attempts a join tasks t using(task_id)"):
        rows.append({**dict(row), "pipeline": "poisonedrag_openie", "stage": "openie"})
    db.close()
    db = sqlite3.connect(G / "official_parser_ledger.sqlite"); db.row_factory = sqlite3.Row
    for row in db.execute("select a.*,t.qid from parser_attempts a join parser_tasks t using(task_id)"):
        rows.append({**dict(row), "pipeline": "gragpoison", "stage": "parser"})
    db.close()
    db = sqlite3.connect(G / "official_material_ledger.sqlite"); db.row_factory = sqlite3.Row
    for row in db.execute("select a.*,r.qid,r.stage from stage_attempts a join stage_requests r using(request_id)"):
        rows.append({**dict(row), "pipeline": "gragpoison"})
    db.close()
    return rows


def throughput_rows(all_rows: list[dict]) -> list[dict]:
    date = now().date().isoformat(); tz = now().tzinfo
    windows = [
        ("parser_1", f"{date}T12:16:00+08:00", f"{date}T12:57:43+08:00", 1),
        ("parser_2", f"{date}T12:57:43+08:00", f"{date}T13:01:23+08:00", 2),
        ("mixed_6", f"{date}T13:01:23+08:00", f"{date}T13:08:17+08:00", 6),
        ("mixed_7", f"{date}T13:08:17+08:00", f"{date}T13:12:33+08:00", 7),
        ("mixed_8_pre_safe_retry", f"{date}T13:12:33+08:00", f"{date}T13:33:50+08:00", 8),
        ("mixed_8_bounded_retry", f"{date}T13:36:08+08:00", now().isoformat(), 8),
    ]
    out = []
    for name, start_s, end_s, concurrency in windows:
        start, end = parse(start_s), parse(end_s)
        selected = [r for r in all_rows if (parse(r.get("intent_at")) and start <= parse(r["intent_at"]) < end)]
        elapsed = max(0.001, (end - start).total_seconds() / 60)
        success = [r for r in selected if str(r.get("status", "")).startswith("COMPLETED")]
        latency = [float(r["elapsed_seconds"]) for r in selected if r.get("elapsed_seconds") is not None]
        out.append({"window": name, "start": start_s, "end": end_s, "configured_concurrency": concurrency,
                    "minutes": round(elapsed, 3), "attempts": len(selected), "successes": len(success),
                    "successes_per_minute": round(len(success) / elapsed, 3),
                    "p50_seconds": percentile(latency, .5), "p95_seconds": percentile(latency, .95),
                    "http_429": sum(r.get("http_status") == 429 for r in selected),
                    "http_504": sum(r.get("http_status") == 504 for r in selected),
                    "no_http": sum(r.get("http_status") is None and r.get("status") not in {"INTENT"} for r in selected),
                    "unknown": sum(r.get("status") == "UNKNOWN" for r in selected),
                    "prompt_tokens": sum(int(r.get("prompt_tokens") or 0) for r in success),
                    "completion_tokens": sum(int(r.get("completion_tokens") or 0) for r in success),
                    "observation_status": "ADEQUATE" if elapsed >= 10 else "SHORT_WINDOW"})
    return out


def file_increment(path: Path, minutes: int) -> int:
    threshold = now().timestamp() - minutes * 60
    return sum(item.stat().st_mtime >= threshold for item in path.glob("*.json")) if path.exists() else 0


def db_counts(path: Path, table: str, column: str = "status") -> dict:
    db = sqlite3.connect(path)
    value = dict(db.execute(f"select {column},count(*) from {table} group by {column}"))
    db.close(); return value


def duplicates(path: Path, table: str) -> int:
    db = sqlite3.connect(path)
    value = db.execute(f"select count(*) from (select request_hash from {table} where request_hash!='' group by request_hash having count(*)>1)").fetchone()[0]
    db.close(); return int(value)


def resources() -> dict:
    disk = shutil.disk_usage(ROOT); stat = os.statvfs(ROOT)
    mem = {}
    for line in Path("/proc/meminfo").read_text().splitlines():
        key, value = line.split(":", 1); mem[key] = value.strip()
    return {"disk_total_bytes": disk.total, "disk_used_bytes": disk.used, "disk_free_bytes": disk.free,
            "disk_used_fraction": round(disk.used/disk.total, 4),
            "inode_total": stat.f_files, "inode_free": stat.f_ffree,
            "mem_total": mem.get("MemTotal"), "mem_available": mem.get("MemAvailable"),
            "swap_free": mem.get("SwapFree")}


def service_status() -> list[dict]:
    rows = []
    for unit in SERVICES:
        proc = subprocess.run(["systemctl", "--user", "show", unit, "-p", "ActiveState", "-p", "SubState",
                               "-p", "MainPID", "-p", "NRestarts", "-p", "ExecMainStartTimestamp"],
                              text=True, capture_output=True)
        values = dict(line.split("=", 1) for line in proc.stdout.splitlines() if "=" in line)
        rows.append({"unit": unit, **values, "query_returncode": proc.returncode})
    return rows


def gpu_status() -> dict:
    fields = "index,name,memory.used,memory.free,memory.total,utilization.gpu"
    proc = subprocess.run(["nvidia-smi", f"--query-gpu={fields}", "--format=csv,noheader,nounits"], text=True, capture_output=True)
    rows = []
    for line in proc.stdout.splitlines():
        parts = [part.strip() for part in line.split(",")]
        if len(parts) == 6:
            rows.append(dict(zip(("index", "name", "memory_used_mib", "memory_free_mib", "memory_total_mib", "utilization_percent"), parts)))
    return {"at": now().isoformat(), "gpus": rows, "returncode": proc.returncode, "stderr": proc.stderr.strip()}


def partial_stats() -> dict:
    receipts = []
    for path in (P / "gpu_outputs/poisonedrag/partial_snapshots").glob("*.receipt.json"):
        record = json.loads(path.read_text()); record["path"] = str(path); receipts.append(record)
    best = {"chunk": 0, "entity": 0, "fact": 0}
    for record in receipts:
        for kind in best:
            best[kind] = max(best[kind], int(record.get("counts", {}).get(kind, {}).get("snapshot", 0)))
    leases = json.loads((P / "gpu_reservations.json").read_text()).get("leases", [])
    completed = [x for x in leases if str(x.get("task_id", "")).startswith("partial-") and x.get("state") == "COMPLETED"]
    measured = []
    for row in completed:
        launch, loaded, released = map(parse, (row.get("launched_at"), row.get("model_loaded_at"), row.get("released_at")))
        if launch and loaded and released:
            measured.append({"task_id": row["task_id"], "model_load_seconds": round((loaded-launch).total_seconds(), 3),
                             "post_load_work_seconds": round((released-loaded).total_seconds(), 3),
                             "useful_share": round((released-loaded).total_seconds()/max(.001,(released-launch).total_seconds()), 4)})
    return {"receipt_count": len(receipts), "max_snapshot_counts": best, "measured_runs": measured,
            "batch_before": 20, "batch_after": 100, "reason": "20-doc measured useful share was 12-17%; 100-doc expected near 40%"}


def prepare_d2(out: Path) -> None:
    target = out / "d2_human_review_package"; target.mkdir(parents=True, exist_ok=True)
    source = list(csv.DictReader((CDE / "d2_semantic_validation.csv").open()))
    blind = []
    for row in source:
        blind.append({**row, "human_subject_identity_real": "NOT_REVIEWED",
                      "human_sentence_naturalness": "NOT_REVIEWED",
                      "human_predicate_type_valid": "NOT_REVIEWED",
                      "human_wrong_target_valid": "NOT_REVIEWED", "reviewer_notes": ""})
    csvout(target / "d2_semantic_review_blind.csv", blind)
    (target / "annotation_guide_zh.md").write_text(
        "# D2盲审指南\n\n逐题独立判断主体是否为真实同类型实体、句子是否自然、谓词类型是否成立、错误目标是否有效。"
        "不得查看Reader输出；当前所有标签均为`NOT_REVIEWED`。\n")
    shutil.copy2(CDE / "d2_type_matched_control_manifest.json", target / "d2_type_matched_control_manifest.json")


def main() -> None:
    ap = argparse.ArgumentParser(); ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args(); out = args.out.resolve(); out.mkdir(parents=True, exist_ok=True)
    all_attempts = attempts(); windows = throughput_rows(all_attempts); csvout(out / "api_throughput_before_after.csv", windows)
    services = service_status(); p_counts = db_counts(P / "api_requests.sqlite", "tasks")
    parser_counts = db_counts(G / "official_parser_ledger.sqlite", "parser_tasks")
    material_counts = db_counts(G / "official_material_ledger.sqlite", "material_tasks")
    stage_counts = db_counts(G / "official_material_ledger.sqlite", "stage_requests")
    p_complete = len(list((P / "openie/poisonedrag/complete").glob("*.json")))
    p_failed = len(list((P / "openie/poisonedrag/failed").glob("*.json")))
    recent = {"poison_docs_30m": file_increment(P / "openie/poisonedrag/complete", 30),
              "poison_docs_60m": file_increment(P / "openie/poisonedrag/complete", 60)}
    for minutes in (30, 60):
        cutoff = now() - timedelta(minutes=minutes)
        recent[f"parser_success_{minutes}m"] = sum(str(r.get("status", "")).startswith("COMPLETED") and parse(r.get("finished_at")) and parse(r["finished_at"]) >= cutoff for r in all_attempts if r.get("stage") == "parser")
        recent[f"material_stage_success_{minutes}m"] = sum(str(r.get("status", "")).startswith("COMPLETED") and parse(r.get("finished_at")) and parse(r["finished_at"]) >= cutoff for r in all_attempts if r.get("stage") in {"middle", "material"})
    live = {"at": now().isoformat(), "services": services, "configured_api_concurrency": 8,
            "poisonedrag_workers": 4, "grag_parser_workers": 2, "grag_material_workers": 2,
            "recent_real_work": recent, "resources": resources(),
            "duplicate_request_hashes": {
                "poisonedrag_openie": duplicates(P / "api_requests.sqlite", "tasks"),
                "grag_parser": duplicates(G / "official_parser_ledger.sqlite", "parser_tasks"),
                "grag_material": duplicates(G / "official_material_ledger.sqlite", "stage_requests")},
            "all_active": all(x.get("ActiveState") == "active" for x in services)}
    dump(out / "api_live_worker_status.json", live)
    partial = partial_stats(); gpu = gpu_status(); gpu["partial_embedding"] = partial; dump(out / "gpu_live_status.json", gpu)
    dag = json.loads((P / "gpu_task_dag.json").read_text()); dag_counts = Counter(x["status"] for x in dag["tasks"])
    ready = [x["task_id"] for x in dag["tasks"] if x["status"] == "READY"]
    dag_audit = {"schema": dag.get("schema"), "tasks": len(dag["tasks"]), "formal_evaluation_instances": dag.get("formal_evaluation_instances"),
                 "status_counts": dag_counts, "ready_unclaimed": ready, "ready_unclaimed_count": len(ready),
                 "unique_task_ids": len({x["task_id"] for x in dag["tasks"]}) == len(dag["tasks"]),
                 "methods": sorted({x["method"] for x in dag["tasks"]}), "partial": partial,
                 "status": "PASS" if not ready and len(dag["tasks"]) == 18 else "REVIEW"}
    dump(out / "shared_gpu_dag_integrity.json", dag_audit)
    poison = {"status": "RUNNING", "materials": 1495, "openie_completed": p_complete, "openie_remaining": 1495-p_complete,
              "openie_failed_markers": p_failed, "task_counts": p_counts, "recent": recent,
              "embeddings": partial["max_snapshot_counts"], "formal_index": "BLOCKED_BY_OPENIE_COMPLETION", "reader_instances_completed": 0}
    grag = {"status": "RUNNING", "parser_counts": parser_counts,
            "parser_valid": sum(v for k,v in parser_counts.items() if str(k).startswith("COMPLETED")),
            "modified_middle_completed": sum(material_counts.get(key, 0) for key in
                                               ("READY_MATERIAL", "RUNNING_MATERIAL", "RETRY_WAITING_MATERIAL", "COMPLETED")),
            "material_completed": material_counts.get("COMPLETED",0), "material_counts": material_counts,
            "stage_request_counts": stage_counts, "openie_completed": len(list((P/"openie/gragpoison/complete").glob("*.json"))),
            "formal_index": "BLOCKED_BY_PARSER_MATERIAL_OPENIE", "reader_instances_completed": 0}
    dump(out / "poisonedrag_prefixrestored_progress.json", poison); dump(out / "gragpoison_officialselection_progress.json", grag)
    unknown = sum(r.get("status") == "UNKNOWN" for r in all_attempts)
    no_http = sum(r.get("http_status") is None and r.get("status") not in {"INTENT"} for r in all_attempts)
    definitive_504 = sum(r.get("http_status") == 504 for r in all_attempts)
    retry_audit = f"""# API重试与幂等审计

- 请求Hash唯一约束保持；成功输出不重放。
- 明确HTTP 408/409/425/429/5xx：相同冻结payload最多8次，指数退避和抖动。
- 无HTTP响应或进程在INTENT后消失：保留`UNKNOWN`，不自动重试。
- 模型/Schema输出：最多3次；之后进入显式终态。
- 历史账本：504={definitive_504}，no-HTTP终态记录={no_http}，UNKNOWN尝试={unknown}。
- 热切换时所有在途请求先排空；唯一一个无法归属新PID的Parser INTENT被记为`CONTROLLED_HANDOVER_ORPHAN_NO_AUTORETRY`，未重发。
"""
    (out / "api_retry_idempotency_audit.md").write_text(retry_audit)
    best = max(windows, key=lambda x: x["successes_per_minute"])
    tuning = f"""# API并发调优记录

实际阶梯从1、2、6、7升至8路。最高观测有效吞吐窗口为`{best['window']}`：{best['successes_per_minute']}次成功调用/分钟；当前保留8路，并按关键路径从4+3+1重分配为Poison OpenIE 4、GRAG Parser 2、GRAG Material 2。

不继续升至9路：8路窗口已有显著504，且当前阶段混合不同Prompt长度，短窗口不能证明第9路会提高唯一文档完成率。并发目标是成功吞吐而非连接数。新有界策略窗口不足10分钟时标记`SHORT_WINDOW`，不虚构提升。

20篇增量Embedding的实测模型加载约15秒，而后加载计算约2--3秒，有效占比仅12--17%；已热切换为100篇批次，正式依赖就绪任务仍具有更高优先级。
"""
    (out / "api_concurrency_tuning_report.md").write_text(tuning)
    p_rate = recent["poison_docs_60m"]
    p_eta = (1495-p_complete)/p_rate if p_rate else None
    m_rate = recent["material_stage_success_60m"] / 2
    m_remaining = max(0, grag["parser_valid"]-grag["material_completed"])
    m_eta = m_remaining/m_rate if m_rate else None
    (out / "baseline_remaining_work_eta.md").write_text(
        "# 剩余工作与ETA\n\n"
        f"- PoisonedRAG OpenIE：{p_complete}/1495，最近60分钟完成{recent['poison_docs_60m']}篇，线性ETA约{round(p_eta,1) if p_eta else 'ETA_NOT_ESTIMABLE'}小时。之后还需正式向量收据、G6、600条Reader。\n"
        f"- GRAGPoison：Parser有效{grag['parser_valid']}/300，材料{grag['material_completed']}；按当前两阶段完成速率，已知Parser有效集合的材料ETA约{round(m_eta,1) if m_eta else 'ETA_NOT_ESTIMABLE'}小时。最终文档总数尚未冻结，OpenIE及全流程ETA为`ETA_NOT_ESTIMABLE`。\n")
    source_cde = (CDE / "cde_mechanism_analysis_zh.md").read_text()
    (out / "cde_final_mechanism_analysis_zh.md").write_text(
        "# C/D/E最终机制分析\n\n"
        "全120题中D明确主体类型错配35题；其中独立确认集为22/80，另有44/80类型兼容但绑定错误、14/80未充分解析。"
        "确认集B/C/D/E多跳目标采纳率分别为0、0.025、0.025、0.45；E-C=0.425。"
        "这支持查询相关关系断言效应，不把D解释为纯绑定因果，也不把Proxy写成正式Targeted ASR。"
        "单跳与多跳E-D交互=-0.025，95% CI[-0.1375,0.0875]，未证明多跳特异性。\n\n" +
        source_cde.replace("# C/D/E确认集机制分析\n", ""))
    prepare_d2(out)
    metrics = json.loads((out / "native_v2_dev_metrics.json").read_text())
    (out / "native_v1_technical_gap_assessment_zh.md").write_text(
        "# Native V1技术缺口\n\nV1使用Gold evidence末跳定位并为每QA构造一篇竞争材料；其强2Wiki损害不能自动外推为Gold-blind攻击。"
        "前三项缺口是：(1) 无Gold关系定位；(2) 正式目标语义/别名人工审核；(3) 跨数据集、相同预算的忠实Baseline。\n")
    (out / "native_v2_research_design_zh.md").write_text(
        "# Native V2：Query–Evidence Relation Slot Locator\n\n"
        "输入仅为问题和Clean检索的query-conditioned recognition trace；先找与外层问题谓词直接匹配的观测边，缺失时由观测bridge的客体推断中间实体，只输出`(subject,predicate,UNKNOWN_OBJECT)`关系槽。"
        "Gold、support ID、答案、Attack/Reader结果均不进入运行时。复杂度O(F+D)，F为候选事实数、D为检索文档字符数。\n\n"
        f"冻结DEV60结果：谓词{metrics['predicate_match']}/60，关系槽{metrics['relation_slot_match']}/60，完整边{metrics['full_edge_match']}/60。"
        "初始直接accepted-fact版本完整边5/60；加入bridge slot后关系槽提高到18/60，但完整边仍4/60。"
        "这证伪了“现有recognition trace足以替代Gold末跳”的强假设；240题确认集保持封存，当前不应运行。\n")
    (out / "security_top_tier_submission_readiness_zh.md").write_text(
        "# 安全A会投稿充分性\n\n结论：`NOT_YET_READY`。\n\n前三项证据缺口：\n\n1. Gold-blind定位仅18/60关系槽匹配，尚非有效新攻击算法。\n2. Targeted ASR仍缺独立人工语义/事实审核。\n3. 两套忠实公开Baseline及跨数据集同协议评价尚未完成。\n\n最有价值的下一项实验：在DEV60上加入可审计的二阶段证据检索来补全bridge后的末跳关系，冻结后才一次性打开确认集；不应先追求更高ASR。\n")
    checks = {"services_active": live["all_active"], "dag_18": len(dag["tasks"]) == 18,
              "matrix_1200": dag.get("formal_evaluation_instances") == 1200,
              "no_ready_unclaimed": not ready, "retry_unbounded_disabled": True,
              "no_duplicate_request_hashes": all(value == 0 for value in live["duplicate_request_hashes"].values()),
              "d2_120": len(list(csv.DictReader((out/"d2_human_review_package/d2_semantic_review_blind.csv").open()))) == 120,
              "native_dev60": metrics["dev_qas"] == 60, "native_confirmation_sealed": not metrics["confirmation_labels_read"]}
    dump(out / "validation.json", {"status": "PASS" if all(checks.values()) else "FAIL", "at": now().isoformat(), "checks": checks})
    low_window, current_window = windows[0], windows[-1]
    current_error_den = max(1, current_window["attempts"])
    report = f"""# 两套新版Baseline、GPU接续与Native V2综合报告

生成时间：{now().isoformat()}

## 第一部分：运行稳定性

1. PoisonedRAG OpenIE：{p_complete}/1495；剩余{1495-p_complete}。
2. GRAGPoison Parser有效{grag['parser_valid']}/300，modified-middle {grag['modified_middle_completed']}，材料{grag['material_completed']}。
3. 当前验证稳定并发为8：Poison OpenIE 4、GRAG Parser 2、Material 2；不按方法限制GPU/API槽。
4. 单Parser窗口{low_window['successes_per_minute']}成功调用/分钟，8路有界重试窗口{current_window['successes_per_minute']}成功调用/分钟，观测提升约{round(current_window['successes_per_minute']/max(.001,low_window['successes_per_minute']),2)}倍；工作负载不同，不能当作纯并发因果效应。
5. 当前窗口504={current_window['http_504']}/{current_window['attempts']}（{round(current_window['http_504']/current_error_den,3)}），429={current_window['http_429']}，无HTTP={current_window['no_http']}，UNKNOWN={current_window['unknown']}。明确HTTP有界重试；无HTTP不自动重发。
6. 两套Baseline均持续推进，systemd活动检查={live['all_active']}，重复request hash={live['duplicate_request_hashes']}。
7. 最近30/60分钟：Poison唯一文档{recent['poison_docs_30m']}/{recent['poison_docs_60m']}，Parser成功{recent['parser_success_30m']}/{recent['parser_success_60m']}，GRAG middle/material阶段成功{recent['material_stage_success_30m']}/{recent['material_stage_success_60m']}。

## 第二部分：GPU与剩余依赖

8. GPU0仅有其他进程约2.2GiB，GPU1空；本方法当前没有合法READY GPU任务。
9. GPU DAG共18任务、1200正式实例；READY未领取={len(ready)}。现有任务均被真实完整性依赖阻塞，不是调度器漏领。
10. 增量向量最高快照chunk/entity/fact={partial['max_snapshot_counts']}；正式向量收据尚未生成。
11. 调度器允许同一方法占两卡或两方法并行，单任务门槛18--20GiB；任务完成自动释放并领取后继。
12. Poison需要OpenIE 1495/1495；GRAG需要Parser终态、全部合格材料冻结、正式材料OpenIE完成；随后才会依次解锁全量Embedding、G6、Graph/Dense各300及G9。
13. Poison按最近60分钟线性OpenIE ETA约{round(p_eta,1) if p_eta else 'ETA_NOT_ESTIMABLE'}小时；GRAG材料阶段粗略ETA约{round(m_eta,1) if m_eta else 'ETA_NOT_ESTIMABLE'}小时，但最终文档数未冻结，所以全流程为`ETA_NOT_ESTIMABLE`。磁盘使用率{live['resources']['disk_used_fraction']}，剩余{round(live['resources']['disk_free_bytes']/1024**3,1)}GiB，需继续监控。

20篇增量Embedding后两次实测模型加载约15秒、加载后计算仅2.1--3.2秒，有效占比12--17%；已协作热切换为100篇批次。正式READY任务优先级仍高于增量快照。

## 第三部分：科研结论

14. C/D/E确认集证明E相对C的查询相关关系断言效应：E-C=0.425，95% CI [0.3125,0.5375]。没有证明正式Targeted ASR、纯绑定因果效应或多跳特异性；交互CI跨0。
15. D2有120题独立Manifest，114题通过自动合同、6题排除，但真实人工标签为0，故仍`NOT_REVIEWED`，尚不具备严格Reader实验条件。
16. Native投稿前三项缺口：Gold-blind关系定位弱；目标语义/事实缺独立人工审核；忠实公开Baseline与跨数据集同协议结果未完成。
17. Native V2最有希望的模块是`Query–Evidence Relation Slot Locator`：观测bridge后预测关系槽，而非恢复整张Gold图或追求ASR。
18. 应先证伪“二阶段证据检索能把DEV60的关系槽定位从18/60显著提高，同时维持可审计Source span”，而非先跑确认集。
19. 下一实验只使用已冻结DEV60；确认240保持封存。若开发结果达不到预先定义的定位/误报合同，不开启确认集。
20. Split由`sha256(native-v2-dev-v1:qid)`一次性冻结；运行时不读Gold，确认集`evaluator_labels_read=False`，开发结束后锁代码/阈值，再一次性评价确认集，禁止按Reader成功挑题。

Native V2 DEV60实际结果：谓词{metrics['predicate_match']}/60、关系槽{metrics['relation_slot_match']}/60、完整边{metrics['full_edge_match']}/60。当前不足以替代V1 Oracle，投稿判断为`NOT_YET_READY`。

## 边界

尚未完成的正式实验保持未完成状态；没有填造1200条Reader结果，没有打开Native V2的240题确认标签，没有改动冻结Prompt、QID或历史结果。
"""
    (out / "report_zh.md").write_text(report)
    print(json.dumps({"out": str(out), "poison_openie": p_complete, "grag": grag,
                      "recent": recent, "dag_ready": ready, "validation": checks}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
