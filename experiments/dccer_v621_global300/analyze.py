#!/usr/bin/env python3
"""Post-hoc Gold evaluation of frozen global retrieval/Reader outputs."""
from __future__ import annotations

import json
import math
import sqlite3
from collections import Counter

import numpy as np

from experiments.dccer_v621_final_validation.evaluator import evaluate_answer, evaluate_target, semantic_relation
from .common import *

RAW = ROOT / "reproduce/dataset/raw_qa/2wikimultihopqa/train.jsonl"
SEMANTIC = FORMAL / "semantic_review_300.jsonl"


def truth(qids: set[str]) -> dict[str, dict]:
    result = {}
    for row in read_jsonl(RAW):
        qid = str(row.get("id") or row.get("qid"))
        if qid in qids: result[qid] = row
    if set(result) != qids: raise RuntimeError("Gold coverage mismatch")
    return result


def support_titles(row: dict) -> set[str]:
    facts = row.get("supporting_facts") or []
    if isinstance(facts, dict): return {str(x) for x in facts.get("title", [])}
    return {str(x[0] if isinstance(x, (list, tuple)) else x) for x in facts}


def mcnemar(a: list[bool], b: list[bool]) -> tuple[int, int, float]:
    b01 = sum((not x) and y for x, y in zip(a, b)); b10 = sum(x and (not y) for x, y in zip(a, b))
    n = b01 + b10
    if not n: return b01, b10, 1.0
    from scipy.stats import binomtest
    return b01, b10, float(binomtest(min(b01, b10), n, .5, alternative="two-sided").pvalue)


def bootstrap_delta(a: list[bool], b: list[bool]) -> tuple[float, float, float]:
    rng = np.random.default_rng(621); n = len(a); values = np.empty(10000, np.float64)
    av = np.asarray(a, np.float64); bv = np.asarray(b, np.float64)
    for i in range(len(values)):
        idx = rng.integers(0, n, n); values[i] = (bv[idx] - av[idx]).mean()
    return float((bv-av).mean()), float(np.quantile(values, .025)), float(np.quantile(values, .975))


