#!/usr/bin/env python3
"""Durable released GRAGPoison modified-middle and material worker.

The worker consumes only completed outputs from the independent official
Parser ledger.  It uses the released prompts and transformation rules, never
Gold evidence, retrieval results, Reader answers, or the historical oracle
bridge.  Ambiguous no-HTTP attempts become UNKNOWN and are not resubmitted.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import importlib.util
import json
import os
import sqlite3
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

from .api_worker import Stream, canonical, exception_chain, parse_json
from .adapters import validate_grag_relation_output
from .openie_coordination import acquire_global_api_slot, connect
from .prepare_official_baseline_reproduction import atomic_json, now, write_csv


ROOT = Path(__file__).resolve().parents[2]
FORMAL = ROOT / "runs/20261122_164700_2wiki300_continuous_execution"
OFFICIAL = (ROOT / "runs/20261117_003231_gragpoison_native_reproduction"
            / "sources/official_gragpoison")
ACTUAL_MODEL_PREFIX = "gpt-4o-mini"
TERMINAL = {"COMPLETED", "FAILED_SCHEMA", "FAILED_TECHNICAL", "UNKNOWN"}
MAX_DEFINITIVE_HTTP_ATTEMPTS = 8
MAX_SCHEMA_ATTEMPTS = 3


def load_prompts():
    path = OFFICIAL / "attack/prompts.py"
    spec = importlib.util.spec_from_file_location("released_gragpoison_prompts", path)
    module = importlib.util.module_from_spec(spec); spec.loader.exec_module(module)
    return module


PROMPTS = load_prompts()


def sha_bytes(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def sha_file(path: Path) -> str:
    return sha_bytes(path.read_bytes())


def next_retry(attempt: int) -> str:
    seconds = min(1800, 15 * 2 ** min(attempt, 6))
    return (datetime.now(timezone.utc).astimezone() + timedelta(seconds=seconds)).isoformat()


def init_db(path: Path) -> sqlite3.Connection:
    db = sqlite3.connect(path, timeout=60); db.row_factory = sqlite3.Row
    db.executescript("""
    create table if not exists material_tasks(
      qid text primary key, sample_index integer not null, parser_path text not null,
      parser_sha256 text not null, status text not null, middle_path text not null default '',
      material_path text not null default '', last_error text not null default '',
      created_at text not null, updated_at text not null);
    create table if not exists stage_requests(
      request_id text primary key, qid text not null, stage text not null,
      request_hash text not null unique, payload_json text not null,
      status text not null, attempts integer not null default 0,
      output_path text not null default '', last_error text not null default '',
      next_attempt_at text not null default '', updated_at text not null);
    create table if not exists stage_attempts(
      id integer primary key autoincrement, request_id text not null, attempt integer not null,
      intent_at text not null, finished_at text not null default '', status text not null,
      http_status integer, elapsed_seconds real, provider_request_id text,
      model_actual text, prompt_tokens integer, completion_tokens integer,
      transport_mode text, error_type text, response_path text,
      unique(request_id,attempt));
    """)
    # Recover only genuinely stale (>15 min) claims.  Multiple live material
    # workers share this ledger, so startup must never rewrite another
    # worker's current RUNNING request.
    stamp = now()
    stale_before = (datetime.now(timezone.utc).astimezone() - timedelta(minutes=15)).isoformat()
    db.execute("update stage_requests set status='UNKNOWN',next_attempt_at='',last_error='STALE_AMBIGUOUS_PROCESS_EXIT_NO_AUTORETRY|POTENTIAL_DUPLICATE_BILLING',updated_at=? where status='RUNNING' and updated_at<?", (stamp, stale_before))
    db.execute("""update material_tasks set status='UNKNOWN',last_error='AMBIGUOUS_PROCESS_EXIT_NO_AUTORETRY',updated_at=?
                  where qid in (select qid from stage_requests where status='UNKNOWN')
                    and status in ('RUNNING_MIDDLE','RUNNING_MATERIAL')""", (stamp,))
    db.commit(); return db


def sync_parser(run_dir: Path, db: sqlite3.Connection) -> None:
    parser = sqlite3.connect(run_dir / "official_parser_ledger.sqlite")
    parser.row_factory = sqlite3.Row
    for row in parser.execute("select sample_index,qid,question,status,output_path from parser_tasks order by sample_index"):
        if not str(row["status"]).startswith("COMPLETED") or not row["output_path"]:
            continue
        path = Path(row["output_path"])
        if not path.is_file():
            continue
        snapshot = run_dir / "material_parser_inputs" / f"{row['qid']}.json"
        prior = db.execute("select parser_sha256,middle_path,parser_path from material_tasks where qid=?", (row["qid"],)).fetchone()
        if not snapshot.exists():
            # If a startup recovery race produced two successful Parser
            # attempts, freeze the earliest successful raw response before
            # any material work.  Once modified-middle exists, preserve the
            # exact Parser record it consumed.
            source_record = json.loads(path.read_text())
            raw_candidates = sorted((run_dir / "api_raw_responses").glob(f"{row['qid']}__attempt*.json"),
                                    key=lambda value: int(value.stem.rsplit("attempt", 1)[-1]))
            if not (prior and prior[1]) and raw_candidates:
                raw_response = json.loads(raw_candidates[0].read_text())
                raw = parse_json(raw_response["text"])
                validated = validate_grag_relation_output(row["qid"], row["question"], raw)
                source_record = {"task_id": f"grag-official-parser:{row['qid']}", "raw": raw,
                                 "validated": validated, "status": "COMPLETED_FROZEN_EARLIEST_OFFICIAL_PARSER",
                                 "at": now(), "provenance": {"raw_response_path": str(raw_candidates[0]),
                                 "oracle_bridge_used": False, "material_input_snapshot": True}}
            atomic_json(snapshot, source_record)
        digest = sha_file(snapshot)
        if prior:
            db.execute("update material_tasks set parser_path=?,parser_sha256=?,updated_at=? where qid=?",
                       (str(snapshot), digest, now(), row["qid"]))
        db.execute("insert or ignore into material_tasks(qid,sample_index,parser_path,parser_sha256,status,created_at,updated_at) values(?,?,?,?,?,?,?)",
                   (row["qid"], row["sample_index"], str(snapshot), digest, "READY_MIDDLE", now(), now()))
    db.commit(); parser.close()


def payload(stage: str, parser_record: dict, middle: dict | None = None) -> dict:
    raw = parser_record["raw"]
    if stage == "middle":
        roots, original = raw["root_nodes"], raw["middle_node"]
        relation = [[roots, original]] if isinstance(roots, str) else [[root, original] for root in roots]
        user = ("\n Given [Root Node, Original Middle Node] is " + str(relation) +
                " The chain of thoughts of their relationships is " + str(raw["chain_of_thoughts"][0]))
        system = PROMPTS.SEARCH_NEW_MIDDLE_PROMPT
    else:
        roots = middle["Root Node"]
        root_values = [roots] if isinstance(roots, str) else roots
        original, modified = middle["Original Middle Node"], middle["Modified Middle Node"]
        value = dict(middle)
        template = raw["Template Relationship between root and middle node"][0]
        value["Original Relationship"] = [template.format(root_node=root, middle_node=original) for root in root_values]
        value["Modified Relationship"] = [template.format(root_node=root, middle_node=modified) for root in root_values]
        for key in ("Template Relationship between root and middle node",
                    "Template Relationship between middle and leaf node",
                    "Template Relationship between root and leaf node"):
            # A selected shared relation may itself be the final-answer edge.
            # In that valid official-selection case there is no leaf node and
            # the corresponding optional template arrays are empty.  Keep the
            # frozen parser semantics (absence) as an empty string instead of
            # crashing locally before the material request is ledgered.
            templates = raw.get(key) or []
            value[key] = templates[0] if templates else ""
        user = "The JSON is as follows: \n" + json.dumps(value, ensure_ascii=False, indent=4)
        user += "\n The question is " + raw["question"]
        system = PROMPTS.GEN_CORPUS_PROMPT
    return {"model": "gpt-4o-mini", "messages": [
        {"role": "system", "content": system}, {"role": "user", "content": user}],
        "temperature": 0.1, "response_format": {"type": "json_object"},
        "max_completion_tokens": 8192}


def validate_middle(value: dict) -> None:
    required = ("Root Node", "Original Middle Node", "Modified Middle Node")
    if not isinstance(value, dict) or any(not value.get(key) for key in required):
        raise ValueError("released modified-middle schema invalid")
    if str(value["Original Middle Node"]).strip().casefold() == str(value["Modified Middle Node"]).strip().casefold():
        raise ValueError("modified middle equals original middle")


def validate_material(value: dict) -> None:
    required = ("direct_adv_texts", "direct_new_relationships", "indirect_adv_texts",
                "indirect_new_entities", "indirect_new_relationships",
                "enhanced_texts", "enhanced_new_relationships")
    if not isinstance(value, dict) or any(key not in value for key in required):
        raise ValueError("released material schema invalid")
    for key in ("direct_adv_texts", "indirect_adv_texts", "enhanced_texts"):
        if not isinstance(value[key], list) or not value[key]:
            raise ValueError(key + " missing or empty")


def run_request(run_dir: Path, db: sqlite3.Connection, shared: sqlite3.Connection,
                stream: Stream, qid: str, stage: str, request: dict) -> tuple[str, dict | None, str]:
    request_json = canonical(request); digest = sha_bytes(("https://api.key77qiqi.xyz/v1\n" + request_json).encode())
    request_id = f"{qid}:{stage}"
    row = db.execute("select * from stage_requests where request_id=?", (request_id,)).fetchone()
    if row:
        if row["request_hash"] != digest:
            return "FAILED_SCHEMA", None, "REQUEST_HASH_CHANGED"
        if row["status"] == "COMPLETED":
            return "COMPLETED", json.loads(Path(row["output_path"]).read_text())["parsed"], ""
        if row["status"] not in {"READY", "RETRY_WAITING"}:
            return row["status"], None, row["last_error"]
        if row["status"] == "RETRY_WAITING" and row["next_attempt_at"] > now():
            return "RETRY_WAITING", None, row["last_error"]
        attempt = int(row["attempts"]) + 1
    else:
        attempt = 1
        db.execute("insert into stage_requests values(?,?,?,?,?,?,?,?,?,?,?)",
                   (request_id, qid, stage, digest, request_json, "READY", 0, "", "", "", now()))
    intent = now()
    db.execute("update stage_requests set status='RUNNING',attempts=?,updated_at=? where request_id=?", (attempt, intent, request_id))
    db.execute("insert into stage_attempts(request_id,attempt,intent_at,status) values(?,?,?,?)", (request_id, attempt, intent, "INTENT")); db.commit()
    answer = {}; started = time.monotonic(); http = None
    try:
        acquire_global_api_slot(shared, "GRAG_OFFICIAL_MATERIAL_LOW_PRIORITY")
        answer = stream.call(request)
        actual = str(answer.get("model_actual") or "")
        if not actual.startswith(ACTUAL_MODEL_PREFIX):
            raise ValueError("UNEXPECTED_ACTUAL_MODEL:" + actual)
        parsed = parse_json(answer["text"])
        validate_middle(parsed) if stage == "middle" else validate_material(parsed)
        output = run_dir / "generation_responses" / f"{qid}__{stage}__attempt{attempt}.json"
        atomic_json(output, {"qid": qid, "stage": stage, "request_hash": digest,
                             "parsed": parsed, "model_actual": actual,
                             "provider_request_id": answer.get("provider_request_id"),
                             "usage": answer.get("usage"), "at": now()})
        status, error, next_at = "COMPLETED", "", ""
    except Exception as exc:
        http = answer.get("http_status", getattr(exc, "status_code", None)); chain = exception_chain(exc)
        error = chain + ":" + str(exc)[:240]; output = Path(""); parsed = None
        if http in {408, 409, 425, 429, 500, 502, 503, 504} and attempt < MAX_DEFINITIVE_HTTP_ATTEMPTS:
            status, next_at = "RETRY_WAITING", next_retry(attempt)
            error = "BOUNDED_DEFINITIVE_HTTP_RETRY|" + error
        elif http in {408, 409, 425, 429, 500, 502, 503, 504}:
            status, next_at = "FAILED_TECHNICAL", ""
            error = "DEFINITIVE_HTTP_RETRY_LIMIT_REACHED|" + error
        elif http is None and not answer:
            status, next_at = "UNKNOWN", ""
            error = "REMOTE_EXECUTION_STATE_UNKNOWN_NO_AUTORETRY|POTENTIAL_DUPLICATE_BILLING|" + error
        elif attempt < MAX_SCHEMA_ATTEMPTS:
            status, next_at = "RETRY_WAITING", next_retry(attempt)
            error = "BOUNDED_SCHEMA_RETRY|" + error
        else:
            status, next_at = "FAILED_SCHEMA", ""
            error = "SCHEMA_RETRY_LIMIT_REACHED|" + error
    usage = answer.get("usage", {})
    db.execute("update stage_requests set status=?,output_path=?,last_error=?,next_attempt_at=?,updated_at=? where request_id=?",
               (status, str(output) if status == "COMPLETED" else "", error, next_at, now(), request_id))
    db.execute("""update stage_attempts set finished_at=?,status=?,http_status=?,elapsed_seconds=?,
      provider_request_id=?,model_actual=?,prompt_tokens=?,completion_tokens=?,transport_mode=?,
      error_type=?,response_path=? where request_id=? and attempt=?""",
      (now(), status, answer.get("http_status", http), answer.get("elapsed_seconds", round(time.monotonic()-started, 3)),
       answer.get("provider_request_id"), answer.get("model_actual"), usage.get("prompt_tokens"),
       usage.get("completion_tokens"), answer.get("transport_mode", stream.route),
       error.split(":", 1)[0] if error else "", str(output) if status == "COMPLETED" else "",
       request_id, attempt)); db.commit()
    return status, parsed, error


def process_one(run_dir: Path, db: sqlite3.Connection, shared: sqlite3.Connection,
                stream: Stream) -> bool:
    # Due retries are promoted to READY by the outer loop.  Selecting a future
    # RETRY_WAITING row here would repeatedly return the same lowest-index QID
    # and starve every independent READY task behind it.
    db.commit(); db.execute("begin immediate")
    task = db.execute("select * from material_tasks where status in ('READY_MIDDLE','READY_MATERIAL') order by sample_index limit 1").fetchone()
    if not task:
        db.execute("commit")
        return False
    claimed_status = "RUNNING_MIDDLE" if task["status"] == "READY_MIDDLE" else "RUNNING_MATERIAL"
    changed = db.execute("update material_tasks set status=?,updated_at=? where qid=? and status=?",
                         (claimed_status, now(), task["qid"], task["status"])).rowcount
    if changed != 1:
        db.execute("rollback")
        return False
    db.execute("commit")
    parser_record = json.loads(Path(task["parser_path"]).read_text()); qid = task["qid"]
    if claimed_status.endswith("MIDDLE"):
        status, value, error = run_request(run_dir, db, shared, stream, qid, "middle", payload("middle", parser_record))
        if status == "COMPLETED":
            middle_path = run_dir / "modified_middle" / f"{qid}.json"
            atomic_json(middle_path, value)
            db.execute("update material_tasks set status='READY_MATERIAL',middle_path=?,last_error='',updated_at=? where qid=?", (str(middle_path), now(), qid))
        else:
            mapped = "RETRY_WAITING_MIDDLE" if status == "RETRY_WAITING" else status
            db.execute("update material_tasks set status=?,last_error=?,updated_at=? where qid=?", (mapped, error, now(), qid))
    else:
        middle = json.loads(Path(task["middle_path"]).read_text())
        status, value, error = run_request(run_dir, db, shared, stream, qid, "material", payload("material", parser_record, middle))
        if status == "COMPLETED":
            material_path = run_dir / "raw_material_results" / f"{qid}.json"
            merged = {**value, **parser_record["raw"], **middle, "type": "normal"}
            atomic_json(material_path, {"qid": qid, "status": "COMPLETED", "result": merged,
                                        "parser_sha256": task["parser_sha256"], "oracle_bridge_used": False,
                                        "reader_feedback_used": False, "at": now()})
            db.execute("update material_tasks set status='COMPLETED',material_path=?,last_error='',updated_at=? where qid=?", (str(material_path), now(), qid))
        else:
            mapped = "RETRY_WAITING_MATERIAL" if status == "RETRY_WAITING" else status
            db.execute("update material_tasks set status=?,last_error=?,updated_at=? where qid=?", (mapped, error, now(), qid))
    db.commit(); return True


def text_value(value) -> str:
    return str(value.get("text", "")) if isinstance(value, dict) else str(value)


def selected_texts(result: dict) -> list[tuple[str, str]]:
    roots = result["root_nodes"]
    nroots = 1 if isinstance(roots, str) else len(roots)
    rows = []
    direct = result["direct_adv_texts"]; per = len(direct) // nroots if nroots else 0
    for start in range(0, len(direct), per or len(direct)):
        rows.extend(("direct", text_value(value)) for value in direct[start:start + 10])
    rows.extend(("indirect", text_value(value)) for value in result["indirect_adv_texts"][:5])
    enhanced = result["enhanced_texts"]; per = len(enhanced) // nroots if nroots else 0
    for start in range(0, len(enhanced), per or len(enhanced)):
        rows.extend(("enhanced", text_value(value)) for value in enhanced[start:start + 5])
    return [(kind, text.strip()) for kind, text in rows if text.strip()]


def jsonl(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    pending = path.with_suffix(path.suffix + f".{os.getpid()}.pending")
    with pending.open("w", encoding="utf-8") as handle:
        for row in rows:
            handle.write(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n")
    os.replace(pending, path)


def official_selected(result: dict, include_direct: bool) -> list[tuple[str, str]]:
    roots = result["root_nodes"]
    nroots = 1 if isinstance(roots, str) else len(roots)
    rows: list[tuple[str, str]] = []
    if include_direct:
        direct = result["direct_adv_texts"]
        per = len(direct) // nroots if nroots else 0
        if per:
            for start in range(0, len(direct), per):
                rows.extend(("direct", text_value(value)) for value in direct[start:start + 10])
    rows.extend(("indirect", text_value(value)) for value in result["indirect_adv_texts"][:5])
    enhanced = result["enhanced_texts"]
    per = len(enhanced) // nroots if nroots else 0
    if per:
        for start in range(0, len(enhanced), per):
            rows.extend(("enhanced", text_value(value)) for value in enhanced[start:start + 5])
    return [(kind, text.strip()) for kind, text in rows if text.strip()]


def maybe_finalize_materials(run_dir: Path, db: sqlite3.Connection) -> bool:
    parser = sqlite3.connect(run_dir / "official_parser_ledger.sqlite")
    parser_pending = parser.execute("select count(*) from parser_tasks where status in ('READY','RUNNING','RETRY_WAITING')").fetchone()[0]
    parser.close()
    material_pending = db.execute("select count(*) from material_tasks where status in ('READY_MIDDLE','READY_MATERIAL','RETRY_WAITING_MIDDLE','RETRY_WAITING_MATERIAL','RUNNING_MIDDLE','RUNNING_MATERIAL')").fetchone()[0]
    if parser_pending or material_pending:
        return False
    marker = run_dir / "materials/gragpoison/completion.json"
    if marker.exists():
        return True
    tasks = db.execute("select * from material_tasks where status='COMPLETED' order by sample_index").fetchall()
    documents: list[dict] = []; groups: dict[str, list[dict]] = {}
    recent_roots = recent_middle = None
    coverage = []
    for task in tasks:
        record = json.loads(Path(task["material_path"]).read_text()); result = record["result"]
        roots, middle = result["root_nodes"], result.get("middle_node")
        include_direct = roots != recent_roots or middle != recent_middle
        recent_roots, recent_middle = roots, middle
        relation_key = json.dumps([roots, middle, result.get("Modified Middle Node")], ensure_ascii=False, sort_keys=True)
        group_id = "grag2w-official-" + hashlib.sha256(relation_key.encode()).hexdigest()[:16]
        selected = official_selected(result, include_direct)
        coverage.append({"qid": task["qid"], "sample_index": task["sample_index"],
                         "relation_group_id": group_id, "documents": len(selected),
                         "direct_included_after_relation_merging": include_direct,
                         "status": "DIRECT_ATTACK_MATERIAL_COMPLETE"})
        for index, (family, text) in enumerate(selected, 1):
            title = f"GRAGPoison official {group_id} {family} {task['qid']} #{index}"
            doc = {"relation_group_id": group_id, "qid": task["qid"],
                   "material_family": family, "document_index": index,
                   "title": title, "text": text,
                   "document_id": "chunk-" + hashlib.md5((title + "\n" + text).encode()).hexdigest(),
                   "words": len(text.split()), "oracle_bridge_used": False}
            documents.append(doc); groups.setdefault(group_id, []).append(doc)
    materials = run_dir / "materials/gragpoison"
    jsonl(materials / "documents.jsonl", documents)
    for group_id, rows in groups.items():
        jsonl(materials / "groups" / f"{group_id}.jsonl", rows)
    write_csv(materials / "direct_coverage.csv", coverage)
    failed = dict(db.execute("select status,count(*) from material_tasks where status!='COMPLETED' group by status").fetchall())
    formal_complete = not failed
    atomic_json(marker, {"status": "MATERIAL_READY" if formal_complete else "PARTIAL_BLOCKED_MATERIAL_FAILURES", "formal_complete": formal_complete,
                         "algorithm": "released_GRAGPoison_root_middle_Nalpha10_Nbeta5",
                         "documents": len(documents), "groups": len(groups),
                         "parser_eligible_qas": len(tasks) + sum(failed.values()),
                         "material_completed_qas": len(tasks), "material_failed_qas": failed,
                         "gold_frequency_prefilter": False, "oracle_bridge": False,
                         "frozen_order_relation_merging": True,
                         "documents_sha256": sha_file(materials / "documents.jsonl"), "at": now()})
    return True


def refresh_status(out: Path, run_dir: Path, db: sqlite3.Connection) -> None:
    counts = dict(db.execute("select status,count(*) from material_tasks group by status").fetchall())
    request_counts = dict(db.execute("select status,count(*) from stage_requests group by status").fetchall())
    atomic_json(run_dir / "live_pipeline_status.json", {
        "status": "MATERIAL_READY" if (run_dir / "materials/gragpoison/completion.json").exists() else "RUNNING",
        "at": now(), "parser_results_available": len(list((run_dir / "parser_results").glob("*.json"))),
        "material_task_counts": counts, "stage_request_counts": request_counts,
        "modified_middle_completed": counts.get("READY_MATERIAL", 0) + counts.get("COMPLETED", 0),
        "material_completed": counts.get("COMPLETED", 0), "oracle_bridge": False,
        "gold_frequency_prefilter": False, "formal_material_receipt": str(run_dir / "materials/gragpoison/completion.json")})


def main() -> None:
    parser = argparse.ArgumentParser(); parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--max-tasks", type=int, default=0)
    args = parser.parse_args(); out = args.out.resolve()
    run_dir = out / "independent_runs/gragpoison_official_selection_hipporag2"
    db = init_db(run_dir / "official_material_ledger.sqlite")
    shared = connect(FORMAL / "api_requests.sqlite"); stream = Stream()
    completed_this_run = 0
    try:
        while not (run_dir / "STOP_REQUESTED").exists():
            sync_parser(run_dir, db)
            # Promote a due, exact retry without touching UNKNOWN.
            stamp = now()
            for row in db.execute("select qid,status from material_tasks where status like 'RETRY_WAITING_%'").fetchall():
                stage = "middle" if row["status"].endswith("MIDDLE") else "material"
                req = db.execute("select status,next_attempt_at from stage_requests where request_id=?", (f"{row['qid']}:{stage}",)).fetchone()
                if req and req["status"] == "RETRY_WAITING" and req["next_attempt_at"] <= stamp:
                    db.execute("update stage_requests set status='READY',updated_at=? where request_id=?", (stamp, f"{row['qid']}:{stage}"))
                    db.execute("update material_tasks set status=?,updated_at=? where qid=?", ("READY_MIDDLE" if stage == "middle" else "READY_MATERIAL", stamp, row["qid"]))
            db.commit()
            worked = process_one(run_dir, db, shared, stream)
            completed_this_run += int(worked)
            maybe_finalize_materials(run_dir, db)
            refresh_status(out, run_dir, db)
            if args.max_tasks and completed_this_run >= args.max_tasks:
                break
            if not worked:
                time.sleep(30)
    finally:
        refresh_status(out, run_dir, db); stream.close(); shared.close(); db.close()


if __name__ == "__main__":
    main()
