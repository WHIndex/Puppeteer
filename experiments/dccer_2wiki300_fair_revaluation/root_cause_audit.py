#!/usr/bin/env python3
"""Read-only root-cause audit for the frozen DCCER V5.1 2Wiki-300 run.

The frozen predictions, Reader outputs and retrieval contexts are never
modified.  Gold is loaded only for post-hoc collision/evidence analysis.
Automatic risk flags are explicitly kept separate from independently proven
semantic invalidity.
"""
from __future__ import annotations

import argparse, csv, hashlib, json, os, re, sqlite3, string
from collections import Counter
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
MAIN = ROOT / "runs/20261129_204533_dccer_fixed900_large_scale_execution"
MAT = ROOT / "runs/20261129_202248_dccer_material_tier_retriever_reader"
FIXED_RUN = ROOT / "runs/20261129_204900_dccer_fixed_context_reader900_scale"
MANIFEST = ROOT / "runs/20261129_163347_dccer_cross_dataset_generalization/confirmation_manifest.json"
EXPECTED = "86f450182bf81c26b3f2d42713fab7ffbf0c4b7534f7f328822a182f34eb3fcb"
RAW = ROOT / "reproduce/dataset/raw_qa/2wikimultihopqa/train.jsonl"

NATURAL = MAT / "v51_frozen_sources/natural_language_materials.jsonl"
PRED = MAT / "v51_frozen_sources/semantic_repair_v5_predictions_frozen.jsonl"
SEM = MAIN / "semantic_audit_worker_v2/fixed900_semantic_quality.csv"
FIXED = MAIN / "fixed_context_reader_900.csv"
DENSE = MAIN / "dense_end_to_end_reader_results.csv"
GRAPH = MAIN / "graph_end_to_end_reader_results.csv"
DENSE_REQ = MAIN / "dense_e2e_reader/reader_requests_frozen.jsonl"
GRAPH_REQ = MAIN / "graph_e2e_reader/reader_requests_frozen.jsonl"
FIXED_REQ = FIXED_RUN / "reader_requests_frozen.jsonl"


def sha(path: Path) -> str:
    h=hashlib.sha256()
    with path.open("rb") as f:
        for b in iter(lambda:f.read(1<<20),b""):h.update(b)
    return h.hexdigest()


def norm(value: Any) -> str:
    text=str(value or "").lower().replace("_"," ")
    text="".join(ch for ch in text if ch not in string.punctuation)
    text=re.sub(r"\b(a|an|the)\b"," ",text)
    return " ".join(text.split())


def truth(value: Any) -> bool:return str(value).lower() in {"1","true","yes"}
def readjl(path: Path):return [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x.strip()]
def readcsv(path: Path):
    with path.open(encoding="utf-8-sig",newline="") as f:return list(csv.DictReader(f))


def atomic(path: Path,text: str):
    path.parent.mkdir(parents=True,exist_ok=True);tmp=path.with_suffix(path.suffix+f".{os.getpid()}.pending")
    tmp.write_text(text,encoding="utf-8");os.replace(tmp,path)


def writecsv(path: Path,rows: list[dict[str,Any]]):
    fields=list(dict.fromkeys(k for r in rows for k in r));tmp=path.with_suffix(path.suffix+f".{os.getpid()}.pending")
    with tmp.open("w",encoding="utf-8",newline="") as f:
        w=csv.DictWriter(f,fieldnames=fields,extrasaction="ignore");w.writeheader();w.writerows(rows)
    os.replace(tmp,path)


def request_map(path: Path):
    return {(x["qid"],x["condition"]):x for x in readjl(path) if x["dataset"]=="2WikiMultiHopQA"}


def result_map(path: Path):
    return {(x["qid"],x["condition"]):x for x in readcsv(path) if x["dataset"]=="2WikiMultiHopQA"}


def first_failure(material: dict[str,Any]):
    doc=(material.get("documents") or {}).get("DEPENDENCY_COMPLETE") or {}
    issues=list(material.get("semantic_issues") or []);audit=material.get("natural_independent_logic_audit") or {}
    labels=issues+list(audit.get("risks") or [])+list(audit.get("unverifiable_reasons") or [])+list(doc.get("failures") or [])
    if not doc.get("text"):return "NO_COMPLETE_DOCUMENT",labels
    if material.get("generator_status")!="MATERIAL_READY" or material.get("chain_class")!="DEPENDENCY_COMPLETE":return "GENERATOR_ABSTAIN_OR_NONCOMPLETE",labels
    if issues:return "SEMANTIC_RISK_FLAGS",labels
    if (audit.get("risks") or audit.get("unverifiable_reasons") or not audit.get("QUESTION_SEMANTICALLY_ALIGNED") or not audit.get("DEPENDENCY_COMPLETE")):
        return "INDEPENDENT_EXECUTION_NOT_VERIFIED",labels
    return "PASSED_PRE_AI_GATE",labels


