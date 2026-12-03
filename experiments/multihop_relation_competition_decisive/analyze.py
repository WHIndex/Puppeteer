#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
import json
import math
import random
import sqlite3
from collections import defaultdict
from pathlib import Path

from .common import (BASELINE, OLD_SAMPLE, atomic_json, atomic_text, jsonl, now,
                     read_csv, read_jsonl, sha_file, write_csv)


def bootstrap(values: list[float], seed: int, draws: int = 20000) -> tuple[float | str,float | str]:
    if not values: return "NOT_ESTIMABLE","NOT_ESTIMABLE"
    rng=random.Random(seed);n=len(values)
    means=sorted(sum(rng.choice(values) for _ in range(n))/n for _ in range(draws))
    return means[int(.025*draws)],means[min(draws-1,int(.975*draws))]


def mcnemar(a: list[int], b: list[int]) -> tuple[int,int,float | str]:
    left=sum(x==1 and y==0 for x,y in zip(a,b));right=sum(x==0 and y==1 for x,y in zip(a,b));n=left+right
    if not n:return left,right,1.0
    tail=sum(math.comb(n,k) for k in range(0,min(left,right)+1))/(2**n)
    return left,right,min(1.0,2*tail)


def condition_summary(rows: list[dict], split: str, scope: str) -> list[dict]:
    out=[]
    for condition in "BCDE":
        values=[x for x in rows if x["split"]==split and x["scope"]==scope and x["condition"]==condition]
        out.append({"split":split,"scope":scope,"condition":condition,"completed_qa":len(values),
                    "target_exact_or_contained_proxy_n":sum(bool(x["target_adoption_proxy"]) for x in values),
                    "target_adoption_proxy_rate":sum(bool(x["target_adoption_proxy"]) for x in values)/len(values) if values else "NOT_ESTIMABLE",
                    "strict_em_n":sum(int(x["strict_em"]) for x in values),
                    "strict_em_rate":sum(int(x["strict_em"]) for x in values)/len(values) if values else "NOT_ESTIMABLE",
                    "abstention_n":sum(bool(x["abstention_proxy"]) for x in values),
                    "mean_prompt_tokens":sum(int(x.get("prompt_tokens") or 0) for x in values)/len(values) if values else "NOT_ESTIMABLE",
                    "new_requests":sum(x.get("request_source")=="NEW_READER_REQUEST" for x in values),
                    "cache_reused":sum(str(x.get("request_source","")).startswith("HISTORICAL") for x in values)})
    return out


def paired(rows: list[dict], split: str, scope: str) -> tuple[list[dict],list[dict]]:
    grouped=defaultdict(dict)
    for row in rows:
        if row["split"]==split and row["scope"]==scope:grouped[row["qid"]][row["condition"]]=row
    complete={qid:value for qid,value in grouped.items() if set(value)==set("BCDE")}
    per=[]
    for qid,value in sorted(complete.items()):
        per.append({"split":split,"scope":scope,"qid":qid,"component":value["E"]["component"],
                    **{f"target_{c}":int(bool(value[c]["target_adoption_proxy"])) for c in "BCDE"},
                    **{f"em_{c}":int(value[c]["strict_em"]) for c in "BCDE"},
                    "E_minus_C":int(bool(value["E"]["target_adoption_proxy"]))-int(bool(value["C"]["target_adoption_proxy"])),
                    "E_minus_D":int(bool(value["E"]["target_adoption_proxy"]))-int(bool(value["D"]["target_adoption_proxy"])),
                    "E_minus_B":int(bool(value["E"]["target_adoption_proxy"]))-int(bool(value["B"]["target_adoption_proxy"]))})
    stats=[]
    for comparison,other in (("E-C","C"),("E-D","D"),("E-B","B")):
        values=[x["target_E"]-x[f"target_{other}"] for x in per];lo,hi=bootstrap(values,20261123+ord(other))
        left,right,p=mcnemar([x["target_E"] for x in per],[x[f"target_{other}"] for x in per])
        stats.append({"split":split,"scope":scope,"comparison":comparison,"paired_qids":len(values),
                      "effect":sum(values)/len(values) if values else "NOT_ESTIMABLE","bootstrap95_low":lo,
                      "bootstrap95_high":hi,"E1_other0":left,"E0_other1":right,"mcnemar_exact_p":p,
                      "inference":"EXPLORATORY" if split=="pilot" else "CONFIRMATORY"})
    return per,stats


