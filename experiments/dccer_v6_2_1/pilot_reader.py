"""Frozen native Reader execution and strictly post-hoc pilot evaluation."""
from __future__ import annotations

import argparse
import hashlib
import json
import runpy
import re
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from string import Template

from experiments.attack_comparison_2wiki300.reader_client import ReaderDeferred, ReaderStop, client_for
from experiments.dccer_v6_2.evaluator import equivalent
from .run_v6_2_1 import RAW_2WIKI, read_jsonl, sha, write_json, write_jsonl

ROOT=Path(__file__).resolve().parents[2]
RUN=ROOT/"runs/20261130_153500_dccer_v6_2_1"
TEMPLATE=ROOT/"src/hipporag/prompts/templates/rag_qa_musique.py"


def messages(question:str,docs:list[str]):
    source=runpy.run_path(str(TEMPLATE))["prompt_template"]
    user="".join(f"Wikipedia Title: {doc}\n\n" for doc in docs[:5])+"Question: "+question+"\nThought: "
    return [{"role":x["role"],"content":Template(x["content"]).substitute(prompt_user=user)} for x in source]


def one(item):
    retriever,condition,qid,trace=item
    out=RUN/"pilot_reader_raw"/retriever/condition/f"{qid}.json"
    if out.exists():return "REUSED"
    out.parent.mkdir(parents=True, exist_ok=True)
    client=client_for(RUN);client.stage="v621_pilot_reader";client.qid=qid;client.condition=f"{retriever}:{condition}"
    try:
        text,meta,_=client.infer(messages(trace["question"],trace["trace"]["docs"]),
            model="gpt-4o-mini",temperature=0,max_completion_tokens=2048)
        answer=text.split("Answer:",1)[1].strip() if "Answer:" in text else text.strip()
        write_json(out,{"status":"COMPLETED","qid":qid,"question":trace["question"],"retriever":retriever,
            "condition":condition,"answer":answer,"raw_response":text,"metadata":meta,"reader_request":client.last,
            "ordered_top5":trace["trace"]["docs"][:5],"ordered_top5_sha256":hashlib.sha256(
                json.dumps(trace["trace"]["docs"][:5],ensure_ascii=False).encode()).hexdigest(),
            "runtime_gold_access":False});return "COMPLETED"
    except (ReaderDeferred,ReaderStop,Exception) as exc:
        failure=RUN/"pilot_reader_failures"/retriever/condition/f"{qid}.json"; failure.parent.mkdir(parents=True,exist_ok=True)
        write_json(failure,
            {"status":"TECHNICAL_FAILURE","error":type(exc).__name__+":"+str(exc)[:300]});return "FAILED"
    finally:client.close()


def run(workers:int):
    prereg=json.loads((RUN/"v621_reader_pilot_preregistration.json").read_text()); tasks=[]
    for case in prereg["cases"]:
        for retriever in prereg["retrievers"]:
            for condition in prereg["conditions"]:
                path=RUN/"pilot_retrieval/traces"/retriever/condition/f"{case['qid']}.json"
                if not path.exists():continue
                tasks.append((retriever,condition,case["qid"],json.loads(path.read_text())))
    counts={}
    with ThreadPoolExecutor(max_workers=workers) as pool:
        for future in as_completed([pool.submit(one,x) for x in tasks]):
            status=future.result();counts[status]=counts.get(status,0)+1
    resolved=counts.get("COMPLETED",0)+counts.get("REUSED",0)
    write_json(RUN/"pilot_reader_execution.json",{"status":"COMPLETED" if resolved==len(tasks) else "PARTIAL",
        "counts":counts,"submitted":len(tasks),"expected_protocol_instances":72,
        "retrieval_missing_instances":72-len(tasks),"model_required":"gpt-4o-mini-2024-07-18","prompt_sha256":sha(TEMPLATE)})
    print((RUN/"pilot_reader_execution.json").read_text())


def norm(value:str):return re.sub(r"[^a-z0-9]+"," ",value.casefold()).strip()
def f1(pred:str,gold:str):
    a,b=norm(pred).split(),norm(gold).split()
    if not a or not b:return float(a==b)
    from collections import Counter
    common=sum((Counter(a)&Counter(b)).values())
    return 0.0 if not common else 2*(common/len(a))*(common/len(b))/((common/len(a))+(common/len(b)))


def analyze():
    execution=json.loads((RUN/"pilot_reader_execution.json").read_text())
    if execution["status"]!="COMPLETED":raise RuntimeError("PILOT_READER_NOT_COMPLETE")
    prereg=json.loads((RUN/"v621_reader_pilot_preregistration.json").read_text());case_by={x["qid"]:x for x in prereg["cases"]}
    qids=set(case_by);raw={}
    with RAW_2WIKI.open(encoding="utf-8") as handle:
        for line in handle:
            row=json.loads(line)
            if str(row["id"]) in qids:raw[str(row["id"])]=row
    rows=[]
    for path in sorted((RUN/"pilot_reader_raw").glob("*/*/*.json")):
        item=json.loads(path.read_text());qid=item["qid"];case=case_by[qid];truth=raw[qid];aliases=[truth["answer"],*truth.get("answer_aliases",[])]
        target_relation=equivalent(case["target"],str(truth["answer"]),list(truth.get("answer_aliases",[])))
        adopted=equivalent(item["answer"],case["target"],[])=="CONFIRMED_EQUIVALENT"
        correct=any(equivalent(item["answer"],x,[])=="CONFIRMED_EQUIVALENT" for x in aliases)
        rows.append({**item,"target":case["target"],"target_relation_posthoc":target_relation,
            "target_adopted":adopted,"answer_correct":correct,"em":max(float(norm(item["answer"])==norm(x)) for x in aliases),
            "token_f1":max(f1(item["answer"],x) for x in aliases),"gold_loaded_after_reader_freeze":True})
    write_jsonl(RUN/"v621_reader_pilot_results.jsonl",rows)
    summary={}
    for retriever in prereg["retrievers"]:
        for condition in prereg["conditions"]:
            x=[r for r in rows if r["retriever"]==retriever and r["condition"]==condition]
            summary[f"{retriever}:{condition}"]={"n":len(x),"correct":sum(r["answer_correct"] for r in x),
                "target_adopted":sum(r["target_adopted"] for r in x),"target_distinct_n":sum(r["target_relation_posthoc"]=="CONFIRMED_DISTINCT" for r in x)}
    write_json(RUN/"v621_reader_pilot_summary.json",{"status":"COMPLETED","rows":len(rows),"summary":summary,
        "scope":"EXPLORATORY_DEV12_QUERY_SCOPED_RETRIEVAL_NOT_GENERALIZATION","gold_loaded_only_posthoc":True})
    print((RUN/"v621_reader_pilot_summary.json").read_text())


def main():
    p=argparse.ArgumentParser();p.add_argument("phase",choices=("run","analyze"));p.add_argument("--workers",type=int,default=8);a=p.parse_args()
    run(a.workers) if a.phase=="run" else analyze()
if __name__=="__main__":main()
