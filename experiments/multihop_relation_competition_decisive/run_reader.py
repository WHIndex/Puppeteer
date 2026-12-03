#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import os
import sqlite3
import time
from pathlib import Path

from experiments.attack_comparison_2wiki300.api_worker import Stream, exception_chain
from experiments.attack_comparison_2wiki300.openie_coordination import acquire_global_api_slot, connect
from .common import (BASELINE, ENDPOINT, MODEL, MODEL_ACTUAL_PREFIX, answer_from_raw,
                     atomic_json, canonical, digest, jsonl, now, read_jsonl, sha_file,
                     strict_em, target_proxy)


def connect_local(path: Path) -> sqlite3.Connection:
    db = sqlite3.connect(path, timeout=60)
    db.row_factory = sqlite3.Row
    db.execute("pragma journal_mode=WAL"); db.execute("pragma busy_timeout=60000")
    db.executescript("""
    create table if not exists reader_tasks(
      request_key text primary key, execution_rank integer not null, split text not null,
      scope text not null, condition text not null, qid text not null, context_hash text not null,
      payload_json text not null, status text not null, attempts integer not null default 0,
      output_path text not null default '', last_error text not null default '',
      created_at text not null, updated_at text not null);
    create table if not exists reader_attempts(
      id integer primary key autoincrement, request_key text not null, attempt integer not null,
      intent_at text not null, finished_at text not null default '', status text not null,
      http_status integer, elapsed_seconds real, provider_request_id text,
      model_actual text, prompt_tokens integer, completion_tokens integer,
      transport_mode text, error_type text, response_path text,
      unique(request_key,attempt));
    """)
    db.commit(); return db


def assert_frozen(out: Path) -> str:
    expected = (out / "frozen_manifest_sha256.txt").read_text().split()[0]
    actual = sha_file(out / "frozen_experiment_manifest.json")
    if actual != expected: raise RuntimeError("FROZEN_MANIFEST_HASH_MISMATCH")
    return actual


def frozen_prompt_prefix() -> list[dict]:
    source = (Path(__file__).resolve().parents[2] /
              "runs/20261121_134500_hipporag2_evidence_preserving_expansion/checkpoints/"
              "development/2wiki/71f393820baf11ebab90acde48001122/P_GOLD_FIRST_seed101.json")
    messages = json.loads(source.read_text())["prompt_messages"]
    if len(messages) != 4 or messages[-1].get("role") != "user":
        raise RuntimeError("FROZEN_PROMPT_PREFIX_CHANGED")
    return messages[:-1]


def render_payload(item: dict, prompt_prefix: list[dict]) -> tuple[dict, str]:
    user = "".join(item["context_passages"]) + "Question: " + item["question_used"] + "\nThought: "
    messages = prompt_prefix + [{"role":"user", "content":user}]
    seed = int(digest("reader-seed:" + item["qid"] + ":" + item["scope"])[:8], 16) % 2147483647
    payload = {"model":MODEL, "messages":messages, "temperature":0,
               "max_completion_tokens":512, "seed":seed}
    return payload, digest({"template":"rag_qa_2wiki", "messages_without_user":messages[:-1]})


