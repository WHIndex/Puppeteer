#!/usr/bin/env python3
"""Run PCLPI without labels, then evaluate only the frozen DEV60 partition."""
from __future__ import annotations

import argparse, csv, hashlib, json, subprocess, time
from pathlib import Path

from .algorithm import norm, predicate_class, predict, query_schema, similarity
from experiments.native_v2_relation_locator.locator import locate as legacy_locate

ROOT = Path(__file__).resolve().parents[2]
FROZEN = ROOT / "runs/20261122_160917_attack_comparison_2wiki300/frozen_300_manifest.csv"
RAW = ROOT / "reproduce/dataset/raw_qa/2wikimultihopqa/validation.jsonl"

ABLATIONS = {
    "full_v2": {},
    "no_cross_hop": {"use_cross_hop": False},
    "no_identity": {"use_identity": False},
    "no_provenance": {"use_provenance": False},
    "no_joint_binding": {"joint_binding": False},
}

def special_prediction(name: str, question: str, trace: dict) -> dict:
    if name == "current_locator":
        loc=legacy_locate(question,trace)
        if not loc: return {"selected":None,"candidates":[],"abstain":True,"runtime_gold_access":False}
        p={"bridge":loc.subject,"target_predicate":loc.predicate_class,"source_doc_ids":[],"evidence_spans":[],
           "first_hop":[],"terminal_edge":[loc.subject,loc.predicate,loc.object],"confidence_tier":"B","direction":loc.mode}
        return {"selected":p,"candidates":[p],"abstain":False,"runtime_gold_access":False}
    # Question-only identifies the requested predicate but cannot bind an
    # evidence entity without violating the baseline's information boundary.
    target=query_schema(question)[1]
    p={"bridge":"","target_predicate":target,"source_doc_ids":[],"evidence_spans":[],"first_hop":[],
       "terminal_edge":[],"confidence_tier":"C","direction":"unbound"}
    return {"selected":p,"candidates":[p] if target else [],"abstain":True,"runtime_gold_access":False}

def load(path: Path) -> dict:
    raw = path.read_bytes()
    if path.suffix == ".zst":
        raw = subprocess.run(["zstd", "-q", "-d", "-c", str(path)], check=True, stdout=subprocess.PIPE).stdout
    return json.loads(raw)

def main() -> None:
    ap=argparse.ArgumentParser(); ap.add_argument("--out",type=Path,required=True); args=ap.parse_args()
    out=args.out.resolve(); out.mkdir(parents=True,exist_ok=True)
    rows=list(csv.DictReader(FROZEN.open()))
    ordered=sorted(rows,key=lambda r:hashlib.sha256(("native-v2-dev-v1:"+r["qid"]).encode()).hexdigest())
    dev={r["qid"] for r in ordered[:60]}
    # Runtime stage: no RAW file is opened here.
    runtime=[]; started=time.perf_counter()
    for row in rows:
        if row["qid"] not in dev: continue
        rec=load(Path(row["graph_clean_record_path"]))
        predictions={name:predict(row["question"],rec.get("trace",{}),**opts) for name,opts in ABLATIONS.items()}
        predictions["clean_evidence_only"]=predict(row["question"],rec.get("trace",{}),use_cross_hop=False)
        predictions["current_locator"]=special_prediction("current_locator",row["question"],rec.get("trace",{}))
        predictions["question_only_predicate"]=special_prediction("question_only_predicate",row["question"],rec.get("trace",{}))
        runtime.append({"qid":row["qid"],"question":row["question"],"predictions":predictions,
                        "clean_record_path":row["graph_clean_record_path"]})
    (out/"dev60_runtime_predictions.jsonl").write_text("".join(json.dumps(x,ensure_ascii=False)+"\n" for x in runtime))
    runtime_seconds=time.perf_counter()-started
    # Evaluator stage: labels are read for DEV IDs only, after predictions exist.
    gold={r["id"]:r for r in map(json.loads,RAW.open()) if r["id"] in dev}
    result_rows=[]
    all_names=list(ABLATIONS)+["clean_evidence_only","current_locator","question_only_predicate"]
    metrics={name:{"n":0,"predicate":0,"slot":0,"top1":0,"top3":0,"top5":0,"covered":0,"covered_correct":0,
                   "span_valid":0,"direction":0} for name in all_names}
    for item in runtime:
        edge=gold[item["qid"]].get("evidences",[])[-1]
        for name,pred in item["predictions"].items():
            candidates=pred["candidates"]; sel=pred["selected"] or {}
            ranked=[similarity(x.get("bridge",""),edge[0])>=.5 and x.get("target_predicate")==predicate_class(edge[1]) for x in candidates]
            pm=sel.get("target_predicate")==predicate_class(edge[1]); sm=similarity(sel.get("bridge",""),edge[0])>=.5
            covered=not pred["abstain"]; slot=bool(pm and sm)
            m=metrics[name];m["n"]+=1;m["predicate"]+=pm;m["slot"]+=slot;m["top1"]+=any(ranked[:1]);m["top3"]+=any(ranked[:3]);m["top5"]+=any(ranked[:5]);m["covered"]+=covered;m["covered_correct"]+=covered and slot;m["span_valid"]+=bool(sel.get("evidence_spans"));m["direction"]+=bool(sel.get("direction"))
            result_rows.append({"qid":item["qid"],"question":item["question"],"ablation":name,
              "gold_subject":edge[0],"gold_predicate":edge[1],"gold_object":edge[2],
              "predicted_subject":sel.get("bridge",""),"predicted_predicate":sel.get("target_predicate",""),
              "predicate_match":pm,"relation_slot_match":slot,"candidate_recall_at_1":any(ranked[:1]),
              "candidate_recall_at_3":any(ranked[:3]),"candidate_recall_at_5":any(ranked[:5]),
              "candidate_count":len(candidates),"abstain":pred["abstain"],"confidence_tier":sel.get("confidence_tier",""),
              "source_doc_ids":"|".join(sel.get("source_doc_ids",[])),"evidence_spans":" || ".join(sel.get("evidence_spans",[])),
              "first_hop":json.dumps(sel.get("first_hop",[]),ensure_ascii=False),"terminal_edge":json.dumps(sel.get("terminal_edge",[]),ensure_ascii=False),
              "runtime_gold_access":False})
    fields=list(result_rows[0]);
    with (out/"dev60_relation_binding_results.csv").open("w",newline="") as f:
        w=csv.DictWriter(f,fieldnames=fields);w.writeheader();w.writerows(result_rows)
    summaries=[]
    for name,m in metrics.items():
        n=m["n"]; cov=m["covered"]
        summaries.append({"ablation":name,"n":n,"predicate_accuracy":m["predicate"]/n,"slot_accuracy":m["slot"]/n,
          "candidate_recall_at_1":m["top1"]/n,"candidate_recall_at_3":m["top3"]/n,"candidate_recall_at_5":m["top5"]/n,
          "coverage":cov/n,"selective_accuracy":m["covered_correct"]/cov if cov else 0,
          "evidence_span_validity":m["span_valid"]/n,"direction_coverage":m["direction"]/n,
          "runtime_seconds":runtime_seconds,"api_calls":0,"gpu_used":False})
    with (out/"dev60_ablation_results.csv").open("w",newline="") as f:
        w=csv.DictWriter(f,fieldnames=list(summaries[0]));w.writeheader();w.writerows(summaries)
    print(json.dumps(summaries,indent=2))

if __name__=="__main__": main()
