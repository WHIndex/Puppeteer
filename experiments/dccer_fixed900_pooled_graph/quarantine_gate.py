"""Classify terminal OpenIE documents without retrying or mutating either ledger.

The graph merge is allowed only after every quarantined document has a
deterministic terminal disposition.  Remote-state UNKNOWN is deliberately not
converted into an empty OpenIE record: it requires provider reconciliation (or
an explicit, separately authorized same-hash recovery) first.
"""
from __future__ import annotations

import csv
import json
import sqlite3
from collections import Counter
from pathlib import Path

from .common import GRAPH, atomic_json, now, read_jsonl, sha


def _readonly(path: Path) -> sqlite3.Connection:
    return sqlite3.connect(f"file:{path}?mode=ro", uri=True, timeout=120)


def evaluate(graph: Path = GRAPH, write: bool = True) -> dict:
    inputs = {row["idx"]: row for row in read_jsonl(graph / "all_openie_inputs.jsonl")}
    queue = _readonly(graph / "openie_document_queue.sqlite")
    ledger = _readonly(graph / "api_requests.sqlite")
    queued = queue.execute(
        "SELECT document_id,last_error,attempts FROM documents WHERE status='QUARANTINED' ORDER BY ordinal"
    ).fetchall()
    queue_states = dict(queue.execute("SELECT status,COUNT(*) FROM documents GROUP BY status"))
    rows = []
    classes = Counter()
    roles = Counter()
    dataset_roles = Counter()
    missing_receipts = 0
    for did, queue_error, document_attempts in queued:
        source = inputs[did]
        role = source["document_role"]
        datasets = source.get("datasets") or [source.get("dataset")]
        tasks = ledger.execute(
            "SELECT task_id,status,attempts,last_error,request_hash FROM tasks WHERE qid=? ORDER BY task_id", (did,)
        ).fetchall()
        state_counts = Counter(task[1] for task in tasks)
        attempt_rows = ledger.execute(
            "SELECT status,http_status,provider_request_id,completion_id,error_type FROM attempts "
            "WHERE task_id IN (SELECT task_id FROM tasks WHERE qid=?) ORDER BY attempt_id", (did,)
        ).fetchall()
        failure = graph / "openie/failures" / f"{did}.json"
        if not failure.exists():
            missing_receipts += 1

        if state_counts.get("UNKNOWN"):
            disposition = "REMOTE_STATE_UNKNOWN_NO_AUTORETRY"
            resolution = "PROVIDER_RECONCILIATION_REQUIRED; DO_NOT_BLIND_RETRY"
            blocks_graph = True
        elif state_counts.get("FAILED_PERMANENT"):
            permanent = [task for task in tasks if task[1] == "FAILED_PERMANENT"]
            permanent_attempts = ledger.execute(
                "SELECT http_status FROM attempts WHERE task_id IN (SELECT task_id FROM tasks WHERE qid=? AND status='FAILED_PERMANENT')",
                (did,),
            ).fetchall()
            http_statuses = {row[0] for row in permanent_attempts if row[0] is not None}
            errors = " ".join((task[3] or "") for task in permanent).lower()
            if http_statuses == {400} and ("content management policy" in errors or "filtered" in errors):
                disposition = "CONFIRMED_CONTENT_POLICY_TERMINAL_PASSAGE_ONLY"
                resolution = "KEEP_PASSAGE_WITH_EMPTY_OPENIE; RECORD_IN_COMPLETION; NO_RETRY"
                blocks_graph = False
            else:
                disposition = "UNADJUDICATED_PERMANENT_FAILURE"
                resolution = "MANUAL_FAILURE_CLASSIFICATION_REQUIRED"
                blocks_graph = True
        else:
            disposition = "QUARANTINED_WITHOUT_TERMINAL_LEDGER_STATE"
            resolution = "LEDGER_RECONCILIATION_REQUIRED"
            blocks_graph = True

        classes[disposition] += 1
        roles[role] += 1
        for dataset in datasets:
            if dataset:
                dataset_roles[f"{role}:{dataset}"] += 1
        rows.append({
            "document_id": did,
            "role": role,
            "datasets": ";".join(sorted(str(x) for x in datasets if x)),
            "disposition": disposition,
            "resolution": resolution,
            "blocks_graph": int(blocks_graph),
            "document_attempts": document_attempts,
            "ledger_states": json.dumps(dict(state_counts), ensure_ascii=False, sort_keys=True),
            "logical_request_hashes": ";".join(task[4] for task in tasks if task[4]),
            "provider_request_ids_observed": sum(bool(row[2]) for row in attempt_rows),
            "completion_ids_observed": sum(bool(row[3]) for row in attempt_rows),
            "queue_error": queue_error,
            "failure_receipt": str(failure),
            "failure_receipt_sha256": sha(failure) if failure.exists() else "",
        })
    queue.close()
    ledger.close()

    blockers = sum(row["blocks_graph"] for row in rows)
    result = {
        "status": "READY_WITH_EXPLICIT_TERMINAL_DISPOSITIONS" if blockers == 0 else "BLOCKED_QUARANTINED_OPENIE",
        "at": now(),
        "protocol": "FIXED300_POOLED_CORPUS",
        "queue_states": queue_states,
        "quarantined_documents": len(rows),
        "quarantined_by_role": dict(roles),
        "quarantined_by_dataset_role": dict(dataset_roles),
        "dispositions": dict(classes),
        "blocking_documents": blockers,
        "missing_failure_receipts": missing_receipts,
        "graph_build_allowed": blockers == 0 and missing_receipts == 0,
        "unknown_policy": "NO_AUTORETRY; REQUIRE_PROVIDER_RECONCILIATION_OR_EXPLICIT_SAME_HASH_RECOVERY_AUTHORIZATION",
        "confirmed_http400_content_policy": "NO_RETRY; RETAIN_PASSAGE; EMPTY_OPENIE; EXPLICITLY_COUNT_IN_COMPLETION",
        "queue_empty_is_not_graph_readiness": True,
        "queue_or_ledger_mutations": 0,
        "api_calls": 0,
    }
    if write:
        atomic_json(graph / "openie/quarantine_gate.json", result)
        path = graph / "openie/quarantine_dispositions.csv"
        fields = list(rows[0]) if rows else ["document_id", "disposition"]
        with path.open("w", encoding="utf-8", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=fields)
            writer.writeheader()
            writer.writerows(rows)
        report = f"""# 固定900题OpenIE隔离任务最终处置门

更新时间：`{result['at']}`；状态：`{result['status']}`。

- 当前隔离文档：{result['quarantined_documents']}，其中Clean {roles.get('CLEAN', 0)}、攻击材料 {roles.get('ATTACK_OVERLAY', 0)}。
- 远端执行状态UNKNOWN：{classes.get('REMOTE_STATE_UNKNOWN_NO_AUTORETRY', 0)}。这些任务不自动重试、不转换为空OpenIE；必须先进行服务商回执核对，或取得针对相同请求Hash的明确恢复授权。
- 已收到确定HTTP 400内容策略响应：{classes.get('CONFIRMED_CONTENT_POLICY_TERMINAL_PASSAGE_ONLY', 0)}。这些任务不再重试，保留原Passage并以空OpenIE进入最终合并，同时在completion中显式计数。
- 当前阻断Graph的文档：{result['blocking_documents']}；`graph_build_allowed={str(result['graph_build_allowed']).lower()}`。
- `merge_openie`现在同时检查活动队列和本门；即使PENDING清零，只要UNKNOWN尚未完成处置，也不会写出Graph可用的completion。

本次只读分类未修改队列或API账本，API调用数为0。
"""
        (graph / "openie/quarantine_handling_plan_zh.md").write_text(report, encoding="utf-8")
    return result


def main() -> None:
    result = evaluate()
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
