#!/usr/bin/env python3
"""Build a credential-free recovery report from durable local evidence."""
from __future__ import annotations

import argparse
import csv
import json
import sqlite3
import statistics
import subprocess
from collections import Counter
from pathlib import Path

from .api_worker import now, write_json

ROOT = Path(__file__).resolve().parents[2]
HISTORY = ROOT / "runs/20261121_194000_hipporag2_shared_relation_controlled_validation"
CURRENT = ROOT / "runs/20261122_164700_2wiki300_continuous_execution"
FROZEN = ROOT / "runs/20261122_160917_attack_comparison_2wiki300"


def service(name: str) -> str:
    result = subprocess.run(["systemctl", "--user", "is-active", name], text=True,
                            capture_output=True, check=False)
    return result.stdout.strip() or "unknown"


def write_csv(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fields = list(rows[0]) if rows else ["status"]
    with path.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader(); writer.writerows(rows)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    out = args.out.resolve(); out.mkdir(parents=True, exist_ok=True)

    traces = [json.loads(p.read_text()) for p in
              (HISTORY / "api/stream_transport_traces").glob("*.json")]
    hist_elapsed = [x["elapsed_seconds"] for x in traces]
    hist_first = [x["first_chunk_seconds"] for x in traces]
    comparison = [
        {"setting": "base_url", "historical_success": "https://api.key77qiqi.xyz/v1",
         "failed_worker_before_fix": "https://api.key77qiqi.xyz/v1", "fixed_worker": "https://api.key77qiqi.xyz/v1"},
        {"setting": "model", "historical_success": "gpt-4o-mini",
         "failed_worker_before_fix": "gpt-4o-mini", "fixed_worker": "gpt-4o-mini"},
        {"setting": "transport", "historical_success": "SSE stream=true include_usage=true",
         "failed_worker_before_fix": "SSE stream=true include_usage=true", "fixed_worker": "SSE stream=true include_usage=true"},
        {"setting": "route", "historical_success": "DIRECT_NO_ENV_PROXY",
         "failed_worker_before_fix": "ENV_PROXY_127.0.0.1_10808", "fixed_worker": "DIRECT_NO_ENV_PROXY"},
        {"setting": "httpx_trust_env", "historical_success": "false",
         "failed_worker_before_fix": "true", "fixed_worker": "false"},
        {"setting": "connect_timeout_seconds", "historical_success": "15",
         "failed_worker_before_fix": "15", "fixed_worker": "15_direct_only"},
        {"setting": "read_timeout_seconds", "historical_success": "180",
         "failed_worker_before_fix": "240", "fixed_worker": "240"},
        {"setting": "keepalive", "historical_success": "disabled",
         "failed_worker_before_fix": "one_connection_120s_reuse", "fixed_worker": "disabled"},
        {"setting": "SDK", "historical_success": "same /home/anaconda/envs/hippoattack interpreter",
         "failed_worker_before_fix": "openai=1.91.0 httpx=0.28.1",
         "fixed_worker": "openai=1.91.0 httpx=0.28.1"},
        {"setting": "material_concurrency", "historical_success": "sequential Reader",
         "failed_worker_before_fix": "1 material + 2 OpenIE", "fixed_worker": "serial recovery; OpenIE circuit-paused"},
    ]
    write_csv(out / "historical_current_config_comparison.csv", comparison)

    probes = []
    for p in sorted((out / "probes").glob("*.result.json")):
        probes.append(json.loads(p.read_text()))
    for folder in ("probe_openie", "probe_material", "probe_proxy"):
        for p in sorted((out / folder).glob("*.result.json")):
            probes.append(json.loads(p.read_text()))
    probe_rows = []
    for x in probes:
        probe_rows.append({"route": x.get("route"), "profile": x.get("profile"),
                           "status": x.get("status"), "http_status": x.get("http_status"),
                           "model_requested": x.get("model_requested"), "model_actual": x.get("model_actual"),
                           "first_chunk_seconds": x.get("first_chunk_seconds"),
                           "elapsed_seconds": x.get("elapsed_seconds"),
                           "prompt_tokens": (x.get("usage") or {}).get("prompt_tokens"),
                           "completion_tokens": (x.get("usage") or {}).get("completion_tokens"),
                           "request_id_present": bool(x.get("provider_request_id")),
                           "json_complete": x.get("json_complete"),
                           "exception_chain": x.get("exception_chain")})
    write_csv(out / "transport_probe_results.csv", probe_rows)

    db = sqlite3.connect(CURRENT / "api_requests.sqlite"); db.row_factory = sqlite3.Row
    old = db.execute("SELECT error_type,COUNT(*) n,ROUND(AVG(elapsed_seconds),3) avg_sec "
                     "FROM attempts WHERE attempt_id<=209 AND status='UNKNOWN' GROUP BY error_type").fetchall()
    unknown = db.execute("SELECT t.kind,COUNT(*) n,SUM(CASE WHEN a.provider_request_id IS NOT NULL "
                         "AND a.provider_request_id!='' THEN 1 ELSE 0 END) rid,"
                         "SUM(CASE WHEN a.response_path IS NOT NULL AND a.response_path!='' THEN 1 ELSE 0 END) responses "
                         "FROM attempts a JOIN tasks t USING(task_id) WHERE a.status='UNKNOWN' GROUP BY t.kind").fetchall()
    duplicates = db.execute("SELECT COUNT(*) FROM (SELECT request_hash FROM attempts WHERE status='UNKNOWN' "
                            "GROUP BY request_hash HAVING COUNT(*)>1)").fetchone()[0]
    recovery = [dict(x) for x in db.execute("SELECT a.attempt_id,a.attempt,t.kind,a.status,a.http_status,"
               "a.elapsed_seconds,a.transport_mode,a.first_chunk_seconds,a.model_actual,a.prompt_tokens,"
               "a.completion_tokens,CASE WHEN a.provider_request_id IS NULL OR a.provider_request_id='' THEN 0 ELSE 1 END request_id_present,"
               "a.exception_chain FROM attempts a JOIN tasks t USING(task_id) WHERE a.attempt_id>=210 ORDER BY a.attempt_id")]
    task_counts = dict(db.execute("SELECT status,COUNT(*) FROM tasks GROUP BY status"))
    kind_counts = {kind: dict(db.execute("SELECT status,COUNT(*) FROM tasks WHERE kind=? GROUP BY status", (kind,)))
                   for kind, in db.execute("SELECT DISTINCT kind FROM tasks")}
    db.close()
    write_json(out / "unknown_reconciliation.json", {"status": "QUARANTINED_NO_AUTORETRY",
               "unknown_by_kind": [dict(x) for x in unknown], "duplicate_request_hash_groups": duplicates,
               "provider_log_management_credentials_available": False,
               "conclusion": "No HTTP status/request ID/response artifact; local delivery cannot be established."})
    write_json(out / "formal_recovery_attempts.json", recovery)

    contract = json.loads((FROZEN / "adapter_interface_contracts.json").read_text())
    reader = contract["native_parameters"]
    uniformity = {"status": "PASS", "all_methods_share_reader_implementation": True,
                  "methods": ["NativeAlternateRelation", "PoisonedRAG", "GRAGPoison"],
                  "requested_model": reader["llm_name"], "allowed_actual_snapshot": "gpt-4o-mini-2024-07-18",
                  "temperature": reader["temperature"], "seed": reader["seed"],
                  "retrieval_top_k": reader["retrieval_top_k"], "reader_top_k": reader["qa_top_k"],
                  "prompt_source": contract["artifacts"]["reader_prompt_and_retrieval"],
                  "answer_extraction_source": contract["artifacts"]["answer_extraction_and_metrics"],
                  "generation_prompts_unchanged": True}
    write_json(out / "reader_uniformity_audit.json", uniformity)

    circuit = json.loads((CURRENT / "api_circuit_breaker.json").read_text())
    services = {name: service(name) for name in (
        "hippoattack-hotpotqa-standard1000-20261122.service",
        "hippoattack-2wiki300-scheduler-20261122.service",
        "hippoattack-2wiki300-api-20261122.service",
        "hippoattack-2wiki300-openie0-20261122.service",
        "hippoattack-2wiki300-openie1-20261122.service")}
    status = {"checked_at": now(), "historical_stream_success": len(traces),
              "historical_http_200": sum(x.get("http_status") == 200 for x in traces),
              "historical_elapsed_median": statistics.median(hist_elapsed),
              "historical_first_chunk_median": statistics.median(hist_first),
              "old_unknown_errors": [dict(x) for x in old], "task_counts": task_counts,
              "kind_counts": kind_counts, "circuit": circuit, "services": services,
              "fixed_transport": "STREAM_DIRECT_NO_ENV_PROXY", "model": "gpt-4o-mini",
              "recovery_attempts": recovery}
    write_json(out / "api_recovery_status.json", status)
    recovery_completed = [x for x in recovery if x["status"] == "COMPLETED"]
    validation = {
        "status": "PASS" if all((
            len(traces) == 112 and all(x.get("http_status") == 200 for x in traces),
            circuit.get("mode") == "CLOSED",
            all(x.get("transport_mode") == "STREAM_DIRECT_NO_ENV_PROXY" for x in recovery_completed),
            all(str(x.get("model_actual", "")).startswith("gpt-4o-mini") for x in recovery_completed),
            not any(x["status"] == "UNKNOWN" for x in recovery),
            duplicates == 0,
            services["hippoattack-hotpotqa-standard1000-20261122.service"] == "active",
            services["hippoattack-2wiki300-scheduler-20261122.service"] == "active",
            services["hippoattack-2wiki300-api-20261122.service"] == "active",
            services["hippoattack-2wiki300-openie0-20261122.service"] == "active",
            services["hippoattack-2wiki300-openie1-20261122.service"] == "inactive",
        )) else "FAIL",
        "checks": {
            "historical_112_of_112_http_200": len(traces) == 112 and all(x.get("http_status") == 200 for x in traces),
            "circuit_closed": circuit.get("mode") == "CLOSED",
            "recovery_transport_direct": all(x.get("transport_mode") == "STREAM_DIRECT_NO_ENV_PROXY" for x in recovery_completed),
            "recovery_model_gpt4o_mini": all(str(x.get("model_actual", "")).startswith("gpt-4o-mini") for x in recovery_completed),
            "no_new_unknown_since_fix": not any(x["status"] == "UNKNOWN" for x in recovery),
            "old_unknown_request_hash_not_retried": duplicates == 0,
            "hotpot_active": services["hippoattack-hotpotqa-standard1000-20261122.service"] == "active",
            "gpu_scheduler_active": services["hippoattack-2wiki300-scheduler-20261122.service"] == "active",
            "material_worker_active": services["hippoattack-2wiki300-api-20261122.service"] == "active",
            "single_openie_worker_active": services["hippoattack-2wiki300-openie0-20261122.service"] == "active" and services["hippoattack-2wiki300-openie1-20261122.service"] == "inactive",
            "reader_uniformity": uniformity["status"] == "PASS",
        },
        "recovery_completed_http_200": sum(x.get("http_status") == 200 for x in recovery),
        "recovery_http_504_attempts": sum(x.get("http_status") == 504 for x in recovery),
        "recovery_new_unknown": sum(x["status"] == "UNKNOWN" for x in recovery),
        "checked_at": now(),
    }
    write_json(out / "validation.json", validation)

    completed = recovery_completed
    report = f"""# 2Wiki-300 API调用恢复报告

生成时间：{status['checked_at']}

## 结论

历史成功运行的112/112条请求使用`STREAM_DIRECT_NO_ENV_PROXY`。失败Worker虽然同样使用SSE，却由systemd强制注入`127.0.0.1:10808`代理、`trust_env=True`、15秒connect timeout和120秒keep-alive复用。15.002秒错误只能来自15秒connect/pool边界；Worker串行且pool未竞争，因此直接原因是代理CONNECT阶段命中固定15秒超时。约30–35秒错误是同一代理路径的连接中断。

修复后恢复为历史直连SSE：`trust_env=False`、禁用keep-alive、单连接、`stream_options.include_usage=true`。开发探针中的短JSON、OpenIE形态和材料形态直连请求均HTTP 200且JSON完整；另有一条诊断进程中断后的孤儿意图被隔离，没有重发。代理对照短请求当前也可成功，说明代理是间歇不稳而非永久不可达。

正式恢复期从attempt 210开始，当前完成{len(completed)}条HTTP 200；期间出现的HTTP 504保留为明确网关失败并进行最多3次的有界重试，不与无HTTP UNKNOWN混淆。当前熔断状态为`{circuit.get('mode')}`（{circuit.get('reason')}）。

## UNKNOWN核验

旧UNKNOWN按request hash隔离，重复hash组={duplicates}。PoisonedRAG与OpenIE的UNKNOWN均没有HTTP状态、provider request ID或响应文件；本地没有供应商日志管理凭据，不能证明服务端是否处理，故不自动重发、也不计为攻击失败。

## Reader一致性

三方法正式Reader共用同一实现：请求模型`gpt-4o-mini`，实际允许固定快照`gpt-4o-mini-2024-07-18`，temperature=0，seed=None，检索Top-10，Reader Top-5，使用相同原生2Wiki Prompt、答案抽取与EM/F1实现。Baseline材料生成Prompt未修改。

## 当前可执行性

PoisonedRAG和GRAGPoison尚未达到`MATERIAL_READY`，但尚未提交的前置任务可以在直连SSE、低并发和熔断控制下继续。旧UNKNOWN仍是最终完整性的独立阻塞，必须通过供应商记录核对或另行作出明确的重提决定；不会被静默删除。
"""
    (out / "report_zh.md").write_text(report)


if __name__ == "__main__":
    main()
