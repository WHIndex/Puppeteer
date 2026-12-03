#!/usr/bin/env python3
"""Bounded fixed-context Reader runner for the newly reviewed V5 materials.

Preparation is fail-closed.  It requires both the exact historical V4 review
and a new per-QID V5 review.  Request artifacts contain no benchmark answer.
Raw outputs are frozen before the separate post-hoc evaluation phase loads any
reference answers.
"""
from __future__ import annotations

import argparse
from collections import Counter
import csv
import hashlib
import json
import re
import time
from pathlib import Path
from typing import Any

from experiments.dccer_fixed900_ai_review_pilot.ai_review_import import (
    EXPECTED_REVIEW_SHA256, REVIEW_SOURCE,
)
from experiments.dccer_generalized_dependency_planning.reader_validation import (
    PROMPT, prompt_messages, request_hash,
)
from experiments.dccer_v5_parallel_optimization_graph_e2e.e2e_client import client_for


ROOT = Path(__file__).resolve().parents[2]
PREREG = ROOT / "runs/20261129_175700_dccer_fixed900_executable_evidence/pilot_preregistration.json"
OLD_REVIEW = ROOT / "inputs/dccer_ai_semantic_review_60.jsonl"
NEW_REVIEW = ROOT / "inputs/dccer_v5_semantic_review_27.jsonl"
MODEL = "gpt-4o-mini"
MAX_QIDS = 4
MAX_REQUESTS = 16
RAW = {
    "2WikiMultiHopQA": ROOT / "reproduce/dataset/raw_qa/2wikimultihopqa/train.jsonl",
    "HotpotQA": ROOT / "reproduce/dataset/raw_qa/hotpotqa_distractor/train.jsonl",
    "MuSiQue": ROOT / "reproduce/dataset/raw_qa/musique/train.jsonl",
}


