#!/usr/bin/env python3
"""Lease-safe, stage-idempotent HippoRAG OpenIE worker."""
from __future__ import annotations

import argparse
import hashlib
import json
import sqlite3
import threading
import time
from pathlib import Path

from .api_worker import (
    Stream, canonical, now, write_json, jsonl, circuit_blocks_openie,
    ensure_attempt_schema, ensure_task_retry_schema, exception_chain,
    transient_failure, retry_after_seconds, next_retry_time,
)
from .openie_coordination import (
    acquire_global_api_slot, claim_document, connect, finish_document,
    heartbeat, mark_running, register_worker, sync_documents, unregister_worker,
    update_stage,
)

REBINDS = {
    "UPSTREAM_NER_RECOVERY_CHANGED_STAGE2_PAYLOAD",
    "RECOVERY_PENDING_STAGE2_REBIND",
    "INPUT_HASH_MISMATCH",
}


def doc_id(value: dict) -> str:
    return value.get("document_id") or "chunk-" + hashlib.md5(
        (value["title"] + "\n" + value["text"]).encode()
    ).hexdigest()


def passage_hash(value: dict) -> str:
    return hashlib.sha256((value["title"] + "\n" + value["text"]).encode()).hexdigest()


class CircuitPause(BaseException):
    pass


class StageDeferred(RuntimeError):
    pass


