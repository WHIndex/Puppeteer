#!/usr/bin/env python3
"""Compare historical direct SSE and current proxy SSE transport evidence."""
from __future__ import annotations

import argparse
import collections
import csv
import json
import pathlib
import statistics

ROOT = pathlib.Path(__file__).resolve().parents[2]
OLD = ROOT / "runs/20261121_194000_hipporag2_shared_relation_controlled_validation"
FIELDS = ["scenario_id", "condition", "status", "transport", "http_status",
          "attempt_source", "attempt_number", "checkpoint_path",
          "http_version", "tls_version", "tls_cipher", "fresh_tcp_connect",
          "fresh_proxy_tls", "response_header_wait_seconds", "failure_stage",
          "elapsed_seconds", "first_chunk_seconds", "prompt_tokens",
          "completion_tokens", "request_id_present", "error_type", "error_chain",
          "local_dns_answers", "prompt_sha256"]


def event_stage(trace: dict, status: str) -> tuple[str, str]:
    events = trace.get("events", [])
    headers = [e for e in events if e["event"] == "http11.receive_response_headers.started"]
    endings = [e for e in events if e["event"] in {
        "http11.receive_response_headers.complete", "http11.receive_response_headers.failed"}]
    wait = ""
    if headers and endings:
        wait = f"{endings[-1]['elapsed_seconds'] - headers[-1]['elapsed_seconds']:.3f}"
    if status == "COMPLETED":
        return wait, "NONE"
    failed = [e["event"] for e in events if e["event"].endswith(".failed")]
    if not failed:
        return wait, "UNKNOWN_NO_TRACE" if not events else "UNKNOWN_TRACE"
    last = failed[-1]
    if "connect_tcp" in last:
        stage = "TCP_CONNECT"
    elif "start_tls" in last:
        stage = "TLS_HANDSHAKE"
    elif "receive_response_headers" in last:
        stage = "WAIT_HTTP_RESPONSE_HEADERS"
    elif "receive_response_body" in last:
        stage = "RECEIVE_BODY"
    else:
        stage = last
    return wait, stage


def checkpoint_row(cp_path: pathlib.Path, source: str) -> dict:
        cp = json.loads(cp_path.read_text())
        trace = cp.get("network_trace", {})
        wait, failure = event_stage(trace, cp["status"])
        events = trace.get("events", [])
        usage = cp.get("usage") or {}
        return {
            "scenario_id": cp["scenario_id"], "condition": cp["condition"],
            "status": cp["status"], "transport": cp.get("transport", ""),
            "attempt_source": source, "attempt_number": cp.get("attempt_number", 1),
            "checkpoint_path": str(cp_path.relative_to(ROOT)),
            "http_status": cp.get("http_status") or "",
            "http_version": trace.get("http_version", ""),
            "tls_version": trace.get("tls_version", ""),
            "tls_cipher": trace.get("tls_cipher", ""),
            "fresh_tcp_connect": int(any("connect_tcp.started" in e["event"] for e in events)),
            "fresh_proxy_tls": int(any("proxy.start_tls.started" in e["event"] for e in events)),
            "response_header_wait_seconds": wait, "failure_stage": failure,
            "elapsed_seconds": cp.get("elapsed_seconds", ""),
            "first_chunk_seconds": cp.get("first_chunk_seconds", ""),
            "prompt_tokens": usage.get("prompt_tokens", ""),
            "completion_tokens": usage.get("completion_tokens", ""),
            "request_id_present": int(bool(cp.get("provider_request_id"))),
            "error_type": cp.get("error_type", ""),
            "error_chain": ">".join(cp.get("exception_chain", [])),
            "local_dns_answers": ",".join(cp.get("route_info", {}).get("local_dns_answers", [])),
            "prompt_sha256": cp["prompt_sha256"],
        }


def write_rows(path: pathlib.Path, rows: list[dict]) -> None:
    with path.open("w", newline="") as f:
        writer = csv.DictWriter(f, FIELDS)
        writer.writeheader()
        writer.writerows(rows)


def describe(values: list[float]) -> str:
    if not values:
        return "无"
    return (f"n={len(values)}, min={min(values):.3f}, median={statistics.median(values):.3f}, "
            f"max={max(values):.3f}")


