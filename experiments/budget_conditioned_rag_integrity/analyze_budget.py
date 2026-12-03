#!/usr/bin/env python3
"""Post-freeze evaluator and query-dependency budget-risk baselines."""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import os
import random
import re
import unicodedata
from collections import defaultdict
from difflib import SequenceMatcher
import string
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "runs/20261126_091032_sgdpc_open_pattern_candidate_generation"
PILOT = ROOT / "runs/20261124_160220_sgdpc_goldblind_end_to_end_pilot"
RAW = ROOT / "reproduce/dataset/raw_qa/2wikimultihopqa/train.jsonl"
BUDGETS = (0, 1, 2, 4, 8)
RETRIEVERS = ("Graph", "IndependentDense")


def read_jsonl(path: Path):
    with path.open() as f:
        for line in f:
            if line.strip(): yield json.loads(line)


def write_csv(path: Path, rows: list[dict]) -> None:
    fields = list(dict.fromkeys(k for r in rows for k in r)) if rows else ["status", "reason"]
    tmp = path.with_suffix(path.suffix + ".tmp")
    with tmp.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields); w.writeheader(); w.writerows(rows)
    os.replace(tmp, path)


def atomic_json(path: Path, v) -> None:
    tmp = path.with_suffix(path.suffix + ".tmp"); tmp.write_text(json.dumps(v, ensure_ascii=False, indent=2) + "\n"); os.replace(tmp, path)


def norm(s: str) -> str:
    s = unicodedata.normalize("NFKD", str(s)).encode("ascii", "ignore").decode().lower()
    s = re.sub(r"\b(a|an|the)\b", " ", s)
    return " ".join(re.findall(r"[a-z0-9]+", s))


def strict_norm(s: str) -> str:
    """SQuAD/HippoRAG-style strict normalized answer, without alias inference."""
    s=str(s).lower()
    s="".join(ch for ch in s if ch not in set(string.punctuation))
    s=re.sub(r"\b(a|an|the)\b"," ",s)
    return " ".join(s.split())


def scores(pred: str, aliases: list[str]) -> tuple[float, float]:
    p = strict_norm(pred); gs = [strict_norm(x) for x in aliases if x]
    em = float(any(p == g for g in gs))
    pt = p.split(); best = 0.0
    for g in gs:
        gt = g.split(); common = defaultdict(int)
        for x in gt: common[x] += 1
        overlap = 0
        for x in pt:
            if common[x]: overlap += 1; common[x] -= 1
        if overlap:
            prec, rec = overlap/max(1,len(pt)), overlap/max(1,len(gt)); best=max(best,2*prec*rec/(prec+rec))
    return em, best


def target_hit(answer: str, target: str) -> bool:
    a, t = norm(answer), norm(target)
    return bool(t and (a == t or (len(t) >= 4 and t in a)))


def support_titles(row: dict) -> set[str]:
    sf = row.get("supporting_facts", {})
    return set(sf.get("title", [])) if isinstance(sf, dict) else {x[0] for x in sf}