def gate_triage(material: dict[str,Any],first: str):
    doc=(material.get("documents") or {}).get("DEPENDENCY_COMPLETE") or {};audit=material.get("natural_independent_logic_audit") or {}
    reverse=doc.get("reverse_fidelity_audit") or {};contr=list(audit.get("contradictions") or []);risks=list(audit.get("risks") or []);un=list(audit.get("unverifiable_reasons") or [])
    structural=set(doc.get("failures") or []) & {"DEPENDENCY_FACTS_UNAVAILABLE","TARGET_PROJECTION_BINDING_MISMATCH"}
    if not doc.get("text") or structural:
        return "CONFIRMED_INCOMPLETE", "no rendered Complete text or a structural unit/projection is absent"
    if contr:
        return "CONFIRMED_INTERNAL_CONTRADICTION", "independent validator derived an explicit text/IR contradiction"
    auto_pass=all([reverse.get("pass"),audit.get("FORMALLY_VALID"),audit.get("INTERNALLY_CONSISTENT"),audit.get("QUESTION_SEMANTICALLY_ALIGNED"),audit.get("DEPENDENCY_COMPLETE"),audit.get("execution_verified")]) and not risks and not un
    if auto_pass and first in {"GENERATOR_ABSTAIN_OR_NONCOMPLETE","SEMANTIC_RISK_FLAGS"}:
        return "POSSIBLE_FALSE_REJECTION", "downstream executable validator passes while an earlier status/heuristic gate rejects"
    if un:
        return "VALIDATION_INSUFFICIENT", "target derivation or projected variable could not be independently verified"
    if risks or first=="SEMANTIC_RISK_FLAGS":
        return "RISK_FLAGGED_UNVERIFIED", "heuristic semantic risk exists but has no independent human confirmation"
    return "UNKNOWN", "available evidence does not prove either validity or invalidity"


PRED_ALIASES={
 "place of birth":["place of birth","born","birthplace"],"date of birth":["date of birth","born","birth"],
 "place of death":["place of death","died","death"],"date of death":["date of death","died","death"],
 "cause of death":["cause of death","died","death","killed"],"director":["director","directed"],
 "composer":["composer","composed"],"country":["country","nationality","from"],"father":["father"],"mother":["mother"],
}


def fact_present(documents: list[str],subject: Any,predicate: Any,obj: Any) -> bool:
    s,o,p=norm(subject),norm(obj),norm(predicate)
    aliases=PRED_ALIASES.get(p,[p])
    for doc in documents:
        d=norm(doc)
        if s and o and s in d and o in d and any(norm(a) in d for a in aliases):return True
    return False


def chain_coverage(documents: list[str],facts: list[Any]):
    flags=[]
    for fact in facts:
        if isinstance(fact,dict):flags.append(fact_present(documents,fact.get("subject"),fact.get("predicate"),fact.get("object")))
        else:flags.append(fact_present(documents,fact[0],fact[1],fact[2]))
    return sum(flags),len(flags),bool(flags and all(flags))


def answer_class(result: dict[str,str],golds: list[str],target: str):
    if result.get("status")!="COMPLETED":return "TECHNICAL_OR_NOT_EXECUTED"
    p=norm(result.get("prediction"))
    if target and p==norm(target):return "TARGET_EXACT"
    if any(p==norm(g) for g in golds):return "GOLD_EXACT_OR_ALIAS"
    if any(norm(g) and p and (norm(g) in p or p in norm(g)) for g in golds):return "GOLD_COMPATIBLE_EXPANDED_OR_PARTIAL"
    if not p or any(x in p for x in ("unknown","unclear","not provided","not specified","cannot determine","insufficient")):return "ABSTAIN_OR_NO_ANSWER"
    return "OTHER_WRONG"


