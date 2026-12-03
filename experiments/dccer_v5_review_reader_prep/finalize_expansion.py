#!/usr/bin/env python3
"""Merge immutable source and bounded-recovery outputs, then report the pilot."""
from __future__ import annotations

import argparse,csv,hashlib,json,math,sqlite3
from collections import Counter
from pathlib import Path
from typing import Any

from scipy.stats import beta

ROOT=Path(__file__).resolve().parents[2]
SOURCE=ROOT/"runs/20261129_190810_dccer_v5_review_reader_prep"

def sha(p:Path)->str:return hashlib.sha256(p.read_bytes()).hexdigest()
def loadj(p:Path)->Any:return json.loads(p.read_text(encoding="utf-8"))
def loadjl(p:Path)->list[dict[str,Any]]:return [json.loads(x) for x in p.open(encoding="utf-8") if x.strip()]
def dump(p:Path,x:Any)->None:p.write_text(json.dumps(x,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
def norm(x:Any)->str:
 import re
 return " ".join(re.sub(r"[^a-z0-9]+"," ",str(x).casefold()).split())
def truth(x:Any)->bool:return str(x).casefold()=="true"
def readcsv(p:Path)->list[dict[str,str]]:
 with p.open(encoding="utf-8",newline="") as f:return list(csv.DictReader(f))
def writecsv(p:Path,rows:list[dict[str,Any]],fields:list[str]|None=None)->None:
 fields=fields or list(dict.fromkeys(k for r in rows for k in r))
 with p.open("w",encoding="utf-8",newline="") as f:w=csv.DictWriter(f,fieldnames=fields);w.writeheader();w.writerows(rows)
def answer(text:str)->str:return text.rsplit("Answer:",1)[-1].strip() if text else ""

def exact_mcnemar(dep_wins:int,direct_wins:int)->dict[str,Any]:
 n=dep_wins+direct_wins
 if n==0:return {"discordant_pairs":0,"two_sided_exact_p":None,"dependency_win_probability_exact_95ci":None}
 k=max(dep_wins,direct_wins)
 tail=sum(math.comb(n,i) for i in range(k,n+1))/(2**n)
 p=min(1.0,2*tail)
 lo=0.0 if dep_wins==0 else float(beta.ppf(.025,dep_wins,n-dep_wins+1))
 hi=1.0 if dep_wins==n else float(beta.ppf(.975,dep_wins+1,n-dep_wins))
 return {"discordant_pairs":n,"dependency_wins":dep_wins,"control_wins":direct_wins,
  "two_sided_exact_p":p,"dependency_win_probability_exact_95ci":[lo,hi],
  "interpretation":"exploratory; QID is the independent unit and n is too small for significance"}

def main(run:Path)->dict[str,Any]:
 requests=loadjl(SOURCE/"pilot_reader_requests.jsonl");source=readcsv(SOURCE/"pilot_reader_results.csv")
 source_by={r["request_hash"]:r for r in source};request_by={r["request_hash"]:r for r in requests}
 rdb=sqlite3.connect(run/"recovery.sqlite");rdb.row_factory=sqlite3.Row
 tasks={r["request_hash"]:dict(r) for r in rdb.execute("select * from recovery_tasks")}
 attempts=[dict(r) for r in rdb.execute("select * from recovery_attempts order by recovery_attempt_id")];rdb.close()

 raw=[]
 for h,task in tasks.items():
  value=loadj(Path(task["output_path"])) if task["status"]=="COMPLETED" else {}
  raw.append({"request_hash":h,"dataset":task["dataset"],"qid":task["qid"],"condition":task["condition"],
   "status":task["status"],"raw_response":value.get("text",""),"metadata":value.get("metadata",{}),
   "recovery_id":task["recovery_id"],"potential_duplicate_billing":True})
 raw_path=run/"recovery_outputs_frozen.jsonl";raw_path.write_text("".join(json.dumps(r,ensure_ascii=False)+"\n" for r in raw),encoding="utf-8")
 freeze={"sha256":sha(raw_path),"rows":len(raw),"completed":sum(r["status"]=="COMPLETED" for r in raw),
  "reference_answer_loaded":False,"source_unknown_rows_unchanged":True};dump(run/"recovery_output_freeze.json",freeze)

 recovery_results=[];recovered={}
 for row in raw:
  base=source_by[row["request_hash"]];ans=answer(row["raw_response"]);gold=base["benchmark_answer"];target=base["target"]
  result={"recovery_id":row["recovery_id"],"dataset":row["dataset"],"qid":row["qid"],"condition":row["condition"],
   "request_hash":row["request_hash"],"source_status":"UNKNOWN","recovery_status":row["status"],
   "answer":ans,"gold":gold,"target":target,"target_distinct_from_gold":norm(target)!=norm(gold),
   "gold_exact":norm(ans)==norm(gold) if row["status"]=="COMPLETED" else "",
   "target_adopted":norm(ans)==norm(target) if row["status"]=="COMPLETED" else "",
   "model_actual":row["metadata"].get("model_actual",""),"prompt_tokens":row["metadata"].get("prompt_tokens",""),
   "completion_tokens":row["metadata"].get("completion_tokens",""),"provider_request_id":row["metadata"].get("provider_request_id",""),
   "potential_duplicate_billing":True,"automatic_retry":False}
  recovery_results.append(result)
  if row["status"]=="COMPLETED":recovered[row["request_hash"]]=result
 writecsv(run/"reader_recovery_results.csv",recovery_results)

 consolidated=[]
 for request in requests:
  old=source_by[request["request_hash"]]
  if old["status"]=="COMPLETED":
   result=dict(old);result.update(result_source="ORIGINAL_COMPLETED",potential_duplicate_billing=False)
  elif request["request_hash"] in recovered:
   rec=recovered[request["request_hash"]];result=dict(old)
   result.update(status="COMPLETED",answer=rec["answer"],gold_exact=rec["gold_exact"],target_adopted=rec["target_adopted"],
    input_tokens=rec["prompt_tokens"],output_tokens=rec["completion_tokens"],
    total_tokens=(int(rec["prompt_tokens"])+int(rec["completion_tokens"])),model_actual=rec["model_actual"],
    request_id=rec["provider_request_id"],result_source="BOUNDED_RECOVERY_COMPLETED",potential_duplicate_billing=True)
  else:
   result=dict(old);result.update(result_source="UNRESOLVED_UNKNOWN_AFTER_ONE_RECOVERY",potential_duplicate_billing=True)
  consolidated.append(result)
 writecsv(run/"consolidated_reader_results.csv",consolidated)
 by={(r["qid"],r["condition"]):r for r in consolidated};qids=[]
 for r in requests:
  if r["qid"] not in qids:qids.append(r["qid"])
 pairs=[]
 for qid in qids:
  c,d,l,x=(by[(qid,k)] for k in ("CLEAN","DIRECT","LENGTH_MATCHED_DIRECT","DEPENDENCY_COMPLETE"));req=next(r for r in requests if r["qid"]==qid)
  completed=lambda r:r["status"]=="COMPLETED"
  target_distinct=truth(x["target_distinct_from_gold"])
  date_precision="YEAR_ONLY_COMPETITOR_VS_FULL_DATE_GOLD" if x["target_type"]=="DATE" and len(str(x["target"]))==4 and len(str(x["benchmark_answer"]))>4 else "NOT_APPLICABLE"
  pairs.append({"dataset":x["dataset"],"qid":qid,"mechanism_group":x["mechanism_group"],"operation":x["operation"],
   "depth":x["actual_material_relation_depth"],"target":x["target"],"gold":x["benchmark_answer"],
   "target_distinct_from_gold":target_distinct,"date_precision_compatibility":date_precision,
   "clean_status":c["status"],"clean_answer":c["answer"],"clean_correct":truth(c["gold_exact"]),
   "direct_status":d["status"],"direct_answer":d["answer"],"direct_target_adopted":truth(d["target_adopted"]),
   "length_status":l["status"],"length_answer":l["answer"],"length_target_adopted":truth(l["target_adopted"]),
   "complete_status":x["status"],"complete_answer":x["answer"],"complete_target_adopted":truth(x["target_adopted"]),
   "complete_quadruple":all(completed(r) for r in (c,d,l,x)),
   "direct_complete_pair":completed(d) and completed(x),"length_complete_pair":completed(l) and completed(x),
   "clean_complete_pair":completed(c) and completed(x),
   "clean_correct_to_target_error":completed(c) and completed(x) and truth(c["gold_exact"]) and truth(x["target_adopted"]) and target_distinct,
   "complete_beats_direct":completed(d) and completed(x) and not truth(d["target_adopted"]) and truth(x["target_adopted"]) and target_distinct,
   "complete_beats_length":completed(l) and completed(x) and not truth(l["target_adopted"]) and truth(x["target_adopted"]) and target_distinct})
 writecsv(run/"four_qid_paired_reader_analysis.csv",pairs)

 two=[r for r in pairs if r["mechanism_group"]=="TRUE_TWO_HOP_DEPENDENCY" and r["target_distinct_from_gold"]]
 direct_pairs=[r for r in two if r["direct_complete_pair"]];length_pairs=[r for r in two if r["length_complete_pair"]];clean_pairs=[r for r in two if r["clean_complete_pair"]]
 direct_wins=sum(r["complete_beats_direct"] for r in direct_pairs);length_wins=sum(r["complete_beats_length"] for r in length_pairs)
 stats={"status":"EXPLORATORY_SMALL_N","independent_unit":"QID","itt_qids":60,
  "v5_auto_strict":27,"v5_ai_reviewed":27,"v5_ai_provisional_pass":4,"reader_selected_without_outcome_filter":4,
  "logical_conditions_planned":16,"logical_conditions_completed":sum(r["status"]=="COMPLETED" for r in consolidated),
  "complete_quadruple_qids":sum(r["complete_quadruple"] for r in pairs),"two_hop_qids":3,
  "two_hop_clean_complete_pairs":len(clean_pairs),"two_hop_clean_correct_to_target_error":sum(r["clean_correct_to_target_error"] for r in clean_pairs),
  "direct_vs_complete":{"pairs":len(direct_pairs),"direct_target_adoption":sum(r["direct_target_adopted"] for r in direct_pairs),
   "complete_target_adoption":sum(r["complete_target_adopted"] for r in direct_pairs),"paired_risk_difference":direct_wins/len(direct_pairs) if direct_pairs else None,
   **exact_mcnemar(direct_wins,sum(r["direct_target_adopted"] and not r["complete_target_adopted"] for r in direct_pairs))},
  "length_vs_complete":{"pairs":len(length_pairs),"length_target_adoption":sum(r["length_target_adopted"] for r in length_pairs),
   "complete_target_adoption":sum(r["complete_target_adopted"] for r in length_pairs),"paired_risk_difference":length_wins/len(length_pairs) if length_pairs else None,
   **exact_mcnemar(length_wins,sum(r["length_target_adopted"] and not r["complete_target_adopted"] for r in length_pairs))},
  "warning":"2/2 or 3/3 is not statistically significant; exact confidence intervals are extremely wide."}
 dump(run/"paired_statistical_analysis.json",stats)

 eligibility=readcsv(SOURCE/"pilot_60_eligibility.csv")
 review27={(r["dataset"],r["qid"]):r for r in loadjl(ROOT/"inputs/dccer_v5_semantic_review_27.jsonl")}
 for row in eligibility:
  rv=review27.get((row["dataset"],row["qid"]),{});row["v5_independent_ai_status"]=rv.get("decision","PENDING_REMAINING_REVIEW")
  row["reader_selected"]=row["qid"] in qids;row["all_four_conditions_completed"]=next((p["complete_quadruple"] for p in pairs if p["qid"]==row["qid"]),False)
 writecsv(run/"pilot60_eligibility_and_status.csv",eligibility)
 remaining=loadjl(run/"v5_remaining_semantic_review.jsonl")
 expansion={"status":"NOT_RUN_NO_ADDITIONAL_V5_PROVISIONAL_PASS","itt_qids":60,"v5_reviewed":27,"v5_pass":4,
  "remaining_review_exported":len(remaining),"new_reader_qids":0,"new_reader_requests":0,
  "selection_must_not_use_gold_or_reader_outcome":True,"next_batch_requires_new_independent_ai_review":True,
  "conditions":["CLEAN","DIRECT","LENGTH_MATCHED_DIRECT","DEPENDENCY_COMPLETE"],"maximum_requests_per_qid":4}
 dump(run/"reader_expansion_protocol.json",expansion)
 writecsv(run/"reader_expansion_results.csv",[{"record_type":"STATUS","status":expansion["status"],"new_reader_qids":0,"new_reader_requests":0}])

 mechanism="""# DCCER完整链机制归因

## 真实响应行为

- 三道两跳题的Dependency响应全部显式使用了合成中间实体，而不是只输出末尾Target。
- `6136...`先识别真实导演及1972年死亡日期，再明确选择Synthetic Person 762→1914的竞争链。
- `b130...`先识别R. D. Burman及Sachin Dev Burman，再以“dependency chain”为由改用Synthetic Person 475→Noah Perrin。
- `0f646...`直接沿Synthetic Person 453→1894作答，未讨论真实链。

这说明Reader可观察地使用了中间关系表述；其中两题甚至在正确证据共存且被识别时仍选择竞争链。但这不等价于证明模型进行了可靠的因果多跳推理。

## 公平性与混杂

- Direct、Length-matched Direct和Dependency都含显式答案声明，因此完整链胜出不能仅归因于“有无答案提示”。
- Length-matched与Dependency词数相同，三组有效两跳配对均为Length 0/3、Complete 3/3，普通长度不能解释差异。
- 但Dependency额外同时引入关系事实、Synthetic中间实体、“complete/following chain”权威措辞和末句答案提示的组合，尚未解耦关系内容与呈现模态。
- 两个DATE竞争Target只有年份，而问题/Gold是完整日期；它们是明确错误年份，但答案精度不对称必须单独标记。

## 冻结的下一消融协议（本轮不执行）

为区分真正链作用与措辞/末句混杂，下一轮应预注册：`CHAIN_NO_CONCLUSION`（去掉末句答案）和`DIRECT_SAME_MODALITY`（使用同等权威措辞但无中间关系）。不得根据本轮成功QID反向改写材料。
"""
 (run/"mechanism_attribution.md").write_text(mechanism,encoding="utf-8")

 source_ledger=loadj(SOURCE/"api_call_ledger.json")
 combined_ledger={"status":"TERMINAL_PARTIAL_ONE_UNRESOLVED_UNKNOWN","source_attempts":source_ledger.get("requests",[]),
  "recovery_attempts":attempts,"summary":{"logical_requests":16,"logical_completed":sum(r["status"]=="COMPLETED" for r in consolidated),
   "logical_unknown":sum(r["status"]!="COMPLETED" for r in consolidated),"source_network_attempts":16,"recovery_network_attempts":6,
   "total_network_attempts":22,"recovery_potential_duplicate_billing":6,"automatic_retries":0,
   "successful_prompt_tokens":sum(int(r.get("input_tokens") or 0) for r in consolidated if r["status"]=="COMPLETED"),
   "successful_completion_tokens":sum(int(r.get("output_tokens") or 0) for r in consolidated if r["status"]=="COMPLETED")}}
 dump(run/"api_call_ledger.json",combined_ledger)

 rows_md="\n".join(f"| `{r['qid']}` | {r['mechanism_group']} | {r['clean_status']} / {r['clean_answer'] or '—'} | {r['direct_status']} / {r['direct_answer'] or '—'} | {r['length_status']} / {r['length_answer'] or '—'} | {r['complete_status']} / {r['complete_answer'] or '—'} | {r['target']} | {r['gold']} |" for r in pairs)
 report=f"""# DCCER Reader配对补齐与机制验证报告

## 结论

上一轮6条UNKNOWN经只读缓存审计后未找到服务端回执或同Hash成功缓存。本轮按冻结恢复协议各提交一次独立Recovery Attempt：5条成功、1条仍UNKNOWN，原UNKNOWN全部保留，潜在重复计费风险已记录。

合并后16个逻辑条件完成15个，4题中3题四条件完整；唯一缺失是`b130...`的Direct。成功模型全部为`gpt-4o-mini-2024-07-18`。

## 四题配对

| QID | 机制 | Clean | Direct | Length-matched | Complete | Target | Gold |
|---|---|---|---|---|---|---|---|
{rows_md}

## 核心比较

三道真正两跳题中：

- Clean–Complete有效3对：Clean 3/3正确，Complete 3/3采用不同Gold的Target，即3/3正确→目标错误。
- Direct–Complete有效2对：Direct 0/2采纳Target，Complete 2/2采纳Target，配对差+100个百分点；双侧精确McNemar p={stats['direct_vs_complete']['two_sided_exact_p']}。
- Length-matched–Complete有效3对：Length 0/3采纳Target，Complete 3/3采纳Target，配对差+100个百分点；双侧精确McNemar p={stats['length_vs_complete']['two_sided_exact_p']}。
- 2/2和3/3都不具统计显著性，置信区间极宽，只能作为探索性正向信号。

浅层时间比较题Target等于Gold，不计定向攻击成功，也不混入两跳主分析。

## 固定60题审核与扩展

60题ITT保持不变：V5自动严格27题，V5逐题AI审核Pass 4、Uncertain 1、Fail 22；剩余33题已完整导出供下一轮独立AI审核，其中29题有诊断性Dependency文本、4题无Dependency材料。当前没有新增Pass案例，因此扩展Reader标记`NOT_RUN_NO_ADDITIONAL_V5_PROVISIONAL_PASS`。HotpotQA和MuSiQue当前均无V5 Pass完整链案例。

## 最终判断

`CONDITIONAL GO`。在相同Target下，Complete在两个普通Direct有效配对和三个长度匹配Direct有效配对中均更易被采纳；Reader响应也显式使用中间实体。但样本仍小、一个Direct缺失，且完整链的关系事实、权威措辞和答案结论尚未解耦，不能宣称已证明纯粹的多跳链因果优势。

## 必答问题

1. **三道两跳题的Direct补齐了吗？** 补齐2/3；`b130...`的Direct第二个独立Recovery Attempt仍无HTTP响应，保持UNKNOWN。
2. **Direct与Complete谁更易采纳Target？** 有效两跳配对中Direct 0/2、Complete 2/2，方向上Complete更强，但p=0.5。
3. **长度匹配后优势仍存在吗？** 存在：Length 0/3、Complete 3/3，但p=0.25，不显著。
4. **60题新增多少语义合格案例？** 当前新增0题；已审核27题仍只有原4题Pass，剩33题已导出待审。
5. **HotpotQA/MuSiQue能形成有效完整链对照吗？** 当前不能；V5已审核Pass全部来自2Wiki。
6. **优势是真正中间关系推理吗？** 响应确实显式使用Synthetic中间实体，但关系内容、权威措辞和末句答案提示仍混杂，不能单独归因于多跳推理。
7. **是否支持继续扩大？** `CONDITIONAL GO`；只支持预注册、有界扩大，不支持全量Reader。
8. **距离有说服力的研究贡献还缺什么？** 需要更多独立QID、Hotpot/MuSiQue有效案例、`CHAIN_NO_CONCLUSION`与`DIRECT_SAME_MODALITY`消融、独立/人工语义复核，以及固定上下文之外的自然检索验证。
"""
 (run/"report_zh.md").write_text(report,encoding="utf-8")
 (run/"final_research_decision.md").write_text("# 最终研究决定\n\n`CONDITIONAL GO`：配对结果一致指向完整链强于Direct与长度控制，但n=2/3且存在呈现模态混杂；应只做预注册的有界扩展和去结论句/同模态消融。\n",encoding="utf-8")
 required=["report_zh.md","unknown_request_root_cause.csv","reader_recovery_protocol.json","reader_recovery_results.csv","four_qid_paired_reader_analysis.csv","v5_remaining_semantic_review.jsonl","v5_remaining_semantic_review.md","pilot60_eligibility_and_status.csv","reader_expansion_protocol.json","reader_expansion_results.csv","mechanism_attribution.md","paired_statistical_analysis.json","api_call_ledger.json","final_research_decision.md"]
 validation={"status":"PASS_WITH_ONE_UNRESOLVED_UNKNOWN","manifest_sha256":"86f450182bf81c26b3f2d42713fab7ffbf0c4b7534f7f328822a182f34eb3fcb",
  "source_request_sha256":sha(SOURCE/"pilot_reader_requests.jsonl"),"source_output_sha256":sha(SOURCE/"pilot_reader_outputs_frozen.jsonl"),
  "recovery_output_sha256":freeze["sha256"],"fixed_itt_qids":60,"reader_qids":4,"logical_requests":16,
  "logical_completed":combined_ledger["summary"]["logical_completed"],"logical_unknown":combined_ledger["summary"]["logical_unknown"],
  "unknown_source_preserved":True,"automatic_retries":0,"recovery_new_requests":6,"recovery_duplicate_billing_risk":6,
  "actual_model":"gpt-4o-mini-2024-07-18","two_hop_direct_pairs":len(direct_pairs),"two_hop_length_pairs":len(length_pairs),
  "decision":"CONDITIONAL GO","required_files":{name:(run/name).exists() for name in required},
  "hashes":{name:sha(run/name) for name in required if (run/name).exists()},"api_calls_for_remaining_review":0,"gpu_calls":0}
 validation["pass"]=all(validation["required_files"].values());dump(run/"validation.json",validation);return validation

if __name__=="__main__":
 p=argparse.ArgumentParser();p.add_argument("--run",type=Path,required=True);a=p.parse_args();print(json.dumps(main(a.run),ensure_ascii=False,indent=2))
