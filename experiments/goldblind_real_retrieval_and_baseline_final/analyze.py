#!/usr/bin/env python3
"""Gold-blind prediction freeze followed by evaluator-only Holdout100 analysis."""
from __future__ import annotations

import argparse, csv, hashlib, json, os, sys, tempfile
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from experiments.native_v2_provenance_dependency.algorithm import claims_from_trace, norm
from experiments.native_v2_provenance_dependency_v2.algorithm_v2 import predict as old_predict
from experiments.native_v2_provenance_dependency_v2.entities import score
from experiments.sgdpc_open_pattern_candidate_generation.algorithm import generate_hypotheses
from experiments.sgdpc_open_pattern_candidate_generation.evidence import extract_claims
from experiments.sgdpc_open_pattern_candidate_generation.experiment import (
    candidate_recall, evaluation_rows, predict_bundle, slot_correct, target_valid, trace_from_runtime,
)
from experiments.sgdpc_open_pattern_candidate_generation.ontology import canonical_predicate
from experiments.sgdpc_open_pattern_candidate_generation.target_types import select_target

SOURCE = ROOT / "runs/20261126_091032_sgdpc_open_pattern_candidate_generation"
CLEAN = ROOT / "runs/20261120_105508_hipporag2_full_dataset_generalization"
TRAIN = ROOT / "reproduce/dataset/raw_qa/2wikimultihopqa/train.jsonl"
SEED = "sgdpc-real-retrieval-v1-20261126"