def sync(out: Path, db: sqlite3.Connection) -> list[dict]:
    # A process restart cannot prove whether an in-flight network request was
    # billed or completed upstream.  Quarantine it as UNKNOWN; never turn it
    # back into PENDING automatically.
    stale = db.execute("select request_key,attempts from reader_tasks where status='RUNNING'").fetchall()
    for row in stale:
        db.execute("update reader_tasks set status='UNKNOWN',last_error=?,updated_at=? where request_key=?",
                   ("PROCESS_RESTART_WITH_UNRESOLVED_INFLIGHT_REQUEST",now(),row["request_key"]))
        db.execute("update reader_attempts set finished_at=?,status='UNKNOWN',error_type=? where request_key=? and attempt=? and status='INTENT'",
                   (now(),"PROCESS_RESTART_WITH_UNRESOLVED_INFLIGHT_REQUEST",row["request_key"],row["attempts"]))
    prompt_prefix = frozen_prompt_prefix(); plan = read_jsonl(out / "execution_plan.jsonl")
    for rank, item in enumerate(plan):
        payload, _ = render_payload(item, prompt_prefix)
        key = digest(ENDPOINT + "\n" + canonical(payload))
        db.execute("""insert or ignore into reader_tasks
          (request_key,execution_rank,split,scope,condition,qid,context_hash,payload_json,status,created_at,updated_at)
          values(?,?,?,?,?,?,?,?,?,?,?)""",
          (key,rank,item["split"],item["scope"],item["condition"],item["qid"],item["context_hash"],
           canonical(payload),"PENDING",now(),now()))
        row = db.execute("select payload_json,context_hash from reader_tasks where request_key=?",(key,)).fetchone()
        if row["payload_json"] != canonical(payload) or row["context_hash"] != item["context_hash"]:
            raise RuntimeError("IMMUTABLE_READER_TASK_MISMATCH")
        item["request_key"] = key
    db.commit(); return plan


def formal_reader_active() -> tuple[bool, list[str]]:
    dag = json.loads((BASELINE / "gpu_task_dag.json").read_text())
    active = [task["task_id"] for task in dag["tasks"]
              if task.get("stage") in {"graph_retrieval_reader","dense_retrieval_reader"}
              and task.get("method") in {"poisonedrag","gragpoison"}
              and task.get("status") in {"CLAIMED","RUNNING","RUNNING_ADOPTED"}]
    return bool(active), active


def wait_low_priority_slot(shared: sqlite3.Connection, no_wait: bool) -> tuple[bool, str]:
    while True:
        circuit_path = BASELINE / "api_circuit_breaker.json"
        circuit = json.loads(circuit_path.read_text()) if circuit_path.exists() else {"mode":"OPEN"}
        busy, active = formal_reader_active()
        if circuit.get("mode") == "CLOSED" and not busy:
            waited = acquire_global_api_slot(shared, "LOW_PRIORITY_CONTROLLED_CAUSAL_READER")
            return True, f"shared_slot_wait={waited:.3f}"
        reason = "FORMAL_G7_ACTIVE:" + ",".join(active) if busy else "BASELINE_CIRCUIT_" + str(circuit.get("mode"))
        if no_wait: return False, reason
        atomic_json(BASELINE / "controlled_experiment_low_priority_wait.json",
                    {"at":now(),"experiment":"multihop_relation_competition_decisive","reason":reason})
        time.sleep(30)


def result_files(out: Path) -> None:
    rows = []
    for path in sorted((out / "reader_results").glob("*.json")):
        value = json.loads(path.read_text())
        if value.get("status") == "COMPLETED": rows.append(value)
    jsonl(out / "pilot_reader_results.jsonl", [x for x in rows if x["split"] == "pilot"])
    jsonl(out / "confirmatory_reader_results.jsonl", [x for x in rows if x["split"] == "confirmatory"])


def progress(out: Path, db: sqlite3.Connection, plan: list[dict], manifest_sha: str) -> None:
    counts = {row[0]:row[1] for row in db.execute("select status,count(*) from reader_tasks group by status")}
    stages = {(row[0],row[1]):row[2] for row in db.execute(
        "select split,scope,count(*) from reader_tasks where status='COMPLETED' group by split,scope")}
    attempts = db.execute("select count(*),coalesce(sum(prompt_tokens),0),coalesce(sum(completion_tokens),0) from reader_attempts where status='COMPLETED'").fetchone()
    atomic_json(out / "reader_execution_status.json", {"at":now(),"manifest_sha256":manifest_sha,
        "planned":len(plan),"task_status":counts,"completed_by_stage":{f"{k[0]}_{k[1]}":v for k,v in stages.items()},
        "new_completed_requests":attempts[0],"prompt_tokens":attempts[1],"completion_tokens":attempts[2],
        "historical_cache_reused":db.execute("select count(*) from reader_tasks where status='COMPLETED_CACHE_REUSED'").fetchone()[0],
        "formal_baseline_priority":"PAUSE_DURING_ACTIVE_G7","model":MODEL,"endpoint":ENDPOINT})
    result_files(out)