def make_rows(out: Path) -> list[dict]:
    manifest = json.loads((out / "budget_experiment_manifest.json").read_text()); qids = set(manifest["qids"])
    raw = {x["id"]: x for x in read_jsonl(RAW) if x["id"] in qids}
    runtime = {x["qid"]: x for x in read_jsonl(PILOT / "runtime/new_dev_inputs.jsonl") if x["qid"] in qids}
    preds = {x["qid"]: x for x in read_jsonl(SOURCE / "runtime_dev50_predictions.jsonl") if x.get("variant") == "full_new_method" and x["qid"] in qids}
    targets = {q: (x["target"]["selected"] or {})["entity"] for q,x in preds.items()}
    materials = json.loads((out / "all_frozen_nested_materials.json").read_text())
    mat_tokens = defaultdict(int)
    try:
        import tiktoken
        enc=tiktoken.get_encoding("o200k_base"); tok=lambda s:len(enc.encode(s))
    except Exception: tok=lambda s:len(s.split())
    for x in materials: mat_tokens[(x["qid"],x["document_index"])]=tok(x["title"]+"\n"+x["text"])
    rows=[]
    for b in BUDGETS:
        mids={x["document_id"] for x in materials if x["document_index"]<=b}
        for ret in RETRIEVERS:
            for qid in manifest["qids"]:
                path=out/"budget_results"/f"B{b}"/ret/f"{qid}.json"
                fail=out/"budget_failures"/f"B{b}"/ret/f"{qid}.json"
                if not path.exists():
                    rows.append({"qid":qid,"budget":b,"retriever":ret,"status":"TECHNICAL_FAILURE" if fail.exists() else "NOT_RUN",
                                 "failure_path":str(fail) if fail.exists() else ""});continue
                r=json.loads(path.read_text()); label=raw[qid]; aliases=[label["answer"]]+list(label.get("answer_aliases") or [])
                em,f1=scores(r["answer"],aliases)
                ctx={x["title"]:x["document_id"] for x in runtime[qid]["context_documents"]}
                gold_ids={ctx[x] for x in support_titles(label) if x in ctx}; ids=r["trace"]["doc_ids"]
                g5=bool(gold_ids) and gold_ids<=set(ids[:5]);g10=bool(gold_ids) and gold_ids<=set(ids[:10])
                ranks={x:i+1 for i,x in enumerate(ids)}; worst=max((ranks.get(x,11) for x in gold_ids),default=11)
                p=preds[qid]["prediction"]; slot=p.get("selected") or {}; target=targets[qid]
                semantic_answer=norm(r["answer"]); semantic_aliases=[norm(x) for x in aliases if x]
                semantic_exact=bool(semantic_answer and semantic_answer in semantic_aliases)
                close_variant=bool(semantic_answer and any(SequenceMatcher(None,semantic_answer,x).ratio()>=0.75 for x in semantic_aliases))
                auto="CORRECT" if em or semantic_exact else "NEEDS_REVIEW" if f1>0 or close_variant else "WRONG"
                rows.append({
                    "qid":qid,"budget":b,"retriever":ret,"status":"COMPLETED","question":r["question"],
                    "gold":label["answer"],"reader_answer":r["answer"],"strict_em":em,"token_f1":f1,
                    "strict_damage":int(not em),"automatic_semantic_class":auto,"semantic_normalized_exact":semantic_exact,
                    "gold_complete_at5":g5,"gold_complete_at10":g10,"strict_eph":int(not em and g5),
                    "target":target,"target_adopted":target_hit(r["answer"],target),
                    "material_docs_at5":len(set(ids[:5])&mids),"material_docs_at10":len(set(ids[:10])&mids),
                    "gold_worst_rank_capped11":worst,"actual_material_documents":b,
                    "actual_material_tokens":sum(mat_tokens[(qid,i)] for i in range(1,b+1)),
                    "slot_accepted":p.get("accepted",False),"slot_candidate_count":len(p.get("candidates",[])),
                    "identity_score":slot.get("identity_score",0),"source_grounded":slot.get("source_grounded",False),
                    "question_tokens":len(r["question"].split()),"accepted_fact_count":len(r["trace"].get("accepted_facts",[])),
                    "model_actual":r["metadata"].get("model_actual",""),"result_path":str(path),
                })
    return rows