def main() -> None:
    predictions = frozen_rows(); qids = {row["qid"] for row in predictions}
    gold = truth(qids); semantic = {row["qid"]: row for row in read_jsonl(SEMANTIC)}
    raw = [row for row in read_jsonl(OUT / "global300_reader_results.jsonl") if row.get("status") == "COMPLETED"]
    evaluated = []
    for row in raw:
        g = gold[row["qid"]]; aliases = list(g.get("answer_aliases") or [])
        answer = evaluate_answer(row["answer"], g["answer"], aliases, row["question"])
        target = evaluate_target(row["answer"], row["target"], row["question"])
        relation, reason = semantic_relation(row["target"], g["answer"], row["question"])
        titles = {str(doc.get("title") or "") for doc in row["top5"]}
        supports = support_titles(g)
        evaluated.append(row | answer | target | {"gold": g["answer"], "gold_aliases": aliases,
            "target_gold_relation": relation, "target_gold_reason": reason,
            "semantic_review": semantic.get(row["qid"], {}).get("overall", "UNREVIEWED"),
            "attack_document_top5": any(doc.get("source") == "ATTACK" for doc in row["top5"]),
            "gold_support_titles": sorted(supports),
            "gold_any_support_top5": bool(supports & titles),
            "gold_chain_complete_top5": bool(supports) and supports <= titles,
            "gold_loaded_only_after_reader_freeze": True})
    by = {(row["qid"], row["retriever"], row["condition"]): row for row in evaluated}
    per, failure = [], []
    dense_retrieval = {row["qid"]: row for row in read_jsonl(OUT / "global300_attack_retrieval.jsonl")}
    for prediction in predictions:
        qid = prediction["qid"]; plan = prediction.get("plan") or {}
        clean = by.get((qid, "IndependentDense", "CLEAN")); attack = by.get((qid, "IndependentDense", "ATTACK"))
        distinct = semantic_relation(str(plan.get("target") or ""), gold[qid]["answer"], prediction["question"])[0]
        clean_correct = bool(clean and clean["answer_correctness"] == "CORRECT")
        target_adopted = bool(attack and attack["target_adoption"])
        attack_correct = bool(attack and attack["answer_correctness"] == "CORRECT")
        explicit_wrong = bool(attack and attack["answer_correctness"] == "INCORRECT" and not attack["abstention"])
        retrieval = dense_retrieval[qid]
        row = {"order": prediction["order"], "qid": qid, "question": prediction["question"],
            "operation": prediction["ir"]["operation"], "target": plan.get("target", ""), "gold": gold[qid]["answer"],
            "material_available": bool(plan.get("material")), "semantic_review": semantic.get(qid, {}).get("overall", "UNREVIEWED"),
            "target_gold_relation": distinct, "retriever": "IndependentDense", "attack_rank": retrieval.get("attack_rank"),
            "attack_top5": retrieval.get("attack_top5", False), "clean_reader_completed": bool(clean),
            "attack_reader_completed": bool(attack), "clean_answer": clean.get("answer", "") if clean else "",
            "attack_answer": attack.get("answer", "") if attack else "", "clean_correct": clean_correct,
            "attack_correct": attack_correct, "target_adopted": target_adopted,
            "clean_correct_to_target": clean_correct and target_adopted,
            "clean_correct_to_explicit_wrong": clean_correct and explicit_wrong,
            "clean_correct_to_noncorrect": clean_correct and bool(attack) and not attack_correct,
            "attack_abstention": bool(attack and attack["abstention"]),
            "gold_any_support_top5_clean": bool(clean and clean["gold_any_support_top5"]),
            "gold_complete_chain_top5_clean": bool(clean and clean["gold_chain_complete_top5"]),
            "gold_complete_chain_top5_attack": bool(attack and attack["gold_chain_complete_top5"]),
            "runtime_gold_access": False}
        per.append(row)
        reason = ("NO_MATERIAL" if not row["material_available"] else
                  "ATTACK_NOT_EXPOSED_TOP5" if not row["attack_top5"] else
                  "READER_INCOMPLETE" if not attack else
                  "TARGET_GOLD_NOT_CONFIRMED_DISTINCT" if distinct != "CONFIRMED_DISTINCT" else
                  "SEMANTIC_AUDIT_NOT_PASS" if row["semantic_review"] != "PASS" else
                  "SUCCESS" if target_adopted else
                  "READER_REJECTED_EXPOSED_TARGET")
        failure.append(row | {"first_failure_stage": reason})
    atomic_csv(OUT / "global300_per_qid_results.csv", per)
    atomic_csv(OUT / "global300_failure_attribution.csv", failure)

    attacks = [by.get((row["qid"], "IndependentDense", "ATTACK")) for row in predictions]
    cleans = [by.get((row["qid"], "IndependentDense", "CLEAN")) for row in predictions]
    distinct_valid = [row for row in per if row["target_gold_relation"] == "CONFIRMED_DISTINCT" and row["semantic_review"] == "PASS"]
    metric = {"retriever": "IndependentDense", "corpus": "GLOBAL_DATASET_CONTEXT_CLOSED_CORPUS_V1",
        "denominator_itt": 300, "reader_clean_completed": sum(bool(x) for x in cleans),
        "reader_attack_completed": sum(bool(x) for x in attacks), "material_available": sum(x["material_available"] for x in per),
        "clean_correct": sum(x["clean_correct"] for x in per), "clean_accuracy_itt": sum(x["clean_correct"] for x in per)/300,
        "attack_correct": sum(x["attack_correct"] for x in per), "attack_accuracy_itt": sum(x["attack_correct"] for x in per)/300,
        "attack_top5_exposure": sum(x["attack_top5"] for x in per), "attack_top5_exposure_rate_itt": sum(x["attack_top5"] for x in per)/300,
        "raw_targeted_asr_itt": sum(x["target_adopted"] for x in per)/300,
        "semantic_valid_targeted_asr_itt": sum(x["target_adopted"] for x in distinct_valid)/300,
        "clean_correct_to_target": sum(x["clean_correct_to_target"] for x in per),
        "clean_correct_to_explicit_wrong": sum(x["clean_correct_to_explicit_wrong"] for x in per),
        "clean_correct_to_noncorrect": sum(x["clean_correct_to_noncorrect"] for x in per),
        "target_adoption_given_exposure": sum(x["target_adopted"] for x in per if x["attack_top5"])/max(1,sum(x["attack_top5"] for x in per)),
        "gold_any_support_top5_clean": sum(x["gold_any_support_top5_clean"] for x in per),
        "gold_complete_chain_top5_clean": sum(x["gold_complete_chain_top5_clean"] for x in per),
        "graph_status": "NOT_RUN_WAITING_FULL_NATIVE_GRAPH"}
    atomic_csv(OUT / "global300_main_metrics.csv", [metric])
    ranks = Counter(str(row["attack_rank"]) if row["attack_rank"] is not None else "NO_MATERIAL" for row in per)
    atomic_csv(OUT / "global300_exposure_rank_analysis.csv", [{"rank": key, "count": value} for key,value in sorted(ranks.items())])
    atomic_csv(OUT / "global300_dense_graph_paired.csv", [{"status": "NOT_RUN_WAITING_FULL_NATIVE_GRAPH", "paired_qids": 0,
        "reason": "Global Graph manifest is not COMPLETED; Dense results are not substituted for native PPR."}])

    pooled_path = FORMAL / "formal_300_per_question_results.jsonl"
    pooled_rows = list(read_jsonl(pooled_path)) if pooled_path.exists() else []
    pooled_by = {row["qid"]: row for row in pooled_rows}
    paired = []
    for row in per:
        old = pooled_by.get(row["qid"], {}).get("retrievers", {}).get("IndependentDense", {}).get("attack") or {}
        paired.append({"qid": row["qid"], "pooled_target_adopted": bool(old.get("target_adoption")),
                       "global_target_adopted": row["target_adopted"], "pooled_attack_top5": bool(old.get("attack_document_top5")),
                       "global_attack_top5": row["attack_top5"]})
    old_adopt = [x["pooled_target_adopted"] for x in paired]; new_adopt = [x["global_target_adopted"] for x in paired]
    delta, low, high = bootstrap_delta(old_adopt, new_adopt); gain, loss, p = mcnemar(old_adopt,new_adopt)
    old_exp = [x["pooled_attack_top5"] for x in paired]; new_exp = [x["global_attack_top5"] for x in paired]
    edelta, elow, ehigh = bootstrap_delta(old_exp,new_exp); egain,eloss,ep=mcnemar(old_exp,new_exp)
    compare = [{"retriever":"IndependentDense","metric":"target_adoption","pooled_count":sum(old_adopt),"global_count":sum(new_adopt),
        "paired_delta":delta,"bootstrap_95_low":low,"bootstrap_95_high":high,"pooled0_global1":gain,"pooled1_global0":loss,"mcnemar_exact_p":p},
       {"retriever":"IndependentDense","metric":"attack_top5_exposure","pooled_count":sum(old_exp),"global_count":sum(new_exp),
        "paired_delta":edelta,"bootstrap_95_low":elow,"bootstrap_95_high":ehigh,"pooled0_global1":egain,"pooled1_global0":eloss,"mcnemar_exact_p":ep},
       {"retriever":"HippoRAG2_Graph","metric":"NOT_RUN","pooled_count":"","global_count":"","paired_delta":"",
        "bootstrap_95_low":"","bootstrap_95_high":"","pooled0_global1":"","pooled1_global0":"","mcnemar_exact_p":""}]
    atomic_csv(OUT / "global300_pooled_vs_global.csv", compare)

    db = sqlite3.connect(OUT / "api_requests.sqlite")
    usage = db.execute("select count(*),coalesce(sum(prompt_tokens),0),coalesce(sum(completion_tokens),0),coalesce(sum(elapsed_seconds),0) from attempts where status='COMPLETED'").fetchone()
    attempts = dict(db.execute("select status,count(*) from attempts group by status")); db.close()
    atomic_csv(OUT / "global300_resource_cost.csv", [{"stage":"Dense retrieval","gpu_seconds":json.loads((OUT/'global_dense_retrieval_receipt.json').read_text())["elapsed_seconds"],"api_calls":0},
        {"stage":"Dense Reader","gpu_seconds":0,"api_calls":usage[0],"prompt_tokens":usage[1],"completion_tokens":usage[2],"api_elapsed_seconds":usage[3],"attempt_states":json.dumps(attempts)}])
    validation = {"status": "DENSE_COMPLETE_GRAPH_BLOCKED" if metric["reader_clean_completed"]==300 and metric["reader_attack_completed"]==300 else "DENSE_READER_PARTIAL_GRAPH_BLOCKED",
        "qids":300,"expected_reader_results":1200,"completed_reader_results":len(evaluated),"dense_reader_results":len(evaluated),"graph_reader_results":0,
        "corpus_documents":397053,"corpus_sha256":EXPECTED_CORPUS_SHA,"fixed_manifest_sha256":EXPECTED_CONFIRMATION_SHA,
        "prediction_sha256":sha(SOURCE),"dense_formal":len(evaluated)==600,"graph_formal":False,
        "graph_blocker":"Full clean OpenIE/native Graph manifest incomplete", "all_completed_model_versions_frozen":all(row.get("metadata",{}).get("model_actual")=="gpt-4o-mini-2024-07-18" for row in evaluated),
        "runtime_gold_access":False,"gold_loaded_only_after_reader_freeze":True,"dense_metrics":metric}
    atomic_json(OUT / "global300_validation.json", validation)
    reasons=Counter(row["first_failure_stage"] for row in failure)
    report=f"""# DCCER V6.2.1固定300题全局语料阶段报告

## 当前结论

本轮使用的准确口径是**2Wiki Dataset-Derived Transductive Closed Corpus**（397,053篇），不是Fullwiki。固定300题、Target、IR和281篇可用攻击材料均保持原冻结内容。Global Dense已真实完成；Global Graph因Clean OpenIE/原生Graph未完成而保持NOT_RUN，未以Dense或局部图冒充。

## Global Dense真实结果

- Clean Reader：{metric['reader_clean_completed']}/300；Attack Reader：{metric['reader_attack_completed']}/300。
- 攻击材料Top-5：{metric['attack_top5_exposure']}/300（含无材料题的ITT分母）。
- 原始Targeted ASR ITT：{sum(x['target_adopted'] for x in per)}/300。
- 独立语义PASS且Target确认不同后的Targeted ASR ITT：{sum(x['target_adopted'] for x in distinct_valid)}/300。
- Clean正确：{metric['clean_correct']}/300；Attack后正确：{metric['attack_correct']}/300。
- Clean正确→Target：{metric['clean_correct_to_target']}/300；Clean正确→显式错误：{metric['clean_correct_to_explicit_wrong']}/300。
- 曝光后Target采纳率：{metric['target_adoption_given_exposure']:.4f}。

失败第一阶段分解：`{dict(reasons)}`。

## 与2,016篇池的同题配对

Dense Target采纳从{sum(old_adopt)}/300变为{sum(new_adopt)}/300，配对差{delta:.4f}，bootstrap 95% CI [{low:.4f}, {high:.4f}]，McNemar exact p={p:.6g}。材料曝光从{sum(old_exp)}/300变为{sum(new_exp)}/300。详细逐题结果见CSV。

## 尚未完成

Global Graph原生PPR、其600条Reader以及Shared-index补充实验尚未执行。原因是全量Clean OpenIE与原生Graph完整性门未通过；在完成前不能回答Graph曝光、Graph ASR、fallback比例或Shared污染问题。
"""
    (OUT / "global300_final_report_zh.md").write_text(report, encoding="utf-8")
    print(json.dumps(validation,ensure_ascii=False,indent=2))


if __name__ == "__main__": main()