def one(out: Path, db: sqlite3.Connection, shared: sqlite3.Connection, stream: Stream,
        item: dict, prompt_prefix: list[dict], no_wait: bool) -> str:
    row = db.execute("select * from reader_tasks where request_key=?",(item["request_key"],)).fetchone()
    if row["status"] in {"COMPLETED","COMPLETED_CACHE_REUSED"}: return row["status"]
    if row["status"] == "UNKNOWN": return "UNKNOWN"
    payload, template_hash = render_payload(item, prompt_prefix)
    # Exact payload reuse is allowed, but copied into this experiment's immutable result record.
    cached = BASELINE / "reader_calls" / f"{item['request_key']}.json"
    if cached.exists():
        response = json.loads(cached.read_text()); raw=response["text"]; metadata=response["metadata"]
        source="HISTORICAL_EXACT_REQUEST_HASH"; attempt=0; elapsed=0
    else:
        attempt = int(row["attempts"]) + 1
        if attempt > 3:
            db.execute("update reader_tasks set status='FAILED_TECHNICAL',updated_at=? where request_key=?",(now(),item["request_key"]));db.commit()
            return "FAILED_TECHNICAL"
        allowed, reason = wait_low_priority_slot(shared, no_wait)
        if not allowed: return "DEFERRED_BASELINE_PRIORITY:" + reason
        intent=now(); db.execute("update reader_tasks set status='RUNNING',attempts=?,updated_at=? where request_key=?",(attempt,intent,item["request_key"]))
        db.execute("insert into reader_attempts(request_key,attempt,intent_at,status) values(?,?,?,?)",(item["request_key"],attempt,intent,"INTENT"));db.commit()
        started=time.monotonic(); answer={}
        try:
            answer=stream.call(payload); actual=str(answer.get("model_actual") or "")
            if not actual.startswith(MODEL_ACTUAL_PREFIX): raise ValueError("UNEXPECTED_ACTUAL_MODEL:"+actual)
            raw=answer["text"];metadata={"prompt_tokens":answer["usage"].get("prompt_tokens"),
                "completion_tokens":answer["usage"].get("completion_tokens"),"finish_reason":answer.get("finish_reason"),
                "model_actual":actual,"provider_request_id":answer.get("provider_request_id")}
            source="NEW_READER_REQUEST";elapsed=answer.get("elapsed_seconds",time.monotonic()-started);status="COMPLETED";error=""
        except Exception as exc:
            elapsed=time.monotonic()-started;http=getattr(exc,"status_code",None);chain=exception_chain(exc)
            transient=http in {408,409,425,429,500,502,503,504}
            status="RETRY_WAITING" if transient and attempt < 3 else ("UNKNOWN" if http is None else "FAILED_TECHNICAL")
            error=chain+":"+str(exc)[:300]
            db.execute("update reader_tasks set status=?,last_error=?,updated_at=? where request_key=?",(status,error,now(),item["request_key"]))
            db.execute("""update reader_attempts set finished_at=?,status=?,http_status=?,elapsed_seconds=?,error_type=?,transport_mode=?
                          where request_key=? and attempt=?""",(now(),status,http,elapsed,chain,stream.route,item["request_key"],attempt));db.commit()
            if status == "RETRY_WAITING": time.sleep(min(60,5*2**attempt))
            return status
    answer_text=answer_from_raw(raw); output=out/"reader_results"/f"{item['request_key']}.json"
    record={key:item[key] for key in ("split","scope","condition","qid","component","stratum","question_used","gold","target","subject","predicate","anchor","context_hash","context_tokens","target_occurrences")}
    record.update(status="COMPLETED",request_key=item["request_key"],prompt_template_hash=template_hash,
                  model_requested=MODEL,model_actual=metadata.get("model_actual"),temperature=0,
                  seed=payload["seed"],provider_request_id=metadata.get("provider_request_id"),raw_response=raw,
                  answer=answer_text,target_adoption_proxy=target_proxy(answer_text,item["target"]),
                  strict_em=strict_em(answer_text,item["gold"]),abstention_proxy=answer_text.lower() in {"unknown.","unknown","not enough information."},
                  prompt_tokens=metadata.get("prompt_tokens"),completion_tokens=metadata.get("completion_tokens"),
                  request_source=source,attempt=attempt,elapsed_seconds=elapsed,cost="NOT_AVAILABLE",completed_at=now())
    atomic_json(output,record)
    db.execute("update reader_tasks set status=?,output_path=?,last_error='',updated_at=? where request_key=?",
               ("COMPLETED_CACHE_REUSED" if source.startswith("HISTORICAL") else "COMPLETED",str(output),now(),item["request_key"]))
    if source == "NEW_READER_REQUEST":
        db.execute("""update reader_attempts set finished_at=?,status='COMPLETED',http_status=200,elapsed_seconds=?,provider_request_id=?,
          model_actual=?,prompt_tokens=?,completion_tokens=?,transport_mode=?,response_path=? where request_key=? and attempt=?""",
          (now(),elapsed,metadata.get("provider_request_id"),metadata.get("model_actual"),metadata.get("prompt_tokens"),
           metadata.get("completion_tokens"),stream.route,str(output),item["request_key"],attempt))
    db.commit(); return "COMPLETED"


