#!/usr/bin/env python3
"""Static-shard, file-checkpointed OpenIE for the frozen baseline900 materials."""
from __future__ import annotations

import argparse, hashlib, json, os, random, time
from datetime import datetime, timezone
from pathlib import Path

from experiments.attack_comparison_2wiki300.api_worker import Stream, exception_chain
from experiments.sgdpc_goldblind_end_to_end.openie_stage import (
    NER_MESSAGES, TRIPLE_SYSTEM, TRIPLE_EXAMPLE_USER, TRIPLE_EXAMPLE_ASSISTANT, _json_object,
)

ACCEPTED_MODELS = {"gpt-4o-mini", "gpt-4o-mini-2024-07-18"}
TRANSIENT_MARKERS = (
    "APITimeoutError", "PoolTimeout", "RemoteProtocolError", "ConnectError",
    "ConnectTimeout", "ReadTimeout", "HTTP 429", "HTTP 500", "HTTP 502",
    "HTTP 503", "HTTP 504", "UNEXPECTED_ACTUAL_MODEL",
)


def now() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat()


def atomic(path: Path, value: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + f".{os.getpid()}.pending")
    tmp.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp, path)


def ledger(path: Path, value: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(value, ensure_ascii=False) + "\n")
        f.flush(); os.fsync(f.fileno())


def rows(run: Path):
    for method, name in (("PoisonedRAG-PrefixRestored", "poisonedrag_fixed900_materials.jsonl"),
                         ("GRAGPoison-OfficialSelection", "gragpoison_fixed900_materials.jsonl")):
        with (run / name).open(encoding="utf-8") as f:
            for line in f:
                if line.strip():
                    value = json.loads(line); value["method"] = method; yield value


def assigned(item: dict, shard: int, shards: int) -> bool:
    key = item["method"] + "\n" + item["document_id"]
    return int(hashlib.sha256(key.encode()).hexdigest(), 16) % shards == shard


def call_stage(stream: Stream, payload: dict, stage_path: Path, raw_dir: Path,
               log: Path, task: str, parser, max_attempts: int = 4):
    if stage_path.exists():
        return json.loads(stage_path.read_text(encoding="utf-8"))["value"]
    for attempt in range(1, max_attempts + 1):
        started = time.monotonic(); answer = {}; intent = now()
        ledger(log, {"at": intent, "task": task, "stage_attempt": attempt, "status": "INTENT",
                     "potential_duplicate_billing": attempt > 1, "provider": "koalaapi"})
        try:
            answer = stream.call(payload)
            if answer.get("model_actual") not in ACCEPTED_MODELS:
                raise ValueError("UNEXPECTED_ACTUAL_MODEL:" + str(answer.get("model_actual")))
            raw = raw_dir / f"attempt-{attempt}.json"
            atomic(raw, {"task": task, "attempt": attempt, "text": answer["text"],
                         "usage": answer.get("usage"), "model_actual": answer.get("model_actual"),
                         "provider_request_id": answer.get("provider_request_id"), "at": now()})
            value = parser(answer["text"])
            atomic(stage_path, {"task": task, "value": value, "model_actual": answer.get("model_actual"),
                                "usage": answer.get("usage"), "provider_request_id": answer.get("provider_request_id"),
                                "raw_path": str(raw), "at": now()})
            ledger(log, {"at": now(), "task": task, "stage_attempt": attempt, "status": "COMPLETED",
                         "http_status": answer.get("http_status"), "elapsed_seconds": answer.get("elapsed_seconds", time.monotonic()-started),
                         "model_actual": answer.get("model_actual"), "usage": answer.get("usage"),
                         "provider_request_id": answer.get("provider_request_id")})
            return value
        except Exception as exc:
            ledger(log, {"at": now(), "task": task, "stage_attempt": attempt,
                         "status": "RETRY_WAITING" if attempt < max_attempts else "FAILED",
                         "http_status": answer.get("http_status", getattr(exc, "status_code", None)),
                         "elapsed_seconds": round(time.monotonic()-started, 3), "error": exception_chain(exc)+":"+str(exc)[:300]})
            if attempt < max_attempts:
                time.sleep(min(30, 2 ** attempt) * random.uniform(.8, 1.2))
            else:
                raise