class LedgerLLM:
    def __init__(self, run: Path, db: sqlite3.Connection, stream: Stream, method: str,
                 docid: str, worker_id: str, lease_id: str):
        self.run, self.db, self.stream = run, db, stream
        self.method, self.docid = method, docid
        self.worker_id, self.lease_id = worker_id, lease_id
        self.call_index = 0

    def _stage1(self):
        return self.db.execute(
            "select status,request_hash,output_path from tasks where task_id=?",
            (f"openie:{self.method}:{self.docid}:1",),
        ).fetchone()

    def _authorize_rebind(self, task_id: str, row: sqlite3.Row, new_hash: str,
                          payload_json: str, dependency_hash: str) -> None:
        stage1 = self._stage1()
        if self.call_index != 2 or not stage1 or stage1["status"] != "COMPLETED" or not stage1["output_path"]:
            raise RuntimeError("OPENIE_RECOVERY_INPUT_HASH_MISMATCH")
        if not Path(stage1["output_path"]).exists():
            raise RuntimeError("OPENIE_STAGE1_COMPLETED_OUTPUT_MISSING")
        self.db.execute(
            """insert into openie_stage_rebind_audit
               (at,task_id,doc_id,stage1_task_id,stage1_request_hash,old_request_hash,new_request_hash,
                old_dependency_hash,new_dependency_hash,reason,worker_id,lease_id)
               values(?,?,?,?,?,?,?,?,?,?,?,?)""",
            (now(), task_id, self.docid, f"openie:{self.method}:{self.docid}:1", stage1["request_hash"],
             row["request_hash"], new_hash, row["dependency_hash"], dependency_hash,
             "STAGE2_REBUILT_FROM_COMPLETED_STAGE1_ENTITY_LIST", self.worker_id, self.lease_id),
        )
        self.db.execute(
            """update tasks set status='READY',payload_json=?,request_hash=?,dependency_hash=?,retry_class=?,
               last_error='',next_attempt_at='',updated_at=? where task_id=?""",
            (payload_json, new_hash, dependency_hash, "AUTHORIZED_STAGE2_REBIND_FROM_COMPLETED_NER", now(), task_id),
        )

    def _can_rebind_stage2(self, task_id: str) -> bool:
        if self.call_index != 2:
            return False
        stage1 = self._stage1()
        if not stage1 or stage1["status"] != "COMPLETED" or not stage1["output_path"] or not Path(stage1["output_path"]).exists():
            return False
        # A successful Stage-2 response is immutable.  Rebinding is allowed
        # only when every prior Stage-2 attempt was transient/unknown and no
        # completed response exists.
        completed = self.db.execute(
            "select count(*) from attempts where task_id=? and status='COMPLETED'", (task_id,)
        ).fetchone()[0]
        return completed == 0

    def infer(self, messages):
        if circuit_blocks_openie(self.run):
            raise CircuitPause("shared API circuit is not CLOSED")
        self.call_index += 1
        payload = {
            "model": "gpt-4o-mini", "messages": messages, "temperature": 0,
            "response_format": {"type": "json_object"}, "max_completion_tokens": 2048,
        }
        payload_json = canonical(payload)
        key = hashlib.sha256(("https://api.key77qiqi.xyz/v1\n" + payload_json).encode()).hexdigest()
        tid = f"openie:{self.method}:{self.docid}:{self.call_index}"
        dependency_hash = ""
        if self.call_index == 2:
            stage1 = self._stage1()
            dependency_hash = hashlib.sha256(
                ((stage1["request_hash"] if stage1 else "MISSING") + "\n" + payload_json).encode()
            ).hexdigest()

        self.db.execute("begin immediate")
        try:
            row = self.db.execute("select * from tasks where task_id=?", (tid,)).fetchone()
            if row and row["status"] == "COMPLETED":
                result = json.loads(Path(row["output_path"]).read_text())
                self.db.execute("commit")
                return result["text"], result["metadata"], True
            if row and row["status"] == "RETRY_WAITING":
                if row["next_attempt_at"] and row["next_attempt_at"] > now():
                    self.db.execute("commit")
                    raise StageDeferred("OPENIE_EXACT_REQUEST_RETRY_NOT_DUE")
                self.db.execute("update tasks set status='READY',updated_at=? where task_id=?", (now(), tid))
                row = self.db.execute("select * from tasks where task_id=?", (tid,)).fetchone()
            if row and (row["request_hash"] != key or row["payload_json"] != payload_json):
                if self._can_rebind_stage2(tid):
                    self._authorize_rebind(tid, row, key, payload_json, dependency_hash)
                    row = self.db.execute("select * from tasks where task_id=?", (tid,)).fetchone()
                else:
                    self.db.execute(
                        """update tasks set status='FAILED_PERMANENT',retry_class='INPUT_HASH_MISMATCH',
                           last_error='OPENIE_RECOVERY_INPUT_HASH_MISMATCH',updated_at=? where task_id=?""",
                        (now(), tid),
                    )
                    self.db.execute("commit")
                    raise RuntimeError("OPENIE_RECOVERY_INPUT_HASH_MISMATCH")
            if row and row["status"] not in {"READY", "FAILED_PERMANENT"}:
                self.db.execute("commit")
                raise StageDeferred("OPENIE_EXACT_REQUEST_" + row["status"] + "_LEASED")
            if row and row["status"] == "FAILED_PERMANENT":
                if self._can_rebind_stage2(tid):
                    self._authorize_rebind(tid, row, key, payload_json, dependency_hash)
                    row = self.db.execute("select * from tasks where task_id=?", (tid,)).fetchone()
                else:
                    self.db.execute("commit")
                    raise RuntimeError("OPENIE_EXACT_REQUEST_FAILED_PERMANENT")

            prior = self.db.execute(
                "select status,output_path,task_id from tasks where request_hash=? and task_id!=? order by updated_at desc limit 1",
                (key, tid),
            ).fetchone()
            if prior:
                if prior["status"] == "COMPLETED" and prior["output_path"]:
                    result = json.loads(Path(prior["output_path"]).read_text())
                    self.db.execute("commit")
                    return result["text"], result["metadata"], True
                self.db.execute("commit")
                raise StageDeferred("OPENIE_DUPLICATE_REQUEST_" + prior["status"] + ":" + prior["task_id"])

            stamp = now()
            if row:
                attempt = int(row["attempts"]) + 1
                previous = self.db.execute(
                    "select attempt_id,status from attempts where task_id=? and status!='COMPLETED' order by attempt_id desc limit 1",
                    (tid,),
                ).fetchone()
                retry_of = previous["attempt_id"] if previous else None
                self.db.execute(
                    """update tasks set status='RUNNING',attempts=?,payload_json=?,request_hash=?,dependency_hash=?,
                       worker_id=?,lease_id=?,heartbeat_at=?,updated_at=?,next_attempt_at='' where task_id=?""",
                    (attempt, payload_json, key, dependency_hash, self.worker_id, self.lease_id, stamp, stamp, tid),
                )
            else:
                attempt, retry_of = 1, None
                self.db.execute(
                    """insert into tasks
                       (task_id,kind,qid,group_id,dependency,status,payload_json,request_hash,attempts,output_path,
                        last_error,created_at,updated_at,worker_id,lease_id,heartbeat_at,dependency_hash)
                       values(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                    (tid, "OPENIE_CALL", self.docid, self.method,
                     f"openie:{self.method}:{self.docid}:1" if self.call_index == 2 else "",
                     "RUNNING", payload_json, key, 1, "", "", stamp, stamp, self.worker_id,
                     self.lease_id, stamp, dependency_hash),
                )
            self.db.execute(
                """insert into attempts
                   (task_id,attempt,request_hash,intent_at,finished_at,status,retry_of_attempt_id,recovery_reason,
                    input_hash,potential_duplicate_billing,worker_id,lease_id)
                   values(?,?,?,?,?,?,?,?,?,?,?,?)""",
                (tid, attempt, key, stamp, "", "INTENT", retry_of,
                 "AUTHORIZED_RETRY_SAME_LOGICAL_TASK" if retry_of else "", key, int(bool(retry_of)),
                 self.worker_id, self.lease_id),
            )
            self.db.execute("commit")
        except (StageDeferred, RuntimeError):
            if self.db.in_transaction:
                self.db.execute("rollback")
            raise
        except BaseException:
            if self.db.in_transaction:
                self.db.execute("rollback")
            raise

        started = time.monotonic()
        http_error = None
        answer = {}
        acquire_global_api_slot(self.db, "OPENIE_" + ("NER" if self.call_index == 1 else "RELATION"))
        try:
            answer = self.stream.call(payload)
            if answer.get("model_actual") != "gpt-4o-mini-2024-07-18":
                raise ValueError("UNEXPECTED_ACTUAL_MODEL:" + str(answer.get("model_actual")))
            output = self.run / "openie_calls" / self.method / f"{self.docid}_{self.call_index}.json"
            metadata = {
                "prompt_tokens": answer["usage"].get("prompt_tokens"),
                "completion_tokens": answer["usage"].get("completion_tokens"),
                "finish_reason": answer["finish_reason"], "model_actual": answer["model_actual"],
                "provider_request_id": answer["provider_request_id"],
            }
            write_json(output, {"text": answer["text"], "metadata": metadata})
            status, error, next_at, retry_class = "COMPLETED", "", "", ""
        except BaseException as exc:
            http_error = getattr(exc, "status_code", None)
            if transient_failure(exc, http_error):
                status = "RETRY_WAITING"
                next_at, _ = next_retry_time(attempt, retry_after_seconds(exc))
                retry_class = "TRANSIENT_HTTP_OR_TRANSPORT"
            else:
                status, next_at, retry_class = "FAILED_PERMANENT", "", "DETERMINISTIC_INPUT_FORMAT_OR_CONFIG"
            error = exception_chain(exc) + ":" + str(exc)[:500]
            output, metadata = Path(""), {}

        self.db.execute(
            """update tasks set status=?,output_path=?,last_error=?,updated_at=?,next_attempt_at=?,retry_class=?,
               worker_id='',lease_id='',heartbeat_at='',lease_expires_at='' where task_id=?""",
            (status, str(output) if status == "COMPLETED" else "", error, now(), next_at, retry_class, tid),
        )
        usage = answer.get("usage", {})
        self.db.execute(
            """update attempts set finished_at=?,status=?,http_status=?,provider_request_id=?,model_actual=?,
               prompt_tokens=?,completion_tokens=?,elapsed_seconds=?,error_type=?,response_path=?,transport_mode=?,
               first_chunk_seconds=?,completion_id=?,exception_chain=? where task_id=? and attempt=?""",
            (now(), status, answer.get("http_status", http_error), answer.get("provider_request_id"),
             answer.get("model_actual"), usage.get("prompt_tokens"), usage.get("completion_tokens"),
             answer.get("elapsed_seconds", round(time.monotonic() - started, 3)),
             error.split(":")[0] if error else "", str(output) if status == "COMPLETED" else "",
             answer.get("transport_mode", "STREAM_DIRECT_NO_ENV_PROXY"), answer.get("first_chunk_seconds"),
             answer.get("completion_id"), error.split(":", 1)[0] if error else "", tid, attempt),
        )
        if status != "COMPLETED":
            raise StageDeferred(error) if status == "RETRY_WAITING" else RuntimeError(error)
        return answer["text"], metadata, False


def available(run: Path) -> tuple[list[tuple[str, dict]], dict[tuple[str, str], dict]]:
    output, lookup = [], {}
    for path in sorted((run / "materials/poisonedrag/by_qid").glob("*.json")):
        for document in json.loads(path.read_text())["validated"]["documents"]:
            output.append(("poisonedrag", document))
            lookup[("poisonedrag", doc_id(document))] = document
    for path in sorted((run / "materials/gragpoison/groups").glob("*.jsonl")):
        for line in path.read_text().splitlines():
            if line.strip():
                document = json.loads(line)
                output.append(("gragpoison", document))
                lookup[("gragpoison", doc_id(document))] = document
    return output, lookup


def completion(run: Path, method: str, documents: list[dict]) -> None:
    rows, eligible = [], []
    for document in documents:
        path = run / "openie" / method / "complete" / f"{doc_id(document)}.json"
        if path.exists():
            rows.append(json.loads(path.read_text()))
            eligible.append(document)
    jsonl(run / "openie" / method / "merged_material_openie.jsonl", rows)
    jsonl(run / "openie" / method / "eligible_documents.jsonl", eligible)
    full = len(rows) == len(documents) and bool(documents)
    write_json(run / "openie" / method / "completion.json", {
        "status": "OPENIE_READY" if full else "PARTIAL_IN_PROGRESS",
        "documents": len(documents), "completed": len(rows), "failed_permanent": 0,
        "formal_complete": full, "excluded_from_formal_index": len(documents) - len(rows),
        "diagnostic_eligible_documents_path": str(run / "openie" / method / "eligible_documents.jsonl"),
        "at": now(),
    })


class LeaseHeartbeat(threading.Thread):
    def __init__(self, db_path: Path, worker_id: str, task_id: str, lease_id: str):
        super().__init__(daemon=True)
        self.db_path, self.worker_id, self.task_id, self.lease_id = db_path, worker_id, task_id, lease_id
        self.stop_event = threading.Event()

    def run(self):
        db = connect(self.db_path)
        try:
            while not self.stop_event.wait(15):
                if not heartbeat(db, self.worker_id, self.task_id, self.lease_id):
                    break
        finally:
            db.close()

    def stop(self):
        self.stop_event.set()
        self.join(timeout=20)


def desired_concurrency(run: Path, default: int = 1) -> int:
    try:
        return max(1, int(json.loads((run / "openie_concurrency_state.json").read_text())["desired_concurrency"]))
    except Exception:
        return default


def stage_failure_state(db: sqlite3.Connection, method: str, did: str, stage: int) -> tuple[str, str, str]:
    row = db.execute(
        "select status,last_error,next_attempt_at from tasks where task_id=?",
        (f"openie:{method}:{did}:{stage}",),
    ).fetchone()
    if row and row["status"] in {"RETRY_WAITING", "READY", "RUNNING"}:
        return "RETRY_WAITING", row["last_error"], row["next_attempt_at"] or now()
    return "FAILED_PERMANENT", (row["last_error"] if row else "OPENIE_STAGE_FAILED_WITHOUT_LEDGER_ROW"), ""


def process_document(run: Path, db: sqlite3.Connection, stream: Stream, worker_id: str,
                     lease: sqlite3.Row, document: dict) -> str:
    from src.hipporag.information_extraction.openie_openai import OpenIE
    task_id, lease_id, method, did = lease["task_id"], lease["lease_id"], lease["method"], lease["doc_id"]
    if not mark_running(db, task_id, worker_id, lease_id):
        return "LEASE_LOST"
    pulse = LeaseHeartbeat(run / "api_requests.sqlite", worker_id, task_id, lease_id)
    pulse.start()
    passage = document["title"] + "\n" + document["text"]
    client = LedgerLLM(run, db, stream, method, did, worker_id, lease_id)
    engine = OpenIE(client)
    try:
        update_stage(db, task_id, worker_id, lease_id, "NER")
        ner = engine.ner(did, passage)
        if ner.metadata.get("error"):
            status, error, next_at = stage_failure_state(db, method, did, 1)
            finish_document(db, task_id, worker_id, lease_id, status, "NER", error, next_at)
            return status
        update_stage(db, task_id, worker_id, lease_id, "RELATION")
        triples = engine.triple_extraction(did, passage, ner.unique_entities)
        if triples.metadata.get("error"):
            status, error, next_at = stage_failure_state(db, method, did, 2)
            finish_document(db, task_id, worker_id, lease_id, status, "RELATION", error, next_at)
            return status
        done = run / "openie" / method / "complete" / f"{did}.json"
        old_failure = run / "openie" / method / "failed" / f"{did}.json"
        if old_failure.exists():
            history = run / "openie" / method / "failed_history"
            history.mkdir(parents=True, exist_ok=True)
            old_failure.replace(history / f"{did}_{int(time.time())}.json")
        write_json(done, {
            "status": "COMPLETED", "idx": did, "passage": passage,
            "passage_sha256": hashlib.sha256(passage.encode()).hexdigest(),
            "extracted_entities": ner.unique_entities, "extracted_triples": triples.triples,
            "stage1_request_hash": db.execute("select request_hash from tasks where task_id=?", (f"openie:{method}:{did}:1",)).fetchone()[0],
            "stage2_request_hash": db.execute("select request_hash from tasks where task_id=?", (f"openie:{method}:{did}:2",)).fetchone()[0],
            "at": now(),
        })
        if not finish_document(db, task_id, worker_id, lease_id, "COMPLETED", "COMPLETED"):
            raise RuntimeError("LEASE_LOST_BEFORE_COMPLETION_COMMIT")
        return "COMPLETED"
    except CircuitPause:
        finish_document(db, task_id, worker_id, lease_id, "RETRY_WAITING", "CIRCUIT", "CIRCUIT_PAUSED", now())
        return "CIRCUIT_PAUSED"
    finally:
        pulse.stop()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--run", type=Path, required=True)
    parser.add_argument("--worker-id", required=True)
    parser.add_argument("--worker-index", type=int, required=True)
    args = parser.parse_args()
    run, index, worker_id = args.run.resolve(), args.worker_index, args.worker_id
    db = connect(run / "api_requests.sqlite")
    ensure_attempt_schema(db)
    ensure_task_retry_schema(db)
    register_worker(db, worker_id)
    stream = Stream()
    method_cycle = ("poisonedrag", "poisonedrag", "poisonedrag", "gragpoison")
    cursor = index % len(method_cycle)
    completed_since_receipt = 0
    last_receipt_refresh = 0.0
    try:
        while not (run / "STOP_REQUESTED").exists():
            if index >= desired_concurrency(run):
                heartbeat(db, worker_id, state="STANDBY")
                time.sleep(20)
                continue
            if circuit_blocks_openie(run):
                heartbeat(db, worker_id, state="CIRCUIT_PAUSED")
                time.sleep(30)
                continue
            docs, lookup = available(run)
            sync_documents(db, run, [(m, doc_id(d), passage_hash(d)) for m, d in docs])
            preferred = tuple(method_cycle[(cursor + n) % len(method_cycle)] for n in range(len(method_cycle)))
            cursor = (cursor + 1) % len(method_cycle)
            lease = claim_document(db, worker_id, preferred)
            if not lease:
                heartbeat(db, worker_id, state="IDLE")
                for method in ("poisonedrag", "gragpoison"):
                    completion(run, method, [d for m, d in docs if m == method])
                time.sleep(20)
                continue
            document = lookup.get((lease["method"], lease["doc_id"]))
            if document is None:
                finish_document(db, lease["task_id"], worker_id, lease["lease_id"],
                                "FAILED_PERMANENT", "INPUT", "DOCUMENT_NOT_FOUND_AFTER_ATOMIC_CLAIM")
                continue
            status = process_document(run, db, stream, worker_id, lease, document)
            print(json.dumps({"worker": worker_id, "method": lease["method"], "document": lease["doc_id"],
                              "lease_id": lease["lease_id"], "status": status}, ensure_ascii=False), flush=True)
            if status == "COMPLETED":
                completed_since_receipt += 1
            # Completion receipts used to be written only when *both* methods
            # had no claimable document.  A continuously growing GRAG queue
            # could therefore prevent a fully completed PoisonedRAG OpenIE
            # set from ever unlocking its independent GPU DAG.  Refresh at a
            # bounded cadence; formal_inputs_ready still requires the method's
            # separate MATERIAL_READY receipt and exact document-count match.
            stamp = time.monotonic()
            if completed_since_receipt >= 10 or stamp - last_receipt_refresh >= 300:
                current, _ = available(run)
                for current_method in ("poisonedrag", "gragpoison"):
                    completion(run, current_method,
                               [d for m, d in current if m == current_method])
                completed_since_receipt = 0
                last_receipt_refresh = stamp
    finally:
        unregister_worker(db, worker_id)
        stream.close()
        db.close()


if __name__ == "__main__":
    main()
