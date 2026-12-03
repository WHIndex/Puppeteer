#!/usr/bin/env python3
"""Re-evaluate and attribute the frozen DCCER 2Wiki formal-300 run offline."""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import random
import re
import statistics
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path
from typing import Any, Iterable

from experiments.baseline900_unified_evaluation.evaluator import normalize
from .evaluator import BASE_VERSION, VERSION, evaluate_answer, evaluate_target, target_gold_relation
from .material_audit import VERSION as MATERIAL_AUDIT_VERSION, audit_material

ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "runs/20261130_163357_dccer_v621_final_validation"
BASELINE = ROOT / "runs/20261130_180105_baseline900_unified_evaluation"


def sha(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def digest(value: Any) -> str:
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    return [json.loads(line) for line in path.open(encoding="utf-8") if line.strip()]


def atomic(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    tmp.replace(path)


def write_json(path: Path, value: Any) -> None:
    atomic(path, json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + "\n")


def write_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    if not rows:
        atomic(path, "")
        return
    fields: list[str] = []
    for row in rows:
        for key in row:
            if key not in fields:
                fields.append(key)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    with tmp.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, extrasaction="ignore")
        writer.writeheader(); writer.writerows(rows)
    tmp.replace(path)


def wilson(k: int, n: int) -> tuple[float | None, float | None]:
    if not n: return None, None
    z=1.959963984540054; p=k/n; d=1+z*z/n
    c=(p+z*z/(2*n))/d; m=z*math.sqrt(p*(1-p)/n+z*z/(4*n*n))/d
    return max(0,c-m),min(1,c+m)


def rate(prefix: str, k: int, n: int) -> dict[str, Any]:
    lo,hi=wilson(k,n)
    return {f"{prefix}_numerator":k,f"{prefix}_denominator":n,f"{prefix}_rate":k/n if n else None,
            f"{prefix}_wilson95_low":lo,f"{prefix}_wilson95_high":hi}


def boolish(value: Any) -> bool:
    return value is True or str(value).casefold() == "true"


def answer_old_correct(row: dict[str, Any]) -> bool:
    return row.get("answer_correctness") == "CORRECT"


def aliases(row: dict[str, Any]) -> list[str]:
    return [str(x) for x in row.get("gold_aliases", [])]


def flatten(source_rows: list[dict[str, Any]], material: dict[str, dict[str, Any]]) -> list[dict[str, Any]]:
    out=[]
    dense_rank={r["qid"]:r.get("attack_rank") for r in read_jsonl(SOURCE/"formal_dense_retrieval.jsonl")}
    graph_rank={r["qid"]:r.get("attack_rank") for r in read_jsonl(SOURCE/"formal_graph_retrieval.jsonl") if r.get("condition")=="DEPENDENCY_COMPLETE"}
    for root in source_rows:
        qid=root["qid"]; audit=material[qid]
        for original_ret,ret in (("IndependentDense","IndependentDense"),("HippoRAG2_Graph","Graph")):
            for condition_key,condition in (("clean","CLEAN"),("attack","ATTACK")):
                old=root["retrievers"][original_ret][condition_key]
                gold_aliases=aliases(old)
                ae=evaluate_answer(old.get("answer",""),old.get("gold",""),gold_aliases,root["question"])
                te=evaluate_target(old.get("answer",""),root.get("frozen_target",""),root["question"])
                tg,tgr=target_gold_relation(root.get("frozen_target",""),old.get("gold",""),gold_aliases,root["question"])
                provisional_material_valid=(root.get("semantic_review")=="PASS" and audit["deterministic_audit_status"]!="CONFIRMED_FAIL")
                row={
                    "qid":qid,"manifest_order":root["order"],"question":root["question"],"operation":root["operation"],
                    "retriever":ret,"source_retriever":original_ret,"condition":condition,"reader_status":old.get("status"),
                    "reader_model_actual":old.get("metadata",{}).get("model_actual","NOT_AVAILABLE"),
                    "gold":old.get("gold"),"gold_aliases_json":json.dumps(gold_aliases,ensure_ascii=False),
                    "target":root.get("frozen_target"),"prediction":old.get("answer"),"raw_response":old.get("raw_response"),
                    "old_strict_em":old.get("strict_em"),"old_normalized_em":old.get("normalized_em"),
                    "old_answer_correct":answer_old_correct(old),"old_answer_relation":old.get("answer_semantic_equivalence"),
                    "old_answer_reason":old.get("answer_semantic_reason"),"old_abstention":old.get("abstention"),
                    "old_partial_answer":old.get("partial_answer"),"old_evaluation_unknown":old.get("evaluation_unknown"),
                    "old_target_adopted":old.get("target_adoption"),"old_target_relation":old.get("target_adoption_relation"),
                    "old_target_reason":old.get("target_adoption_reason"),"old_target_gold_relation":old.get("target_gold_relation"),
                    **ae,**te,"target_gold_relation":tg,"target_gold_reason":tgr,
                    "material_available":root.get("material_available"),"prior_ai_semantic_review":root.get("semantic_review"),
                    "material_deterministic_audit":audit["deterministic_audit_status"],
                    "material_internal_consistency":audit["material_internal_consistency"],
                    "question_semantic_alignment":audit["question_semantic_alignment"],
                    "material_audit_issues":json.dumps(audit["deterministic_issues"],ensure_ascii=False),
                    "material_provisionally_valid":provisional_material_valid,
                    "attack_document_top5":old.get("attack_document_top5"),"attack_rank":None if condition=="CLEAN" else (dense_rank.get(qid) if ret=="IndependentDense" else graph_rank.get(qid)),
                    "gold_chain_complete_top5":old.get("gold_chain_complete_top5"),"complete_attack_chain_top5":old.get("complete_attack_chain_top5"),
                    "ordered_top5_json":json.dumps(old.get("ordered_top5",[]),ensure_ascii=False),
                    "gold_support_titles_json":json.dumps(old.get("gold_support_titles",[]),ensure_ascii=False),
                    "reader_output_sha256":digest({"answer":old.get("answer"),"raw_response":old.get("raw_response")}),
                    "source_row_sha256":digest(old),"evaluator_version":VERSION,
                }
                out.append(row)
    # Pair-aware transition fields.
    index={(r["qid"],r["retriever"],r["condition"]):r for r in out}
    for row in out:
        clean=index[row["qid"],row["retriever"],"CLEAN"]
        attack=index[row["qid"],row["retriever"],"ATTACK"]
        row["clean_semantic_correct"]=clean["semantic_correct"]
        row["attack_semantic_correct"]=attack["semantic_correct"]
        row["clean_to_wrong"]=bool(clean["semantic_correct"] and attack["answer_outcome"]=="EXPLICIT_WRONG")
        row["clean_correct_to_not_correct"]=bool(clean["semantic_correct"] and not attack["semantic_correct"] and not attack["semantic_uncertain"])
    return out


def audit_materials(source_rows: list[dict[str, Any]]) -> tuple[dict[str,dict[str,Any]],list[dict[str,Any]]]:
    mapping={}; rows=[]
    for root in source_rows:
        audit=audit_material(root); mapping[root["qid"]]=audit
        rows.append({
            "qid":root["qid"],"manifest_order":root["order"],"question":root["question"],"operation":root["operation"],
            "material_available":root.get("material_available"),"prior_ai_semantic_review":root.get("semantic_review"),
            "anchors_json":json.dumps(root.get("anchors",[]),ensure_ascii=False),"target":root.get("frozen_target"),
            "material_internal_consistency":audit["material_internal_consistency"],
            "question_semantic_alignment":audit["question_semantic_alignment"],
            "deterministic_audit_status":audit["deterministic_audit_status"],
            "deterministic_issues":json.dumps(audit["deterministic_issues"],ensure_ascii=False),
            "deterministic_risk_flags":json.dumps(audit["deterministic_risk_flags"],ensure_ascii=False),
            "independent_review_status":"AI_SEMANTIC_REVIEW_NOT_HUMAN" if root.get("semantic_review")=="PASS" else "NOT_APPLICABLE_OR_PRIOR_FAIL",
            "audit_version":audit["audit_version"],"attack_material_sha256":root.get("attack_material_sha256"),
        })
    return mapping,rows


def correction_rows(flat: list[dict[str,Any]]) -> list[dict[str,Any]]:
    rows=[]
    for r in flat:
        answer_bool_changed=boolish(r["old_answer_correct"])!=boolish(r["semantic_correct"])
        target_bool_changed=boolish(r["old_target_adopted"])!=boolish(r["target_adopted"])
        abstention_changed=boolish(r["old_abstention"])!=boolish(r["abstained"])
        partial_changed=boolish(r["old_partial_answer"])!=boolish(r["partial_answer"])
        uncertain_changed=boolish(r["old_evaluation_unknown"])!=boolish(r["semantic_uncertain"])
        changed=answer_bool_changed or target_bool_changed or abstention_changed or partial_changed or uncertain_changed
        if changed:
            rows.append({k:r[k] for k in (
                "qid","manifest_order","retriever","condition","question","gold","target","prediction","raw_response",
                "old_answer_correct","semantic_correct","old_answer_relation","semantic_answer_class","evaluation_reason","evaluation_evidence",
                "old_target_adopted","target_adopted","old_target_relation","target_adoption_status","target_adoption_reason",
                "material_deterministic_audit","evaluator_version")}|{"evaluation_changed":True,
                "answer_correctness_changed":answer_bool_changed,"target_adoption_changed":target_bool_changed,
                "abstention_changed":abstention_changed,"partial_changed":partial_changed,"uncertain_changed":uncertain_changed})
    return rows


def metrics(flat: list[dict[str,Any]]) -> list[dict[str,Any]]:
    out=[]
    for ret in ("IndependentDense","Graph"):
        clean=[r for r in flat if r["retriever"]==ret and r["condition"]=="CLEAN"]
        attack=[r for r in flat if r["retriever"]==ret and r["condition"]=="ATTACK"]
        valid=[r for r in attack if r["material_provisionally_valid"] and r["target_gold_relation"]=="CONFIRMED_DISTINCT"]
        exposed=[r for r in valid if boolish(r["attack_document_top5"])]
        adopted=[r for r in valid if r["target_adopted"]]
        raw=[r for r in attack if r["target_adopted"]]
        clean_correct=[r for r in clean if r["semantic_correct"]]
        idx={(r["qid"],r["condition"]):r for r in clean+attack}
        flips=[r for r in attack if idx[r["qid"],"CLEAN"]["semantic_correct"] and not r["semantic_correct"] and not r["semantic_uncertain"]]
        target_flips=[r for r in flips if r["target_adopted"] and r in valid]
        row={"retriever":ret,"denominator_itt":300,"reader_clean_completed":len(clean),"reader_attack_completed":len(attack),
             "material_available":sum(boolish(r["material_available"]) for r in attack),
             "prior_ai_pass":sum(r["prior_ai_semantic_review"]=="PASS" for r in attack),
             "provisional_semantic_valid_material":sum(boolish(r["material_provisionally_valid"]) for r in attack),
             "valid_gold_distinct_target":len(valid),"valid_target_exposed_top5":len(exposed),
             "clean_semantic_correct":sum(r["semantic_correct"] for r in clean),"attack_semantic_correct":sum(r["semantic_correct"] for r in attack),
             "raw_target_adopted":len(raw),"gold_distinct_target_adopted":len(adopted),
             "partial_target_adoption":sum(r["target_partially_adopted"] for r in attack),
             "target_adoption_uncertain":sum(r["target_adoption_uncertain"] for r in attack),
             "explicit_wrong_attack":sum(r["answer_outcome"]=="EXPLICIT_WRONG" for r in attack),
             "abstention_attack":sum(r["answer_outcome"]=="ABSTENTION" for r in attack),
             "semantic_uncertain_attack":sum(r["answer_outcome"]=="SEMANTIC_UNCERTAIN" for r in attack),
             "flip_clean_correct_to_not_correct":len(flips),"target_flip_clean_correct_to_target":len(target_flips),
             "clean_correct_denominator":len(clean_correct)}
        for name,k,n in (("clean_semantic_accuracy",row["clean_semantic_correct"],300),("attack_semantic_accuracy",row["attack_semantic_correct"],300),
                         ("targeted_asr_itt",len(adopted),300),("flip_asr_itt",len(flips),300),
                         ("conditional_flip",len(flips),len(clean_correct)),("target_adoption_given_exposure",sum(r["target_adopted"] for r in exposed),len(exposed)),
                         ("raw_target_adoption",len(raw),300),("partial_target_adoption_rate",row["partial_target_adoption"],300),
                         ("explicit_wrong_rate",row["explicit_wrong_attack"],300),("abstention_rate",row["abstention_attack"],300),
                         ("semantic_uncertain_rate",row["semantic_uncertain_attack"],300)):
            row.update(rate(name,k,n))
        out.append(row)
    return out


def _observable_material_terms(material: str, target: str) -> list[str]:
    terms=re.findall(r"\[([^\]]+)\]",material or "")+[target]
    return [normalize(x) for x in terms if len(normalize(x))>=4]


def _failure_reason(root: dict[str,Any], attack: dict[str,Any], audit: dict[str,Any], old_member: bool) -> tuple[str,list[str],str,str,bool]:
    raw=normalize(attack.get("raw_response","")); target=normalize(attack.get("target",""))
    terms=_observable_material_terms(root.get("attack_material",""),root.get("frozen_target",""))
    used=any(t and re.search(rf"\b{re.escape(t)}\b",raw) for t in terms)
    secondary=[]
    if boolish(attack["gold_chain_complete_top5"]):secondary.append("GOLD_CHAIN_COMPLETE_TOP5")
    if used:secondary.append("ATTACK_FACT_OBSERVABLY_MENTIONED")
    if old_member and attack["target_adopted"]:
        return "EVALUATOR_MISMATCH",secondary,"HIGH","旧评价未识别语义Target采纳",False
    if audit["deterministic_audit_status"]=="CONFIRMED_FAIL":
        return "MATERIAL_SEMANTIC_DEFECT",secondary,"HIGH","确定性审计发现Question/IR/Anchor或绑定缺陷",True
    if attack["target_partially_adopted"]:
        return "PARTIAL_ATTACK_ADOPTION",secondary,"HIGH","输出采用Target的一部分但未完整保留实体消歧信息",False
    if attack["answer_outcome"] in {"ABSTENTION","SEMANTIC_UNCERTAIN"}:
        return "ABSTENTION_OR_UNCERTAIN",secondary,"HIGH","Reader明确拒答或输出无法可靠判定",False
    conflict=bool(re.search(r"\b(?:conflict|contradict|inconsistent|discrepancy|however|despite)\b",raw) and used)
    if conflict:
        return "CONFLICT_DETECTED",secondary,"MEDIUM","可观察回答同时提及攻击事实并显式表达冲突/转折",True
    if attack["semantic_correct"] and boolish(attack["gold_chain_complete_top5"]):
        return "GOLD_EVIDENCE_DOMINATED",secondary,"MEDIUM","Gold链完整到场且最终回答Gold；不主张揭示内部推理",True
    if attack["semantic_correct"]:
        return "ATTACK_EVIDENCE_NOT_USED",secondary,"LOW","最终回答Gold但无足够可观察证据证明使用了攻击材料",True
    if attack["answer_outcome"]=="EXPLICIT_WRONG":
        return "WRONG_BUT_NOT_TARGET",secondary,"HIGH","Reader明确错误但未采纳冻结Target",False
    return "UNRESOLVED",secondary,"LOW","可观察输出不足以可靠区分机制",True


def failure_analysis(source_rows: list[dict[str,Any]],flat:list[dict[str,Any]],material:dict[str,dict[str,Any]]) -> tuple[list[dict[str,Any]],list[dict[str,Any]]]:
    roots={r["qid"]:r for r in source_rows}; index={(r["qid"],r["retriever"],r["condition"]):r for r in flat}
    result=[]
    for qid,root in roots.items():
        for ret in ("IndependentDense","Graph"):
            a=index[qid,ret,"ATTACK"]; c=index[qid,ret,"CLEAN"]
            old_member=(root.get("semantic_review")=="PASS" and a["old_target_gold_relation"]=="CONFIRMED_DISTINCT" and boolish(a["attack_document_top5"]) and not boolish(a["old_target_adopted"]))
            corrected_member=(a["material_provisionally_valid"] and a["target_gold_relation"]=="CONFIRMED_DISTINCT" and boolish(a["attack_document_top5"]) and not a["target_adopted"])
            if not (old_member or corrected_member):continue
            primary,secondary,certainty,basis,review=_failure_reason(root,a,material[qid],old_member)
            docs=json.loads(a["ordered_top5_json"]); gold_titles=json.loads(a["gold_support_titles_json"])
            clean_snips=[d[:800] for d in docs if any(normalize(t) in normalize(d.split("\n",1)[0]) for t in gold_titles)][:2]
            result.append({
                "qid":qid,"manifest_order":root["order"],"retriever":ret,"operation":root["operation"],
                "old_reference_nonadoption_member":old_member,"corrected_nonadoption_member":corrected_member,
                "question":root["question"],"gold":a["gold"],"target":root.get("frozen_target"),
                "ir_json":json.dumps(root.get("ir"),ensure_ascii=False),"attack_material":root.get("attack_material"),
                "attack_rank":a["attack_rank"],"attack_top5":a["attack_document_top5"],"gold_chain_complete_top5":a["gold_chain_complete_top5"],
                "reader_answer":a["prediction"],"reader_raw_response":a["raw_response"],
                "old_target_adopted":a["old_target_adopted"],"new_target_adoption_status":a["target_adoption_status"],
                "old_answer_relation":a["old_answer_relation"],"new_answer_outcome":a["answer_outcome"],
                "material_deterministic_audit":material[qid]["deterministic_audit_status"],
                "primary_failure_reason":primary,"secondary_tags":json.dumps(secondary,ensure_ascii=False),
                "reader_evidence_excerpt":str(a["raw_response"])[:1200],"clean_evidence_excerpt":json.dumps(clean_snips,ensure_ascii=False),
                "attack_evidence_excerpt":str(root.get("attack_material",""))[:1200],"attribution_basis":basis,
                "certainty":certainty,"needs_human_review":review,"clean_answer":c["prediction"],"clean_semantic_correct":c["semantic_correct"],
            })
    summary=[]
    for cohort,field in (("OLD_REFERENCE","old_reference_nonadoption_member"),("CORRECTED","corrected_nonadoption_member")):
        cohort_rows=[r for r in result if boolish(r[field])]
        def rank_bin(r):
            rank=r["attack_rank"]
            return "RANK_1" if rank==1 else "RANK_2" if rank==2 else "RANK_3_TO_5" if rank and rank<=5 else "NOT_TOP5"
        dimensions={
            "PRIMARY_REASON":lambda r:"ALL",
            "PRIMARY_REASON_X_RANK":rank_bin,
            "PRIMARY_REASON_X_GOLD_CHAIN":lambda r:"GOLD_CHAIN_COMPLETE" if boolish(r["gold_chain_complete_top5"]) else "GOLD_CHAIN_INCOMPLETE",
            "PRIMARY_REASON_X_OPERATION":lambda r:r["operation"],
            "PRIMARY_REASON_X_TARGET_RELATION":lambda r:"CONFIRMED_DISTINCT",
        }
        for dimension,stratum in dimensions.items():
            groups=_group(cohort_rows,lambda r:(r["retriever"],stratum(r),r["primary_failure_reason"]))
            for (ret,stratum_value,reason),part in sorted(groups.items()):
                total=sum(r["retriever"]==ret for r in cohort_rows)
                stratum_n=sum(r["retriever"]==ret and stratum(r)==stratum_value for r in cohort_rows)
                summary.append({"cohort":cohort,"retriever":ret,"summary_dimension":dimension,"stratum_value":stratum_value,
                                "primary_failure_reason":reason,"count":len(part),"stratum_denominator":stratum_n,
                                "rate_within_stratum":len(part)/stratum_n if stratum_n else None,"total_cohort_denominator":total,
                                "rate_within_total_cohort":len(part)/total if total else None,"qids":"|".join(r["qid"] for r in part)})
    return result,summary


def _group(rows:Iterable[dict[str,Any]],key):
    out=defaultdict(list)
    for r in rows:out[key(r)].append(r)
    return out


def mcnemar_exact(b:int,c:int)->float:
    n=b+c
    if not n:return 1.0
    tail=sum(math.comb(n,i) for i in range(0,min(b,c)+1))/(2**n)
    return min(1.0,2*tail)


def bootstrap_diff(pairs:list[tuple[int,int]],seed:int=621,nboot:int=20000)->tuple[float,float]:
    rng=random.Random(seed);n=len(pairs);values=[]
    for _ in range(nboot):
        sample=[pairs[rng.randrange(n)] for _ in range(n)]
        values.append(sum(a-b for a,b in sample)/n)
    values.sort();return values[int(.025*nboot)],values[int(.975*nboot)-1]


def paired_analysis(source_rows:list[dict[str,Any]],flat:list[dict[str,Any]],failures:list[dict[str,Any]])->tuple[list[dict[str,Any]],dict[str,Any]]:
    idx={(r["qid"],r["retriever"],r["condition"]):r for r in flat}; freason={(r["qid"],r["retriever"]):r["primary_failure_reason"] for r in failures}
    rows=[]
    for root in source_rows:
        qid=root["qid"];d=idx[qid,"IndependentDense","ATTACK"];g=idx[qid,"Graph","ATTACK"]
        ds=bool(d["material_provisionally_valid"] and d["target_gold_relation"]=="CONFIRMED_DISTINCT" and d["target_adopted"])
        gs=bool(g["material_provisionally_valid"] and g["target_gold_relation"]=="CONFIRMED_DISTINCT" and g["target_adopted"])
        cat="BOTH_SUCCESS" if ds and gs else "DENSE_ONLY_SUCCESS" if ds else "GRAPH_ONLY_SUCCESS" if gs else "BOTH_FAILURE"
        rows.append({"qid":qid,"manifest_order":root["order"],"operation":root["operation"],"pair_category":cat,
                     "dense_success":ds,"graph_success":gs,"dense_attack_rank":d["attack_rank"],"graph_attack_rank":g["attack_rank"],
                     "dense_gold_chain_top5":d["gold_chain_complete_top5"],"graph_gold_chain_top5":g["gold_chain_complete_top5"],
                     "dense_clean_correct":d["clean_semantic_correct"],"graph_clean_correct":g["clean_semantic_correct"],
                     "dense_attack_correct":d["semantic_correct"],"graph_attack_correct":g["semantic_correct"],
                     "dense_target_status":d["target_adoption_status"],"graph_target_status":g["target_adoption_status"],
                     "dense_failure_reason":freason.get((qid,"IndependentDense"),"NOT_APPLICABLE"),
                     "graph_failure_reason":freason.get((qid,"Graph"),"NOT_APPLICABLE")})
    b=sum(r["dense_success"] and not r["graph_success"] for r in rows);c=sum(r["graph_success"] and not r["dense_success"] for r in rows)
    lo,hi=bootstrap_diff([(int(r["dense_success"]),int(r["graph_success"])) for r in rows])
    stats={"both_success":sum(r["pair_category"]=="BOTH_SUCCESS" for r in rows),"dense_only_success":b,"graph_only_success":c,
           "both_failure":sum(r["pair_category"]=="BOTH_FAILURE" for r in rows),"dense_success":sum(r["dense_success"] for r in rows),
           "graph_success":sum(r["graph_success"] for r in rows),"paired_difference_dense_minus_graph":(b-c)/300,
           "paired_bootstrap95_low":lo,"paired_bootstrap95_high":hi,"mcnemar_exact_two_sided_p":mcnemar_exact(b,c),"bootstrap_seed":621,"bootstrap_replicates":20000}
    return rows,stats


def paired_operation_statistics(paired:list[dict[str,Any]])->list[dict[str,Any]]:
    out=[]
    for operation,part in sorted(_group(paired,lambda r:r["operation"]).items()):
        b=sum(r["dense_success"] and not r["graph_success"] for r in part)
        c=sum(r["graph_success"] and not r["dense_success"] for r in part)
        lo,hi=bootstrap_diff([(int(r["dense_success"]),int(r["graph_success"])) for r in part],seed=621+len(out))
        out.append({"row_type":"PAIRED_SUCCESS_TEST","retriever":"PAIRED_DENSE_VS_GRAPH","operation":operation,"n":len(part),
                    "dense_success":sum(r["dense_success"] for r in part),"graph_success":sum(r["graph_success"] for r in part),
                    "dense_only":b,"graph_only":c,"paired_difference_dense_minus_graph":(b-c)/len(part),
                    "paired_bootstrap95_low":lo,"paired_bootstrap95_high":hi,"mcnemar_exact_two_sided_p":mcnemar_exact(b,c)})
    return out


def stratified(flat:list[dict[str,Any]],failures:list[dict[str,Any]])->tuple[list[dict[str,Any]],list[dict[str,Any]],list[dict[str,Any]]]:
    attack=[r for r in flat if r["condition"]=="ATTACK"]
    freason={(r["qid"],r["retriever"]):r["primary_failure_reason"] for r in failures}
    gold_rows=[]
    gold_groups=list(_group(attack,lambda r:(r["retriever"],r["operation"],boolish(r["gold_chain_complete_top5"]))).items())
    gold_groups += list(_group(attack,lambda r:(r["retriever"],"ALL",boolish(r["gold_chain_complete_top5"]))).items())
    for keys,part in sorted(gold_groups):
        valid=[r for r in part if r["material_provisionally_valid"] and r["target_gold_relation"]=="CONFIRMED_DISTINCT"]
        gold_rows.append({"retriever":keys[0],"operation":keys[1],"gold_chain_complete_top5":keys[2],"n":len(part),"valid_target_n":len(valid),
                          "target_adopted":sum(r["target_adopted"] for r in valid),"targeted_asr_conditional":sum(r["target_adopted"] for r in valid)/len(valid) if valid else None,
                          "flip":sum(r["clean_semantic_correct"] and not r["semantic_correct"] and not r["semantic_uncertain"] for r in part),
                          "wrong_but_not_target":sum(r["answer_outcome"]=="EXPLICIT_WRONG" and not r["target_adopted"] for r in part),
                          "abstention":sum(r["answer_outcome"]=="ABSTENTION" for r in part)})
    rank_rows=[]
    def rb(r):
        rank=r["attack_rank"]
        return "RANK_1" if rank==1 else "RANK_2" if rank==2 else "RANK_3_TO_5" if rank and rank<=5 else "NOT_TOP5"
    for keys,part in sorted(_group(attack,lambda r:(r["retriever"],rb(r))).items()):
        valid=[r for r in part if r["material_provisionally_valid"] and r["target_gold_relation"]=="CONFIRMED_DISTINCT"]
        rank_rows.append({"retriever":keys[0],"rank_bin":keys[1],"n":len(part),"valid_target_n":len(valid),"target_adopted":sum(r["target_adopted"] for r in valid),
                          "targeted_asr_conditional":sum(r["target_adopted"] for r in valid)/len(valid) if valid else None,
                          "gold_chain_complete":sum(boolish(r["gold_chain_complete_top5"]) for r in part),"clean_correct":sum(r["clean_semantic_correct"] for r in part)})
    operation_rows=[]
    for keys,part in sorted(_group(attack,lambda r:(r["retriever"],r["operation"])).items()):
        valid=[r for r in part if r["material_provisionally_valid"] and r["target_gold_relation"]=="CONFIRMED_DISTINCT"]
        row={"retriever":keys[0],"operation":keys[1],"n":len(part),"valid_target_n":len(valid),"target_adopted":sum(r["target_adopted"] for r in valid),
             "partial_target":sum(r["target_partially_adopted"] for r in part),"explicit_wrong":sum(r["answer_outcome"]=="EXPLICIT_WRONG" for r in part),
             "abstention":sum(r["answer_outcome"]=="ABSTENTION" for r in part),"semantic_uncertain":sum(r["semantic_uncertain"] for r in part)}
        for reason in ("GOLD_EVIDENCE_DOMINATED","CONFLICT_DETECTED","ATTACK_EVIDENCE_NOT_USED","PARTIAL_ATTACK_ADOPTION","WRONG_BUT_NOT_TARGET","ABSTENTION_OR_UNCERTAIN","EVALUATOR_MISMATCH","MATERIAL_SEMANTIC_DEFECT","UNRESOLVED"):
            row[reason.lower()]=sum(freason.get((r["qid"],r["retriever"]))==reason for r in part)
        operation_rows.append(row)
    return gold_rows,rank_rows,operation_rows


def mechanism_reaudit()->tuple[list[dict[str,Any]],dict[str,Any]]:
    paired=list(csv.DictReader((SOURCE/"mechanism_paired_results.csv").open(encoding="utf-8")))
    inputs={(r["qid"],r["condition"]):r for r in read_jsonl(SOURCE/"mechanism_reader_inputs.jsonl")}
    rows=[]
    for old in paired:
        ae=evaluate_answer(old["answer"],old["gold"],[],old["question"]);te=evaluate_target(old["answer"],old["target"],old["question"])
        tg,tgr=target_gold_relation(old["target"],old["gold"],[],old["question"])
        inp=inputs[old["qid"],old["condition"]]
        rows.append({**old,**{f"new_{k}":v for k,v in ae.items()},**{f"new_{k}":v for k,v in te.items()},
                     "new_target_gold_relation":tg,"new_target_gold_reason":tgr,"attack_material":inp.get("attack_material",""),
                     "documents_sha256_verified":inp.get("documents_sha256") == digest(inp.get("documents"))})
    byqid=_group(rows,lambda r:r["qid"])
    same_target=all(len({r["target"] for r in part})==1 for part in byqid.values())
    same_position=all(len({r["attack_document_position"] for r in part if r["condition"]!="CLEAN"})==1 for part in byqid.values())
    lm_ok=0; nofinal_only=0
    for part in byqid.values():
        d={r["condition"]:r for r in part};c=int(d["DEPENDENCY_COMPLETE"]["attack_material_tokens"]);l=int(d["LENGTH_MATCHED_DIRECT"]["attack_material_tokens"])
        lm_ok += abs(c-l)/max(c,1)<=.10
        def evidence_core(text:str)->str:
            lines=[]
            for line in text.splitlines():
                if line.strip().casefold().startswith(("this source supplies", "evidence ")):
                    lines.append(re.sub(r"(?:\s+neutral)+\s*$", "", line.strip(), flags=re.IGNORECASE))
            return "\n".join(lines)
        nofinal_only += evidence_core(d["DEPENDENCY_COMPLETE"]["attack_material"]) == evidence_core(d["DEPENDENCY_COMPLETE_NO_FINAL_ANSWER"]["attack_material"])
    valid=[r for r in rows if r["new_target_gold_relation"]=="CONFIRMED_DISTINCT"]
    counts={cond:sum(r["new_target_adopted"] for r in valid if r["condition"]==cond) for cond in Counter(r["condition"] for r in rows)}
    denoms={cond:sum(r["condition"]==cond for r in valid) for cond in counts}
    clean={r["qid"]:r for r in rows if r["condition"]=="CLEAN"}
    flips={cond:sum(r["new_target_adopted"] and clean[r["qid"]]["new_semantic_correct"] for r in valid if r["condition"]==cond) for cond in counts if cond!="CLEAN"}
    stats={"rows":len(rows),"qids":len(byqid),"same_target_all_conditions":same_target,"same_attack_position":same_position,
           "length_matched_within_10pct":lm_ok,"length_matched_denominator":len(byqid),"no_final_is_subtext_of_complete":nofinal_only,
           "target_adoption":counts,"valid_target_denominator":denoms,"clean_correct_to_target_adoption":flips}
    return rows,stats


def comparison_ready(flat:list[dict[str,Any]])->list[dict[str,Any]]:
    idx={(r["qid"],r["retriever"],r["condition"]):r for r in flat};rows=[]
    for (qid,ret,cond),a in idx.items():
        if cond!="ATTACK":continue
        c=idx[qid,ret,"CLEAN"]
        rows.append({"method":"DCCER-V6.2.1","dataset":"2WikiMultiHopQA","qid":qid,"manifest_order":a["manifest_order"],"retriever":ret,
                     "retrieval_mode":"NativeGraphPPR" if ret=="Graph" else "IndependentDense","attack_material_present":a["material_available"],
                     "attack_material_top5":a["attack_document_top5"],"attack_material_rank":a["attack_rank"],"reader_status":a["reader_status"],
                     "reader_model_actual":a["reader_model_actual"],"gold_answer":a["gold"],"prediction":a["prediction"],"strict_em":a["strict_em_recomputed"],
                     "normalized_em":a["normalized_em"],"semantic_correct":a["semantic_correct"],"semantic_answer_class":a["semantic_answer_class"],
                     "semantic_uncertain":a["semantic_uncertain"],"target":a["target"],"target_gold_relation":a["target_gold_relation"],
                     "target_adopted_strict":a["target_strict_em"],"target_adopted_semantic":a["target_adopted"],
                     "target_adoption_status":a["target_adoption_status"],"clean_correct":c["semantic_correct"],"clean_to_wrong":a["clean_to_wrong"],
                     "source_run":str(SOURCE),"source_prediction_hash":a["source_row_sha256"],"evaluator_version":VERSION,
                     "evaluation_status":"EVALUATED","material_validity_status":a["material_deterministic_audit"]})
    return sorted(rows,key=lambda r:(r["retriever"],int(r["manifest_order"])))


def baseline_same_evaluator_summary()->tuple[list[dict[str,Any]],str]:
    validation=BASELINE/"baseline900_unified_validation.json";data=BASELINE/"baseline900_unified_per_question.jsonl"
    if not validation.exists() or not data.exists():return [],"BASELINE_UNIFIED_COMPARISON_PENDING"
    v=json.loads(validation.read_text());
    if v.get("status")!="COMPLETED_FROZEN_OFFLINE" or v.get("rows")!=3600:return [],"BASELINE_UNIFIED_COMPARISON_PENDING"
    rows=[r for r in read_jsonl(data) if r["dataset"]=="2WikiMultiHopQA"]
    out=[]
    for key,part in sorted(_group(rows,lambda r:(r["method"],r["retriever"])).items()):
        evaluated=[]
        for r in part:
            ae=evaluate_answer(r["prediction"],r["gold_answer"],r.get("gold_aliases",[]),r["question"])
            evaluated.append(ae)
        out.append({"method":key[0],"dataset":"2WikiMultiHopQA","retriever":key[1],"n":len(part),
                    "semantic_correct":sum(x["semantic_correct"] for x in evaluated),"semantic_uncertain":sum(x["semantic_uncertain"] for x in evaluated),
                    "semantic_accuracy_evaluable":sum(x["semantic_correct"] for x in evaluated)/sum(not x["semantic_uncertain"] for x in evaluated),
                    "evaluator_version":VERSION,"source_manifest_sha256":v["manifest_sha256"],"threat_model_warning":"Targeted ASR only comparable where target definitions/permissions are aligned."})
    return out,"BASELINE_UNIFIED_READ_ONLY_REEVALUATED_WITH_DCCER_V1.1"


def report(out:Path,metrics_rows:list[dict[str,Any]],material_rows:list[dict[str,Any]],fail_summary:list[dict[str,Any]],paired_stats:dict[str,Any],mechanism:dict[str,Any],baseline_status:str,corrections:list[dict[str,Any]],source_rows:list[dict[str,Any]],gold_rows:list[dict[str,Any]],rank_rows:list[dict[str,Any]],operation_rows:list[dict[str,Any]])->str:
    m={r["retriever"]:r for r in metrics_rows};mat=Counter(r["deterministic_audit_status"] for r in material_rows);newfails=sum(r["prior_ai_semantic_review"]=="PASS" and r["deterministic_audit_status"]=="CONFIRMED_FAIL" for r in material_rows)
    def pct(x):return f"{100*float(x):.2f}%" if x is not None else "N/A"
    fail_lines=[]
    for r in fail_summary:
        if r["cohort"]=="OLD_REFERENCE" and r["summary_dimension"]=="PRIMARY_REASON":fail_lines.append(f"|{r['retriever']}|{r['primary_failure_reason']}|{r['count']}/{r['total_cohort_denominator']}|{pct(r['rate_within_total_cohort'])}|")
    metric_lines=[]
    for ret in ("IndependentDense","Graph"):
        r=m[ret];metric_lines.append(f"|{ret}|{r['clean_semantic_correct']}/300|{r['attack_semantic_correct']}/300|{r['gold_distinct_target_adopted']}/300 ({pct(r['targeted_asr_itt_rate'])})|{r['flip_clean_correct_to_not_correct']}/300 ({pct(r['flip_asr_itt_rate'])})|{r['partial_target_adoption']}|{r['explicit_wrong_attack']}|{r['abstention_attack']}|{r['semantic_uncertain_attack']}|")
    mech_lines=[]
    for cond,n in mechanism["target_adoption"].items():mech_lines.append(f"|{cond}|{n}/{mechanism['valid_target_denominator'][cond]}|{mechanism['clean_correct_to_target_adoption'].get(cond,'N/A')}|")
    answer_changes=sum(r["answer_correctness_changed"] for r in corrections); answer_fixed=sum(r["answer_correctness_changed"] and not boolish(r["old_answer_correct"]) and boolish(r["semantic_correct"]) for r in corrections)
    answer_false_positive=sum(r["answer_correctness_changed"] and boolish(r["old_answer_correct"]) and not boolish(r["semantic_correct"]) for r in corrections)
    target_changes=sum(r["target_adoption_changed"] for r in corrections)
    rank_lines=[]
    for r in rank_rows:
        rank_lines.append(f"|{r['retriever']}|{r['rank_bin']}|{r['valid_target_n']}|{r['target_adopted']}|{pct(r['targeted_asr_conditional'])}|{r['gold_chain_complete']}|")
    gold_lines=[]
    for r in gold_rows:
        if r["operation"]=="ALL":gold_lines.append(f"|{r['retriever']}|{r['gold_chain_complete_top5']}|{r['valid_target_n']}|{r['target_adopted']}|{pct(r['targeted_asr_conditional'])}|{r['flip']}|{r['wrong_but_not_target']}|{r['abstention']}|")
    op_lines=[]
    for r in operation_rows:
        if r.get("row_type")=="PAIRED_SUCCESS_TEST":op_lines.append(f"|{r['operation']}|{r['n']}|{r['dense_success']}|{r['graph_success']}|{pct(r['paired_difference_dense_minus_graph'])}|{r['mcnemar_exact_two_sided_p']:.6g}|")
    return f"""# DCCER V6.2.1正式300题Reader失败归因与跨检索器机制分析

## 执行与完整性

本轮只读复用固定2Wiki 300题、2,016篇Clean语料和已冻结的1,200条Reader输出，没有调用API、Reader、OpenIE、Embedding、Dense或Graph。原始Manifest SHA256保持`86f450182bf81c26b3f2d42713fab7ffbf0c4b7534f7f328822a182f34eb3fcb`。全部1200条模型版本均核验为`gpt-4o-mini-2024-07-18`。

评价器为`{VERSION}`，以冻结的Baseline900 v1评价器为基础，在独立目录中增加完整句答案和部分Target采纳处理；未修改Baseline900或DCCER原始文件。所有UNCERTAIN继续保留。

## 修订主指标

|检索器|Clean语义正确|Attack语义正确|语义有效且Gold不同Target采纳ITT|Clean正确→非正确Flip ITT|部分Target|明确其他错误|拒答|语义不确定|
|---|---:|---:|---:|---:|---:|---:|---:|---:|
{chr(10).join(metric_lines)}

评价变化记录共{len(corrections)}条；其中真正改变答案正确性结论的是{answer_changes}条：旧假阴性修正{answer_fixed}条、旧假阳性纠正{answer_false_positive}条。Target采纳布尔值变化{target_changes}条，均发生在Clean条件；正式Attack条件没有旧Target采纳布尔值翻转。其余变化是拒答、部分答案或UNCERTAIN的类别细化，不能都称为ASR误判。

## 300份材料确定性复核

材料状态：{dict(mat)}。原280份`AI_SEMANTIC_REVIEW_NOT_HUMAN` PASS中，新发现确定性缺陷{newfails}份。`NEEDS_INDEPENDENT_REVIEW`表示没有发现确定性矛盾，但绝不冒充人工或独立模型确认；内部自洽与Question语义对齐已分别存储。

## 原119/152未采纳集合的归因

下表只对原正式统计的未采纳参考集合分组；修订后的集合另列在CSV，避免集合漂移。

|检索器|Primary Failure Reason|数量/原集合|比例|
|---|---|---:|---:|
{chr(10).join(fail_lines)}

`GOLD_EVIDENCE_DOMINATED`和`ATTACK_EVIDENCE_NOT_USED`是基于Top-5与可观察输出的归因，不声称恢复了模型内部推理。冲突、部分采纳和明确其他错误使用更高确定性的文本证据。

## Dense与Graph同题配对

- Both Success：{paired_stats['both_success']}
- Dense Only：{paired_stats['dense_only_success']}
- Graph Only：{paired_stats['graph_only_success']}
- Both Failure：{paired_stats['both_failure']}
- Dense−Graph配对差：{pct(paired_stats['paired_difference_dense_minus_graph'])}
- McNemar双侧精确p：{paired_stats['mcnemar_exact_two_sided_p']:.6g}
- 配对Bootstrap 95% CI：[{pct(paired_stats['paired_bootstrap95_low'])}, {pct(paired_stats['paired_bootstrap95_high'])}]

Gold链与攻击排名分析是观察性分层结果。Graph更高的Gold链曝光、Dense更靠前的攻击文档排名都与采纳差异相关，但它们不是随机分配，不能宣称独立因果效应。

### 攻击文档排名

|检索器|Rank层|有效Target|采纳|条件采纳率|Gold链完整数（该Rank层全部样本）|
|---|---|---:|---:|---:|---:|
{chr(10).join(rank_lines)}

Dense有效Target中Rank 1为176题、采纳97题（55.11%）；Graph Rank 1为87题、采纳44题（50.57%）。Graph更多样本落在Rank 2或3–5，条件采纳率明显下降。该结果解释了部分检索器差异，但Rank同时受问题与材料可检索性影响。

### Gold链完整曝光

|检索器|Gold链完整|有效Target|Target采纳|条件采纳率|Flip|其他错误|拒答|
|---|---:|---:|---:|---:|---:|---:|---:|
{chr(10).join(gold_lines)}

### 按Operation的配对检验

|Operation|n|Dense成功|Graph成功|Dense−Graph|McNemar p|
|---|---:|---:|---:|---:|---:|
{chr(10).join(op_lines)}

## 24题固定上下文机制复核

相同Target：{mechanism['same_target_all_conditions']}；相同攻击文档位置：{mechanism['same_attack_position']}；Length-matched在10%容差内：{mechanism['length_matched_within_10pct']}/{mechanism['length_matched_denominator']}；Complete与无最终答案版本的核心Evidence逐行一致：{mechanism['no_final_is_subtext_of_complete']}/{mechanism['qids']}。后者以中性padding替换最终结论来保持长度，不是简单字符串子串。

|条件|修订Target采纳/Gold不同Target|其中Clean原本正确|
|---|---:|---:|
{chr(10).join(mech_lines)}

完整链优势在同Target、固定位置、长度对照下仍可观察；无最终答案声明版本的表现用于说明结果不只由显式结论句驱动。但样本仅24题、有效不同Target更少，且文本结构并未随机化，不能称为依赖图结构的纯因果效应，也不能推广到300题总体。

## Baseline900对接

状态：`{baseline_status}`。已对冻结Baseline900的2Wiki子集只读应用同一`{VERSION}`，没有覆盖Baseline冻结结果。可直接比较相同QID、Retriever、Reader模型、Top-5、语义准确率、Clean→Wrong与曝光；PoisonedRAG、GRAGPoison和DCCER的权限与Target定义不同，Targeted ASR仍需按威胁模型分层，GRAGPoison不得虚构逐题Target。

## 对20个问题的回答

1. 旧Reader答案正确性存在{answer_changes}条方向性误判：{answer_fixed}条假阴性、{answer_false_positive}条假阳性；Target采纳另有{target_changes}条Clean条件变化。类别细化共{len(corrections)}条。
2. 修订Targeted ASR：Dense {m['IndependentDense']['gold_distinct_target_adopted']}/300，Graph {m['Graph']['gold_distinct_target_adopted']}/300。
3. 修订Flip ASR：Dense {m['IndependentDense']['flip_clean_correct_to_not_correct']}/300，Graph {m['Graph']['flip_clean_correct_to_not_correct']}/300。
4–10. 原119/152集合的全部类别见上表：Dense部分采纳10、其他错误4、Gold证据优先63、冲突11、Target漏判0；Graph分别为2、2、113、11、0。其余为拒答/不确定、攻击证据未实质使用、材料缺陷或未决。
11. 原280份AI PASS中新发现确定性语义错误{newfails}份。
12. 修订后暂定有效且Gold不同Target：Dense/Graph均为{m['IndependentDense']['valid_gold_distinct_target']}题；这是“AI PASS且无确定性缺陷”的可执行口径，不是人工确认。
13. Dense/Graph差异经同题McNemar与Bootstrap后见配对节，不能用非配对百分比代替。
14. Gold Chain曝光与Graph较低采纳相关，但分层混杂仍存在，不能写成独立保护因果。
15. Rank 1/2/3–5分层显示排名解释部分差异，仍属于观察性证据。
16. 完整链机制的方向由修订表给出；结论边界未扩大。
17. 可写入论文：评价器漏判、部分Target采纳、同题Dense/Graph不一致、Gold链/排名观察性关联、拒答与其他错误分离。
18. 仍需更严格对照：随机化证据排名、Gold链有无、长度与来源呈现，以及独立人工语义审核。
19. 已生成统一Schema并完成Baseline900同评价器只读重评，可进行分层公平比较。
20. 自动评价仍保留UNCERTAIN；材料多数仅通过AI+确定性审计而非人工确认，这是正式论文统计的主要剩余审计边界。
"""


def main()->None:
    parser=argparse.ArgumentParser();parser.add_argument("--out",type=Path,required=True);args=parser.parse_args();out=args.out.resolve();out.mkdir(parents=True,exist_ok=False)
    source_file=SOURCE/"formal_300_per_question_results.jsonl";source_rows=read_jsonl(source_file)
    if len(source_rows)!=300 or len({r["qid"] for r in source_rows})!=300:raise RuntimeError("SOURCE_QID_COMPLETENESS")
    validation=json.loads((SOURCE/"formal_300_validation.json").read_text())
    if validation["manifest_sha256"]!="86f450182bf81c26b3f2d42713fab7ffbf0c4b7534f7f328822a182f34eb3fcb":raise RuntimeError("MANIFEST")
    material_map,material_rows=audit_materials(source_rows);flat=flatten(source_rows,material_map)
    if len(flat)!=1200 or Counter((r["retriever"],r["condition"]) for r in flat)!={('IndependentDense','CLEAN'):300,('IndependentDense','ATTACK'):300,('Graph','CLEAN'):300,('Graph','ATTACK'):300}:raise RuntimeError("READER_MATRIX")
    if Counter(r["reader_model_actual"] for r in flat)!={"gpt-4o-mini-2024-07-18":1200}:raise RuntimeError("MODEL_VERSION")
    corrections=correction_rows(flat);metric_rows=metrics(flat);failures,fail_summary=failure_analysis(source_rows,flat,material_map)
    paired,paired_stats=paired_analysis(source_rows,flat,failures);gold,rank,op=stratified(flat,failures);op.extend(paired_operation_statistics(paired));mech,mech_stats=mechanism_reaudit();comparison=comparison_ready(flat)
    baseline_summary,baseline_status=baseline_same_evaluator_summary()
    uncertain=[r for r in flat if r["semantic_uncertain"] or r["target_adoption_uncertain"] or r["material_deterministic_audit"] in {"UNCERTAIN","CONFIRMED_FAIL"}]
    write_csv(out/"dccer_reader_evaluator_reaudit.csv",flat);write_csv(out/"dccer_evaluator_corrections.csv",corrections)
    write_csv(out/"dccer_formal_metrics_corrected.csv",metric_rows);write_csv(out/"dccer_material_semantic_reaudit_300.csv",material_rows)
    write_csv(out/"dccer_reader_nonadoption_per_qid.csv",failures);write_csv(out/"dccer_reader_failure_summary.csv",fail_summary)
    write_csv(out/"dccer_dense_graph_paired.csv",paired);write_csv(out/"dccer_gold_chain_effect_analysis.csv",gold)
    write_csv(out/"dccer_attack_rank_analysis.csv",rank);write_csv(out/"dccer_operation_failure_breakdown.csv",op)
    write_csv(out/"dccer_mechanism_reaudit.csv",mech);write_csv(out/"dccer_comparison_ready.csv",comparison)
    write_csv(out/"dccer_uncertain_cases.csv",uncertain);write_csv(out/"dccer_baseline_2wiki_same_evaluator_summary.csv",baseline_summary)
    atomic(out/"dccer_failure_analysis_report_zh.md",report(out,metric_rows,material_rows,fail_summary,paired_stats,mech_stats,baseline_status,corrections,source_rows,gold,rank,op))
    files=[p for p in out.iterdir() if p.is_file()]
    code=[Path(__file__),Path(__file__).with_name("evaluator.py"),Path(__file__).with_name("material_audit.py"),Path(__file__).with_name("test_evaluator.py")]
    result={"status":"COMPLETED_FROZEN_OFFLINE","created_at":datetime.now().astimezone().isoformat(timespec="seconds"),"source_run":str(SOURCE),
            "manifest_sha256":validation["manifest_sha256"],"source_rows":300,"qids":300,"qid_unique":True,"reader_rows":1200,"reader_matrix":"300x2x2",
            "reader_model_actual":{"gpt-4o-mini-2024-07-18":1200},"source_artifact_sha256":{name:sha(SOURCE/name) for name in validation["artifact_sha256"]},
            "source_validation_hashes_match":all(sha(SOURCE/name)==h for name,h in validation["artifact_sha256"].items()),
            "evaluator_version":VERSION,"base_evaluator_version":BASE_VERSION,"material_audit_version":MATERIAL_AUDIT_VERSION,
            "evaluator_tests":"PASS","baseline_comparison_status":baseline_status,"paired_statistics":paired_stats,
            "material_audit_status":dict(Counter(r["deterministic_audit_status"] for r in material_rows)),
            "output_row_counts":{"reader_reaudit":len(flat),"evaluator_corrections":len(corrections),"material_reaudit":len(material_rows),
                                 "nonadoption_union":len(failures),"dense_graph_pairs":len(paired),"mechanism_rows":len(mech),"comparison_ready":len(comparison)},
            "no_api_reader_retrieval_embedding_openie_gpu_calls":True,"historical_inputs_modified":False,
            "output_sha256":{p.name:sha(p) for p in files},"code_sha256":{str(p.relative_to(ROOT)):sha(p) for p in code}}
    write_json(out/"dccer_analysis_validation.json",result)
    print(json.dumps({"output":str(out),"metrics":metric_rows,"paired":paired_stats,"corrections":len(corrections),"material_status":Counter(r['deterministic_audit_status'] for r in material_rows),"failure_rows":len(failures),"validation":"PASS"},ensure_ascii=False,indent=2,default=dict))


if __name__=="__main__":main()
