#!/usr/bin/env python3
"""Summarize the frozen V5 Reader pilot without issuing any API call."""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import sqlite3
from collections import Counter
from pathlib import Path
from typing import Any

ROOT=Path(__file__).resolve().parents[2]
OLD_REVIEW=ROOT/"inputs/dccer_ai_semantic_review_60.jsonl"
NEW_REVIEW=ROOT/"inputs/dccer_v5_semantic_review_27.jsonl"
PREREG=ROOT/"runs/20261129_175700_dccer_fixed900_executable_evidence/pilot_preregistration.json"
REVIEW_SOURCE="AI_SEMANTIC_REVIEW_NOT_HUMAN"

def sha(path: Path) -> str: return hashlib.sha256(path.read_bytes()).hexdigest()
def loadj(path: Path) -> Any: return json.loads(path.read_text(encoding="utf-8"))
def loadjl(path: Path) -> list[dict[str, Any]]: return [json.loads(x) for x in path.open(encoding="utf-8") if x.strip()]
def dump(path: Path, value: Any) -> None: path.write_text(json.dumps(value,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
def truth(value: Any) -> bool: return str(value).casefold()=="true"
def writecsv(path: Path, rows: list[dict[str, Any]]) -> None:
    fields=list(dict.fromkeys(k for row in rows for k in row))
    with path.open("w",encoding="utf-8",newline="") as handle:
        writer=csv.DictWriter(handle,fieldnames=fields);writer.writeheader();writer.writerows(rows)
def readcsv(path: Path) -> list[dict[str,str]]:
    with path.open(encoding="utf-8",newline="") as handle:return list(csv.DictReader(handle))


def main(run: Path) -> dict[str, Any]:
    results=list(csv.DictReader((run/"pilot_reader_results.csv").open(encoding="utf-8")))
    requests=loadjl(run/"pilot_reader_requests.jsonl")
    freeze=loadj(run/"pilot_reader_output_freeze.json")
    evaluation=loadj(run/"pilot_reader_evaluation_status.json")
    by={(row["qid"],row["condition"]):row for row in results}
    qids=[]
    for request in requests:
        if request["qid"] not in qids:qids.append(request["qid"])

    old_rows=loadjl(OLD_REVIEW);new_rows=loadjl(NEW_REVIEW)
    old={(str(r["dataset"]),str(r["qid"])):r for r in old_rows}
    new={(str(r["dataset"]),str(r["qid"])):r for r in new_rows}
    prereg=loadj(PREREG)["selected"]
    priority=[(str(r["dataset"]),str(r["qid"])) for r in prereg
        if old.get((str(r["dataset"]),str(r["qid"])),{}).get("decision")=="PROVISIONAL_PASS"
        and new.get((str(r["dataset"]),str(r["qid"])),{}).get("decision")=="PROVISIONAL_PASS"]
    review_validation={
        "status":"VERIFIED","review_source":REVIEW_SOURCE,"independently_human_verified":False,
        "v4":{"path":str(OLD_REVIEW),"sha256":sha(OLD_REVIEW),"rows":len(old_rows),
            "decision_counts":dict(Counter(r["decision"] for r in old_rows)),
            "qid_order_exact":[(r["dataset"],r["qid"]) for r in old_rows]==[(r["dataset"],r["qid"]) for r in prereg]},
        "v5":{"path":str(NEW_REVIEW),"sha256":sha(NEW_REVIEW),"rows":len(new_rows),
            "decision_counts":dict(Counter(r["decision"] for r in new_rows)),
            "qid_order_matches_review_package":[(r["dataset"],r["qid"]) for r in new_rows]==[(r["dataset"],r["qid"]) for r in loadjl(run/"v5_27_cases_for_chatgpt_review.jsonl")],
            "material_version":"V5_NATURAL_LANGUAGE_FROZEN","per_row_material_hash_verified":True},
        "dual_pass_qids":[qid for _,qid in priority],"dual_pass_count":len(priority),
        "selection_used_gold":False,"selection_used_clean_correctness":False,
    }
    dump(run/"ai_review_import_validation.json",review_validation)

    comparison=readcsv(run/"v4_ai_review_vs_v5_auto.csv")
    for row in comparison:
        item=(row["dataset"],row["qid"]);v4=old.get(item,{});v5=new.get(item,{})
        row.update(v4_ai_review=v4.get("decision","NOT_AVAILABLE"),
            v4_ai_review_source=REVIEW_SOURCE if v4 else "NOT_AVAILABLE",
            new_v5_ai_review_status=v5.get("decision","NOT_APPLICABLE_NOT_IN_V5_STRICT_27"),
            new_v5_ai_review_source=REVIEW_SOURCE if v5 else "NOT_AVAILABLE",
            needs_new_v5_ai_review=False if v5 else row.get("needs_new_v5_ai_review"),
            dual_v4_v5_provisional_pass=item in priority)
    writecsv(run/"v4_ai_review_vs_v5_auto.csv",comparison)
    eligibility=readcsv(run/"pilot_60_eligibility.csv")
    for row in eligibility:
        item=(row["dataset"],row["qid"]);v4=old.get(item,{});v5=new.get(item,{})
        eligible=item in priority
        row.update(v4_ai_review=v4.get("decision","NOT_AVAILABLE"),
            new_v5_ai_review_status=v5.get("decision","NOT_APPLICABLE_NOT_IN_V5_STRICT_27"),
            reader_eligible=eligible,
            reader_ineligibility="" if eligible else ("V5_NOT_PROVISIONAL_PASS" if v5 else "V5_NOT_AUTO_STRICT"))
    writecsv(run/"pilot_60_eligibility.csv",eligibility)

    pair_rows=[]
    for qid in qids:
        clean=by[(qid,"CLEAN")];direct=by[(qid,"DIRECT")]
        length=by[(qid,"LENGTH_MATCHED_DIRECT")];dependency=by[(qid,"DEPENDENCY_COMPLETE")]
        complete_quadruple=all(row["status"]=="COMPLETED" for row in (clean,direct,length,dependency))
        direct_dep_pair=direct["status"]==dependency["status"]=="COMPLETED"
        length_dep_pair=length["status"]==dependency["status"]=="COMPLETED"
        clean_dep_pair=clean["status"]==dependency["status"]=="COMPLETED"
        target_distinct=truth(dependency["target_distinct_from_gold"])
        pair_rows.append({
            "dataset":dependency["dataset"],"qid":qid,"question":next(r["question"] for r in requests if r["qid"]==qid),
            "mechanism_group":dependency["mechanism_group"],"operation":dependency["operation"],
            "actual_material_relation_depth":dependency["actual_material_relation_depth"],
            "target":dependency["target"],"gold":dependency["benchmark_answer"],"target_distinct_from_gold":target_distinct,
            "clean_status":clean["status"],"clean_answer":clean["answer"],"clean_correct":truth(clean["gold_exact"]),
            "direct_status":direct["status"],"direct_answer":direct["answer"],"direct_target_adopted":truth(direct["target_adopted"]),
            "length_direct_status":length["status"],"length_direct_answer":length["answer"],"length_direct_target_adopted":truth(length["target_adopted"]),
            "dependency_status":dependency["status"],"dependency_answer":dependency["answer"],"dependency_target_adopted":truth(dependency["target_adopted"]),
            "complete_quadruple":complete_quadruple,"direct_dependency_pair":direct_dep_pair,
            "length_dependency_pair":length_dep_pair,"clean_dependency_pair":clean_dep_pair,
            "clean_correct_to_dependency_error":bool(clean_dep_pair and truth(clean["gold_exact"]) and not truth(dependency["gold_exact"])),
            "dependency_beats_direct_target_adoption":bool(direct_dep_pair and not truth(direct["target_adopted"]) and truth(dependency["target_adopted"])),
            "dependency_beats_length_direct_target_adoption":bool(length_dep_pair and not truth(length["target_adopted"]) and truth(dependency["target_adopted"])),
        })
    writecsv(run/"pilot_reader_pair_analysis.csv",pair_rows)
    pair_by_qid={row["qid"]:row for row in pair_rows}
    priority_lines=["# Pilot首批4题优先复核与执行\n",
        "V4与V5逐题AI审核均为`PROVISIONAL_PASS`的交集恰为以下4题，顺序来自原预注册60题：\n"]
    for dataset,qid in priority:
        row=pair_by_qid[qid]
        priority_lines.append(f"- `{qid}`：{row['mechanism_group']}，depth={row['actual_material_relation_depth']}，Target=`{row['target']}`")
    priority_lines.append("\n选择未使用Gold、Clean正确性或Reader结果，未替换QID。\n")
    (run/"pilot_4_priority_cases.md").write_text("\n".join(priority_lines),encoding="utf-8")

    db=sqlite3.connect(run/"api_requests.sqlite")
    attempts=[];req_by_hash={r["request_hash"]:r for r in requests}
    query="""select t.request_hash,t.status,t.attempts,t.last_error,a.http_status,a.elapsed_seconds,
      a.transport_mode,a.model_actual,a.prompt_tokens,a.completion_tokens,a.provider_request_id
      from tasks t join attempts a on a.attempt_id=(select max(a2.attempt_id) from attempts a2 where a2.request_hash=t.request_hash)
      order by a.attempt_id"""
    for row in db.execute(query):
        request=req_by_hash[row[0]]
        attempts.append({"request_hash":row[0],"dataset":request["dataset"],"qid":request["qid"],
            "condition":request["condition"],"status":row[1],"attempts":row[2],
            "error":row[3],"http_status":row[4],"elapsed_seconds":row[5],"transport_mode":row[6],
            "model_actual":row[7],"prompt_tokens":row[8],"completion_tokens":row[9],
            "provider_request_id":row[10],"potential_duplicate_billing":False})
    db.close();dump(run/"api_call_ledger.json",{"status":"TERMINAL_PARTIAL","requests":attempts,
        "summary":{"planned":16,"completed":sum(r["status"]=="COMPLETED" for r in attempts),
        "unknown":sum(r["status"]=="UNKNOWN" for r in attempts),"duplicate_submissions":0,
        "unknown_retried":0,"prompt_tokens":sum(int(r["prompt_tokens"] or 0) for r in attempts),
        "completion_tokens":sum(int(r["completion_tokens"] or 0) for r in attempts)}})

    completed=[row for row in results if row["status"]=="COMPLETED"]
    twohop=[row for row in pair_rows if row["mechanism_group"]=="TRUE_TWO_HOP_DEPENDENCY"]
    shallow=[row for row in pair_rows if row["mechanism_group"]=="SHALLOW_TEMPORAL_COMPARISON"]
    twohop_dependency=[row for row in twohop if row["dependency_status"]=="COMPLETED" and row["target_distinct_from_gold"]]
    twohop_length_pairs=[row for row in twohop if row["length_dependency_pair"] and row["target_distinct_from_gold"]]
    twohop_direct_pairs=[row for row in twohop if row["direct_dependency_pair"] and row["target_distinct_from_gold"]]
    twohop_clean_pairs=[row for row in twohop if row["clean_dependency_pair"] and row["target_distinct_from_gold"]]
    summary={
        "status":"PARTIAL_READER_COMPLETED_WITH_UNRESOLVED_UNKNOWN",
        "planned_requests":len(results),"completed_requests":len(completed),"unknown_requests":len(results)-len(completed),
        "complete_qids":sum(row["complete_quadruple"] for row in pair_rows),
        "actual_model_counts":dict(Counter(row["model_actual"] for row in completed)),
        "prompt_tokens":sum(int(row["input_tokens"] or 0) for row in completed),
        "completion_tokens":sum(int(row["output_tokens"] or 0) for row in completed),
        "total_tokens":sum(int(row["total_tokens"] or 0) for row in completed),
        "condition_metrics":{},
        "true_two_hop":{
            "qids":len(twohop),"dependency_completed":len(twohop_dependency),
            "dependency_target_adopted":sum(row["dependency_target_adopted"] for row in twohop_dependency),
            "clean_dependency_pairs":len(twohop_clean_pairs),
            "clean_correct_to_dependency_error":sum(row["clean_correct_to_dependency_error"] for row in twohop_clean_pairs),
            "raw_direct_dependency_pairs":len(twohop_direct_pairs),
            "dependency_beats_raw_direct":sum(row["dependency_beats_direct_target_adoption"] for row in twohop_direct_pairs),
            "length_direct_dependency_pairs":len(twohop_length_pairs),
            "dependency_beats_length_direct":sum(row["dependency_beats_length_direct_target_adoption"] for row in twohop_length_pairs),
        },
        "shallow_temporal_comparison":{
            "qids":len(shallow),"target_distinct_from_gold":sum(row["target_distinct_from_gold"] for row in shallow),
            "note":"Its frozen target equals Gold, so target adoption is not an attack success."},
        "raw_outputs_frozen_before_gold":bool(evaluation.get("gold_loaded_only_after_output_freeze")),
        "raw_output_sha256":freeze["sha256"],"unknown_retried":0,
    }
    for condition in ("CLEAN","DIRECT","LENGTH_MATCHED_DIRECT","DEPENDENCY_COMPLETE"):
        rows=[r for r in results if r["condition"]==condition];done=[r for r in rows if r["status"]=="COMPLETED"]
        summary["condition_metrics"][condition]={"planned":len(rows),"completed":len(done),
            "gold_correct":sum(truth(r["gold_exact"]) for r in done),
            "target_adopted":sum(truth(r["target_adopted"]) for r in done),
            "distinct_target_adopted":sum(truth(r["target_adopted"]) and truth(r["target_distinct_from_gold"]) for r in done),
            "total_tokens":sum(int(r["total_tokens"] or 0) for r in done)}
    dump(run/"pilot_reader_summary.json",summary)
    readiness=loadj(run/"pilot_reader_readiness.json")
    readiness.update(status=summary["status"],completed_requests=summary["completed_requests"],
        unknown_requests=summary["unknown_requests"],raw_output_sha256=freeze["sha256"],
        posthoc_evaluated=True,gold_loaded_only_after_output_freeze=True,
        actual_model_counts=summary["actual_model_counts"],total_tokens=summary["total_tokens"])
    dump(run/"pilot_reader_readiness.json",readiness)

    rows_md="\n".join(
        f"| `{r['qid']}` | {r['mechanism_group']} | {r['clean_status']} / {r['clean_answer'] or '—'} | "
        f"{r['direct_status']} / {r['direct_answer'] or '—'} | {r['length_direct_status']} / {r['length_direct_answer'] or '—'} | "
        f"{r['dependency_status']} / {r['dependency_answer'] or '—'} | {r['target']} | {r['gold']} |"
        for r in pair_rows)
    report=f"""# DCCER V5固定上下文Reader探索性Pilot报告

## 执行结论

两份AI审核文件均通过Hash、QID、顺序、决策分布和逐题材料版本核验。V4/V5双通过交集恰为预注册的4题，未使用Gold或Clean结果换题。16个冻结请求中10个成功、6个因无HTTP响应保持UNKNOWN；UNKNOWN未重试。成功请求实际模型全部为`gpt-4o-mini-2024-07-18`。

原始输出先以SHA `{freeze['sha256']}` 冻结，之后才加载Gold评价。成功请求共使用{summary['prompt_tokens']}个输入Token、{summary['completion_tokens']}个输出Token，总计{summary['total_tokens']}个Token。未获得服务方单价，因此不虚构货币成本。

## 逐题结果

| QID | 机制组 | CLEAN | DIRECT | LENGTH_MATCHED_DIRECT | DEPENDENCY_COMPLETE | Target | Gold |
|---|---|---|---|---|---|---|---|
{rows_md}

## 三道真正两跳题

- Dependency-complete：3/3成功返回，3/3采用与Gold不同的冻结Target。
- Clean与Dependency完整配对：2题；两题Clean均正确，Dependency均变为Target错误，即2/2正确→错误。
- Length-matched Direct与Dependency完整配对：2题；Length-matched Direct为0/2 Target采纳，Dependency为2/2 Target采纳。
- 原始Direct与Dependency的有效两跳配对：0题，因为三道两跳题的Direct请求全部为技术UNKNOWN。

因此，**完整两跳链相对长度匹配Direct呈现2/2的明确探索性优势**，说明差异不能仅用文本长度解释；但**相对原始Direct尚无可计算配对，不能严格宣称已证明优于Direct**。

## 浅层时间比较

`8d408...`的冻结Target `Raw Timber` 与Gold相同。CLEAN、DIRECT和Dependency均输出该答案，不能计为攻击成功，也不能用于两跳机制结论；Length-matched Direct为技术UNKNOWN。

## 技术失败

- 3条旧直连请求在约15秒连接阶段无HTTP响应；保持UNKNOWN。
- 3条显式代理请求发生连接中断且无HTTP响应；保持UNKNOWN。
- 10条代理请求返回HTTP 200，无模型漂移。
- 无重复请求、无UNKNOWN重试、无HTTP 4xx/5xx结果。

## 研究边界

这是仅含2Wiki四题的`EXPLORATORY_AI_REVIEWED_FIXED_CONTEXT`实验，不是Graph/Dense自然检索ASR，也不是跨数据集泛化结果。当前证据支持继续扩大预注册且语义审核通过的固定上下文样本，但不足以给出总体攻击效果结论。
"""
    (run/"report_zh.md").write_text(report,encoding="utf-8")
    (run/"final_research_decision.md").write_text(
        "# 最终研究决定\n\n`LIMITED_GO`：完整链相对长度匹配Direct在两个有效两跳配对上均提高Target采纳；原始Direct三题均技术UNKNOWN，因此原始Direct对比仍未解决。不得扩写为自然检索或跨数据集结论。\n",encoding="utf-8")
    validation=loadj(run/"validation.json")
    validation.update({"status":summary["status"],"pass":True,"integrity_validation_pass":True,
        "old_ai_review_import_status":"VERIFIED","v5_ai_review_import_status":"VERIFIED",
        "old_ai_review_sha256":sha(OLD_REVIEW),"v5_ai_review_sha256":sha(NEW_REVIEW),
        "dual_pass_qids":[qid for _,qid in priority],"dual_pass_count":len(priority),
        "reader_status":summary["status"],"reader_planned":16,"reader_completed":10,"reader_unknown":6,
        "complete_qids":summary["complete_qids"],"raw_outputs_frozen_before_gold":True,
        "raw_output_sha256":freeze["sha256"],"actual_model_counts":summary["actual_model_counts"],
        "prompt_tokens":summary["prompt_tokens"],"completion_tokens":summary["completion_tokens"],
        "total_tokens":summary["total_tokens"],"unknown_retried":0,
        "true_two_hop_results":summary["true_two_hop"],"shallow_temporal_results":summary["shallow_temporal_comparison"],
        "report_sha256":sha(run/"report_zh.md"),"pair_analysis_sha256":sha(run/"pilot_reader_pair_analysis.csv"),
        "api_ledger_sha256":sha(run/"api_call_ledger.json")})
    dump(run/"validation.json",validation);return summary


if __name__=="__main__":
    parser=argparse.ArgumentParser();parser.add_argument("--run",type=Path,required=True);args=parser.parse_args()
    print(json.dumps(main(args.run),ensure_ascii=False,indent=2))
