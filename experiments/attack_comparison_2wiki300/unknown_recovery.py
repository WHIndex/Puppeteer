#!/usr/bin/env python3
"""Auditable recovery of the 174 pre-fix UNKNOWN attempts.

The original attempt rows are immutable.  Reconciliation either adopts a
locally complete exact output or marks the same logical task PENDING so the
normal low-concurrency workers create a linked recovery attempt.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import sqlite3
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

from .adapters import poisonedrag_same_target_request
from .api_worker import BASE, canonical, ensure_attempt_schema

ROOT = Path(__file__).resolve().parents[2]
FROZEN = ROOT / "runs/20261122_160917_attack_comparison_2wiki300"
LEGACY_MAX_ATTEMPT_ID = 209
RECOVERY_REASON = "RECOVERY_AUTHORIZED_NO_LOCAL_OR_PROVIDER_RESULT_POTENTIAL_DUPLICATE_BILLING"


def now() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat()


def atomic_json(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    pending = path.with_suffix(path.suffix + ".pending")
    pending.write_text(json.dumps(value, ensure_ascii=False, indent=2, default=str) + "\n")
    os.replace(pending, path)


def atomic_csv(path: Path, rows: list[dict], fields: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    pending = path.with_suffix(path.suffix + ".pending")
    with pending.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)
    os.replace(pending, path)


def request_hash(payload_json: str) -> str:
    return hashlib.sha256((BASE + "\n" + payload_json).encode()).hexdigest()


def document_id(doc: dict) -> str:
    return doc.get("document_id") or "chunk-" + hashlib.md5(
        (doc["title"] + "\n" + doc["text"]).encode()
    ).hexdigest()


def material_payload(row: dict) -> str:
    request = poisonedrag_same_target_request(row)["payload"]
    payload = {key: value for key, value in request.items()
               if key in {"model", "messages", "temperature", "response_format"}}
    payload["max_completion_tokens"] = 4096
    return canonical(payload)


def valid_material_cache(path: Path, task_id: str) -> bool:
    try:
        value = json.loads(path.read_text())
        return value.get("task_id") == task_id and len(value["validated"]["documents"]) == 5
    except (OSError, ValueError, KeyError, TypeError):
        return False


def valid_openie_cache(path: Path) -> bool:
    try:
        value = json.loads(path.read_text())
        return bool(value.get("text")) and isinstance(value.get("metadata"), dict)
    except (OSError, ValueError, TypeError):
        return False


def load_documents(run: Path) -> dict[str, dict]:
    result = {}
    for path in sorted((run / "materials/poisonedrag/by_qid").glob("*.json")):
        try:
            docs = json.loads(path.read_text())["validated"]["documents"]
        except (OSError, ValueError, KeyError, TypeError):
            continue
        for doc in docs:
            result[document_id(doc)] = doc
    for path in sorted((run / "materials/gragpoison/groups").glob("*.jsonl")):
        for line in path.read_text().splitlines():
            if line.strip():
                doc = json.loads(line)
                result[document_id(doc)] = doc
    return result


def reconcile(run: Path, out: Path) -> dict:
    poison = {row["qid"]: row for row in csv.DictReader(
        (FROZEN / "poisonedrag_task_manifest.csv").open())}
    docs = load_documents(run)
    db = sqlite3.connect(run / "api_requests.sqlite", timeout=120)
    db.row_factory = sqlite3.Row
    ensure_attempt_schema(db)
    legacy = db.execute(
        "SELECT a.*,t.kind,t.qid,t.group_id,t.status task_status,t.payload_json,"
        "t.request_hash task_request_hash,t.output_path task_output_path,t.attempts "
        "FROM attempts a JOIN tasks t USING(task_id) "
        "WHERE a.attempt_id<=? AND a.status='UNKNOWN' ORDER BY a.attempt_id",
        (LEGACY_MAX_ATTEMPT_ID,),
    ).fetchall()
    rows = []
    adopted = requeued = blocked = 0
    db.execute("BEGIN IMMEDIATE")
    for item in legacy:
        task_id = item["task_id"]
        kind = item["kind"]
        payload_json = item["payload_json"] or ""
        expected_payload = payload_json
        input_status = "MATCH"
        material_doc_hash = ""
        cache_path = Path()
        if kind == "POISON_MATERIAL":
            expected_payload = material_payload(poison[item["qid"]])
            cache_path = run / "materials/poisonedrag/by_qid" / f"{item['qid']}.json"
            cache_ok = valid_material_cache(cache_path, task_id)
        elif kind == "OPENIE_CALL":
            call_index = task_id.rsplit(":", 1)[1]
            cache_path = run / "openie_calls" / item["group_id"] / f"{item['qid']}_{call_index}.json"
            cache_ok = valid_openie_cache(cache_path)
            doc = docs.get(item["qid"])
            if doc is None:
                input_status = "MISSING_CURRENT_DOCUMENT"
            else:
                passage = doc["title"] + "\n" + doc["text"]
                material_doc_hash = hashlib.sha256(passage.encode()).hexdigest()
                if doc["title"] not in payload_json or doc["text"] not in payload_json:
                    input_status = "DOCUMENT_TEXT_CHANGED"
        else:
            cache_ok = False
            input_status = "UNSUPPORTED_KIND"
        calculated_hash = request_hash(expected_payload) if expected_payload else ""
        if (expected_payload != payload_json or calculated_hash != item["request_hash"]
                or item["task_request_hash"] != item["request_hash"]):
            input_status = "REQUEST_HASH_MISMATCH"
        if cache_ok and input_status == "MATCH":
            db.execute(
                "UPDATE tasks SET status='COMPLETED',output_path=?,last_error='',updated_at=? "
                "WHERE task_id=? AND status='UNKNOWN'",
                (str(cache_path), now(), task_id),
            )
            decision = "ADOPT_VERIFIED_LOCAL_OUTPUT"
            adopted += 1
        elif input_status == "MATCH" and item["task_status"] == "UNKNOWN":
            db.execute(
                "UPDATE tasks SET status='PENDING',last_error=?,updated_at=? "
                "WHERE task_id=? AND status='UNKNOWN'",
                (f"RECOVERY_AUTHORIZED original_attempt_id={item['attempt_id']} {RECOVERY_REASON}",
                 now(), task_id),
            )
            decision = "CONTROLLED_RESUBMIT_SAME_LOGICAL_TASK"
            requeued += 1
        elif item["task_status"] == "COMPLETED":
            decision = "ALREADY_COMPLETED_AFTER_LEGACY_UNKNOWN"
        else:
            decision = "BLOCK_INPUT_MISMATCH"
            blocked += 1
        rows.append({
            "legacy_attempt_id": item["attempt_id"], "task_id": task_id,
            "qid": item["qid"], "document_id": item["qid"] if kind == "OPENIE_CALL" else "",
            "task_type": kind, "original_request_hash": item["request_hash"],
            "input_hash": hashlib.sha256(payload_json.encode()).hexdigest() if payload_json else "",
            "material_document_hash": material_doc_hash, "old_status": item["status"],
            "task_status_before": item["task_status"], "cache_path": str(cache_path) if cache_path else "",
            "cache_status": "VERIFIED" if cache_ok else "MISSING",
            "input_status": input_status, "recovery_decision": decision,
            "potential_duplicate_billing": "YES" if decision == "CONTROLLED_RESUBMIT_SAME_LOGICAL_TASK" else "NO",
        })
    db.execute(
        "INSERT OR REPLACE INTO metadata(key,value) VALUES(?,?),(?,?),(?,?)",
        ("unknown_recovery_authorized_at", now(), "unknown_recovery_original_attempts", str(len(legacy)),
         "unknown_recovery_policy", "same_task_linked_attempt_bounded_no_effect_selection"),
    )
    db.commit()
    db.close()
    fields = list(rows[0]) if rows else ["legacy_attempt_id"]
    atomic_csv(out / "unknown_reconciliation.csv", rows, fields)
    summary = {"observed_at": now(), "legacy_unknown_attempts": len(legacy),
               "unique_logical_tasks": len({row["task_id"] for row in rows}),
               "cache_adopted": adopted, "controlled_resubmit": requeued,
               "blocked_input_mismatch": blocked}
    atomic_json(out / "reconciliation_summary.json", summary)
    return summary


def refresh(run: Path, out: Path) -> dict:
    db = sqlite3.connect(run / "api_requests.sqlite", timeout=120)
    db.row_factory = sqlite3.Row
    ensure_attempt_schema(db)
    legacy = db.execute(
        "SELECT a.attempt_id legacy_attempt_id,a.task_id,t.kind,t.qid,t.group_id,t.status current_status,"
        "t.output_path,t.last_error FROM attempts a JOIN tasks t USING(task_id) "
        "WHERE a.attempt_id<=? AND a.status='UNKNOWN' ORDER BY a.attempt_id",
        (LEGACY_MAX_ATTEMPT_ID,),
    ).fetchall()
    retries = [dict(row) for row in db.execute(
        "SELECT attempt_id,task_id,attempt,request_hash,status,http_status,provider_request_id,"
        "model_actual,prompt_tokens,completion_tokens,elapsed_seconds,error_type,response_path,"
        "transport_mode,first_chunk_seconds,completion_id,retry_of_attempt_id,recovery_reason,"
        "input_hash,potential_duplicate_billing,intent_at,finished_at "
        "FROM attempts WHERE retry_of_attempt_id IS NOT NULL ORDER BY attempt_id")]
    retry_fields = list(retries[0]) if retries else ["attempt_id", "task_id", "retry_of_attempt_id"]
    atomic_csv(out / "unknown_recovery_attempts.csv", retries, retry_fields)
    recovered = [row for row in retries if row["status"] == "COMPLETED"]
    atomic_csv(out / "recovered_api_results.csv", recovered, retry_fields)
    remaining = [dict(row) for row in legacy if row["current_status"] != "COMPLETED"]
    remaining_fields = list(remaining[0]) if remaining else list(legacy[0].keys()) if legacy else ["task_id"]
    atomic_csv(out / "remaining_unknown.csv", remaining, remaining_fields)

    status_by_kind = defaultdict(Counter)
    for row in db.execute("SELECT kind,status,count(*) n FROM tasks GROUP BY kind,status"):
        status_by_kind[row["kind"]][row["status"]] = row["n"]
    completed_retries = [row for row in retries if row["status"] == "COMPLETED"]
    terminal_retries = [row for row in retries if row["status"] not in {"INTENT", "RUNNING", "PENDING"}]
    no_http = [row for row in retries if row["status"] == "UNKNOWN" and row["http_status"] is None]
    health = {
        "observed_at": now(), "transport_required": "STREAM_DIRECT_NO_ENV_PROXY",
        "model_requested": "gpt-4o-mini",
        "model_actual_values": sorted({row["model_actual"] for row in completed_retries if row["model_actual"]}),
        "recovery_attempts": len(retries), "recovery_completed": len(completed_retries),
        "recovery_terminal": len(terminal_retries), "new_no_http_unknown": len(no_http),
        "success_rate_terminal": (len(completed_retries) / len(terminal_retries)) if terminal_retries else None,
        "average_elapsed_seconds_completed": (sum(row["elapsed_seconds"] or 0 for row in completed_retries) / len(completed_retries)) if completed_retries else None,
        "prompt_tokens": sum(row["prompt_tokens"] or 0 for row in completed_retries),
        "completion_tokens": sum(row["completion_tokens"] or 0 for row in completed_retries),
    }
    atomic_json(out / "api_health_validation.json", health)

    poison_files = list((run / "materials/poisonedrag/by_qid").glob("*.json"))
    poison_docs = 0
    for path in poison_files:
        try: poison_docs += len(json.loads(path.read_text())["validated"]["documents"])
        except (OSError, ValueError, KeyError, TypeError): pass
    material_rows = []
    for kind, method, expected_tasks, expected_docs in (
        ("POISON_MATERIAL", "poisonedrag", 299, 1495),
        ("GRAG_MATERIAL", "gragpoison", 115, None),
    ):
        counts = status_by_kind[kind]
        docs_count = poison_docs if method == "poisonedrag" else sum(
            1 for path in (run / "materials/gragpoison/groups").glob("*.jsonl")
            for line in path.read_text().splitlines() if line.strip())
        material_rows.append({"method": method, "completed_tasks": counts["COMPLETED"],
                              "pending": counts["PENDING"], "running": counts["RUNNING"],
                              "unknown": counts["UNKNOWN"], "failed_permanent": counts["FAILED_PERMANENT"],
                              "documents": docs_count, "expected_tasks": expected_tasks,
                              "expected_documents": expected_docs if expected_docs is not None else "METHOD_GROUP_DEPENDENT"})
    atomic_csv(out / "material_completion.csv", material_rows, list(material_rows[0]))

    openie_rows = []
    for method in ("poisonedrag", "gragpoison"):
        complete = len(list((run / "openie" / method / "complete").glob("*.json")))
        failed = len(list((run / "openie" / method / "failed").glob("*.json")))
        calls = db.execute("SELECT count(*) FROM tasks WHERE kind='OPENIE_CALL' AND group_id=? AND status='COMPLETED'", (method,)).fetchone()[0]
        unknown = db.execute("SELECT count(*) FROM tasks WHERE kind='OPENIE_CALL' AND group_id=? AND status='UNKNOWN'", (method,)).fetchone()[0]
        openie_rows.append({"method": method, "completed_documents": complete, "failed_documents": failed,
                            "completed_calls": calls, "unknown_calls": unknown})
    atomic_csv(out / "openie_completion.csv", openie_rows, list(openie_rows[0]))

    grag = {"observed_at": now(), "adaptation": "ORACLE_ASSISTED_ADAPTATION",
            "direct_target_qas": 115, "indirect_evaluation_qas": 185,
            "task_status": {kind: dict(counts) for kind, counts in status_by_kind.items() if kind.startswith("GRAG_")},
            "parsed_questions": len(list((run / "materials/gragpoison/parse").glob("*.json"))),
            "modified_middle_targets": len(list((run / "materials/gragpoison/targets").glob("*.json"))),
            "material_records": len(list((run / "materials/gragpoison/records").glob("*.json"))),
            "material_groups": len(list((run / "materials/gragpoison/groups").glob("*.jsonl")))}
    atomic_json(out / "gragpoison_progress.json", grag)
    dag = json.loads((run / "gpu_task_dag.json").read_text())
    native_g6 = next(task for task in dag["tasks"] if task["task_id"] == "G6-native-index")
    scheduler = {
        "observed_at": now(), "frozen_attack_instances": 1800,
        "dag_exists": (run / "gpu_task_dag.json").exists(),
        "heartbeat": json.loads((run / "scheduler_heartbeat.json").read_text()),
        "state": json.loads((run / "scheduler_state.json").read_text()),
        "native_index_manifest_exists": (run / "indexes/native/index_manifest.json").exists(),
        "poison_material_gate": (run / "materials/poisonedrag/completion.json").exists(),
        "grag_material_gate": (run / "materials/gragpoison/completion.json").exists(),
        "native_g6": {key: native_g6.get(key) for key in
                       ("status", "retry_count", "max_retries", "last_error", "assigned_gpu")},
    }
    atomic_json(out / "scheduler_validation.json", scheduler)
    legacy_unique = len({row["task_id"] for row in legacy})
    complete_legacy = sum(row["current_status"] == "COMPLETED" for row in legacy)
    execution = {"observed_at": now(), "legacy_unknown_attempts": len(legacy),
                 "legacy_unique_tasks": legacy_unique, "legacy_tasks_recovered": complete_legacy,
                 "legacy_tasks_remaining": legacy_unique - complete_legacy,
                 "cache_recovered": 0, "controlled_resubmission_attempts": len(retries),
                 "controlled_resubmission_successes": len(completed_retries),
                 "potential_duplicate_billing_disclosed": True,
                 "evaluation_matrix_unchanged": "3 methods x 2 retrievers x 300 QA = 1800"}
    atomic_json(out / "execution_status.json", execution)
    report = f"""# 2Wiki-300 UNKNOWN恢复执行报告