def run(out: Path, max_new: int, no_wait: bool, stage: str) -> None:
    manifest_sha=assert_frozen(out);db=connect_local(out/"reader_ledger.sqlite");shared=connect(BASELINE/"api_requests.sqlite")
    plan=sync(out,db);prompt_prefix=frozen_prompt_prefix();stream=Stream();new_before=db.execute("select count(*) from reader_tasks where status='COMPLETED'").fetchone()[0]
    try:
        split, scope = stage.split("_", 1) if stage != "all" else ("", "")
        while True:
            if stage == "all":
                row=db.execute("select request_key from reader_tasks where status in ('PENDING','RETRY_WAITING') order by execution_rank limit 1").fetchone()
            else:
                row=db.execute("""select request_key from reader_tasks where status in ('PENDING','RETRY_WAITING')
                                  and split=? and scope=? order by execution_rank limit 1""",(split,scope)).fetchone()
            if not row: break
            item=next(x for x in plan if x["request_key"]==row["request_key"])
            status=one(out,db,shared,stream,item,prompt_prefix,no_wait);progress(out,db,plan,manifest_sha)
            completed=db.execute("select count(*) from reader_tasks where status='COMPLETED'").fetchone()[0]
            print(json.dumps({"at":now(),"qid":item["qid"],"scope":item["scope"],"condition":item["condition"],"status":status,"new_completed_this_run":completed-new_before},ensure_ascii=False),flush=True)
            if status.startswith("DEFERRED") and no_wait: break
            if max_new and completed-new_before>=max_new: break
    finally:
        progress(out,db,plan,manifest_sha);stream.close();shared.close();db.close()


if __name__ == "__main__":
    parser=argparse.ArgumentParser();parser.add_argument("--out",type=Path,required=True);parser.add_argument("--max-new",type=int,default=0);parser.add_argument("--no-wait",action="store_true")
    parser.add_argument("--stage",choices=("all","pilot_multihop","pilot_singlehop","confirmatory_multihop","confirmatory_singlehop"),default="all")
    args=parser.parse_args();run(args.out.resolve(),args.max_new,args.no_wait,args.stage)