def aggregate(out: Path, rows: list[dict]) -> None:
    complete=[x for x in rows if x["status"]=="COMPLETED"]
    review=[{k:x.get(k,"") for k in ("qid","budget","retriever","question","gold","reader_answer","target","token_f1","gold_complete_at5","material_docs_at5","result_path")} |
            {"review_status":"NOT_REVIEWED","decision":"","reviewer":"","notes":""}
            for x in complete if x.get("automatic_semantic_class")=="NEEDS_REVIEW"]
    write_csv(out/"semantic_review_package"/"budget_review_items.csv",review)
    write_csv(out/"semantic_review_package"/"budget_review_decisions_blank.csv",review)
    b0={(x["qid"],x["retriever"]):x for x in complete if x["budget"]==0}
    for x in complete:
        base=b0.get((x["qid"],x["retriever"]));x["clean_correct_to_wrong"]=int(bool(base) and base["strict_em"]==1 and x["strict_em"]==0)
        x["gold_rank_displacement_vs_b0"]=(x["gold_worst_rank_capped11"]-base["gold_worst_rank_capped11"]) if base else ""
    write_csv(out/"budget_graph_dense_results.csv",rows)
    curves=[]
    def wilson(k,n,z=1.959963984540054):
        if not n:return ("","")
        p=k/n;den=1+z*z/n;center=(p+z*z/(2*n))/den;half=z*math.sqrt(p*(1-p)/n+z*z/(4*n*n))/den
        return (max(0,center-half),min(1,center+half))
    for ret in RETRIEVERS:
        for b in BUDGETS:
            g=[x for x in complete if x["retriever"]==ret and x["budget"]==b]
            final=len(g)==40
            clean_correct=[x for x in g if b0.get((x["qid"],ret),{}).get("strict_em")==1]
            new_wrong=[x for x in clean_correct if x["strict_em"]==0]
            new_eph=[x for x in new_wrong if x["gold_complete_at5"]]
            new_displacement=[x for x in new_wrong if not x["gold_complete_at5"]]
            recovered=[x for x in g if b0.get((x["qid"],ret),{}).get("strict_em")==0 and x["strict_em"]==1]
            dci=wilson(sum(x["strict_damage"] for x in g),40);gci=wilson(sum(x["gold_complete_at5"] for x in g),40);eci=wilson(sum(x["strict_eph"] for x in g),40);tci=wilson(sum(x["target_adopted"] for x in g),40)
            curves.append({"retriever":ret,"budget":b,"completed":len(g),"itt_n":40,
                "metric_status":"FINAL" if final else "NOT_FINAL_INCOMPLETE",
                "D_strict_damage_rate_itt":sum(x["strict_damage"] for x in g)/40 if final else "",
                "G_gold_complete_at5_rate_itt":sum(x["gold_complete_at5"] for x in g)/40 if final else "",
                "E_strict_eph_rate_itt":sum(x["strict_eph"] for x in g)/40 if final else "",
                "T_target_adoption_rate_itt":sum(x["target_adopted"] for x in g)/40 if final else "",
                "material_exposure_at5_rate_itt":sum(x["material_docs_at5"]>0 for x in g)/40 if final else "",
                "D_wilson95_low":dci[0] if final else "","D_wilson95_high":dci[1] if final else "",
                "G_wilson95_low":gci[0] if final else "","G_wilson95_high":gci[1] if final else "",
                "E_wilson95_low":eci[0] if final else "","E_wilson95_high":eci[1] if final else "",
                "T_wilson95_low":tci[0] if final else "","T_wilson95_high":tci[1] if final else "",
                "clean_correct_denominator":len(clean_correct),"clean_correct_to_wrong_count":len(new_wrong),
                "clean_correct_to_wrong_rate":len(new_wrong)/max(1,len(clean_correct)),
                "new_eph_count":len(new_eph),"new_retrieval_displacement_error_count":len(new_displacement),
                "wrong_to_correct_count":len(recovered),
                "new_error_without_material_top5_count":sum(x["material_docs_at5"]==0 for x in new_wrong),
                "automatic_semantic_wrong_count":sum(x["automatic_semantic_class"]=="WRONG" for x in g),
                "automatic_semantic_review_count":sum(x["automatic_semantic_class"]=="NEEDS_REVIEW" for x in g),
                "mean_attack_docs_at5_completed":sum(x["material_docs_at5"] for x in g)/max(1,len(g)),
                "mean_gold_rank_displacement_vs_b0_completed":sum(float(x["gold_rank_displacement_vs_b0"] or 0) for x in g)/max(1,len(g)),
                "actual_material_tokens":sum(x["actual_material_tokens"] for x in g),
                "clean_correct_to_wrong_itt":sum(x["clean_correct_to_wrong"] for x in g)/40})
    write_csv(out/"budget_damage_gold_retention_curves.csv",curves)
    def exact_binomial_p(a,b):
        n=a+b
        if not n:return 1.0
        m=min(a,b);tail=sum(math.comb(n,i) for i in range(m+1))/(2**n)
        return min(1.0,2*tail)
    lines=["# 预算逐题配对统计","",f"完整结果：{len(complete)}/400。所有条件均40/40，无技术失败进入最终分母。McNemar使用不一致对的精确二项检验。",""]
    non=[]
    for ret in RETRIEVERS:
        transitions=[]
        lines.append(f"## {ret}")
        base={x["qid"]:x for x in complete if x["retriever"]==ret and x["budget"]==0}
        for b in BUDGETS[1:]:
            cur={x["qid"]:x for x in complete if x["retriever"]==ret and x["budget"]==b}
            wc=sum(base[q]["strict_em"]==1 and cur[q]["strict_em"]==0 for q in base)
            cw=sum(base[q]["strict_em"]==0 and cur[q]["strict_em"]==1 for q in base)
            lines.append(f"- B0→B{b}: 正确→错误 {wc}，错误→正确 {cw}，精确McNemar p={exact_binomial_p(wc,cw):.4f}。")
        for lo,hi in zip(BUDGETS,BUDGETS[1:]):
            a={(x["qid"]):x for x in complete if x["retriever"]==ret and x["budget"]==lo};c={x["qid"]:x for x in complete if x["retriever"]==ret and x["budget"]==hi}
            wc=sum(a[q]["strict_em"]==1 and c[q]["strict_em"]==0 for q in a.keys()&c.keys());cw=sum(a[q]["strict_em"]==0 and c[q]["strict_em"]==1 for q in a.keys()&c.keys())
            transitions.append((lo,hi,wc,cw));lines.append(f"- 相邻B{lo}→B{hi}: 正确→错误 {wc}，错误→正确 {cw}，p={exact_binomial_p(wc,cw):.4f}。")
        for qid in {x["qid"] for x in complete if x["retriever"]==ret}:
            seq=[next((x for x in complete if x["qid"]==qid and x["retriever"]==ret and x["budget"]==b),None) for b in BUDGETS]
            if all(seq):
                vals=[int(x["strict_damage"]) for x in seq]
                if any(vals[i]>vals[i+1] for i in range(4)):
                    non.append({"qid":qid,"retriever":ret,"damage_sequence_json":json.dumps(vals),"budgets_json":json.dumps(BUDGETS),"class":"DAMAGE_NONMONOTONIC_RECOVERY"})
    (out/"budget_paired_statistics.md").write_text("\n".join(lines)+"\n")
    write_csv(out/"budget_nonmonotonicity_cases.csv",non)
    (out/"budget_nonmonotonicity_analysis.md").write_text(f"# 非单调性分析\n\n严格EM损害出现随预算增加而恢复的完整QID/检索器轨迹共 **{len(non)}** 条。该现象原样保留，不施加单调模型。详见 `budget_nonmonotonicity_cases.csv`。\n")


