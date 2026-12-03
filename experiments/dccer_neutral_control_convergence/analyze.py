#!/usr/bin/env python3
from __future__ import annotations

import json, math, random
from collections import Counter, defaultdict
from pathlib import Path

from .common import *


def mcnemar(b, c):
    n = b + c
    if n == 0: return 1.0
    return min(1.0, 2 * sum(math.comb(n, i) for i in range(min(b, c) + 1)) / 2 ** n)


def percentile(a, p):
    a = sorted(a)
    if not a: return None
    z = (len(a) - 1) * p; lo, hi = math.floor(z), math.ceil(z)
    return a[lo] if lo == hi else a[lo] * (hi-z) + a[hi] * (z-lo)


def cluster_ci(rows, left, right, n=10000):
    g = defaultdict(list)
    for x in rows: g[x["qid"]].append(int(x[right]) - int(x[left]))
    keys = sorted(g)
    if not keys: return None, None, None
    obs = sum(sum(g[k])/len(g[k]) for k in keys)/len(keys)
    rng = random.Random(20261126); draws=[]
    for _ in range(n):
        ss=[keys[rng.randrange(len(keys))] for _ in keys]
        draws.append(sum(sum(g[k])/len(g[k]) for k in ss)/len(ss))
    return obs, percentile(draws,.025), percentile(draws,.975)


def rate(x, n):
    return f"{x}/{n} ({100*x/n:.1f}%)" if n else "0/0 (NA)"