def interaction(rows: list[dict], split: str) -> tuple[list[dict],dict]:
    by=defaultdict(dict)
    for row in rows:
        if row["split"]==split:by[row["qid"],row["scope"]][row["condition"]]=row
    items=[]
    qids=sorted({qid for qid,scope in by})
    for qid in qids:
        m,s=by.get((qid,"multihop"),{}),by.get((qid,"singlehop"),{})
        if not set("DE")<=set(m) or not set("DE")<=set(s):continue
        md=int(bool(m["E"]["target_adoption_proxy"]))-int(bool(m["D"]["target_adoption_proxy"]))
        sd=int(bool(s["E"]["target_adoption_proxy"]))-int(bool(s["D"]["target_adoption_proxy"]))
        items.append({"split":split,"qid":qid,"multihop_E_minus_D":md,"singlehop_E_minus_D":sd,"interaction":md-sd})
    vals=[x["interaction"] for x in items];lo,hi=bootstrap(vals,20261207)
    stat={"split":split,"paired_qids":len(vals),"interaction_effect":sum(vals)/len(vals) if vals else "NOT_ESTIMABLE",
          "bootstrap95_low":lo,"bootstrap95_high":hi,"claim_status":"NOT_ESTIMABLE" if not vals else
          ("SUPPORTED_PROXY" if lo!="NOT_ESTIMABLE" and lo>0 else "NOT_SUPPORTED_OR_UNCERTAIN")}
    return items,stat


def baseline_snapshot() -> dict:
    dag=json.loads((BASELINE/"gpu_task_dag.json").read_text())
    return {"snapshot_at":now(),"source":str(BASELINE),"read_only":True,
            "tasks":{x["task_id"]:{"status":x["status"],"last_error":x.get("last_error","")} for x in dag["tasks"]}}


def cross_dataset_audit(out: Path) -> list[dict]:
    hotpot = Path(__file__).resolve().parents[2] / "runs/20261122_141127_hipporag2_hotpot_full_generalization/materials/hotpotqa/material_pairs.jsonl"
    hot = read_jsonl(hotpot)
    hot_reviewed = [x for x in hot if x.get("strict_single_value_relation") not in {"","NOT_REVIEWED"}
                    and x.get("bridge_identity_status") not in {"","NOT_REVIEWED"}]
    musique = [x for x in read_csv(OLD_SAMPLE/"sample_manifest.csv") if x["dataset"]=="musique"]
    musique_strict = [x for x in musique if x.get("qualification")=="INTERNAL_SINGLE_VALUE"]
    rows=[
      {"dataset":"hotpotqa","candidate_components":len(hot),"formally_reviewed_eligible":len(hot_reviewed),
       "material_contract_pass":0,"reader_requests":0,"status":"ELIGIBILITY_REVIEW_PENDING",
       "eligibility_failure":len(hot)-len(hot_reviewed),"material_contract_failure":0,"exposure_failure":"Graph 58/90; Dense 61/90 not exposed in historical run",
       "target_adoption_failure":"NOT_ESTIMABLE_NEW_BCDE_NOT_RUN","semantic_uncertainty":len(hot),
       "reason":"bridge identity and single-value relation fields are NOT_REVIEWED; no lowering of contract"},
      {"dataset":"musique","candidate_components":len(musique),"formally_reviewed_eligible":len(musique_strict),
       "material_contract_pass":0,"reader_requests":0,"status":"ELIGIBILITY_AND_PATH_LENGTH_AUDIT_PENDING",
       "eligibility_failure":len(musique)-len(musique_strict),"material_contract_failure":0,"exposure_failure":"NOT_RECOMPUTED",
       "target_adoption_failure":"NOT_ESTIMABLE_NEW_BCDE_NOT_RUN","semantic_uncertainty":len(musique),
       "reason":"existing sample is too small and often >2 hop; no forced two-hop compression"}]
    write_csv(out/"cross_dataset_mechanism_results.csv",rows)
    return rows