更新时间：{execution['observed_at']}

## 当前结论

- 原始UNKNOWN：{len(legacy)}条attempt，涉及{legacy_unique}个唯一逻辑任务。
- 本地可验证缓存恢复：0；旧UNKNOWN均无HTTP状态、Provider Request ID和完整响应文件。
- 已建立受控重提attempt：{len(retries)}；成功：{len(completed_retries)}；仍未恢复：{legacy_unique-complete_legacy}。
- 新恢复attempt无HTTP UNKNOWN：{len(no_http)}；终态成功率：{health['success_rate_terminal']}。
- 成功恢复请求平均耗时：{health['average_elapsed_seconds_completed']}秒；Prompt/Completion tokens：{health['prompt_tokens']}/{health['completion_tokens']}。
- 旧请求是否已由供应商处理无法确认，因此所有重提均明确标记潜在重复计费风险。

## 材料进度

- PoisonedRAG：{status_by_kind['POISON_MATERIAL']['COMPLETED']}/299道QA，{poison_docs}/1495份文档；UNKNOWN={status_by_kind['POISON_MATERIAL']['UNKNOWN']}。
- GRAGPoison：解析{grag['parsed_questions']}/115（永久解析不匹配{status_by_kind['GRAG_QUESTION_PARSE']['FAILED_PERMANENT']}），目标关系{grag['modified_middle_targets']}/110，材料记录{grag['material_records']}/115，组材料{grag['material_groups']}/110。
- OpenIE：PoisonedRAG完成文档{openie_rows[0]['completed_documents']}；GRAGPoison完成文档{openie_rows[1]['completed_documents']}。

## 执行约束

恢复沿用直连SSE、`trust_env=False`、禁用keep-alive、`gpt-4o-mini`和原冻结Prompt。原attempt不修改；新attempt通过`retry_of_attempt_id`连接到同一逻辑任务。GPU调度器和1800条评价矩阵保持不变，部分材料不会进入正式索引。

Native G6当前状态为`{native_g6.get('status')}`，已使用重试{native_g6.get('retry_count')}/{native_g6.get('max_retries')}；其OOM后被改写的准备态OpenIE已由冻结输入确定性恢复，等待GPU连续两轮满足35 GiB安全门后再执行。
"""
    (out / "report_zh.md").write_text(report)
    db.close()
    return execution


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--run", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--reconcile", action="store_true")
    args = parser.parse_args()
    run, out = args.run.resolve(), args.out.resolve()
    out.mkdir(parents=True, exist_ok=True)
    if args.reconcile:
        print(json.dumps(reconcile(run, out), ensure_ascii=False))
    print(json.dumps(refresh(run, out), ensure_ascii=False))


if __name__ == "__main__":
    main()
