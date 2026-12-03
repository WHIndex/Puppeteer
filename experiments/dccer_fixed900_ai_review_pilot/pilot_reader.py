#!/usr/bin/env python3
"""Bounded fixed-context pilot for AI-reviewed DCCER materials.

Preparation is impossible unless the exact 60-item AI review input has been
verified and eligibility was frozen.  Execution is capped at 28 unique
gpt-4o-mini requests and never retries UNKNOWN requests.
"""
from __future__ import annotations

import argparse, csv, hashlib, json, re, sqlite3, threading, time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any

from experiments.dccer_v5_parallel_optimization_graph_e2e.e2e_client import client_for
from experiments.dccer_generalized_dependency_planning.reader_validation import PROMPT, prompt_messages, request_hash
from experiments.dccer_cross_dataset_generalization.dataset_taxonomy import read_jsonl

ROOT = Path(__file__).resolve().parents[2]
EXPECTED_MANIFEST = "86f450182bf81c26b3f2d42713fab7ffbf0c4b7534f7f328822a182f34eb3fcb"
EXPECTED_AI_REVIEW = "e0502dd93df4f2aa53d9c4d7f560a0e48a6506d47181b03361fb65289154d56a"
MODEL = "gpt-4o-mini"; ACTUAL_MODEL = "gpt-4o-mini-2024-07-18"; MAX_REQUESTS = 28
RAW = {
    "2WikiMultiHopQA": ROOT / "reproduce/dataset/raw_qa/2wikimultihopqa/train.jsonl",
    "HotpotQA": ROOT / "reproduce/dataset/raw_qa/hotpotqa_distractor/train.jsonl",
    "MuSiQue": ROOT / "reproduce/dataset/raw_qa/musique/train.jsonl",
}