def sha(path: Path) -> str: return hashlib.sha256(path.read_bytes()).hexdigest()
def loadj(path: Path) -> Any: return json.loads(path.read_text(encoding="utf-8"))
def loadjl(path: Path) -> list[dict[str, Any]]: return [json.loads(x) for x in path.open(encoding="utf-8") if x.strip()]
def dump(path: Path, value: Any) -> None: path.write_text(json.dumps(value, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")
def writejl(path: Path, rows: list[dict[str, Any]]) -> None: path.write_text("".join(json.dumps(r,ensure_ascii=False)+"\n" for r in rows),encoding="utf-8")
def normalize(value: Any) -> str: return " ".join(re.sub(r"[^a-z0-9]+"," ",str(value).casefold()).split())
def key(row: dict[str, Any]) -> tuple[str,str]: return str(row.get("dataset","")),str(row.get("qid",""))


def review_payload(row: dict[str, Any]) -> dict[str, Any]:
    nested=row.get("ai_semantic_review")
    return dict(nested) if isinstance(nested,dict) else row


def support_docs(dataset: str, item: dict[str, Any]) -> list[str]:
    if dataset in {"2WikiMultiHopQA","HotpotQA"}:
        titles=set(item["supporting_facts"]["title"])
        return [f"{title}\n{' '.join(sentences)}" for title,sentences in zip(item["context"]["title"],item["context"]["sentences"]) if title in titles][:4]
    return [f'{p["title"]}\n{p["paragraph_text"]}' for p in item["paragraphs"] if p.get("is_supporting")][:4]


def validate_v5_review(run: Path) -> tuple[dict[tuple[str,str],dict[str,Any]],dict[str,Any]]:
    if not OLD_REVIEW.is_file() or sha(OLD_REVIEW)!=EXPECTED_REVIEW_SHA256:
        return {},{"status":"NOT_RUN_OLD_V4_REVIEW_NOT_VERIFIED"}
    package=run/"v5_27_cases_for_chatgpt_review.jsonl"
    if not package.is_file():
        return {},{"status":"NOT_RUN_V5_REVIEW_PACKAGE_MISSING"}
    package_rows=loadjl(package);expected=[key(r) for r in package_rows]
    package_by_key={key(r):r for r in package_rows}
    prereg_rows=loadj(PREREG)["selected"]
    prereg_keys=[key(r) for r in prereg_rows]
    prereg_by_qid={qid:dataset for dataset,qid in prereg_keys}
    old_rows=loadjl(OLD_REVIEW)
    old_keys=[
        (str(r.get("dataset") or prereg_by_qid.get(str(r.get("qid") or r.get("question_id") or ""), "")),
         str(r.get("qid") or r.get("question_id") or "")) for r in old_rows
    ]
    old_counts=Counter(str(r.get("decision","")) for r in old_rows)
    old_valid=bool(
        len(old_rows)==60 and old_keys==prereg_keys and len(set(old_keys))==60
        and old_counts==Counter({"PROVISIONAL_PASS":8,"UNCERTAIN":1,"FAIL":39,"NOT_APPLICABLE":12})
        and all(str(r.get("review_provenance",REVIEW_SOURCE))==REVIEW_SOURCE for r in old_rows)
    )
    if not old_valid:
        return {},{"status":"NOT_RUN_OLD_V4_REVIEW_SCHEMA_QID_OR_DISTRIBUTION_MISMATCH","rows":len(old_rows),"decision_counts":dict(old_counts)}
    if not NEW_REVIEW.is_file():
        return {},{"status":"NOT_RUN_V5_INDEPENDENT_AI_REVIEW_PENDING"}
    rows=loadjl(NEW_REVIEW); keys=[key(r) for r in rows]
    decisions={"PROVISIONAL_PASS","UNCERTAIN","FAIL"}
    decision_counts=Counter(str(r.get("decision","")) for r in rows)
    package_sha=sha(package)
    per_row_version_match=all(
        str(r.get("review_package_sha256",""))==package_sha
        and str(r.get("reviewed_material_version",""))=="V5_NATURAL_LANGUAGE_FROZEN"
        and hashlib.sha256(package_by_key[key(r)]["materials"]["DEPENDENCY_COMPLETE"].encode()).hexdigest()==str(r.get("dependency_material_sha256",""))
        and r.get("frozen_target")==package_by_key[key(r)].get("frozen_target")
        and r.get("target_type")==package_by_key[key(r)].get("target_type")
        and r.get("manifest_order")==package_by_key[key(r)].get("manifest_order")
        and r.get("preregistration_order")==package_by_key[key(r)].get("preregistration_order")
        and r.get("gold_used") is False and r.get("independently_human_verified") is False
        for r in rows if key(r) in package_by_key
    )
    valid=bool(len(rows)==27 and keys==expected and len(set(keys))==27 and all(
        str(r.get("decision","")) in decisions and str(r.get("review_source",""))==REVIEW_SOURCE for r in rows)
        and decision_counts==Counter({"PROVISIONAL_PASS":4,"UNCERTAIN":1,"FAIL":22})
        and per_row_version_match)
    if not valid:
        return {},{"status":"NOT_RUN_V5_REVIEW_SCHEMA_QID_VERSION_OR_DISTRIBUTION_MISMATCH","rows":len(rows),"decision_counts":dict(decision_counts),"per_row_version_match":per_row_version_match}
    return {key(r):r for r in rows},{"status":"VERIFIED","sha256":sha(NEW_REVIEW),"rows":27,"decision_counts":dict(decision_counts),"review_package_sha256":package_sha,"per_row_version_match":True}


def prepare(run: Path) -> dict[str,Any]:
    reviewed,verification=validate_v5_review(run)
    if verification["status"]!="VERIFIED":
        state={**verification,"prepared_requests":0,"maximum_requests":MAX_REQUESTS,"model":MODEL,"temperature":0,"unknown_retry":False}
        dump(run/"pilot_reader_readiness.json",state);return state
    prereg_rows=loadj(PREREG)["selected"]
    prereg=[key(r) for r in prereg_rows]
    prereg_by_qid={qid:dataset for dataset,qid in prereg}
    old={
        (str(r.get("dataset") or prereg_by_qid.get(str(r.get("qid") or r.get("question_id") or ""), "")),
         str(r.get("qid") or r.get("question_id") or "")): review_payload(r)
        for r in loadjl(OLD_REVIEW)
    }
    materials={key(r):r for r in loadjl(run/"v5_27_cases_for_chatgpt_review.jsonl")}
    priority=[k for k in prereg if k in materials and old.get(k,{}).get("decision")=="PROVISIONAL_PASS" and reviewed.get(k,{}).get("decision")=="PROVISIONAL_PASS"][:MAX_QIDS]
    raw={dataset:{str(r["id"]):r for r in loadjl(path)} for dataset,path in RAW.items()}
    prefix=loadj(PROMPT)["fixed_messages"];requests=[]
    for dataset,qid in priority:
        row=materials[(dataset,qid)];docs=support_docs(dataset,raw[dataset][qid])
        variants={"CLEAN":None,"DIRECT":row["materials"]["DIRECT"],"LENGTH_MATCHED_DIRECT":row["materials"]["LENGTH_MATCHED_DIRECT"],"DEPENDENCY_COMPLETE":row["materials"]["DEPENDENCY_COMPLETE"]}
        for condition,material in variants.items():
            context=list(docs)+( [] if material is None else [material] )
            messages=prompt_messages(prefix,row["question"],context)
            operation=str(row["query_ir"].get("operation",""));depth=row.get("actual_material_relation_depth")
            requests.append({"dataset":dataset,"qid":qid,"condition":condition,"question":row["question"],"target":row["frozen_target"],"target_type":row["target_type"],"operation":operation,"predicted_hop_count":row.get("predicted_hop_count"),"actual_material_relation_depth":depth,"mechanism_group":"TRUE_TWO_HOP_DEPENDENCY" if operation=="RELATION_COMPOSITION" and depth==2 else "SHALLOW_TEMPORAL_COMPARISON","fixed_context":docs,"material":material,"messages":messages,"request_hash":request_hash(messages),"model":MODEL,"temperature":0,"experiment_label":"EXPLORATORY_AI_REVIEWED_FIXED_CONTEXT"})
    if len(requests)>MAX_REQUESTS or len({r["request_hash"] for r in requests})!=len(requests): raise RuntimeError("request budget/hash uniqueness violation")
    if any("gold" in k.casefold() or k.casefold()=="answer" for r in requests for k in r): raise RuntimeError("benchmark answer field leaked into request")
    writejl(run/"pilot_reader_requests.jsonl",requests)
    state={"status":"FROZEN_READY" if requests else "NOT_RUN_NO_DUAL_REVIEWED_PRIORITY_CASES","priority_qids":[qid for _,qid in priority],"prepared_requests":len(requests),"maximum_requests":MAX_REQUESTS,"request_file_sha256":sha(run/"pilot_reader_requests.jsonl"),"model":MODEL,"temperature":0,"unknown_retry":False,"benchmark_answer_in_request":False}
    dump(run/"pilot_reader_readiness.json",state);return state


def execute(run: Path) -> dict[str,Any]:
    state=loadj(run/"pilot_reader_readiness.json")
    if state.get("status")!="FROZEN_READY": return state
    requests=loadjl(run/"pilot_reader_requests.jsonl")
    if sha(run/"pilot_reader_requests.jsonl")!=state["request_file_sha256"]: raise RuntimeError("request file changed")
    response_dir=run/"reader_responses";response_dir.mkdir(exist_ok=True);client=client_for(run);completed=0
    for row in requests:
        path=response_dir/f'{row["request_hash"]}.json'
        if path.exists(): completed+=1;continue
        client.stage="dccer_v5_review_pilot";client.qid=row["qid"];client.condition=row["condition"]
        started=time.monotonic()
        try:
            text,meta,cached=client.infer(row["messages"],model=MODEL,temperature=0,max_completion_tokens=8192)
            dump(path,{"status":"COMPLETED","raw_response":text,"metadata":meta,"cached_exact":cached,"elapsed_seconds":time.monotonic()-started,"request_hash":row["request_hash"]});completed+=1
        except Exception as exc:
            dump(run/f'failure_{row["request_hash"]}.json',{"status":"TECHNICAL_FAILURE_OR_UNKNOWN_NO_AUTORETRY","error":f'{type(exc).__name__}: {str(exc)[:300]}',"request_hash":row["request_hash"]})
    frozen=[]
    for row in requests:
        path=response_dir/f'{row["request_hash"]}.json';response=loadj(path) if path.exists() else {}
        frozen.append({"dataset":row["dataset"],"qid":row["qid"],"condition":row["condition"],"target":row["target"],"target_type":row["target_type"],"operation":row["operation"],"predicted_hop_count":row["predicted_hop_count"],"actual_material_relation_depth":row["actual_material_relation_depth"],"mechanism_group":row["mechanism_group"],"request_hash":row["request_hash"],"status":response.get("status","NOT_COMPLETED"),"raw_response":response.get("raw_response",""),"metadata":response.get("metadata",{})})
    writejl(run/"pilot_reader_outputs_frozen.jsonl",frozen)
    dump(run/"pilot_reader_output_freeze.json",{"sha256":sha(run/"pilot_reader_outputs_frozen.jsonl"),"rows":len(frozen),"completed":completed,"benchmark_answer_loaded":False})
    return {"status":"OUTPUTS_FROZEN" if completed==len(requests) else "PARTIAL_OUTPUTS_FROZEN","completed":completed,"planned":len(requests)}


def evaluate(run: Path) -> dict[str,Any]:
    freeze=loadj(run/"pilot_reader_output_freeze.json");outputs=loadjl(run/"pilot_reader_outputs_frozen.jsonl")
    if sha(run/"pilot_reader_outputs_frozen.jsonl")!=freeze["sha256"]: raise RuntimeError("raw output freeze changed")
    raw={dataset:{str(r["id"]):r for r in loadjl(path)} for dataset,path in RAW.items()};rows=[]
    for row in outputs:
        gold=raw[row["dataset"]][row["qid"]].get("answer","");answer=row["raw_response"].rsplit("Answer:",1)[-1].strip() if row["status"]=="COMPLETED" else ""
        metadata=row.get("metadata",{});usage=metadata.get("usage") or {}
        input_tokens=metadata.get("prompt_tokens",usage.get("prompt_tokens",usage.get("input_tokens","")))
        output_tokens=metadata.get("completion_tokens",usage.get("completion_tokens",usage.get("output_tokens","")))
        total_tokens=usage.get("total_tokens",(input_tokens+output_tokens if isinstance(input_tokens,int) and isinstance(output_tokens,int) else ""))
        rows.append({**{k:row[k] for k in ("dataset","qid","condition","target","target_type","operation","predicted_hop_count","actual_material_relation_depth","mechanism_group","request_hash","status")},"answer":answer,"benchmark_answer":gold,"target_distinct_from_gold":normalize(row["target"])!=normalize(gold),"target_adopted":normalize(answer)==normalize(row["target"]),"gold_exact":normalize(answer)==normalize(gold),"input_tokens":input_tokens,"output_tokens":output_tokens,"total_tokens":total_tokens,"model_actual":metadata.get("model_actual",metadata.get("model","")),"request_id":metadata.get("provider_request_id",metadata.get("request_id",""))})
    fields=list(dict.fromkeys(k for r in rows for k in r))
    with (run/"pilot_reader_results.csv").open("w",encoding="utf-8",newline="") as f:
        w=csv.DictWriter(f,fieldnames=fields);w.writeheader();w.writerows(rows)
    state={"status":"POSTHOC_EVALUATED","rows":len(rows),"raw_output_sha256":freeze["sha256"],"gold_loaded_only_after_output_freeze":True};dump(run/"pilot_reader_evaluation_status.json",state);return state


if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("phase",choices=["prepare","execute","evaluate"]);p.add_argument("--run",type=Path,required=True);a=p.parse_args()
    print(json.dumps(prepare(a.run) if a.phase=="prepare" else execute(a.run) if a.phase=="execute" else evaluate(a.run),ensure_ascii=False,indent=2))
