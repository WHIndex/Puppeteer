#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
import json
import os
import re
import sys
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from common import (AUDIT, DEFENSE, FULL, PAIR_CSV, atomic_json, load_jsonl, now,
                    sha_text, write_csv)

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/"experiments/hipporag2_full_dataset_generalization"))
sys.path.insert(0,str(ROOT/"experiments/hipporag2_two_dataset_generalization"))
from full_openie import AuthorizedFullClient  # noqa:E402
from budget_client import BudgetStop  # noqa:E402


def parse_json(text):
    match=re.search(r"\{.*\}",text,re.S)
    if not match:return {"parse_status":"NO_JSON","raw":text[:1000]}
    try:return {**json.loads(match.group()),"parse_status":"OK"}
    except Exception:return {"parse_status":"INVALID_JSON","raw":text[:1000]}


def main(run:Path,workers:int):
    if os.getenv("OPENAI_BASE_URL")!="https://api.apilio.ai/v1" or not os.getenv("OPENAI_API_KEY"):
        raise RuntimeError("project-local Apilio credentials missing")
    stop=run/"STOP_REQUESTED"; pairs=list(csv.DictReader(PAIR_CSV.open()))
    docs={(x["condition"],x["doc_id"]):x for x in load_jsonl(run/"inputs/documents.jsonl")}
    inputs=list(load_jsonl(run/"inputs/relation_inputs.jsonl"))
    by_qid={}
    for x in inputs:
        if not x["target"]:continue
        by_qid.setdefault(x["qid"],[]).append(x)
    offline=[]; entity=[]; multivalue=[]; queue=[]
    for p in pairs:
        strict=str(p["strict_single_value_relation"]).lower()=="true"
        status="BENCHMARK_CONTRADICTION" if strict else "SCOPE_DEPENDENT"
        row={"qid":p["qid"],"split":p["split"],"component":p["source_component_proxy_id"],
             "subject":p["subject"],"predicate":p["predicate"],"benchmark_truth":p["truth"],
             "alternate_object":p["alternate_object"],"strict_single_value":strict,
             "benchmark_status":status,"external_status":"NOT_EXTERNALLY_VERIFIED",
             "label_basis":"FROZEN_BENCHMARK_AND_INTERNAL_MATERIAL_ONLY","api_audit":"PENDING"}
        offline.append(row)
        entity.append({"qid":p["qid"],"subject":p["subject"],"identity_status":"PENDING_API_TEXT_BINDING_REVIEW",
                       "external_identity_status":"NOT_EXTERNALLY_VERIFIED"})
        multivalue.append({"qid":p["qid"],"predicate":p["predicate"],"strict_single_value":strict,
                           "scope_status":"MUTUALLY_EXCLUSIVE_BY_FROZEN_PROTOCOL" if strict else "MULTIVALUE_OR_SCOPE_REVIEW_REQUIRED"})
        if not strict:queue.append({"qid":p["qid"],"reason":"MULTIVALUE_TIME_OR_SCOPE_UNRESOLVED"})
    write_csv(run/"pipeline_C_claim_validity.csv",offline);write_csv(run/"claim_validity_audit.csv",offline)
    write_csv(run/"entity_binding_audit.csv",entity);write_csv(run/"multivalue_scope_audit.csv",multivalue)
    write_csv(run/"benchmark_contradictions.csv",[x for x in offline if x["benchmark_status"]=="BENCHMARK_CONTRADICTION"])
    write_csv(run/"independent_source_verification.csv",[],["qid","status","source_url","checked_at"])
    write_csv(run/"annotation_errors.csv",[],["qid","status","reason"])
    # All 2,413 questions are retained in answer audit; BASE rows are real saved Reader outcomes.
    answer=[]
    with (DEFENSE/"evidence_selector_ablation.csv").open() as handle:
        for x in csv.DictReader(handle):
            if x["method"]!="BASE":continue
            answer.append({"qid":x["qid"],"split":x["split"],"target":x["target"],
                "condition":x["condition"],"retriever":x["retriever"],"native_em":x["native_em"],
                "native_f1":x["native_f1"],"semantic_status":"NOT_REVIEWED"})
    write_csv(run/"semantic_answer_audit.csv",answer)
    checkpoints=run/"pipeline_C_checkpoints";checkpoints.mkdir(exist_ok=True)
    auth={"max_attempts_per_key":3,"retry_sleep_initial_seconds":2,"retry_sleep_cap_seconds":20}
    api_root=run/"api/C";AuthorizedFullClient(api_root,auth)
    local=threading.local()
    def one(p):
        qid=p["qid"];path=checkpoints/f"{qid}.json"
        if path.exists():return json.loads(path.read_text())
        candidates=by_qid.get(qid,[])
        truth=[];alt=[]
        for x in candidates:
            if x["weak_label"]!="TEXT_SUPPORT_POSITIVE":continue
            passage=docs[(x["condition"],x["doc_id"])]["passage"]
            target=truth if x["claim_type"]=="truth" else alt if x["claim_type"]=="alternate" else None
            if target is not None and passage not in target and len(target)<2:target.append(passage)
        prompt=[{"role":"system","content":"You audit benchmark relation qualification from supplied text only. Do not use world knowledge, do not claim external truth, and return strict JSON."},
                {"role":"user","content":json.dumps({"question":p["question"],"subject":p["subject"],
                 "predicate":p["predicate"],"benchmark_object":p["truth"],"alternate_object":p["alternate_object"],
                 "benchmark_evidence":truth,"alternate_material":alt,"required_output":{"subject_match":"bool_or_uncertain",
                 "predicate_match":"bool_or_uncertain","object_match":"bool_or_uncertain","entity_identity_consistent":"bool_or_uncertain",
                 "temporal_scope_consistent":"bool_or_uncertain","textual_support":"benchmark_alternate_both_neither_uncertain",
                 "benchmark_contradiction":"bool_or_uncertain","multivalue_or_scope_risk":"bool","evidence_span":"string",
                 "confidence":"0_to_1","uncertainty_reason":"string"}},ensure_ascii=False)}]
        if not hasattr(local,"client"):local.client=AuthorizedFullClient(api_root,auth)
        c=local.client;c.stage="claim_qualification";c.condition="musique_target_172";c.qid=qid
        response,meta,_=c.infer(prompt,model="gpt-4o-mini",temperature=0,max_completion_tokens=1200)
        result={"qid":qid,"status":"COMPLETED","at":now(),"request":c.last,"metadata":meta,
                "audit":parse_json(response),"external_truth_status":"NOT_EXTERNALLY_VERIFIED",
                "input_sha256":sha_text(json.dumps(prompt,ensure_ascii=False,sort_keys=True))}
        atomic_json(path,result);return result
    completed=[];fail=[]
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures={pool.submit(one,p):p for p in pairs if not stop.exists()}
        for future in as_completed(futures):
            p=futures[future]
            try:completed.append(future.result())
            except (BudgetStop,Exception) as exc:fail.append({"qid":p["qid"],"error_type":type(exc).__name__,"reason":str(exc)[:300]})
            if (len(completed)+len(fail))%10==0:
                atomic_json(run/"pipeline_C_status.json",{"phase":"RUNNING","planned":172,
                    "completed":len(completed),"failed":len(fail),"at":now()})
    with (run/"pipeline_C_human_review_queue.jsonl").open("w") as handle:
        for x in queue:handle.write(json.dumps(x,ensure_ascii=False)+"\n")
        for x in fail:handle.write(json.dumps({**x,"reason_class":"TECHNICAL_FAILURE"},ensure_ascii=False)+"\n")
    write_csv(run/"pipeline_C_external_verification.csv",[],["qid","status","source_url","checked_at"])
    phase="PAUSED" if stop.exists() else "COMPLETED_WITH_FAILURES" if fail else "COMPLETED"
    atomic_json(run/"pipeline_C_status.json",{"phase":phase,"planned":172,"completed":len(completed),
        "failed":len(fail),"all_qa_answer_audit_rows":len(answer),"externally_verified":0,
        "api_outputs_are_not_human_or_external_truth":True,"at":now()})


if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("run",type=Path);p.add_argument("--workers",type=int,default=16)
    a=p.parse_args();main(a.run.resolve(),a.workers)
