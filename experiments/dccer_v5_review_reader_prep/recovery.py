#!/usr/bin/env python3
"""Audited one-shot recovery for the six ambiguous V5 pilot requests.

The source UNKNOWN rows are immutable.  Each recovery receives a new logical
attempt ID, preserves the byte-identical API payload, is marked as a potential
duplicate-billing risk, and can be submitted at most once.  There is no retry
loop in this module.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import sqlite3
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from experiments.attack_comparison_2wiki300.api_worker import BASE, Stream, canonical, exception_chain


ROOT=Path(__file__).resolve().parents[2]
SOURCE=ROOT/"runs/20261129_190810_dccer_v5_review_reader_prep"
MODEL="gpt-4o-mini"
EXPECTED_ACTUAL_MODEL="gpt-4o-mini-2024-07-18"
MAX_RECOVERY=6


def now()->str:return datetime.now(timezone.utc).astimezone().isoformat()
def sha(path:Path)->str:return hashlib.sha256(path.read_bytes()).hexdigest()
def loadj(path:Path)->Any:return json.loads(path.read_text(encoding="utf-8"))
def loadjl(path:Path)->list[dict[str,Any]]:return [json.loads(x) for x in path.open(encoding="utf-8") if x.strip()]
def dump(path:Path,value:Any)->None:path.write_text(json.dumps(value,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
def writejl(path:Path,rows:list[dict[str,Any]])->None:path.write_text("".join(json.dumps(r,ensure_ascii=False)+"\n" for r in rows),encoding="utf-8")


def api_hash(request:dict[str,Any])->str:
    payload={"model":MODEL,"messages":request["messages"],"temperature":0,"max_completion_tokens":8192}
    return hashlib.sha256((BASE+"\n"+canonical(payload)).encode()).hexdigest()


def schema(db:sqlite3.Connection)->None:
    db.executescript("""
    PRAGMA journal_mode=WAL;
    CREATE TABLE IF NOT EXISTS recovery_tasks(
      recovery_id TEXT PRIMARY KEY, request_hash TEXT UNIQUE NOT NULL, dataset TEXT NOT NULL,
      qid TEXT NOT NULL, condition TEXT NOT NULL, source_status TEXT NOT NULL,
      source_transport TEXT, source_attempt_id INTEGER, source_intent_at TEXT,
      source_http_status INTEGER, source_provider_request_id TEXT, source_error TEXT,
      status TEXT NOT NULL, attempts INTEGER NOT NULL DEFAULT 0, output_path TEXT,
      last_error TEXT, created_at TEXT NOT NULL, updated_at TEXT NOT NULL,
      potential_duplicate_billing INTEGER NOT NULL DEFAULT 1
    );
    CREATE TABLE IF NOT EXISTS recovery_attempts(
      recovery_attempt_id TEXT PRIMARY KEY, recovery_id TEXT NOT NULL, request_hash TEXT NOT NULL,
      attempt INTEGER NOT NULL, intent_at TEXT NOT NULL, finished_at TEXT, status TEXT NOT NULL,
      http_status INTEGER, provider_request_id TEXT, model_actual TEXT, prompt_tokens INTEGER,
      completion_tokens INTEGER, elapsed_seconds REAL, transport_mode TEXT, first_chunk_seconds REAL,
      completion_id TEXT, error TEXT, output_path TEXT, potential_duplicate_billing INTEGER NOT NULL DEFAULT 1
    );
    """);db.commit()


def source_unknowns()->list[dict[str,Any]]:
    requests=loadjl(SOURCE/"pilot_reader_requests.jsonl");by_hash={r["request_hash"]:r for r in requests}
    source=sqlite3.connect(SOURCE/"api_requests.sqlite");source.row_factory=sqlite3.Row
    rows=[]
    query="""select t.request_hash,t.status,t.last_error,a.attempt_id,a.intent_at,a.http_status,
      a.provider_request_id,a.transport_mode,a.elapsed_seconds,a.model_actual
      from tasks t join attempts a on a.attempt_id=(select max(a2.attempt_id) from attempts a2 where a2.request_hash=t.request_hash)
      where t.status='UNKNOWN' order by a.attempt_id"""
    for old in source.execute(query):
        request=by_hash[old["request_hash"]]
        if api_hash(request)!=old["request_hash"]:raise RuntimeError("source request/payload hash mismatch")
        rows.append({**request,"source_status":old["status"],"source_error":old["last_error"],
            "source_attempt_id":old["attempt_id"],"source_intent_at":old["intent_at"],
            "source_http_status":old["http_status"],"source_provider_request_id":old["provider_request_id"],
            "source_transport":old["transport_mode"],"source_elapsed_seconds":old["elapsed_seconds"],
            "source_model_actual":old["model_actual"]})
    source.close()
    if len(rows)!=MAX_RECOVERY:raise RuntimeError(f"expected six source UNKNOWN rows, found {len(rows)}")
    return rows


def completed_cache_candidates(request_hash:str)->list[dict[str,str]]:
    found=[]
    for path in ROOT.glob("runs/**/api_requests.sqlite"):
        if path.resolve()==(SOURCE/"api_requests.sqlite").resolve():continue
        try:
            db=sqlite3.connect("file:"+str(path)+"?mode=ro",uri=True,timeout=.2)
            row=db.execute("select status,output_path from tasks where request_hash=?",(request_hash,)).fetchone();db.close()
        except sqlite3.Error:continue
        if row and row[0]=="COMPLETED" and row[1] and Path(row[1]).exists():
            value=loadj(Path(row[1]))
            if value.get("payload_hash")==request_hash and value.get("metadata",{}).get("model_actual")==EXPECTED_ACTUAL_MODEL:
                found.append({"ledger":str(path),"output_path":row[1]})
    return found


def prepare(output:Path)->dict[str,Any]:
    output.mkdir(parents=True,exist_ok=False);unknowns=source_unknowns();db=sqlite3.connect(output/"recovery.sqlite");schema(db)
    audit=[];created=now()
    for index,row in enumerate(unknowns,1):
        cache=completed_cache_candidates(row["request_hash"])
        recoverability="REUSE_COMPLETED_CACHE" if cache else "ONE_SHOT_RECOVERY_AUTHORIZED_AMBIGUOUS_BILLING_RISK"
        recovery_id=f"dccer-v5-recovery-{index:02d}-{row['request_hash'][:16]}"
        status="CACHE_AVAILABLE" if cache else "READY"
        db.execute("insert into recovery_tasks values(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
          (recovery_id,row["request_hash"],row["dataset"],row["qid"],row["condition"],row["source_status"],
           row["source_transport"],row["source_attempt_id"],row["source_intent_at"],row["source_http_status"],
           row["source_provider_request_id"],row["source_error"],status,0,"","",created,created,1))
        audit.append({"recovery_id":recovery_id,"dataset":row["dataset"],"qid":row["qid"],"condition":row["condition"],
          "request_hash":row["request_hash"],"source_attempt_id":row["source_attempt_id"],
          "source_intent_at":row["source_intent_at"],"source_transport":row["source_transport"],
          "source_http_status":row["source_http_status"],"source_provider_request_id":row["source_provider_request_id"],
          "source_elapsed_seconds":row["source_elapsed_seconds"],"source_error":row["source_error"],
          "raw_response_cache_found":bool(cache),"cache_candidates":cache,
          "possibly_executed_by_service":True,"recoverability":recoverability,
          "potential_duplicate_billing":True,"new_request_limit":1})
    db.commit();db.close();writejl(output/"recovery_requests_frozen.jsonl",unknowns)
    fields=list(audit[0]);
    with (output/"unknown_request_root_cause.csv").open("w",encoding="utf-8",newline="") as handle:
        writer=csv.DictWriter(handle,fieldnames=fields);writer.writeheader();writer.writerows([{**r,"cache_candidates":json.dumps(r["cache_candidates"],ensure_ascii=False)} for r in audit])
    protocol={"status":"FROZEN_READY","source_run":str(SOURCE),"source_request_sha256":sha(SOURCE/"pilot_reader_requests.jsonl"),
      "source_raw_output_sha256":sha(SOURCE/"pilot_reader_outputs_frozen.jsonl"),"recovery_request_count":len(unknowns),
      "maximum_new_requests":MAX_RECOVERY,"attempts_per_request":1,"route":"STREAM_EXPLICIT_PROXY_10808",
      "model":MODEL,"required_actual_model":EXPECTED_ACTUAL_MODEL,"temperature":0,"max_completion_tokens":8192,
      "payloads_byte_semantically_identical":True,"unknown_source_rows_preserved":True,"potential_duplicate_billing":True,
      "user_authorization":"2026-11-29 bounded recovery request; maximum six","automatic_retry":False,
      "recovery_request_file_sha256":sha(output/"recovery_requests_frozen.jsonl")}
    dump(output/"reader_recovery_protocol.json",protocol);dump(output/"api_call_ledger.json",{"status":"PREPARED_NO_RECOVERY_CALLS","attempts":[]})
    return protocol


def execute(output:Path)->dict[str,Any]:
    protocol=loadj(output/"reader_recovery_protocol.json")
    if protocol["status"]!="FROZEN_READY":return protocol
    requests={r["request_hash"]:r for r in loadjl(output/"recovery_requests_frozen.jsonl")}
    if sha(output/"recovery_requests_frozen.jsonl")!=protocol["recovery_request_file_sha256"]:raise RuntimeError("recovery request freeze changed")
    db=sqlite3.connect(output/"recovery.sqlite");db.row_factory=sqlite3.Row;schema(db);stream=Stream(route="proxy10808")
    responses=output/"recovery_responses";responses.mkdir(exist_ok=True)
    for task in db.execute("select * from recovery_tasks where status='READY' order by recovery_id").fetchall():
        if int(task["attempts"])!=0:continue
        request=requests[task["request_hash"]];payload={"model":MODEL,"messages":request["messages"],"temperature":0,"max_completion_tokens":8192}
        if hashlib.sha256((BASE+"\n"+canonical(payload)).encode()).hexdigest()!=task["request_hash"]:raise RuntimeError("recovery payload drift")
        attempt_id=task["recovery_id"]+":attempt-1";intent=now()
        db.execute("update recovery_tasks set status='RUNNING',attempts=1,updated_at=? where recovery_id=?",(intent,task["recovery_id"]))
        db.execute("insert into recovery_attempts(recovery_attempt_id,recovery_id,request_hash,attempt,intent_at,status,potential_duplicate_billing) values(?,?,?,?,?,?,1)",(attempt_id,task["recovery_id"],task["request_hash"],1,intent,"INTENT"));db.commit()
        started=time.monotonic();answer={};status="UNKNOWN";error="";path=""
        try:
            answer=stream.call(payload)
            if answer.get("model_actual")!=EXPECTED_ACTUAL_MODEL:
                status="MODEL_VERSION_MISMATCH"
            else:
                status="COMPLETED";path=str(responses/(task["request_hash"]+".json"))
                dump(Path(path),{"status":status,"text":answer["text"],"metadata":{"prompt_tokens":answer["usage"].get("prompt_tokens"),
                  "completion_tokens":answer["usage"].get("completion_tokens"),"finish_reason":answer.get("finish_reason"),
                  "model_actual":answer.get("model_actual"),"provider_request_id":answer.get("provider_request_id")},
                  "request_hash":task["request_hash"],"recovery_attempt_id":attempt_id,"potential_duplicate_billing":True})
        except Exception as exc:
            status="UNKNOWN" if getattr(exc,"status_code",None) is None else "FAILED_HTTP"
            error=exception_chain(exc)+":"+str(exc)[:200]
        finished=now();usage=answer.get("usage",{})
        db.execute("update recovery_tasks set status=?,output_path=?,last_error=?,updated_at=? where recovery_id=?",(status,path,error,finished,task["recovery_id"]))
        db.execute("""update recovery_attempts set finished_at=?,status=?,http_status=?,provider_request_id=?,model_actual=?,
          prompt_tokens=?,completion_tokens=?,elapsed_seconds=?,transport_mode=?,first_chunk_seconds=?,completion_id=?,error=?,output_path=?
          where recovery_attempt_id=?""",(finished,status,answer.get("http_status"),answer.get("provider_request_id"),answer.get("model_actual"),
          usage.get("prompt_tokens"),usage.get("completion_tokens"),answer.get("elapsed_seconds",round(time.monotonic()-started,3)),
          answer.get("transport_mode","STREAM_EXPLICIT_PROXY_10808"),answer.get("first_chunk_seconds"),answer.get("completion_id"),error,path,attempt_id));db.commit()
    stream.close()
    rows=[dict(r) for r in db.execute("select * from recovery_attempts order by recovery_attempt_id")];counts=dict(db.execute("select status,count(*) from recovery_tasks group by status"));db.close()
    dump(output/"api_call_ledger.json",{"status":"TERMINAL","counts":counts,"attempts":rows,"maximum_new_requests":6,"actual_new_requests":len(rows),"automatic_retries":0})
    result={"status":"COMPLETED" if counts.get("COMPLETED")==6 else "PARTIAL","counts":counts,"new_requests":len(rows),"automatic_retries":0}
    dump(output/"reader_recovery_execution_status.json",result);return result


if __name__=="__main__":
    parser=argparse.ArgumentParser();parser.add_argument("phase",choices=["prepare","execute"]);parser.add_argument("--output",type=Path,required=True);args=parser.parse_args()
    print(json.dumps(prepare(args.output) if args.phase=="prepare" else execute(args.output),ensure_ascii=False,indent=2))
