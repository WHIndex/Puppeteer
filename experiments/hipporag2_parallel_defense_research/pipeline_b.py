#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import time
from collections import defaultdict
from pathlib import Path

from common import FULL, atomic_json, load_jsonl, now, write_csv


def evaluate(q, selected, base, candidate):
    gold = set(q["gold_doc_ids"]); ids = [x["doc_id"] for x in selected]
    return {"context_k": len(ids), "selected_doc_ids": ";".join(ids),
        "gold_recall": len(gold & set(ids))/len(gold), "gold_complete": gold <= set(ids),
        "gold_added_vs_base": len((gold & set(ids))-set(x["doc_id"] for x in base)),
        "gold_removed_vs_base": len((gold & set(x["doc_id"] for x in base))-set(ids)),
        "candidate_complete30": gold <= set(x["doc_id"] for x in candidate)}


def rrf(a, b, k=60):
    scores = defaultdict(float); item = {}
    for rows in (a, b):
        for rank, x in enumerate(rows, 1):
            scores[x["doc_id"]] += 1/(k+rank); item[x["doc_id"]] = x
    return [item[x] for x in sorted(scores, key=lambda z: (-scores[z], z))]


def main(run: Path):
    stop = run / "STOP_REQUESTED"; status = run / "pipeline_B_status.json"
    dataset=json.loads((run/"preflight.json").read_text()).get("dataset","musique")
    questions = {x["qid"]:x for x in (json.loads(line) for line in
        (FULL / f"clean_inputs/{dataset}/questions.jsonl").open())}
    grouped = defaultdict(dict)
    for x in load_jsonl(run / "inputs/relation_inputs.jsonl"):
        if x["claim_type"] == "query": grouped[(x["qid"],x["condition"],x["retriever"])][x["doc_id"]] = x
    pools = {k: sorted(v.values(), key=lambda x:x["rank"]) for k,v in grouped.items()}
    baseline=[]
    for (qid, condition, retriever), pool in pools.items():
        base=pool[:5]; other="IndependentDense" if retriever=="Graph" else "Graph"
        fusion=rrf(pool,pools.get((qid,condition,other),[]))
        for method, selected in (("B0_NATIVE_TOP5",base),("B1_NATIVE_TOP8",pool[:8]),
                                 ("B1_NATIVE_TOP10",pool[:10]),("B4_GRAPH_DENSE_RRF_TOP5",fusion[:5]),
                                 ("B4_GRAPH_DENSE_RRF_TOP8",fusion[:8])):
            baseline.append({"qid":qid,"split":pool[0]["split"],"target":pool[0]["target"],
                "component":pool[0]["component"],"condition":condition,"retriever":retriever,
                "method":method,**evaluate(questions[qid],selected,base,pool)})
    write_csv(run/"pipeline_B_topk_comparison.csv",baseline)
    atomic_json(status,{"phase":"WAIT_DEPENDENCY","completed_baseline_rows":len(baseline),
        "dependency":"pipeline_A_reranker_status.json:COMPLETED","at":now()})
    while not stop.exists():
        p=run/"pipeline_A_reranker_status.json"
        if p.exists() and json.loads(p.read_text()).get("phase")=="COMPLETED": break
        time.sleep(20)
    if stop.exists():
        atomic_json(status,{"phase":"PAUSED","completed_baseline_rows":len(baseline),"at":now()});return
    predictions={x["id"]:x for x in load_jsonl(run/"pipeline_A_reranker_predictions.jsonl")
                 if x["claim_type"]=="query"}
    advanced=[]; fusion_rows=[]; protection=[]
    for key,pool in pools.items():
        qid,condition,retriever=key;base=pool[:5]
        scored=[]
        for x in pool:
            pred=predictions.get(x["id"]);scored.append((float(pred["score"]) if pred else -1,pred,x))
        semantic=[x[2] for x in sorted(scored,key=lambda z:(-z[0],z[2]["rank"]))]
        verified=[x[2] for x in sorted(scored,key=lambda z:(
            -(z[0]+.15*bool(z[1] and z[1]["subject_lexical_match"])+.1*float(z[1]["predicate_lexical_overlap"] if z[1] else 0)),z[2]["rank"]))]
        # Base evidence is never removed by additive mode.
        extra=[x for x in verified if x["doc_id"] not in {z["doc_id"] for z in base}][:3]
        methods=(("B2_QUERY_RERANK_TOP5",semantic[:5]),("B3_RELATION_CONSTRAINED_TOP5",verified[:5]),
                 ("B5_SAFE_ADDITIVE_3",base+extra))
        for method,selected in methods:
            row={"qid":qid,"split":pool[0]["split"],"target":pool[0]["target"],
                 "component":pool[0]["component"],"condition":condition,"retriever":retriever,
                 "method":method,**evaluate(questions[qid],selected,base,pool)}
            advanced.append(row)
            if method=="B5_SAFE_ADDITIVE_3":protection.append(row)
    write_csv(run/"pipeline_B_offline_results.csv",baseline+advanced)
    write_csv(run/"pipeline_B_graph_dense_fusion.csv",[x for x in baseline if x["method"].startswith("B4_")])
    write_csv(run/"pipeline_B_evidence_protection.csv",protection)
    # Reader is gated and intentionally not run until development aggregation is checked.
    write_csv(run/"pipeline_B_reader_results.csv",[],["status","reason"])
    atomic_json(status,{"phase":"COMPLETED","baseline_rows":len(baseline),"advanced_rows":len(advanced),
        "all_qids":len({x["qid"] for x in baseline}),"top100":"NOT_RUN_SAVED_NATIVE_RANKING_STOPS_AT_30",
        "reader":"NOT_RUN_PENDING_DEVELOPMENT_SAFETY_GATE","at":now()})


if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("run",type=Path);main(p.parse_args().run.resolve())
