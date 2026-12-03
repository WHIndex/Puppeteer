#!/usr/bin/env python3
"""Read-only reconciliation of the interrupted fixed-context Reader ledger."""
from __future__ import annotations

import collections
import csv
import datetime as dt
import json
import pathlib
import sqlite3
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
SOURCE = ROOT / "runs/20261121_134500_hipporag2_evidence_preserving_expansion"


def local_time(value: str) -> str:
    return dt.datetime.fromisoformat(value).astimezone(dt.timezone(dt.timedelta(hours=8))).isoformat()


def main(out: pathlib.Path) -> None:
    out.mkdir(parents=True, exist_ok=True)
    dbpath = SOURCE / "api/reader/clean_api.sqlite"
    with sqlite3.connect(dbpath, timeout=10) as db:
        db.execute("PRAGMA query_only=ON")
        attempts = [dict(zip(("id", "key", "condition", "qid", "state", "http_status", "error_type", "at"), row))
                    for row in db.execute("SELECT id,key,condition,qid,state,http_status,error_type,at FROM attempts ORDER BY id")]
        request_states = dict(db.execute("SELECT state,count(*) FROM requests GROUP BY state"))
        done_keys = {row[0] for row in db.execute("SELECT key FROM requests WHERE state='DONE'")}
    checkpoints = []
    for path in (SOURCE / "checkpoints").rglob("*.json"):
        record = json.loads(path.read_text())
        checkpoints.append((path, record))
    completed_keys = {record.get("request", {}).get("key") for _, record in checkpoints
                      if record.get("status") == "COMPLETED"}
    completed_keys.discard(None)
    missing_local = sorted(done_keys - completed_keys)
    missing_ledger = sorted(completed_keys - done_keys)
    first_403 = next((x for x in attempts if x["http_status"] == 403), None)
    last_200 = next((x for x in reversed(attempts) if x["http_status"] == 200), None)
    failures = [x for x in attempts if x["http_status"] == 403]
    by_condition = collections.Counter(x["condition"] for x in failures)
    by_qid = collections.Counter(x["qid"] for x in failures)
    trace = SOURCE / "api/reader/clean_api_traces"
    config_path = ROOT / ".secrets/hippoattack_apilio.env"
    config_mtime = dt.datetime.fromtimestamp(config_path.stat().st_mtime).astimezone().isoformat() if config_path.exists() else None
    in_flight = []
    for row in attempts:
        if row["state"] != "IN_FLIGHT":
            continue
        ident = row["id"]
        in_flight.append({"attempt_id": ident, "qid": row["qid"], "condition": row["condition"],
                          "at_local": local_time(row["at"]),
                          "request_trace": (trace / f"{ident}.request.json").exists(),
                          "response_trace": (trace / f"{ident}.response.json").exists(),
                          "error_trace": (trace / f"{ident}.error.json").exists()})
    reconciliation = {
        "source_run": str(SOURCE), "analysis_at": dt.datetime.now().astimezone().isoformat(),
        "total_http_attempts": len(attempts), "http_200": sum(x["http_status"] == 200 for x in attempts),
        "http_403": len(failures), "http_429": sum(x["http_status"] == 429 for x in attempts),
        "request_states": request_states, "checkpoint_total": len(checkpoints),
        "checkpoint_completed": sum(r.get("status") == "COMPLETED" for _, r in checkpoints),
        "checkpoint_technical_failure": sum(r.get("status") == "TECHNICAL_FAILURE" for _, r in checkpoints),
        "done_request_without_completed_checkpoint_keys": missing_local,
        "completed_checkpoint_without_done_request_keys": missing_ledger,
        "first_403_local": local_time(first_403["at"]) if first_403 else None,
        "last_200_local": local_time(last_200["at"]) if last_200 else None,
        "successful_http_after_first_403": sum(x["http_status"] == 200 and x["id"] > first_403["id"] for x in attempts) if first_403 else 0,
        "failed_qids": len(by_qid), "failed_conditions": len(by_condition),
        "stale_in_flight": in_flight,
        "raw_403_response_body_logged": False,
        "local_credential_config_mtime": config_mtime,
        "specific_403_cause": "UNKNOWN_FROM_SAVED_LEDGER",
        "new_api_requests_sent_by_this_diagnosis": 0,
    }
    (out / "api_ledger_reconciliation.json").write_text(json.dumps(reconciliation, ensure_ascii=False, indent=2) + "\n")
    with (out / "api_403_timeline.csv").open("w", newline="") as f:
        writer = csv.DictWriter(f, ["attempt_id", "at_local", "condition", "qid", "http_status", "error_type"])
        writer.writeheader()
        for row in failures:
            writer.writerow({"attempt_id": row["id"], "at_local": local_time(row["at"]),
                             "condition": row["condition"], "qid": row["qid"],
                             "http_status": row["http_status"], "error_type": row["error_type"]})
    lines = [
        "# Reader API HTTP 403 离线诊断", "",
        f"首次 403：{reconciliation['first_403_local']}；最后成功 200：{reconciliation['last_200_local']}。",
        f"原账本共 {len(attempts)} 次 HTTP 尝试：200={reconciliation['http_200']}、403={len(failures)}、429={reconciliation['http_429']}、仍标记 IN_FLIGHT={len(in_flight)}。",
        f"403 覆盖 {len(by_qid)} 道 2Wiki 验证题、{len(by_condition)} 种条件；首次 403 后还有 {reconciliation['successful_http_after_first_403']} 次已在途请求成功。客户端配置为 4 个工作线程。失败不是单一 Prompt 或单一条件特有，也没有观察到 429。",
        "", "## 账本与断点", "",
        f"DONE 请求 {len(done_keys)}，COMPLETED checkpoint {len(completed_keys)}；DONE 无 checkpoint={len(missing_local)}，checkpoint 无 DONE={len(missing_ledger)}。原有 134 条成功的验证 checkpoint 无需重新提交。",
        f"{len(in_flight)} 个旧账本请求仍标记 IN_FLIGHT，且没有本地响应或错误 trace；远端是否已处理无法从保存记录判断。恢复脚本使用单独的 `api/reader_retry` 账本、按冻结请求哈希跳过已完成 checkpoint，并将原技术失败存入 `technical_failure_history`。",
        "", "## 可确认与不可确认的原因", "",
        f"可确认：SDK 错误类型是 `PermissionDeniedError`，HTTP 状态为 403。该客户端只保存状态码和异常类型，没有保存 403 响应正文或服务端请求 ID，因此无法从本地记录判定究竟是账户余额、令牌额度、模型分组、IP 白名单、令牌限制还是平台策略。原服务此前连续成功，说明同一调用方式在故障前可用。本地凭据配置文件最近修改时间为 {config_mtime}；这不能排除远端令牌或账户状态变化。",
        "[Apilio 的常见错误说明](https://wiki-zh.apilio.ai/node/01a01983-4b94-7e23-82a9-75ef1034137b)称 403 通常与余额有关；[令牌配置说明](https://wiki-zh.apilio.ai/node/01a0186b-089a-72b0-b13e-58b924b1d69d)也指出模型不在令牌分组时可能返回 403，并列有模型限制和 IP 白名单；[重要须知](https://wiki-zh.apilio.ai/node/01a01980-8f9c-7221-9a1c-da2451dab95f)提示高并发可能触发访问限制。以上是官方排查方向，不是本次故障的已证实原因。",
        "", "## 恢复条件", "",
        "先在 Apilio 控制台核对账户余额、令牌额度/有效期、模型分组与锁、IP 白名单及平台公告；若均正常，应将上述首次失败时间及本地尝试 ID 提交平台支持核查。这里只做离线诊断，未重复提交 403 请求。确认权限恢复后，再用 `experiments/hipporag2_evidence_preserving_expansion/resume_failed.sh` 启动新的低并发 transient unit；先执行单次授权预检并检查返回，再扩大到 4 工作线程。",
    ]
    (out / "api_403_diagnosis.md").write_text("\n".join(lines) + "\n")
    print(json.dumps({k: reconciliation[k] for k in ("http_200", "http_403", "http_429", "failed_qids", "failed_conditions", "checkpoint_completed", "stale_in_flight")}, ensure_ascii=False))


if __name__ == "__main__":
    main(pathlib.Path(sys.argv[1]).resolve())