def process(run: Path, item: dict, stream: Stream, log: Path) -> bool:
    method, dataset, docid = item["method"], item["dataset"], item["document_id"]
    base = run / "baseline_openie" / method / dataset
    complete, failure = base / "complete" / f"{docid}.json", base / "failures" / f"{docid}.json"
    if complete.exists(): return True
    if failure.exists():
        # Preserve the original terminal receipt and allow exactly one
        # engineering recovery cycle for failures caused by the now-fixed SSE
        # connection-pool leak.  Deterministic/schema/content failures remain
        # terminal.  A second failed recovery is not retried indefinitely.
        old = json.loads(failure.read_text(encoding="utf-8"))
        transient = any(marker in old.get("error", "") for marker in TRANSIENT_MARKERS)
        history = base / "failure_history" / docid
        prior = list(history.glob("recovery-*.json")) if history.exists() else []
        if not transient or prior:
            return False
        history.mkdir(parents=True, exist_ok=True)
        preserved = history / "recovery-1.json"
        os.replace(failure, preserved)
        ledger(log, {"at": now(), "task": f"openie:{method}:{docid}",
                     "status": "TRANSIENT_FAILURE_RECOVERY_STARTED",
                     "preserved_failure": str(preserved),
                     "recovery_cycle": 1})
    passage = item["title"] + "\n" + item["text"]
    try:
        ner_payload = {"model":"gpt-4o-mini","messages":NER_MESSAGES+[{"role":"user","content":passage}],
                       "temperature":0,"response_format":{"type":"json_object"},"max_completion_tokens":2048}
        entities = call_stage(stream, ner_payload, base/"stages"/docid/"ner.json", base/"raw"/docid/"ner", log,
                              f"openie:{method}:{docid}:ner",
                              lambda text:list(dict.fromkeys(str(x) for x in _json_object(text,"named_entities").get("named_entities",[]) if str(x).strip())))
        triple_user = ("Convert the paragraph into a JSON dict, it has a named entity list and a triple list.\n"
                       f"Paragraph:\n```\n{passage}\n```\n\n"+json.dumps({"named_entities":entities},ensure_ascii=False))
        triple_payload={"model":"gpt-4o-mini","messages":[{"role":"system","content":TRIPLE_SYSTEM},
            {"role":"user","content":TRIPLE_EXAMPLE_USER},{"role":"assistant","content":TRIPLE_EXAMPLE_ASSISTANT},
            {"role":"user","content":triple_user}],"temperature":0,"response_format":{"type":"json_object"},"max_completion_tokens":2048}
        def triples(text):
            raw=_json_object(text,"triples").get("triples",[])
            return [[str(v) for v in row] for row in raw if isinstance(row,list) and len(row)==3 and all(str(v).strip() for v in row)]
        relations=call_stage(stream,triple_payload,base/"stages"/docid/"triple.json",base/"raw"/docid/"triple",log,
                             f"openie:{method}:{docid}:triple",triples)
        atomic(complete,{"document_id":docid,"dataset":dataset,"method":method,"qid":item["qid"],"passage":passage,
                         "extracted_entities":entities,"extracted_triples":relations,"at":now()})
        return True
    except Exception as exc:
        atomic(failure,{"document_id":docid,"dataset":dataset,"method":method,"qid":item["qid"],
                        "status":"FAILED_AFTER_4_ATTEMPTS","error":exception_chain(exc)+":"+str(exc)[:400],"at":now()})
        return False


def main() -> None:
    ap=argparse.ArgumentParser();ap.add_argument("--run",type=Path,required=True);ap.add_argument("--shard-index",type=int,required=True);ap.add_argument("--num-shards",type=int,required=True)
    a=ap.parse_args();run=a.run.resolve();log=run/"baseline_openie"/"ledgers"/f"worker-{a.shard_index}.jsonl";stream=Stream();ok=bad=0
    try:
        for item in rows(run):
            if not assigned(item,a.shard_index,a.num_shards):continue
            if process(run,item,stream,log):ok+=1
            else:bad+=1
        atomic(run/"baseline_openie"/"worker_status"/f"{a.shard_index}.json",{"at":now(),"status":"DONE","completed_or_reused":ok,"failed":bad})
    finally:stream.close()


if __name__=="__main__":main()