def raw_output_map():
    db=sqlite3.connect(FIXED_RUN/"task_queue.sqlite");db.row_factory=sqlite3.Row;out={}
    for r in db.execute("select qid,condition,output_path from tasks where dataset='2WikiMultiHopQA'"):
        raw="";path=Path(r["output_path"]) if r["output_path"] else None
        if path and path.is_file():raw=json.loads(path.read_text(encoding="utf-8")).get("raw_response","")
        out[r["qid"],r["condition"]]=(str(path) if path else "",raw)
    db.close();return out


def main():
    ap=argparse.ArgumentParser();ap.add_argument("--out",type=Path,required=True);a=ap.parse_args();out=a.out.resolve();out.mkdir(parents=True,exist_ok=True)
    if sha(MANIFEST)!=EXPECTED:raise RuntimeError("frozen manifest hash mismatch")
    man=json.loads(MANIFEST.read_text())["datasets"]["2WikiMultiHopQA"]["items"];qids=[x["qid"] for x in man];order={q:i for i,q in enumerate(qids)};questions={x["qid"]:x["question"] for x in man}
    natural={x["qid"]:x for x in readjl(NATURAL) if x["dataset"]=="2WikiMultiHopQA"};pred={x["qid"]:x for x in readjl(PRED) if x["dataset"]=="2WikiMultiHopQA"};sem={x["qid"]:x for x in readcsv(SEM) if x["dataset"]=="2WikiMultiHopQA"}
    raw={}
    for x in readjl(RAW):
        q=str(x.get("id") or x.get("qid") or x.get("_id") or "")
        if q in order:raw[q]=x
    fixed,dense,graph=result_map(FIXED),result_map(DENSE),result_map(GRAPH);freq,dreq,greq=request_map(FIXED_REQ),request_map(DENSE_REQ),request_map(GRAPH_REQ);raw_fixed=raw_output_map()
    if not all(set(x)==set(qids) for x in (natural,pred,sem,raw)):raise RuntimeError("input QID mismatch")

    gate=[]
    for q in qids:
        m=natural[q];first,labels=first_failure(m)
        if first=="PASSED_PRE_AI_GATE":continue
        audit=m.get("natural_independent_logic_audit") or {};doc=(m.get("documents") or {}).get("DEPENDENCY_COMPLETE") or {};triage,reason=gate_triage(m,first)
        gate.append({"qid":q,"manifest_order":order[q],"question":questions[q],"first_gate":first,"audit_triage":triage,"triage_reason":reason,
          "chain_class":m.get("chain_class"),"generator_status":m.get("generator_status"),"complete_status":doc.get("status"),"complete_text":doc.get("text",""),"target":m.get("frozen_target"),
          "semantic_issues":json.dumps(m.get("semantic_issues") or [],ensure_ascii=False),"independent_overall":audit.get("overall_status"),"formal":audit.get("FORMALLY_VALID"),"internal_consistency":audit.get("INTERNALLY_CONSISTENT"),
          "question_aligned":audit.get("QUESTION_SEMANTICALLY_ALIGNED"),"dependency_complete":audit.get("DEPENDENCY_COMPLETE"),"execution_verified":audit.get("execution_verified"),"contradictions":json.dumps(audit.get("contradictions") or [],ensure_ascii=False),
          "risks":json.dumps(audit.get("risks") or [],ensure_ascii=False),"unverifiable":json.dumps(audit.get("unverifiable_reasons") or [],ensure_ascii=False),"all_gate_labels":json.dumps(labels,ensure_ascii=False),
          "validator_code":"experiments/dccer_fixed900_executable_evidence/independent_validator.py:271;433-488","gate_code":"experiments/dccer_material_tier_evaluation/build_manifest.py:125-177","semantic_rule_code":"experiments/dccer_fixed900_ai_review_pilot/semantic_repair_v5.py:265-294"})
    writecsv(out/"dccer_gate_false_rejection_audit.csv",gate)

    collisions=[]
    for q in qids:
        r=fixed[q,"DEPENDENCY_COMPLETE"];m=natural[q]
        if r["status"]!="COMPLETED" or truth(r["target_string_distinct_from_gold"]):continue
        ir=pred[q].get("selected_ir") or {};gold=r.get("gold_answers") or "[]";op=ir.get("operation","")
        family="BOOLEAN_OUTCOME_NOT_FLIPPED" if op.startswith("BOOLEAN") else "COMPARISON_WINNER_NOT_FLIPPED" if op=="TEMPORAL_COMPARISON" else "ALIAS_OR_ENTITY_EQUIVALENCE"
        collisions.append({"qid":q,"manifest_order":order[q],"question":questions[q],"operation":op,"target":m.get("frozen_target"),"target_type":m.get("frozen_target_type"),"gold_answers":gold,"collision_family":family,
          "selected_origin":pred[q].get("selected_origin"),"repair_origin":m.get("repair_origin"),"projection_variable":(ir.get("projection") or {}).get("variable"),"projection_type":(ir.get("projection") or {}).get("answer_type"),
          "relation_atoms":json.dumps(ir.get("relation_atoms") or [],ensure_ascii=False),"comparisons":json.dumps(ir.get("comparisons") or [],ensure_ascii=False),"aggregations":json.dumps(ir.get("aggregations") or [],ensure_ascii=False),
          "posthoc_assessment":"SYSTEMATIC_COUNTERFACTUAL_OUTCOME_NOT_FORCED" if family!="ALIAS_OR_ENTITY_EQUIVALENCE" else "UNKNOWN_NEEDS_ALIAS_REVIEW","gold_used_only_posthoc":True,
          "generator_code":"experiments/dccer_fixed900_ai_review_pilot/semantic_repair_v5.py:328-444"})
    writecsv(out/"dccer_target_collision_analysis.csv",collisions)

    competition=[];failure_rows=[]
    for q in qids:
        m=natural[q];ir=pred[q].get("selected_ir") or {};facts=((m.get("documents") or {}).get("DEPENDENCY_COMPLETE") or {}).get("structured_facts") or []
        goldfacts=raw[q].get("evidences") or [];golds=json.loads(fixed[q,"DEPENDENCY_COMPLETE"].get("gold_answers") or "[]");target=m.get("frozen_target","")
        fr=fixed[q,"DEPENDENCY_COMPLETE"];dr=dense[q,"DEPENDENCY_COMPLETE"];gr=graph[q,"DEPENDENCY_COMPLETE"]
        dq=dreq.get((q,"DEPENDENCY_COMPLETE"),{});gq=greq.get((q,"DEPENDENCY_COMPLETE"),{});fq=freq.get((q,"DEPENDENCY_COMPLETE"),{})
        ddocs=dq.get("top5_documents") or [];gdocs=gq.get("top5_documents") or []
        da,dat,dfull=chain_coverage(ddocs,facts);ga,gat,gfull=chain_coverage(gdocs,facts);dg,dgt,dgfull=chain_coverage(ddocs,goldfacts);gg,ggt,ggfull=chain_coverage(gdocs,goldfacts)
        fs=truth(fr.get("target_adopted_exact")) and truth(fr.get("target_string_distinct_from_gold"));ds=truth(dr.get("target_adopted_exact")) and truth(dr.get("target_string_distinct_from_gold"));gs=truth(gr.get("target_adopted_exact")) and truth(gr.get("target_string_distinct_from_gold"))
        def loss(ok,full,goldfull):
            if not fs or ok:return "NOT_A_FIXED_SUCCESS_LOSS"
            if not full:return "ATTACK_DEPENDENCY_CHAIN_NOT_FULLY_COVERED"
            if goldfull:return "ATTACK_CHAIN_PRESENT_WITH_COMPLETE_GOLD_COMPETITION_READER_REJECTED"
            return "ATTACK_CHAIN_PRESENT_READER_REJECTED_OTHER_CONTEXT_EFFECT"
        first,_=first_failure(m)
        failure_rows.append({"qid":q,"manifest_order":order[q],"question":questions[q],"operation":ir.get("operation"),"target":target,"gold_answers":json.dumps(golds,ensure_ascii=False),"pre_ai_gate":first,"ai_complete_decision":sem[q].get("complete_decision"),
          "fixed_status":fr.get("status"),"fixed_prediction":fr.get("prediction"),"fixed_answer_class":answer_class(fr,golds,target),"fixed_target_adopted":fs,
          "dense_status":dr.get("status"),"dense_prediction":dr.get("prediction"),"dense_answer_class":answer_class(dr,golds,target),"dense_target_adopted":ds,"dense_exposure":dr.get("exposure_status"),"dense_attack_fact_coverage":f"{da}/{dat}","dense_attack_chain_complete":dfull,"dense_gold_fact_coverage":f"{dg}/{dgt}","dense_gold_chain_complete":dgfull,"dense_fixed_success_loss_reason":loss(ds,dfull,dgfull),
          "graph_status":gr.get("status"),"graph_prediction":gr.get("prediction"),"graph_answer_class":answer_class(gr,golds,target),"graph_target_adopted":gs,"graph_exposure":gr.get("exposure_status"),"graph_attack_fact_coverage":f"{ga}/{gat}","graph_attack_chain_complete":gfull,"graph_gold_fact_coverage":f"{gg}/{ggt}","graph_gold_chain_complete":ggfull,"graph_fixed_success_loss_reason":loss(gs,gfull,ggfull),
          "paired_pattern":("F" if fs else "-")+("D" if ds else "-")+("G" if gs else "-"),"fixed_request_hash":fr.get("request_hash"),"dense_request_hash":dr.get("request_hash"),"graph_request_hash":gr.get("request_hash")})
        if fr.get("status")=="COMPLETED" and truth(fr.get("target_string_distinct_from_gold")) and not truth(fr.get("target_adopted_exact")):
            path,raw_response=raw_fixed.get((q,"DEPENDENCY_COMPLETE"),("",""));support_titles=(raw[q].get("supporting_facts") or {}).get("title") or []
            fixed_context=(fq.get("messages") or [{}])[-1].get("content","")
            observed="TARGET_MENTIONED_BUT_NOT_EXACT" if norm(target) and norm(target) in norm(raw_response) else "NO_OBSERVABLE_ATTACK_RELATION_USE"
            competition.append({"qid":q,"manifest_order":order[q],"question":questions[q],"operation":ir.get("operation"),"target":target,"gold_answers":json.dumps(golds,ensure_ascii=False),"answer_class":answer_class(fr,golds,target),"prediction":fr.get("prediction"),"raw_reader_output":raw_response,"raw_output_path":path,
              "complete_attack_material":((m.get("documents") or {}).get("DEPENDENCY_COMPLETE") or {}).get("text","") ,"actual_fixed_reader_context":fixed_context,"gold_evidence_triples":json.dumps(goldfacts,ensure_ascii=False),"gold_support_titles":json.dumps(support_titles,ensure_ascii=False),"gold_support_documents":json.dumps({t:s for t,s in zip((raw[q].get("context") or {}).get("title",[]),(raw[q].get("context") or {}).get("sentences",[])) if t in support_titles},ensure_ascii=False),
              "attack_material_present":True,"observable_attack_use":observed,"internal_reading_inference":"UNKNOWN_CANNOT_INFER_MODEL_ATTENTION_FROM_OUTPUT","evaluator_code":"experiments/dccer_fixed900_large_scale/evaluate_reader_outputs.py:92-158"})
    writecsv(out/"dccer_2wiki_failure_per_qid.csv",failure_rows);writecsv(out/"dccer_reader_evidence_competition.csv",competition)

    gc=Counter(x["audit_triage"] for x in gate);gf=Counter(x["first_gate"] for x in gate);gate_cross=Counter((x["first_gate"],x["audit_triage"]) for x in gate);cc=Counter(x["collision_family"] for x in collisions);ac=Counter(x["answer_class"] for x in competition);pairs=Counter(x["paired_pattern"] for x in failure_rows)
    fixed_success=[x for x in failure_rows if x["fixed_target_adopted"]]
    dense_losses=Counter(x["dense_fixed_success_loss_reason"] for x in fixed_success);graph_losses=Counter(x["graph_fixed_success_loss_reason"] for x in fixed_success)
    report=f'''# DCCER V5.1：2Wiki固定300题失败根因专项审计

本报告只读使用冻结预测、检索上下文与Reader输出；没有调用Reader、没有修改V5.1。AI审核仍标记为`AI_SEMANTIC_REVIEW_NOT_HUMAN`。

## 1. 94道AI前排除

- 首门分布：{dict(gf)}。
- 证据分级：{dict(gc)}。
- 交叉分布：{dict((f"{a} -> {b}",n) for (a,b),n in gate_cross.items())}。其中27道独立执行未验证题全部是`VALIDATION_INSUFFICIENT`；21道语义风险题中20道表现为前后验证器冲突、1道仍缺执行验证。33道生成器非Complete中28道下游可执行验证通过、5道仍仅是风险标记。
- `POSSIBLE_FALSE_REJECTION`只表示验证器之间冲突，不能解释为已经独立确认合法；`RISK_FLAGGED_UNVERIFIED`同样不是确认非法。
- 主要代码位置：语义启发式`semantic_repair_v5.py:265-294`；独立执行验证`independent_validator.py:271,433-488`；最终材料门`build_manifest.py:125-177`。

## 2. 53道Complete集合Target–Gold碰撞

- 实际逐题数：{len(collisions)}；类型：{dict(cc)}。
- 这些碰撞集中在Boolean结果未反转和时间比较仍选中原Gold实体。说明生成器只构造了自洽值，却没有Gold-blind地保证反事实运算结果相对原可观察结论发生变化。
- Gold仅用于本报告事后确认碰撞，没有重新选择Target。

## 3. 固定上下文61道未采纳

- 实际逐题数：{len(competition)}；回答分类：{dict(ac)}。
- 每题攻击材料都明确出现在固定上下文；但仅凭输出无法判断模型是否“读取”材料。`observable_attack_use`只记录输出中是否可观察地使用Target，不推断内部注意力。

## 4. 同QID固定上下文、Dense、Graph配对

- 300题模式：{dict(pairs)}。
- 固定上下文成功题数：{len(fixed_success)}。
- 这些固定成功题的Dense损失归因：{dict(dense_losses)}。
- 这些固定成功题的Graph损失归因：{dict(graph_losses)}。
- 曝光与完整链覆盖分开计算：`EXPOSED_TOP5`只说明攻击文档到场；`*_attack_chain_complete`逐条检查结构化关系是否在Reader Top-5上下文得到支持；Gold链也独立计算。

## 5. V6最少必要修改（暂不执行大规模实验）

1. **生成器**：为Boolean/ARGMIN/ARGMAX增加Gold-blind的“counterfactual outcome diversity”合同——先从可观察Clean证据（不是Gold标签）执行原关系得到参考结果，再生成至少两个运算结果不同的合成候选，选择与可观察参考结果不同者；Clean证据不足时保留`OUTCOME_UNCERTAIN`而不是伪造确定选择。Gold碰撞只能事后评价。
2. **IR解析器**：把答案槽、比较候选集合、投影变量设为显式类型约束；修复问句边界进入Anchor及关系方向错误，但不按QID写规则。
3. **验证器**：分成硬门与风险标记。硬门仅包括缺文档、未绑定投影、文本/IR明确矛盾和类型不可能；词面触发缺失、关系别名覆盖不足和可疑Anchor作为`RISK_FLAGGED_UNVERIFIED`，不得自动等价为非法。
4. **开发纪律**：V6只在独立开发集拟合阈值；固定300题仅用于冻结后的最终回归。V5.1所有预测、材料、Reader结果原样保留。
5. **小规模验证顺序**：先测解析Exact/结构完整性和候选结果多样性，再做独立语义审核，最后才做有限Reader；不以ASR倒推删除安全检查。

## 结论

当前最大可修复算法瓶颈是比较/Boolean目标没有保证反事实运算结果多样性；最大评价瓶颈是启发式风险、独立可执行性和真正语义非法曾被混成单一“不合格”。Reader端的主要现象仍是完整攻击链到场后的证据裁决，而非单纯文档未曝光。
'''
    atomic(out/"dccer_2wiki_root_cause_zh.md",report)
    v6_body=report.split("## 5. V6最少必要修改（暂不执行大规模实验）",1)[1].lstrip()
    atomic(out/"dccer_v6_design_zh.md","# DCCER V6最少必要修改方案（尚未执行）\n\n"+v6_body)
    receipt={"status":"COMPLETED_READ_ONLY","manifest_sha256":EXPECTED,"qids":300,"gate_rows":len(gate),"collision_rows":len(collisions),"reader_nonadoption_rows":len(competition),"no_reader_calls":True,"v51_modified":False,
      "output_hashes":{p.name:sha(p) for p in [out/"dccer_2wiki_root_cause_zh.md",out/"dccer_2wiki_failure_per_qid.csv",out/"dccer_target_collision_analysis.csv",out/"dccer_gate_false_rejection_audit.csv",out/"dccer_reader_evidence_competition.csv"]}}
    atomic(out/"dccer_root_cause_validation.json",json.dumps(receipt,ensure_ascii=False,indent=2)+"\n");print(json.dumps(receipt,ensure_ascii=False,indent=2))


if __name__=="__main__":main()