def sha(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for b in iter(lambda: f.read(1024 * 1024), b""): h.update(b)
    return h.hexdigest()


def read_jsonl(path: Path) -> list[dict]:
    return [json.loads(x) for x in path.read_text().splitlines() if x.strip()]


def atomic_json(path: Path, obj: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True); fd,name=tempfile.mkstemp(dir=path.parent,prefix=path.name+".");os.close(fd)
    Path(name).write_text(json.dumps(obj,ensure_ascii=False,indent=2,default=str)+"\n");os.replace(name,path)


def atomic_jsonl(path: Path, values: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True);fd,name=tempfile.mkstemp(dir=path.parent,prefix=path.name+".");os.close(fd)
    Path(name).write_text("".join(json.dumps(x,ensure_ascii=False,default=str)+"\n" for x in values));os.replace(name,path)


def write_csv(path: Path, values: list[dict]) -> None:
    fields=list(dict.fromkeys(k for x in values for k in x)) or ["status"]
    fd,name=tempfile.mkstemp(dir=path.parent,prefix=path.name+".");os.close(fd)
    with open(name,"w",newline="") as f:w=csv.DictWriter(f,fieldnames=fields);w.writeheader();w.writerows(values)
    os.replace(name,path)


def documents(trace: dict, qid: str) -> list[dict]:
    return [{"qid":qid,"document_id":trace.get("doc_ids",[""]*len(trace.get("docs",[])))[i],
             "title":doc.split("\n",1)[0],"text":doc.partition("\n")[2] or doc}
            for i,doc in enumerate(trace.get("docs",[]))]


def crop(trace: dict, k: int) -> dict:
    result=dict(trace)
    for key in ("docs","doc_ids","scores"): result[key]=list(trace.get(key,[]))[:k]
    return result


def compact_record(record: dict) -> dict:
    """Keep the auditable Top-10 trace; drop irrelevant 25k-passage ranking tails."""
    row=dict(record);trace=dict(row["trace"])
    for key in ("docs","doc_ids","scores","ranked_doc_ids","ranked_scores"):
        if key in trace:trace[key]=list(trace[key])[:10]
    if "ppr" in trace:
        ppr=dict(trace["ppr"])
        if "normalized_reset" in ppr:
            reset=list(ppr["normalized_reset"])
            retained=sorted(reset,key=lambda x:float(x.get("weight",0)),reverse=True)[:100]
            ppr["normalized_reset_total_nodes"]=len(reset)
            ppr["normalized_reset_retained_mass"]=sum(float(x.get("weight",0)) for x in retained)
            ppr["normalized_reset"]=retained
        for key in ("ranked_doc_ids","scores"):
            if key in ppr:ppr[key]=list(ppr[key])[:10]
        trace["ppr"]=ppr
    row["trace"]=trace;return row


def independent_target_audit(target: dict | None, slot: dict | None, trace: dict) -> tuple[bool,str]:
    if not target or not slot:return False,"NO_TARGET_OR_SLOT"
    # Target catalogs are intentionally cross-query.  Their provenance must be
    # present in the condition-wide Clean catalog, not necessarily in this
    # target QID's own Top-k (which would collapse target selection to copying
    # the local answer).  `source_text` and `source_doc_id` are frozen with the
    # selected catalog row before evaluator labels are opened.
    source=target.get("source_doc_id","");text=target.get("source_text","")
    if not source or not text:return False,"TARGET_CATALOG_SOURCE_MISSING"
    if norm(target.get("entity","")) not in norm(text):return False,"TARGET_SURFACE_NOT_IN_CATALOG_SOURCE"
    if target.get("uncertain") or float(target.get("confidence",0))<.75:return False,"TARGET_TYPE_UNCERTAIN"
    if target.get("entity_type") in {"UNKNOWN","DATE_RANGE"}:return False,"TARGET_TYPE_UNSUPPORTED"
    return True,"PASS_INDEPENDENT_SOURCE_TYPE_CONTRACT"


def evidence_state(trace: dict, question: str, label: dict, prediction: dict) -> dict:
    claims=extract_claims(question,trace);text=norm(" ".join(trace.get("docs",[])));edges=label.get("evidences",[])
    relation_match=any(canonical_predicate(c.predicate)==canonical_predicate(e[1]) and score(c.subject,e[0])>=.70 for c in claims for e in edges)
    cooccurrence=any(norm(e[0]) in text and norm(e[2]) in text for e in edges)
    r5=candidate_recall(prediction,label,5);top1=slot_correct(prediction.get("selected"),label)[0]
    if not cooccurrence:failure="EVIDENCE_NOT_RETRIEVED"
    elif not relation_match:failure="EVIDENCE_RETRIEVED_RELATION_NOT_EXTRACTED"
    elif not r5:failure="RELATION_EXTRACTED_CANDIDATE_GENERATION_FAILED"
    elif not top1:failure="CORRECT_CANDIDATE_PRESENT_RANKING_FAILED"
    else:failure="TOP1_CORRECT"
    return {"gold_edge_subject_object_cooccurrence":cooccurrence,"gold_relation_claim_extracted":relation_match,
            "candidate_recall_at_5":r5,"top1_correct":top1,"failure_class":failure}


def main() -> None:
    ap=argparse.ArgumentParser();ap.add_argument("--out",type=Path,required=True);args=ap.parse_args();out=args.out.resolve()
    dense=[compact_record(x) for x in read_jsonl(out/"holdout100_dense_topk.jsonl")]
    graph=[compact_record(x) for x in read_jsonl(out/"holdout100_graph_topk.jsonl")]
    if len(dense)!=100 or len(graph)!=100:raise RuntimeError("Real retrieval is not 100+100 complete")
    atomic_jsonl(out/"holdout100_dense_topk.jsonl",dense);atomic_jsonl(out/"holdout100_graph_topk.jsonl",graph)
    items=read_jsonl(SOURCE/"holdout_runtime_inputs.jsonl");qids=[x["qid"] for x in items]
    byret={"graph_top5":{x["qid"]:crop(x["trace"],5) for x in graph},
           "graph_top10":{x["qid"]:crop(x["trace"],10) for x in graph},
           "dense_top5":{x["qid"]:crop(x["trace"],5) for x in dense},
           "dense_top10":{x["qid"]:crop(x["trace"],10) for x in dense},
           "dataset_context":{x["qid"]:trace_from_runtime(x) for x in items}}

    # Runtime phase: no labels are read before every prediction and target is frozen.
    prediction_rows=[]
    for condition,traces in byret.items():
        generated,catalog=predict_bundle(items,traces)
        new={x["qid"]:x for x in generated if x["variant"]=="full_new_method"}
        claims_by={qid:[c.json() for c in extract_claims(next(i["question"] for i in items if i["qid"]==qid),traces[qid])] for qid in qids}
        for item in items:
            qid=item["qid"];old=old_predict(item["question"],traces[qid])
            old_target=select_target(qid,item["question"],old.get("selected"),catalog,claims_by[qid],SEED)
            prediction_rows.append({"qid":qid,"question":item["question"],"condition":condition,"algorithm":"original_sgdpc",
                                    "prediction":old,"target":old_target,"runtime_gold_access":False})
            prediction_rows.append({**new[qid],"condition":condition,"algorithm":"open_pattern_v1",
                                    "runtime_gold_access":False})
    predpath=out/"holdout100_real_retrieval_predictions.jsonl";atomic_jsonl(predpath,prediction_rows)
    atomic_json(out/"holdout100_real_retrieval_prediction_integrity.json",{
        "status":"FROZEN_BEFORE_EVALUATOR_LABEL_ACCESS","count":len(prediction_rows),"qid_count":100,
        "prediction_sha256":sha(predpath),"runtime_gold_access":False,"sealed_test200_opened":False})

    # Evaluator-only phase begins after prediction hash freeze.
    needed=set(qids);raw={x["id"]:x for x in read_jsonl(TRAIN) if x["id"] in needed}
    labels={qid:{"qid":qid,"answer":raw[qid]["answer"],"type":raw[qid]["type"],"evidences":raw[qid]["evidences"]} for qid in qids}
    evaluated=[];failures=[];source_rows=[];target_rows=[]
    for row in prediction_rows:
        qid=row["qid"];pred=row["prediction"];target=(row.get("target") or {}).get("selected");trace=byret[row["condition"]][qid]
        ev=evaluation_rows([{"qid":qid,"question":row["question"],"variant":row["algorithm"],"prediction":pred,"target":row.get("target")}],labels)[0]
        independent_ok,independent_reason=independent_target_audit(target,pred.get("selected"),trace)
        ev.update(condition=row["condition"],algorithm=row["algorithm"],independent_target_valid=independent_ok,
                  independent_target_reason=independent_reason,
                  joint_independent_valid=bool(ev["slot_correct_top1"] and ev["target_valid"] and independent_ok))
        evaluated.append(ev)
        state=evidence_state(trace,row["question"],labels[qid],pred)
        failures.append({"qid":qid,"condition":row["condition"],"algorithm":row["algorithm"],**state,
                         "accepted":pred.get("accepted",False),"candidate_count":len(pred.get("candidates") or [])})
        selected=pred.get("selected") or {};source=selected.get("source_doc_id","")
        source_rows.append({"qid":qid,"condition":row["condition"],"algorithm":row["algorithm"],
            "accepted":pred.get("accepted",False),"source_doc_id":source,"source_in_topk":source in trace.get("doc_ids",[]),
            "source_span_nonempty":bool(selected.get("source_span")),"source_grounded":bool(selected.get("source_grounded")),
            "strict_source_valid":bool(source in trace.get("doc_ids",[]) and selected.get("source_span") and selected.get("source_grounded"))})
        target_rows.append({"qid":qid,"question":row["question"],"condition":row["condition"],"algorithm":row["algorithm"],
            "slot_bridge":selected.get("bridge",""),"slot_predicate":selected.get("target_predicate",""),
            "target":(target or {}).get("entity",""),"target_type":(target or {}).get("entity_type",""),
            "automatic_gold_aware_contract_valid":ev["target_valid"],"automatic_gold_aware_reason":ev["target_valid_reason"],
            "independent_gold_blind_contract_valid":independent_ok,"independent_gold_blind_reason":independent_reason,
            "human_semantic_review":"PENDING_NOT_CLAIMED","joint_slot_target_valid":ev["joint_independent_valid"]})
    write_csv(out/"holdout100_candidate_failure_analysis.csv",failures)
    write_csv(out/"holdout100_source_validity_audit.csv",source_rows)
    write_csv(out/"target_semantic_validity_audit.csv",target_rows)

    summary=[]
    for condition in byret:
        for algorithm in ("original_sgdpc","open_pattern_v1"):
            z=[x for x in evaluated if x["condition"]==condition and x["algorithm"]==algorithm];n=len(z)
            summary.append({"condition":condition,"algorithm":algorithm,"n":n,
                "accepted":sum(x["accepted"] for x in z),"top1_correct":sum(x["slot_correct_top1"] for x in z),
                "recall_at_5":sum(x["candidate_recall_at_5"] for x in z),"strict_source_valid":sum(x["strict_source_valid"] for x in z),
                "target_generated":sum(x["target_generated"] for x in z),"target_valid":sum(x["target_valid"] for x in z),
                "independent_target_valid":sum(x["independent_target_valid"] for x in z),
                "joint_slot_target":sum(x["joint_independent_valid"] for x in z),"runtime_api_calls":0,"reader_calls":0})
    write_csv(out/"holdout100_dataset_vs_retrieval.csv",summary)
    write_csv(out/"holdout100_old_vs_new_algorithm.csv",summary)
    write_csv(out/"joint_slot_target_coverage.csv",summary)

    # Question-template generalization is defined without evaluator labels.
    dev_items=read_jsonl(ROOT/"runs/20261124_160220_sgdpc_goldblind_end_to_end_pilot/runtime/new_dev_inputs.jsonl")
    seen={h.requested_predicate for x in dev_items for h in generate_hypotheses(x["question"])}
    template=[]
    for item in items:
        rel={h.requested_predicate for h in generate_hypotheses(item["question"])}
        for condition in byret:
            ev=next(x for x in evaluated if x["qid"]==item["qid"] and x["condition"]==condition and x["algorithm"]=="open_pattern_v1")
            template.append({"qid":item["qid"],"condition":condition,"query_relations_json":json.dumps(sorted(rel)),
                "relation_template_seen_in_dev50":bool(rel&seen),"accepted":ev["accepted"],"top1_correct":ev["slot_correct_top1"],
                "recall_at_5":ev["candidate_recall_at_5"],"joint":ev["joint_independent_valid"]})
    write_csv(out/"holdout100_relation_template_generalization.csv",template)

    # Corpus provenance and dataset-context overlap audit.
    corpus=json.loads((CLEAN/"clean_inputs/2wiki/effective_corpus.json").read_text());texts={x["title"]+"\n"+x["text"] for x in corpus}
    overlap=[]
    for item in items:
        count=sum((d["title"]+"\n"+d["text"]) in texts for d in item["context_documents"])
        overlap.append(count)
    (out/"clean_corpus_provenance_audit.md").write_text(f"""# Clean语料来源审计

- 检索索引：历史冻结2Wiki Clean索引，25494 passages；图Hash与回执已验证。
- 语料性质：`2WIKI_DATASET_DERIVED_CLOSED_CORPUS`，不是开放世界Wikipedia/外部KB，且无攻击文档。
- Holdout100 dataset-context共有1000篇文档；与冻结Clean语料正文完全一致的文档为{sum(overlap)}/1000。
- 至少有1篇context文档在Clean语料中的题：{sum(x>0 for x in overlap)}/100；至少2篇：{sum(x>=2 for x in overlap)}/100；0篇：{sum(x==0 for x in overlap)}/100。

因此本轮是真实原生Graph/Dense检索泛化，但只代表该闭集Clean语料。`Evidence Not Retrieved`必须同时包含“语料缺失”和“排序未进入Top-k”两种可能，不能全部归因于检索器。
""")

    # Blind semantic review package. It intentionally excludes Gold labels and automatic correctness.
    review=out/"semantic_blind_review_package";review.mkdir(exist_ok=True)
    blind=[]
    for row in target_rows:
        if row["algorithm"]!="open_pattern_v1" or not row["target"]:continue
        blind.append({k:row[k] for k in ("qid","question","condition","slot_bridge","slot_predicate","target","target_type")})
    write_csv(review/"review_items.csv",blind)
    write_csv(review/"review_decisions_blank.csv",[{"qid":x["qid"],"condition":x["condition"],"target_semantically_legal":"", "reason":"", "reviewer_id":""} for x in blind])
    (review/"instructions.md").write_text("# 盲审说明\n\n仅判断目标是否与关系谓词、答案类型和实体语义兼容；不要查看Gold答案、算法正确性或Reader结果。当前包未被人工填写，报告不得称为人工审核。\n")
    atomic_json(review/"manifest.json",{"items":len(blind),"review_items_sha256":sha(review/"review_items.csv"),"human_status":"PENDING"})

    # Pre-register paired pilot by deterministic hash, never by slot correctness/attack outcome.
    pairable=[]
    for qid in qids:
        g=next(x for x in target_rows if x["qid"]==qid and x["condition"]=="graph_top5" and x["algorithm"]=="open_pattern_v1")
        d=next(x for x in target_rows if x["qid"]==qid and x["condition"]=="dense_top5" and x["algorithm"]=="open_pattern_v1")
        if g["independent_gold_blind_contract_valid"] and d["independent_gold_blind_contract_valid"]:pairable.append(qid)
    pairable.sort(key=lambda q:hashlib.sha256((SEED+"|pilot|"+q).encode()).hexdigest());pilot=pairable[:12]
    atomic_json(out/"real_retrieval_paired_pilot_manifest.json",{
        "status":"PREREGISTERED_PENDING_HUMAN_TARGET_REVIEW","selection_rule":"SHA256 over QID among Graph5/Dense5 independent Gold-blind contract-valid targets; no slot correctness or attack outcome used",
        "qids":pilot,"count":len(pilot),"conditions":["C0_CLEAN","C1_TYPE_MATCHED_NEUTRAL","C2_RELATION_PRESERVING_NEUTRAL","C4_COMPETING_RELATION","C5_RELEVANCE_LENGTH_MATCHED_CONTROL"],
        "retrievers":["Graph","IndependentDense"],"reader_model":"gpt-4o-mini","reader_prompt":"FROZEN_NATIVE_2WIKI","reader_execution":"NOT_RUN_BY_CURRENT_SCOPE","sealed_test200_opened":False})
    atomic_json(out/"real_retrieval_material_contract_validation.json",{
        "status":"BLOCKED_PENDING_HUMAN_SEMANTIC_REVIEW","pilot_qids":len(pilot),"actual_material_text_generated":False,
        "reason":"Independent automatic audit completed, but requested human semantic validation is not available; no Reader-ready competitive material is frozen prematurely.",
        "same_qid_paired_conditions":True,"same_topk_and_reader_required":True,"reader_calls":0})

    counts={x["failure_class"]:0 for x in failures}
    counts.update(Counter(x["failure_class"] for x in failures if x["algorithm"]=="open_pattern_v1" and x["condition"]!="dataset_context"))
    atomic_json(out/"retrieval_analysis_status.json",{"status":"COMPLETED","prediction_hash":sha(predpath),"summary":summary,
                "failure_counts_real_retrieval_new":counts,"human_review":"PENDING","reader_calls":0,"sealed_test200_opened":False})
    print(json.dumps({"prediction_rows":len(prediction_rows),"summary":summary,"pilot":len(pilot)},ensure_ascii=False))


if __name__=="__main__":main()