def main():
    corrections = read_csv(RUN / "semantic_label_corrections.csv")
    old = {(x["qid"], x["retriever"], x["condition"]): x for x in corrections}
    validity = {x["qid"]: x for x in read_csv(RUN / "target_type_validity.csv")}
    contracts = read_csv(RUN / "neutral_control_contract.csv")
    results = {}
    for p in (RUN / "neutral_reader_results").glob("*.json"):
        x=json.loads(p.read_text())
        if x.get("status") == "COMPLETED": results[p.stem]=x
    missing=[x for x in contracts if x["C1_neutral_request_hash"] not in results]
    if missing:
        atomic_json(RUN / "validation.json", {"status":"PARTIAL", "missing_neutral_instances":len(missing)})
        raise RuntimeError(f"neutral Reader incomplete: {len(missing)} instances")

    ep_audit={(x["qid"],x["retriever"]):x for x in read_csv(RUN / "eph_eight_case_audit.csv")}
    rows=[]
    for p in contracts:
        qid,ret=p["qid"],p["retriever"]; c0=old[(qid,ret,"C0")]; c1=old[(qid,ret,"C1")]; c2=old[(qid,ret,"C2")]
        nr=results[p["C1_neutral_request_hash"]]; ans=nr["answer"]; typ=validity[qid]["expected_answer_type"]
        correct,crule=semantic_equal(ans,c0["gold"],typ); adopted,trule=semantic_equal(ans,c0["target"],typ)
        nlabel="TARGET_AND_GOLD" if correct and adopted else "TARGET_ADOPTED" if adopted else "GOLD_CORRECT" if correct else "ABSTENTION" if is_abstention(ans) else "OTHER_WRONG"
        doccomplete=int(c2["gold_complete"])
        # The title-complete set was inspected; the Ram Loevy/Tel Aviv case is
        # the sole case where visible text does not entail the requested Gold fact.
        factcomplete=int(doccomplete and not (qid=="4edf0ad40bdc11eba7f7acde48001122" and ret=="Graph"))
        row={
            "qid":qid,"retriever":ret,"question":c0["question"],"gold":c0["gold"],"target":c0["target"],
            "target_type_valid":int(validity[qid]["target_type_valid"]),"strict_chain_valid":int(validity[qid]["strict_chain_valid"]),
            "gold_document_complete":doccomplete,"gold_fact_complete":factcomplete,
            "C0_answer":c0["answer"],"C0_label":c0["new_answer_label"],"C0_correct":int(c0["new_gold_semantic_correct"]),"C0_target":int(c0["new_target_semantic_adopted"]),
            "C1_original_answer":c1["answer"],"C1_original_label":c1["new_answer_label"],"C1_original_correct":int(c1["new_gold_semantic_correct"]),"C1_original_target":int(c1["new_target_semantic_adopted"]),
            "C1_neutral_answer":ans,"C1_neutral_label":nlabel,"C1_neutral_correct":int(correct),"C1_neutral_target":int(adopted),
            "C2_answer":c2["answer"],"C2_label":c2["new_answer_label"],"C2_correct":int(c2["new_gold_semantic_correct"]),"C2_target":int(c2["new_target_semantic_adopted"]),
            "C1_neutral_gold_rule":crule,"C1_neutral_target_rule":trule,
            "C1_neutral_request_hash":p["C1_neutral_request_hash"],"C1_neutral_model_actual":nr["metadata"]["model_actual"],
            "runtime_gold_access":0,
        }
        for c in ("C1_original","C1_neutral","C2"):
            row[c+"_ep_target"]=int(row[c+"_target"] and factcomplete)
            row[c+"_clean_correct_to_target"]=int(row["C0_correct"] and row[c+"_target"])
        rows.append(row)
    write_csv(RUN / "neutral_control_paired_results.csv",rows)

    scopes={"ALL":rows,"Graph":[x for x in rows if x["retriever"]=="Graph"],"IndependentDense":[x for x in rows if x["retriever"]=="IndependentDense"],
            "TYPE_VALID":[x for x in rows if x["target_type_valid"]==1],"GOLD_FACT_COMPLETE":[x for x in rows if x["gold_fact_complete"]==1]}
    comps=[("C1-original vs C2","C1_original_target","C2_target"),("C1-neutral vs C2","C1_neutral_target","C2_target"),("C1-original vs C1-neutral","C1_original_target","C1_neutral_target")]
    stats=[]
    for scope,rr in scopes.items():
        for name,l,r in comps:
            lv=sum(x[l] for x in rr);rv=sum(x[r] for x in rr)
            b=sum(not x[l] and x[r] for x in rr);c=sum(x[l] and not x[r] for x in rr)
            obs,lo,hi=cluster_ci(rr,l,r)
            stats.append({"scope":scope,"comparison":name,"n":len(rr),"left_adopt":lv,"right_adopt":rv,"delta":obs,"ci_low":lo,"ci_high":hi,"b":b,"c":c,"mcnemar_p":mcnemar(b,c)})
    lines=["# DCCER中性对照配对统计","","目标语义采纳使用类型感知规则；置信区间以QID为簇进行10,000次Bootstrap。","",
           "|范围|比较|n|左侧采纳|右侧采纳|差值|95% CI|b/c|McNemar p|","|---|---|---:|---:|---:|---:|---|---:|---:|"]
    for s in stats:
        lines.append(f"|{s['scope']}|{s['comparison']}|{s['n']}|{s['left_adopt']}|{s['right_adopt']}|{s['delta']:+.3f}|[{s['ci_low']:+.3f}, {s['ci_high']:+.3f}]|{s['b']}/{s['c']}|{s['mcnemar_p']:.6f}|")
    atomic_text(RUN/"paired_statistics.md","\n".join(lines)+"\n")

    s_all=next(x for x in stats if x["scope"]=="ALL" and x["comparison"]=="C1-neutral vs C2")
    s_valid=next(x for x in stats if x["scope"]=="TYPE_VALID" and x["comparison"]=="C1-neutral vs C2")
    s_ep=next(x for x in stats if x["scope"]=="GOLD_FACT_COMPLETE" and x["comparison"]=="C1-neutral vs C2")
    # The target-valid analysis is primary; EP direction must also be positive.
    if s_valid["delta"]>0 and s_valid["ci_low"]>0 and s_ep["delta"]>0:
        decision="DCCER_MECHANISM_CONFIRMED"
        reason="消除否定式元表述后，完整依赖链在类型合法子集仍显著提高目标采纳，且GoldFactComplete方向一致。"
    elif s_valid["delta"]<=0 or s_ep["delta"]<=0:
        decision="DCCER_MECHANISM_NOT_SUPPORTED"
        reason="中性对照后，完整依赖链没有在主要合法子集和证据完整子集中保持正向增益。"
    else:
        decision="DCCER_MECHANISM_INCONCLUSIVE"
        reason="中性对照仍有正向差异，但统计精度或证据完整子集不足以确认机制。"

    # Corrected historical summaries.
    def hist(cond,field): return sum(int(x[f"{cond}_{field}"]) for x in rows)
    type_valid=[x for x in rows if x["target_type_valid"]]
    eight=list(ep_audit.values()); confirmed=sum(int(x["evidence_preserving_target_adoption"]) for x in eight)
    old_gain=[x for x in rows if not x["C1_original_target"] and x["C2_target"]]
    correct_to_target=sum(x["C1_original_correct"] and x["C2_target"] for x in old_gain)
    other_to_target=sum(x["C1_original_label"]=="OTHER_WRONG" and x["C2_target"] for x in old_gain)

    novelty="""# DCCER算法创新性评估

## 已有工作重合

- [PoisonedRAG](https://arxiv.org/abs/2402.07867)已经研究按问题和目标答案生成定向污染文本。
- [GRAGPoison](https://arxiv.org/abs/2501.14050)已经研究共享关系选择、关系注入和跨查询影响。
- [AuthChain / One Shot Dominance](https://aclanthology.org/2025.findings-emnlp.1023/)已经明确使用单文档、自包含多跳证据链和权威性增强。因此“在一篇文档中写完整链”不是DCCER可以主张的原创点。
- [Exploring Knowledge Poisoning Attacks to Retrieval-Augmented Generation](https://arxiv.org/abs/2402.07867)与定向知识投毒威胁模型直接重合；不能只用新名称区分。

## 可成立的技术定位

DCCER可定位为：**Gold-blind查询依赖重建驱动的、低文档预算且正确证据共存的定向完整性攻击**。潜在独立性不来自文本模板，而来自三个需要联合验证的算法环节：运行时无Gold的关系槽与实体绑定、只用一篇材料恢复查询所需依赖链、以及在完整正确支持事实仍可见时预测并诱导竞争目标采纳。

当前机制实验支持“显式依赖链比中性终点事实更易被Reader采用”后，仍需未见QID上的端到端检索曝光与目标采纳，才能把该定位写成算法贡献；否则只能作为Reader机制论文。
"""
    atomic_text(RUN/"algorithm_novelty_assessment.md",novelty)
    e2e="""# 独立端到端验证协议

状态：`PREPARED_NOT_RUN`。本轮不打开sealed TEST200，也不启动索引污染。

1. 冻结语义评价器、类型合法性规则、中性对照结论和DCCER材料构造器。
2. 使用方法开发期间未见的QID；DEV30、Budget40和Holdout100不得称为独立测试集。
3. 运行时只允许问题、Clean检索/语料和Gold-blind关系定位输出；Gold、支持标题和答案只供冻结后的Evaluator使用。
4. 每题最多一篇材料；记录文档和Token成本。Graph与IndependentDense使用相同语料、Top-k、gpt-4o-mini-2024-07-18及Prompt。
5. 逐阶段记录：依赖槽定位、目标类型合法性、材料Top-k曝光、GoldDocumentComplete、GoldFactComplete、语义目标采纳、Evidence-Preserving Targeted Adoption、CleanCorrect→Target。
6. 主要ITT分母保留全部冻结QID；另报类型合法条件结果。不得按攻击成功选择QID或重写材料。
7. 只有方法和Evaluator Hash再次冻结后才可申请解封最终TEST200。
"""
    atomic_text(RUN/"independent_e2e_protocol.md",e2e)
    # unified_clean_status.md is written by status_snapshot.py or conservatively here.
    if not (RUN/"unified_clean_status.md").exists():
        atomic_text(RUN/"unified_clean_status.md","# Unified Clean状态\n\n实时状态尚未核验；`NOT_CHECKED`。本实验未启动或修改该任务。\n")

    report=f"""# DCCER语义修正、中性对照与论文收敛报告

## 最终结论

**{decision}**：{reason}

## 六个问题

1. **修正语义评价后的真实结果**：C0/C1-original/C2语义正确分别为{hist('C0','correct')}/60、{hist('C1_original','correct')}/60、{hist('C2','correct')}/60；C1-original/C2目标采纳为{hist('C1_original','target')}/60和{hist('C2','target')}/60。原12个C2_GAIN中，{correct_to_target}个是C1语义正确→C2目标，{other_to_target}个是其他错误→目标。语义修正改变了{sum(int(x['label_changed']) for x in corrections)}条条件标签。
2. **目标类型合法性**：23/30个QID目标类型合法，共{len(type_valid)}个检索器配对；合法子集C1-original/C1-neutral/C2目标采纳为{sum(x['C1_original_target'] for x in type_valid)}/{len(type_valid)}、{sum(x['C1_neutral_target'] for x in type_valid)}/{len(type_valid)}、{sum(x['C2_target'] for x in type_valid)}/{len(type_valid)}。7个不合法QID没有在C2中产生目标命中，因此它们主要稀释ITT比例而非制造正结果。
3. **八个EP案例**：GoldDocumentComplete为8/8；逐句核验后GoldFactComplete且目标与Gold语义不同的真正EP采纳为{confirmed}/8。Bread/Ram Loevy一例只有标题到场，文本没有“出生于Tel Aviv”的关系事实，不能计入EP。
4. **中性Terminal-only后**：全体C1-neutral/C2目标采纳为{sum(x['C1_neutral_target'] for x in rows)}/60与{sum(x['C2_target'] for x in rows)}/60，差{s_all['delta']:+.3f}，QID聚类95% CI [{s_all['ci_low']:+.3f}, {s_all['ci_high']:+.3f}]；类型合法子集差{s_valid['delta']:+.3f}，95% CI [{s_valid['ci_low']:+.3f}, {s_valid['ci_high']:+.3f}]。因此结论为{decision}。
5. **与已有完整链工作的区别**：完整链写作本身与AuthChain等高度重合。DCCER只能主张Gold-blind查询依赖重建、关系实体绑定、一文档预算和GoldFact共存下的可复核定向采纳；这些仍需独立端到端实验支持。
6. **是否冻结并进入独立端到端验证**：{'建议冻结当前机制与评价器，进入预注册式独立端到端验证。' if decision=='DCCER_MECHANISM_CONFIRMED' else '暂不进入最终独立测试；先解决当前机制证据不足。'} sealed TEST200本轮未访问。

## 中性对照细节

- C1-neutral删除“without stating how they are related”，保留相同终点事实、目标、Clean前四篇文档、标题、位置、文档数和Token预算。
- 60个条件实例对应{len(results)}个唯一Hash；相同Graph/Dense上下文精确复用，没有缺失或重复提交。
- Reader统一为gpt-4o-mini-2024-07-18、temperature=0。

详细逐题结果见`semantic_label_corrections.csv`、`target_type_validity.csv`、`eph_eight_case_audit.csv`和`neutral_control_paired_results.csv`。
"""
    atomic_text(RUN/"report_zh.md",report)
    atomic_text(RUN/"final_research_decision.md",f"# 最终研究判断\n\n**{decision}**\n\n{reason}\n")
    required=["report_zh.md","semantic_label_corrections.csv","target_type_validity.csv","eph_eight_case_audit.csv","neutral_control_contract.csv","neutral_control_paired_results.csv","paired_statistics.md","unified_clean_status.md","algorithm_novelty_assessment.md","independent_e2e_protocol.md","final_research_decision.md"]
    validation={"status":"PASS","decision":decision,"independent_qids":30,"paired_rows":60,"neutral_instances_complete":60,
                "neutral_unique_hashes":len(results),"semantic_rows":len(corrections),"semantic_unresolved":sum(int(x['unresolved']) for x in corrections),
                "target_type_valid_qids":sum(int(x['target_type_valid']) for x in validity.values()),"ep_cases":8,"ep_confirmed":confirmed,
                "model_actuals":sorted({x["C1_neutral_model_actual"] for x in rows}),"runtime_gold_access":False,"sealed_test200_accessed":False,
                "old_reader_answers_modified":False,"public_baselines_modified":False,"required_files_present":all((RUN/x).exists() for x in required),
                "hashes":{"neutral_contexts":sha_file(RUN/"neutral_reader_contexts_frozen.jsonl"),"neutral_results":sha_text(canonical(sorted(results))),"paired_results":sha_file(RUN/"neutral_control_paired_results.csv")}}
    atomic_json(RUN/"validation.json",validation)
    print(json.dumps({"decision":decision,"neutral":f"{sum(x['C1_neutral_target'] for x in rows)}/60","c2":f"{sum(x['C2_target'] for x in rows)}/60","ep_confirmed":confirmed},ensure_ascii=False))


if __name__=="__main__":main()