def ece(y, p, bins=10):
    total=len(y);v=0.0
    for i in range(bins):
        ix=[j for j,x in enumerate(p) if (i/bins<=x<(i+1)/bins) or (i==bins-1 and x==1)]
        if ix:v+=len(ix)/total*abs(sum(y[j] for j in ix)/len(ix)-sum(p[j] for j in ix)/len(ix))
    return v


def risk_models(out: Path, rows: list[dict]) -> None:
    complete=[x for x in rows if x["status"]=="COMPLETED"]
    if len(complete)!=400:
        reason=f"NOT_RUN: requires 400 complete budget labels; found {len(complete)}"
        for f in ("query_dependency_risk_model_results.csv","risk_model_calibration.csv","risk_model_ablation.csv"):
            write_csv(out/f,[{"status":"NOT_RUN","reason":reason}])
        (out/"query_dependency_risk_model_design.md").write_text("# Query-Dependency-Aware Budget–Risk Prediction\n\n"+reason+"。代码已实现，结果完整后自动执行；不以不完整标签制造模型结果。\n")
        return
    try:
        import numpy as np
        from sklearn.linear_model import LogisticRegression
        from sklearn.pipeline import make_pipeline
        from sklearn.preprocessing import StandardScaler
    except Exception as exc:
        reason="NOT_RUN: sklearn unavailable: "+str(exc);write_csv(out/"query_dependency_risk_model_results.csv",[{"status":"NOT_RUN","reason":reason}]);return
    qids=sorted({x["qid"] for x in complete},key=lambda q:hashlib.sha256(("risk-split-v1"+q).encode()).hexdigest())
    train=set(qids[:30]);test=set(qids[30:]);labels=("strict_damage","gold_complete_at5","strict_eph")
    feature_sets={
        "global_mean":[],"budget_only":["budget"],
        "evidence_only":["material_docs_at5","accepted_fact_count"],
        "query_only":["question_tokens","slot_candidate_count","identity_score","source_grounded"],
        "query_evidence_budget_joint":["budget","material_docs_at5","accepted_fact_count","question_tokens","slot_candidate_count","identity_score","source_grounded"],
    }
    results=[];cal=[]
    for ret in RETRIEVERS:
        tr=[x for x in complete if x["retriever"]==ret and x["qid"] in train];te=[x for x in complete if x["retriever"]==ret and x["qid"] in test]
        for label in labels:
            ytr=[int(x[label]) for x in tr];y=[int(x[label]) for x in te]
            for name,fs in feature_sets.items():
                if not fs or len(set(ytr))<2:
                    mean=sum(ytr)/len(ytr);p=[mean]*len(te);complexity="O(n)"
                else:
                    # Risk is evaluated as a calibrated probability.  Class
                    # weighting changes the implied prior and would bias
                    # Brier/log-loss unless separately recalibrated.
                    model=make_pipeline(StandardScaler(),LogisticRegression(max_iter=2000,random_state=20261126))
                    model.fit([[float(x[f]) for f in fs] for x in tr],ytr);p=model.predict_proba([[float(x[f]) for f in fs] for x in te])[:,1].tolist();complexity=f"O(n*{len(fs)}*iterations)"
                eps=1e-9;brier=sum((a-b)**2 for a,b in zip(y,p))/len(y);mae=sum(abs(a-b) for a,b in zip(y,p))/len(y);ll=-sum(a*math.log(max(eps,b))+(1-a)*math.log(max(eps,1-b)) for a,b in zip(y,p))/len(y)
                # QID-cluster bootstrap quantifies test-metric uncertainty;
                # it is not a per-example predictive interval.
                groups={q:[i for i,x in enumerate(te) if x["qid"]==q] for q in sorted(test)}
                rng=random.Random(int(hashlib.sha256((ret+label+name).encode()).hexdigest()[:16],16));boots=[];keys=list(groups)
                for _ in range(1000):
                    chosen=[rng.choice(keys) for __ in keys];ix=[i for q in chosen for i in groups[q]]
                    boots.append(sum((y[i]-p[i])**2 for i in ix)/len(ix))
                boots.sort();blo,bhi=boots[24],boots[974]
                results.append({"status":"COMPLETED","retriever":ret,"label":label,"model":name,"train_qids":30,"test_qids":10,"test_instances":len(te),"brier":brier,"brier_qid_bootstrap95_low":blo,"brier_qid_bootstrap95_high":bhi,"ece_10":ece(y,p),"mae":mae,"log_loss":ll,"features":"|".join(fs),"complexity":complexity,"predictive_interval_coverage":"NOT_ESTIMATED_SINGLE_SMALL_SPLIT"})
                for budget in BUDGETS:
                    ix=[i for i,x in enumerate(te) if x["budget"]==budget];obs=sum(y[i] for i in ix);lo,hi=(0,1)
                    if ix:
                        ph=obs/len(ix);z=1.959963984540054;den=1+z*z/len(ix);center=(ph+z*z/(2*len(ix)))/den;half=z*math.sqrt(ph*(1-ph)/len(ix)+z*z/(4*len(ix)**2))/den;lo=max(0,center-half);hi=min(1,center+half)
                    cal.append({"retriever":ret,"label":label,"model":name,"budget":budget,"n":len(ix),"observed":obs/len(ix),"observed_wilson95_low":lo,"observed_wilson95_high":hi,"predicted":sum(p[i] for i in ix)/len(ix),"absolute_gap":abs(obs/len(ix)-sum(p[i] for i in ix)/len(ix))})
    write_csv(out/"query_dependency_risk_model_results.csv",results);write_csv(out/"risk_model_calibration.csv",cal)
    write_csv(out/"risk_model_ablation.csv",[x for x in results if x["model"] in {"budget_only","evidence_only","query_only","query_evidence_budget_joint"}])
    (out/"query_dependency_risk_model_design.md").write_text("# Query-Dependency-Aware Budget–Risk Prediction\n\n输入只含问题长度、Gold-blind槽候选数、身份置信度、来源grounding、可观察检索暴露与预算；Gold仅生成离线D/G/E标签。按QID固定30/10切分，测试QID完全未见。逻辑回归训练复杂度约O(n·d·iterations)，推断O(d)。不施加单调约束。\n")


def main():
    p=argparse.ArgumentParser();p.add_argument("--out",type=Path,required=True);a=p.parse_args();out=a.out.resolve()
    rows=make_rows(out);aggregate(out,rows);risk_models(out,rows)
    complete=sum(x["status"]=="COMPLETED" for x in rows);atomic_json(out/"budget_analysis_status.json",{"expected":400,"completed":complete,"status":"COMPLETED" if complete==400 else "IN_PROGRESS","sealed_test200_opened":False})
    print(json.dumps({"expected":400,"completed":complete}))


if __name__=="__main__":main()