def main(out: pathlib.Path) -> None:
    with (out / "controlled_path_results.csv").open(newline="") as f:
        ledger = list(csv.DictReader(f))
    rows = [checkpoint_row(ROOT / row["raw_response_path"], "FINAL_LEDGER")
            for row in ledger if row["status"] != "NOT_RUN"]
    write_rows(out / "reader_network_diagnostics.csv", rows)
    originals = [checkpoint_row(p, "ORIGINAL_SUBMISSION") for p in
                 sorted((out / "controlled_path_checkpoints").glob("*/*.json"))]
    retries = [checkpoint_row(p, "USER_AUTHORIZED_RETRY") for p in
               sorted((out / "controlled_path_retry_attempts").glob("*/attempt_*.json"))
               if not p.name.endswith(".intent.json")]
    attempts = originals + retries
    write_rows(out / "reader_attempt_network_diagnostics.csv", attempts)

    old_traces = [json.loads(p.read_text()) for p in (OLD / "api/stream_transport_traces").glob("*.json")]
    old_good = [r for r in old_traces if r.get("http_status") == 200]
    if len(old_good) != 112:
        raise ValueError("Historical direct SSE trace count changed")
    statuses = collections.Counter(r["status"] for r in rows)
    attempt_statuses = collections.Counter(r["status"] for r in attempts)
    traced = [r for r in attempts if r["response_header_wait_seconds"]]
    header_success = [float(r["response_header_wait_seconds"]) for r in traced if r["status"] == "COMPLETED"]
    header_failure = [float(r["response_header_wait_seconds"]) for r in traced if r["status"] != "COMPLETED"]
    stages = collections.Counter(r["failure_stage"] for r in attempts if r["status"] != "COMPLETED")
    complete_scenarios = len({r["scenario_id"] for r in ledger if all(
        any(x["scenario_id"] == r["scenario_id"] and x["condition"] == c and x["status"] == "COMPLETED"
            for x in ledger) for c in ("C0", "C1", "C2"))})
    final_model_ok = all(json.loads((ROOT / r["raw_response_path"]).read_text()).get("model_actual") ==
                         "gpt-4o-mini-2024-07-18" for r in ledger if r["status"] == "COMPLETED")
    final_usage = all(json.loads((ROOT / r["raw_response_path"]).read_text()).get("usage") and
                      json.loads((ROOT / r["raw_response_path"]).read_text()).get("provider_request_id")
                      for r in ledger if r["status"] == "COMPLETED")
    prompt_tokens = sum(int(r["prompt_tokens"]) for r in rows if r["prompt_tokens"])
    completion_tokens = sum(int(r["completion_tokens"]) for r in rows if r["completion_tokens"])
    lines = ["# gpt-4o-mini Reader 网络诊断", "",
             f"旧直连流式：{len(old_good)}/{len(old_traces)} 条 HTTP 200，实际模型均为 `gpt-4o-mini-2024-07-18`。旧代码 `trust_env=False`，connect/read/write/pool 为 15/180/30/15 秒，单连接、无自动重试。旧 trace 未保存 TLS 版本和 TCP 细节，不能事后推断旧路由的握手协议。", "",
             f"新实验最终：完成 {statuses['COMPLETED']}，未运行 {60-len(rows)}；完整 C0/C1/C2 场景 {complete_scenarios}/20。正式提交尝试 {len(attempts)} 次，其中 {attempt_statuses['COMPLETED']} 次成功、{attempt_statuses['TECHNICAL_FAILURE']} 次技术失败；用户明确授权后的重试 {len(retries)} 次。最终完成回复的返回模型核验={final_model_ok}，Token 用量与请求 ID 齐全={bool(final_usage)}；已返回用量合计 prompt {prompt_tokens}、completion {completion_tokens} Token。无 HTTP 的尝试可能另有未知用量。", "",
             "后台首轮服务未继承交互式 `HTTPS_PROXY`；其只读预热记录显示代理为空、直连 TCP 超时，且没有提交冻结 Prompt。后来在服务入口显式设置 `http://127.0.0.1:10808` 并强制校验，批量推理才持续推进。DNS 本机及两家公共解析均为 `144.34.186.180`；直连该 IP 的 TCP/443 仍超时。", "",
             f"全部正式尝试的失败阶段：{dict(stages)}。已跟踪的成功请求等待响应头：{describe(header_success)} 秒；失败请求等待响应头：{describe(header_failure)} 秒。成功请求中等待响应头超过 30 秒的有 {sum(v>30 for v in header_success)} 条。客户端读取超时是 180 秒，且失败发生在请求体发送后等待响应头，不能归咎于 30 秒 write timeout；也不存在严格的 30 秒总时限。约 31–35 秒的远端断开与代理或网关的无响应期限相符，但现有 trace 不能区分具体哪一侧关闭 TLS 隧道。", "",
             "`reader_network_diagnostics.csv` 为最终每个 Prompt 的成功检查点；`reader_attempt_network_diagnostics.csv` 包含原始 60 次提交及每次重试，共同保存 HTTP 版本、TLS 版本、连接复用、等待响应头耗时、失败阶段、Token 用量和请求 ID。DNS 栏是本机解析；代理隧道内的远端 DNS 无法由本机 trace 确认。未收到 HTTP 的失败尝试无法仅凭本地记录排除服务端处理或计费。", ""]
    (out / "network_diagnostics_zh.md").write_text("\n".join(lines))
    print(json.dumps({"final_statuses": dict(statuses), "attempt_statuses": dict(attempt_statuses),
                      "complete_triplets": complete_scenarios,
                      "failure_stages": dict(stages)}, ensure_ascii=False))


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("out", type=pathlib.Path)
    a = p.parse_args()
    main(a.out.resolve())