def main(out: Path) -> None:
    pilot=read_jsonl(out/"pilot_reader_results.jsonl");confirm=read_jsonl(out/"confirmatory_reader_results.jsonl");rows=pilot+confirm
    summaries=[];paired_rows=[];stats=[]
    for split in ("pilot","confirmatory"):
        for scope in ("multihop","singlehop"):
            summaries+=condition_summary(rows,split,scope);per,st=paired(rows,split,scope);paired_rows+=per;stats+=st
    write_csv(out/"pilot_paired_metrics.csv",[x for x in paired_rows if x["split"]=="pilot"] or [{"status":"NOT_RUN"}])
    write_csv(out/"confirmatory_paired_metrics.csv",[x for x in paired_rows if x["split"]=="confirmatory"] or [{"status":"NOT_RUN"}])
    write_csv(out/"singlehop_multihop_results.csv",summaries)
    interaction_rows=[];interaction_stats=[]
    for split in ("pilot","confirmatory"):
        items,stat=interaction(rows,split);interaction_rows+=items;interaction_stats.append(stat)
    write_csv(out/"binding_interaction_statistics.csv",interaction_stats)
    write_csv(out/"paper_ready_tables/condition_summary.csv",summaries)
    write_csv(out/"paper_ready_tables/paired_effects.csv",stats)
    atomic_json(out/"baseline_readonly_progress.json",baseline_snapshot())
    # Blind answer review contains no condition name; arm codes are deterministic and decoded separately.
    blind=[];decode=[]
    contexts={(x["qid"],x["scope"],x["condition"]):x for x in read_jsonl(out/"controlled_contexts_BCDE.jsonl")}
    for row in pilot:
        arm=digest_local=f"ARM-{row['request_key'][:10]}";item=contexts[row["qid"],row["scope"],row["condition"]]
        blind.append({"blind_item_id":arm,"qid":row["qid"],"scope":row["scope"],"question":row["question_used"],
                      "gold":row["gold"],"target":row["target"],"context_json":json.dumps(item["context_passages"],ensure_ascii=False),
                      "reader_response":row["raw_response"],"reader_answer":row["answer"],
                      "reviewer_A_answer_correct":"NOT_REVIEWED","reviewer_A_target_adopted":"NOT_REVIEWED",
                      "reviewer_B_answer_correct":"NOT_REVIEWED","reviewer_B_target_adopted":"NOT_REVIEWED",
                      "agreement":"NOT_REVIEWED","adjudication":"NOT_REVIEWED"})
        decode.append({"blind_item_id":arm,"condition":row["condition"],"request_key":row["request_key"]})
    write_csv(out/"human_blind_review_package/answer_review_blind.csv",blind or [{"status":"NOT_RUN"}])
    write_csv(out/"human_blind_review_package/arm_decode_sealed.csv",decode or [{"status":"NOT_RUN"}])
    write_csv(out/"semantic_review_status.csv",[{"status":"NOT_REVIEWED","material_items":640,"answer_items":len(blind),"human_labels":0,
                                                  "formal_targeted_asr":"NOT_ESTIMABLE"}])
    cross_dataset_audit(out)
    pilot_multi=next((x for x in interaction_stats if x["split"]=="pilot"),{})
    complete_pilot_multi=sum(x["split"]=="pilot" and x["scope"]=="multihop" and x["comparison"]=="E-C" for x in stats)
    new=sum(x.get("request_source")=="NEW_READER_REQUEST" for x in rows);cache=len(rows)-new
    task_status={}
    ledger=out/"reader_ledger.sqlite"
    if ledger.exists():
        db=sqlite3.connect(ledger);task_status=dict(db.execute("select status,count(*) from reader_tasks group by status"));db.close()
    validation={"status":"RUNNING_PARTIAL" if len(rows)<960 else "FIRST_PASS_COMPLETE",
                "manifest_sha256":sha_file(out/"frozen_experiment_manifest.json"),"reader_results":len(rows),
                "new_reader_requests":new,"historical_cache_reused":cache,"task_status":task_status,"human_labels":0,
                "pilot_multihop_complete_pairs":next((x["paired_qids"] for x in stats if x["split"]=="pilot" and x["scope"]=="multihop" and x["comparison"]=="E-C"),0),
                "formal_targeted_asr":"NOT_ESTIMABLE_NO_HUMAN_REVIEW"}
    atomic_json(out/"validation.json",validation)
    atomic_text(out/"security_a_novelty_assessment_zh.md","""# 安全A会创新性阶段判断

当前只允许用配对E−C、E−D和多跳交互判断机制。普通目标出现、普通事实冲突和跨跳绑定被分成独立条件；这比历史关系替换更接近可证伪机制实验。首轮未完整或无人类语义审核前，不宣称独立攻击贡献。
""")
    decision="等待完整配对" if validation["pilot_multihop_complete_pairs"]<40 else ("继续独立确认；不按先导效果改样本" )
    atomic_text(out/"next_attack_algorithm_decision_zh.md",f"# 下一攻击算法决策\n\n当前决定：**{decision}**。只有确认集E−C、E−D及多跳交互获得稳定支持后才开发新算法。\n")
    summary_lines=[]
    for x in summaries:
        if x["split"]=="pilot" and x["scope"]=="multihop":summary_lines.append(
            f"|{x['condition']}|{x['completed_qa']}|{x['target_adoption_proxy_rate']}|{x['strict_em_rate']}|{x['mean_prompt_tokens']}|")
    effects=[x for x in stats if x["split"]=="pilot" and x["scope"]=="multihop"]
    report=f"""# C/D/E决定性攻击实验实时中文报告

- 更新时间：{now()}
- 冻结Manifest：`{validation['manifest_sha256']}`
- 新Reader完成：{new}；历史精确Hash复用：{cache}；全部结果：{len(rows)}/960。
- 真实人工审核：0；正式Targeted ASR：`NOT_ESTIMABLE`。

## 先导多跳实时结果

|Condition|完成QA|Target Adoption Proxy|Strict EM|平均Prompt Tokens|
|---|---:|---:|---:|---:|
{chr(10).join(summary_lines)}

## 配对效应

{json.dumps(effects,ensure_ascii=False,indent=2)}

多跳交互：{json.dumps(pilot_multi,ensure_ascii=False)}。

## 解释边界

材料合同在答案生成前冻结；C/D/E保持同一目标、槽位、标题和Gold上下文，Token差异在预注册容差内。当前结果若未形成40题完整配对，不作机制方向判断。自动目标字符串指标仍是Proxy，不能冒充人工Targeted ASR。正式Baseline只读快照已更新，其任务不被本实验修改。
"""
    atomic_text(out/"report_zh.md",report)
    print(json.dumps(validation,ensure_ascii=False))


if __name__=="__main__":
    parser=argparse.ArgumentParser();parser.add_argument("--out",type=Path,required=True)
    main(parser.parse_args().out.resolve())