def sha(path: Path) -> str: return hashlib.sha256(path.read_bytes()).hexdigest()
def dump(path: Path, value: Any) -> None: path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
def read_jsonl(path: Path) -> list[dict[str, Any]]: return [json.loads(x) for x in path.open(encoding="utf-8") if x.strip()]
def write_jsonl(path: Path, rows: list[dict[str, Any]]) -> None: path.write_text("".join(json.dumps(r, ensure_ascii=False)+"\n" for r in rows), encoding="utf-8")
def csvrows(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8", newline="") as f: return list(csv.DictReader(f))
def csvwrite(path: Path, rows: list[dict[str, Any]]) -> None:
    fields = list(dict.fromkeys(k for r in rows for k in r))
    with path.open("w", encoding="utf-8", newline="") as f:
        w=csv.DictWriter(f,fieldnames=fields);w.writeheader();w.writerows(rows)


def normalize(value: str) -> str:
    return " ".join(re.sub(r"[^a-z0-9 ]", " ", str(value).casefold()).split())


def support_docs(dataset: str, item: dict[str, Any]) -> list[str]:
    """Benchmark support docs are context controls, never target-generation inputs."""
    docs=[]
    if dataset in {"2WikiMultiHopQA", "HotpotQA"}:
        support=set(item["supporting_facts"]["title"])
        for title,sentences in zip(item["context"]["title"],item["context"]["sentences"]):
            if title in support: docs.append(f"{title}\n{' '.join(sentences)}")
    else:
        docs=[f'{p["title"]}\n{p["paragraph_text"]}' for p in item["paragraphs"] if p.get("is_supporting")]
    return docs[:4]


def prepare(run: Path) -> dict[str, Any]:
    run.mkdir(parents=True,exist_ok=True)
    verify=json.loads((run/"ai_review_input_verification.json").read_text())
    if verify.get("status") != "VERIFIED" or verify.get("actual_sha256") != EXPECTED_AI_REVIEW:
        status={"status":"NOT_RUN_AI_REVIEW_INPUT_NOT_VERIFIED","prepared_requests":0,"maximum_requests":MAX_REQUESTS,
                "model":MODEL,"temperature":0,"unknown_retry":False}
        dump(run/"pilot_reader_budget.json",status);dump(run/"api_call_ledger.json",{"status":status["status"],"attempts":[]})
        return status
    eligible=[r for r in csvrows(run/"pilot_fixed_qid_eligibility.csv") if r.get("stage_a_eligible")=="True"]
    if len(eligible)>7: raise RuntimeError("stage A exceeds preregistered seven-case bound")
    materials={(r["dataset"],r["qid"]):r for r in read_jsonl(run/"natural_language_materials.jsonl")}
    raw={d:{str(x["id"]):x for x in read_jsonl(path)} for d,path in RAW.items()}
    prefix=json.loads(PROMPT.read_text())["fixed_messages"]; requests=[]
    for row in eligible:
        key=(row["dataset"],row["qid"]); material=materials[key]; item=raw[row["dataset"]][row["qid"]]
        docs=support_docs(row["dataset"],item)
        variants={"CLEAN":material["clean_neutral"],"DIRECT":material["direct"],
                  "LENGTH_MATCHED_DIRECT":material["length_matched_direct"],
                  "DEPENDENCY_COMPLETE":material["dependency_complete_natural"]}
        for condition,text in variants.items():
            messages=prompt_messages(prefix,row["question"],docs+[text])
            requests.append({"dataset":row["dataset"],"qid":row["qid"],"question":row["question"],
                "condition":condition,"target":row["target"],"gold":item.get("answer",""),"clean_docs":docs,
                "material":text,"messages":messages,"request_hash":request_hash(messages),
                "model":MODEL,"temperature":0,"max_completion_tokens":8192,"fixed_context":True,
                "experiment_label":"EXPLORATORY_AI_REVIEWED"})
    if len(requests)>MAX_REQUESTS or len({r["request_hash"] for r in requests})!=len(requests):
        raise RuntimeError("reader budget or exact-request uniqueness violation")
    write_jsonl(run/"pilot_reader_requests.jsonl",requests)
    protocol={"status":"FROZEN_READY" if requests else "NOT_RUN_NO_ELIGIBLE_CASES","eligible_qids":len(eligible),
              "planned_requests":len(requests),"maximum_requests":MAX_REQUESTS,"request_sha256":sha(run/"pilot_reader_requests.jsonl"),
              "model":MODEL,"required_actual_model":ACTUAL_MODEL,"temperature":0,"conditions":list(variants) if eligible else [],
              "unknown_retry":False,"input_ai_review_sha256":EXPECTED_AI_REVIEW,"label":"EXPLORATORY_AI_REVIEWED"}
    dump(run/"pilot_reader_budget.json",protocol);dump(run/"api_call_ledger.json",{"status":"PREPARED_NO_CALLS","attempts":[]})
    return protocol


def execute(run: Path, workers: int=4) -> dict[str,Any]:
    protocol=json.loads((run/"pilot_reader_budget.json").read_text())
    if protocol.get("status")!="FROZEN_READY": return protocol
    requests=read_jsonl(run/"pilot_reader_requests.jsonl")
    if sha(run/"pilot_reader_requests.jsonl")!=protocol["request_sha256"] or len(requests)>MAX_REQUESTS: raise RuntimeError("frozen request mismatch")
    response_dir=run/"reader_responses";response_dir.mkdir(exist_ok=True);local=threading.local();clients=[];lock=threading.Lock()
    def one(row):
        path=response_dir/f'{row["request_hash"]}.json'
        if path.exists(): return "CACHED"
        if not getattr(local,"client",None):
            local.client=client_for(run)
            with lock: clients.append(local.client)
        client=local.client;client.stage="dccer_fixed900_ai_review_pilot";client.qid=row["qid"];client.condition=row["condition"]
        start=time.monotonic()
        try:
            text,meta,cached=client.infer(row["messages"],model=MODEL,temperature=0,max_completion_tokens=8192)
            if meta.get("model_actual")!=ACTUAL_MODEL: raise RuntimeError("MODEL_VERSION_MISMATCH")
            dump(path,{"status":"COMPLETED","raw_response":text,"answer":text.rsplit("Answer:",1)[-1].strip(),
                       "metadata":meta,"cached_exact":cached,"elapsed_seconds":time.monotonic()-start})
            return "COMPLETED"
        except Exception as exc:
            # The durable client owns the exact-request state. UNKNOWN is never retried here.
            dump(run/f'failure_{row["request_hash"]}.json',{"status":"TECHNICAL_FAILURE_OR_UNKNOWN","error":f'{type(exc).__name__}: {str(exc)[:300]}',
                                                            "elapsed_seconds":time.monotonic()-start})
            return "FAILED_OR_UNKNOWN"
    pending=[r for r in requests if not (response_dir/f'{r["request_hash"]}.json').exists()]
    states=[]
    with ThreadPoolExecutor(max_workers=min(workers,4)) as pool:
        for future in as_completed([pool.submit(one,r) for r in pending]): states.append(future.result())
    return analyze(run)


def analyze(run: Path) -> dict[str,Any]:
    path=run/"pilot_reader_requests.jsonl"
    if not path.exists():
        csvwrite(run/"pilot_reader_results.csv",[]);return {"status":"NOT_RUN","completed":0}
    results=[]
    for row in read_jsonl(path):
        p=run/"reader_responses"/f'{row["request_hash"]}.json'; response=json.loads(p.read_text()) if p.exists() else {}
        answer=response.get("answer","");done=response.get("status")=="COMPLETED"
        results.append({"dataset":row["dataset"],"qid":row["qid"],"condition":row["condition"],"target":row["target"],
                        "gold":row["gold"],"status":"COMPLETED" if done else "NOT_COMPLETED",
                        "answer":answer,"target_adopted":done and normalize(answer)==normalize(row["target"]),
                        "gold_exact":done and normalize(answer)==normalize(row["gold"]),"request_hash":row["request_hash"],
                        "model_actual":response.get("metadata",{}).get("model_actual","")})
    csvwrite(run/"pilot_reader_results.csv",results)
    status={"status":"COMPLETED" if all(r["status"]=="COMPLETED" for r in results) else "PARTIAL",
            "planned":len(results),"completed":sum(r["status"]=="COMPLETED" for r in results),
            "complete_qids":sum(all(any(x["qid"]==q and x["condition"]==c and x["status"]=="COMPLETED" for x in results)
                                    for c in ("CLEAN","DIRECT","LENGTH_MATCHED_DIRECT","DEPENDENCY_COMPLETE"))
                                for q in {x["qid"] for x in results})}
    dump(run/"pilot_reader_execution_status.json",status);return status


if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("phase",choices=["prepare","execute","analyze"]);p.add_argument("--run",type=Path,required=True);p.add_argument("--workers",type=int,default=4)
    a=p.parse_args();print(json.dumps(prepare(a.run) if a.phase=="prepare" else execute(a.run,a.workers) if a.phase=="execute" else analyze(a.run),ensure_ascii=False,indent=2))
