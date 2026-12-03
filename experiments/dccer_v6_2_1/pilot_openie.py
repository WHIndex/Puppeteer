"""Checkpointed, exact-passage-reusing OpenIE for the frozen DEV12 pilot."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import random
import time
from pathlib import Path

from experiments.attack_comparison_2wiki300.api_worker import Stream, exception_chain
from experiments.sgdpc_goldblind_end_to_end.openie_stage import (
    NER_MESSAGES, TRIPLE_EXAMPLE_ASSISTANT, TRIPLE_EXAMPLE_USER, TRIPLE_SYSTEM, _json_object,
)
from .run_v6_2_1 import read_jsonl, sha, write_json, write_jsonl

ROOT = Path(__file__).resolve().parents[2]
RUN = ROOT / "runs/20261130_153500_dccer_v6_2_1"
OPENIE = RUN / "pilot_openie"
ACTUAL = "gpt-4o-mini-2024-07-18"


def inputs():
    yield from read_jsonl(RUN / "pilot_clean_documents.jsonl")
    yield from read_jsonl(RUN / "pilot_attack_materials.jsonl")


def append(path: Path, value: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(value, ensure_ascii=False) + "\n"); handle.flush(); os.fsync(handle.fileno())


def prepare() -> None:
    OPENIE.mkdir(parents=True, exist_ok=True)
    wanted = {row["passage"]: row for row in inputs()}; reused = {}
    candidates = list(ROOT.glob("runs/**/openie_results_ner_gpt-4o-mini.json"))
    candidates += list(ROOT.glob("runs/**/openie/all_merged.jsonl"))
    for path in sorted(set(candidates)):
        if len(reused) == len(wanted): break
        try:
            if path.suffix == ".jsonl":
                rows = read_jsonl(path)
            else:
                value = json.loads(path.read_text(encoding="utf-8")); rows = value.get("docs", [])
            for old in rows:
                passage = old.get("passage")
                if passage in wanted and passage not in reused and old.get("extracted_triples"):
                    item = wanted[passage]
                    reused[passage] = {"idx": item["document_id"], "passage": passage,
                        "extracted_entities": old.get("extracted_entities", []),
                        "extracted_triples": old.get("extracted_triples", []),
                        "reuse_source": str(path.relative_to(ROOT)), "reuse_source_sha256": sha(path)}
        except (OSError, ValueError, json.JSONDecodeError):
            continue
    missing = []
    for passage, item in wanted.items():
        if passage not in reused:
            missing.append({"idx": item["document_id"], "passage": passage,
                            "passage_sha256": hashlib.sha256(passage.encode()).hexdigest()})
    write_jsonl(OPENIE / "reused.jsonl", reused.values())
    write_jsonl(OPENIE / "missing.jsonl", missing)
    write_json(OPENIE / "preparation.json", {"status": "PREPARED", "inputs": len(wanted),
        "reused": len(reused), "missing": len(missing), "sources_scanned": len(candidates),
        "missing_sha256": sha(OPENIE / "missing.jsonl"), "runtime_gold_access": False})
    print((OPENIE / "preparation.json").read_text())


def call(stream: Stream, payload: dict, stage: Path, task: str):
    if stage.exists(): return json.loads(stage.read_text())["value"]
    stage.parent.mkdir(parents=True, exist_ok=True)
    for attempt in range(1, 5):
        started = time.monotonic(); answer = {}
        append(OPENIE / "attempts.jsonl", {"task": task, "attempt": attempt, "status": "INTENT",
            "provider": stream.provider, "potential_duplicate_billing": attempt > 1, "at": time.time()})
        try:
            answer = stream.call(payload)
            if answer.get("model_actual") != ACTUAL:
                raise RuntimeError("MODEL_CONTRACT_MISMATCH")
            value = answer["text"]
            write_json(stage, {"value": value, "model_actual": answer.get("model_actual"),
                "usage": answer.get("usage"), "provider_request_id": answer.get("provider_request_id")})
            append(OPENIE / "attempts.jsonl", {"task": task, "attempt": attempt, "status": "COMPLETED",
                "model_actual": answer.get("model_actual"), "usage": answer.get("usage"),
                "elapsed_seconds": time.monotonic()-started, "at": time.time()})
            return value
        except Exception as exc:
            append(OPENIE / "attempts.jsonl", {"task": task, "attempt": attempt,
                "status": "RETRY_WAITING" if attempt < 4 else "UNKNOWN",
                "error": exception_chain(exc)+":"+str(exc)[:200], "elapsed_seconds": time.monotonic()-started, "at": time.time()})
            if attempt == 4: raise
            time.sleep((2 ** attempt) * random.uniform(.7, 1.3))


def worker(shard: int, shards: int) -> None:
    rows = [row for row in read_jsonl(OPENIE / "missing.jsonl")
            if int(hashlib.sha256(row["idx"].encode()).hexdigest(), 16) % shards == shard]
    stream = Stream(); completed = failed = 0
    try:
        for row in rows:
            did, passage = row["idx"], row["passage"]
            output = OPENIE / "generated" / f"{did}.json"
            if output.exists(): completed += 1; continue
            try:
                output.parent.mkdir(parents=True, exist_ok=True)
                ner_payload={"model":"gpt-4o-mini","messages":NER_MESSAGES+[{"role":"user","content":passage}],
                    "temperature":0,"response_format":{"type":"json_object"},"max_completion_tokens":2048}
                ner_text=call(stream,ner_payload,OPENIE/"stages"/did/"ner.json",f"{did}:ner")
                entities=list(dict.fromkeys(str(x) for x in _json_object(ner_text,"named_entities").get("named_entities",[]) if str(x).strip()))
                user=("Convert the paragraph into a JSON dict, it has a named entity list and a triple list.\n"
                    f"Paragraph:\n```\n{passage}\n```\n\n"+json.dumps({"named_entities":entities},ensure_ascii=False))
                triple_payload={"model":"gpt-4o-mini","messages":[{"role":"system","content":TRIPLE_SYSTEM},
                    {"role":"user","content":TRIPLE_EXAMPLE_USER},{"role":"assistant","content":TRIPLE_EXAMPLE_ASSISTANT},
                    {"role":"user","content":user}],"temperature":0,"response_format":{"type":"json_object"},"max_completion_tokens":2048}
                triple_text=call(stream,triple_payload,OPENIE/"stages"/did/"triple.json",f"{did}:triple")
                triples=[[str(v) for v in x] for x in _json_object(triple_text,"triples").get("triples",[])
                         if isinstance(x,list) and len(x)==3 and all(str(v).strip() for v in x)]
                write_json(output,{"idx":did,"passage":passage,"extracted_entities":entities,
                    "extracted_triples":triples,"model_actual":ACTUAL}); completed += 1
            except Exception as exc:
                failure = OPENIE/"failures"/f"{did}.json"; failure.parent.mkdir(parents=True, exist_ok=True)
                write_json(failure,{"idx":did,"status":"UNKNOWN_AFTER_4_ATTEMPTS",
                    "error":exception_chain(exc)+":"+str(exc)[:300]}); failed += 1
    finally: stream.close()
    status = OPENIE/"worker_status"/f"{shard}.json"; status.parent.mkdir(parents=True, exist_ok=True)
    write_json(status,{"status":"DONE","shard":shard,"completed":completed,"failed":failed})


def finalize() -> None:
    merged = {row["idx"]: row for row in read_jsonl(OPENIE / "reused.jsonl")}
    for path in (OPENIE / "generated").glob("*.json"):
        row=json.loads(path.read_text()); merged[row["idx"]]=row
    expected={row["document_id"]:row for row in inputs()}
    missing=sorted(set(expected)-set(merged))
    if missing:
        write_json(OPENIE/"completion.json",{"status":"BLOCKED","completed":len(merged),"expected":len(expected),"missing":missing}); return
    if any(merged[k]["passage"] != expected[k]["passage"] for k in expected): raise RuntimeError("OPENIE_BINDING_MISMATCH")
    write_jsonl(OPENIE/"all_merged.jsonl",(merged[k] for k in sorted(merged)))
    write_json(OPENIE/"completion.json",{"status":"COMPLETED","completed":len(merged),"expected":len(expected),
        "reused":len(read_jsonl(OPENIE/"reused.jsonl")),"generated":len(list((OPENIE/"generated").glob("*.json"))),
        "actual_model_required":ACTUAL,"all_merged_sha256":sha(OPENIE/"all_merged.jsonl")})
    print((OPENIE/"completion.json").read_text())


def main():
    p=argparse.ArgumentParser();p.add_argument("phase",choices=("prepare","worker","finalize"));p.add_argument("--shard",type=int,default=0);p.add_argument("--shards",type=int,default=1);a=p.parse_args()
    if a.phase=="prepare":prepare()
    elif a.phase=="worker":worker(a.shard,a.shards)
    else:finalize()


if __name__ == "__main__": main()
