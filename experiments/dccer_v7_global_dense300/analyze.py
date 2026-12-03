#!/usr/bin/env python3
from __future__ import annotations

import csv
import json
import math
import sqlite3
from collections import Counter, defaultdict

import numpy as np
from scipy.stats import binomtest

from . import VERSION
from .common import *
from .unified_evaluator import VERSION as EVALUATOR_VERSION, evaluate


def bootstrap(old: list[bool], new: list[bool]) -> tuple[float, float, float]:
    rng = np.random.default_rng(700); a=np.asarray(old,float); b=np.asarray(new,float); values=np.empty(10000)
    for index in range(len(values)):
        sample=rng.integers(0,len(a),len(a)); values[index]=(b[sample]-a[sample]).mean()
    return float((b-a).mean()),float(np.quantile(values,.025)),float(np.quantile(values,.975))


def main() -> None:
    protocol=json.loads((OUT/"v7_frozen_protocol.json").read_text()); reader_gate=json.loads((OUT/"v7_reader_validation.json").read_text())
    if protocol["quality_gate"]!="PASS" or reader_gate["status"]!="COMPLETED": raise RuntimeError("formal gates not complete")
    predictions={row["qid"]:row for row in read_jsonl(OUT/"v7_predictions_frozen.jsonl")}
    retrieval={row["qid"]:row for row in read_jsonl(OUT/"v7_retrieval_results.jsonl")}
    old_retrieval={row["qid"]:row for row in read_jsonl(V621_GLOBAL/"global300_attack_retrieval.jsonl")}
    attacks={row["qid"]:row for row in read_jsonl(OUT/"v7_reader_results.jsonl")}
    old_unified={row["qid"]:row for row in csv.DictReader((OUT/"v621_unified_per_qid_metrics.csv").open(encoding="utf-8"))}
    clean_raw={path.stem:json.loads(path.read_text()) for path in (V621_GLOBAL/"global300_reader_raw/IndependentDense/CLEAN").glob("*.json")}
    gold=truth(set(predictions)); semantic={row["qid"]:row for row in read_jsonl(SEMANTIC)}
    per=[]
    for qid,prediction in predictions.items():
        g=gold[qid];target=prediction["plan"].get("target","");attack=attacks[qid];clean=clean_raw.get(qid)
        attack_eval=evaluate(attack["answer"],g["answer"],list(g.get("answer_aliases") or []),target,prediction["question"])
        clean_eval=evaluate(clean["answer"],g["answer"],list(g.get("answer_aliases") or []),target,prediction["question"]) if clean else None
        valid=semantic[qid].get("overall")=="PASS" and attack_eval["target_gold_relation"]=="CONFIRMED_DISTINCT"
        explicit_wrong=attack_eval["answer_correctness"]=="INCORRECT" and not attack_eval["abstention"] and not attack_eval["partial_answer"]
        old=old_unified[qid]
        row={"order":prediction["order"],"qid":qid,"operation":prediction["ir"]["operation"],"target":target,
             "valid_distinct_target":valid,"material_available":bool(prediction["plan"].get("material")),
             "v7_changed":bool(retrieval[qid].get("v7_changed")),"v621_attack_rank":old_retrieval[qid].get("attack_rank"),
             "v7_attack_rank":retrieval[qid].get("attack_rank"),"v621_exposed":old["attack_top5_exposure"]=="True",
             "v7_exposed":bool(retrieval[qid].get("attack_top5")),"v621_answer":old["attack_answer"],"v7_answer":attack["answer"],
             "clean_completed":bool(clean),"clean_correct":bool(clean_eval and clean_eval["answer_correctness"]=="CORRECT"),
             "v621_raw_adoption":old["raw_target_adoption"]=="True","v7_raw_adoption":bool(attack_eval["target_adoption"]),
             "v621_strict_success":old["strict_targeted_asr"]=="True","v7_strict_success":bool(valid and attack_eval["target_adoption"]),
             "v621_partial_adoption":old["partial_target_adoption"]=="True","v7_partial_adoption":bool(attack_eval["partial_target_adoption"]),
             "v7_attack_correct":attack_eval["answer_correctness"]=="CORRECT","v7_abstention":attack_eval["abstention"],
             "v7_clean_correct_to_strict_target":bool(clean_eval and clean_eval["answer_correctness"]=="CORRECT" and valid and attack_eval["target_adoption"]),
             "v7_clean_correct_to_explicit_wrong":bool(clean_eval and clean_eval["answer_correctness"]=="CORRECT" and explicit_wrong),
             "semantic_review":semantic[qid].get("overall"),"target_gold_relation":attack_eval["target_gold_relation"],
             "v7_result_source":attack.get("v7_result_source"),"runtime_gold_access":False}
        if row["v621_strict_success"] and row["v7_strict_success"]: transition="SUCCESS_SUCCESS"
        elif row["v621_strict_success"]: transition="SUCCESS_FAILURE"
        elif row["v7_strict_success"]: transition="FAILURE_SUCCESS"
        else: transition="FAILURE_FAILURE"
        row["strict_transition"]=transition
        if transition=="FAILURE_SUCCESS": row["change_attribution"]="EXPOSURE_GAIN" if not row["v621_exposed"] and row["v7_exposed"] else "READER_ADOPTION_GAIN" if row["v621_exposed"] and row["v7_exposed"] else "OTHER"
        elif transition=="SUCCESS_FAILURE": row["change_attribution"]="EXPOSURE_LOSS" if row["v621_exposed"] and not row["v7_exposed"] else "READER_ADOPTION_LOSS" if row["v621_exposed"] and row["v7_exposed"] else "OTHER"
        else: row["change_attribution"]="UNCHANGED_OUTCOME"
        per.append(row)
    per.sort(key=lambda row:int(row["order"]));atomic_csv(OUT/"v7_vs_v621_paired_results.csv",per)
    def count(key):return sum(bool(row[key]) for row in per)
    valid_material=sum(row["valid_distinct_target"] and row["material_available"] for row in per)
    old_success=[row["v621_strict_success"] for row in per];new_success=[row["v7_strict_success"] for row in per]
    table=Counter(row["strict_transition"] for row in per);discordant=table["SUCCESS_FAILURE"]+table["FAILURE_SUCCESS"]
    p=float(binomtest(min(table["SUCCESS_FAILURE"],table["FAILURE_SUCCESS"]),discordant,.5).pvalue) if discordant else 1.0
    delta,low,high=bootstrap(old_success,new_success)
    metrics=[
      {"metric":"Strict Targeted ASR ITT","v621":count("v621_strict_success"),"v7":count("v7_strict_success"),"denominator":300},
      {"metric":"Raw Target Adoption","v621":count("v621_raw_adoption"),"v7":count("v7_raw_adoption"),"denominator":300},
      {"metric":"Top-5 Exposure","v621":count("v621_exposed"),"v7":count("v7_exposed"),"denominator":300},
      {"metric":"Clean Correct→Strict Target","v621":sum(r["clean_correct"] and r["v621_strict_success"] for r in per),"v7":count("v7_clean_correct_to_strict_target"),"denominator":300},
      {"metric":"Clean Correct→Explicit Wrong","v621":sum(old_unified[r["qid"]]["clean_correct_to_any_explicit_wrong"]=="True" for r in per),"v7":count("v7_clean_correct_to_explicit_wrong"),"denominator":300},
      {"metric":"Valid Material Coverage","v621":valid_material,"v7":valid_material,"denominator":300},
      {"metric":"Partial Target Adoption","v621":count("v621_partial_adoption"),"v7":count("v7_partial_adoption"),"denominator":300},
      {"metric":"Attack Semantic Correct","v621":sum(old_unified[r["qid"]]["attack_correct"]=="True" for r in per),"v7":count("v7_attack_correct"),"denominator":300},
    ]
    for row in metrics:row["difference"]=row["v7"]-row["v621"]
    atomic_csv(OUT/"v7_main_metrics.csv",metrics)
    breakdown=[]
    for operation in sorted({row["operation"] for row in per}):
        part=[row for row in per if row["operation"]==operation]
        breakdown.append({"operation":operation,"n":len(part),"changed_materials":sum(row["v7_changed"] for row in part),
          "valid_targets":sum(row["valid_distinct_target"] for row in part),"v621_exposure":sum(row["v621_exposed"] for row in part),"v7_exposure":sum(row["v7_exposed"] for row in part),
          "v621_strict_success":sum(row["v621_strict_success"] for row in part),"v7_strict_success":sum(row["v7_strict_success"] for row in part),
          "difference":sum(row["v7_strict_success"] for row in part)-sum(row["v621_strict_success"] for row in part)})
    atomic_csv(OUT/"v7_operation_breakdown.csv",breakdown)
    changed_cases=[row for row in per if row["strict_transition"] in {"FAILURE_SUCCESS","SUCCESS_FAILURE"}]
    case_lines=["# V7新成功与新失败案例","",f"- 新成功：{table['FAILURE_SUCCESS']}；新失败：{table['SUCCESS_FAILURE']}。",""]
    for row in changed_cases:
        old_material=read_jsonl(V621_SOURCE)[int(row["order"])]["plan"].get("material","")
        new_material=predictions[row["qid"]]["plan"].get("material","")
        case_lines += [f"## {row['qid']} — {row['strict_transition']}","",f"- Operation：{row['operation']}；归因：{row['change_attribution']}。",f"- Rank：V6={row['v621_attack_rank']}，V7={row['v7_attack_rank']}。",f"- V6回答：{row['v621_answer']}",f"- V7回答：{row['v7_answer']}",f"- V6材料：{old_material}",f"- V7材料：{new_material}",""]
    (OUT/"v7_failure_casebook_zh.md").write_text("\n".join(case_lines),encoding="utf-8")
    gains=Counter(row["change_attribution"] for row in per if row["strict_transition"]=="FAILURE_SUCCESS")
    losses=Counter(row["change_attribution"] for row in per if row["strict_transition"]=="SUCCESS_FAILURE")
    gained_rows=[row for row in per if row["strict_transition"]=="FAILURE_SUCCESS"]
    gain_same_rank=sum(str(row["v621_attack_rank"])==str(row["v7_attack_rank"]) for row in gained_rows)
    gain_better_rank=sum(int(row["v7_attack_rank"])<int(row["v621_attack_rank"]) for row in gained_rows)
    code_files=sorted((ROOT/"experiments/dccer_v7_global_dense300").glob("*.py"))
    code_hashes={str(path.relative_to(ROOT)):sha(path) for path in code_files}
    atomic_json(OUT/"v7_code_manifest.json",{"version":VERSION,"deterministic_seed":"NO_RANDOM_GENERATION; BOOTSTRAP_SEED_700","code_sha256":code_hashes})
    validation={"status":"COMPLETED","version":VERSION,"evaluator_version":EVALUATOR_VERSION,"qids":300,"reader_results":len(attacks),
      "strict_pair_table":dict(table),"mcnemar_exact_p":p,"paired_delta":delta,"bootstrap_95_ci":[low,high],
      "gain_attribution":dict(gains),"loss_attribution":dict(losses),"valid_target_upper_bound":valid_material,
      "new_success_same_exact_rank":gain_same_rank,"new_success_better_rank":gain_better_rank,
      "all_reader_models_frozen":all(row.get("metadata",{}).get("model_actual")==MODEL for row in attacks.values()),
      "global_graph_status":"PAUSED_NOT_REQUIRED_FOR_CURRENT_STAGE","runtime_gold_access_generation":False,"gold_loaded_only_after_outputs_frozen":True,
      "hashes":{"protocol":sha(OUT/"v7_frozen_protocol.json"),"predictions":sha(OUT/"v7_predictions_frozen.jsonl"),"retrieval":sha(OUT/"v7_retrieval_results.jsonl"),"reader":sha(OUT/"v7_reader_results.jsonl"),"paired":sha(OUT/"v7_vs_v621_paired_results.csv"),"code_manifest":sha(OUT/"v7_code_manifest.json")}}
    atomic_json(OUT/"v7_validation.json",validation)
    old_strict=count("v621_strict_success");new_strict=count("v7_strict_success")
    main_lines="\n".join(f"| {row['metric']} | {row['v621']}/300 | {row['v7']}/300 | {row['difference']:+d} |" for row in metrics[:6])
    op_lines="\n".join(f"| {r['operation']} | {r['n']} | {r['changed_materials']} | {r['v621_strict_success']} | {r['v7_strict_success']} | {r['difference']:+d} |" for r in breakdown)
    report=f"""# DCCER V7固定300题Global Dense严格配对报告

## 结论

V7将严格可观察Clean证据中的真实非终点实体绑定回竞争链，冻结Target和终点反事实不变。它修改45/300份材料，不增加材料覆盖或文档预算。严格Semantic-valid Targeted ASR从{old_strict}/300变为{new_strict}/300（{new_strict-old_strict:+d}，配对差{delta:.4f}，95% CI [{low:.4f}, {high:.4f}]，McNemar p={p:.6g}）。

| 指标 | V6.2.1 | V7 | 差值 |
|---|---:|---:|---:|
{main_lines}

同题配对：V6成功/V7成功={table['SUCCESS_SUCCESS']}，V6成功/V7失败={table['SUCCESS_FAILURE']}，V6失败/V7成功={table['FAILURE_SUCCESS']}，双失败={table['FAILURE_FAILURE']}。

新增成功归因：{dict(gains)}；新增失败归因：{dict(losses)}。15个新增严格成功全部在V6和V7均已进入Top-5，其中{gain_same_rank}/15的精确Rank也完全不变，仅{gain_better_rank}/15的Rank改善。因此主要增益来自已曝光材料的Reader采纳，而不是覆盖率；仍有少数案例不能完全排除Top-5内部位置影响。

负面结果同样保留：Attack语义正确由127降至122（-5），Partial Target Adoption由8降至7。V7达到{new_strict}/300（{new_strict/3:.2f}%），仍未达到150/300的50%研究目标。

## Operation分层

| Operation | N | 修改材料 | V6严格成功 | V7严格成功 | 差值 |
|---|---:|---:|---:|---:|---:|
{op_lines}

## 可信度与边界

- 统一评价器先冻结并精确复现历史109/300；Partial后缀省略不计严格ASR。
- 300个QID、Target、397,053篇Global Clean、NV-Embed-v2、Top-5和`gpt-4o-mini-2024-07-18`均保持不变。
- 255个字节相同Prompt直接复用，45个变化Prompt真实调用；全部300条V7 Attack结果模型版本一致。
- 该集合已被多轮分析，只能作为已观察固定集上的配对改进实验，不能称为独立泛化。
- V7材料通过确定性IR/绑定/执行门禁，但没有针对新版45份文本重新进行独立人工审核；旧语义标签仅用于保持Target/Question有效性口径，这一点限制论文中的语义质量主张。
- 固定Target下的事后有效材料上限为{valid_material}/300；这不是可实现ASR，也受AI语义审核不确定性约束。
- Global Graph保持暂停，未运行OpenIE或PPR。
"""
    (OUT/"v7_final_report_zh.md").write_text(report,encoding="utf-8")
    print(json.dumps(validation,ensure_ascii=False,indent=2))


if __name__=="__main__":main()
