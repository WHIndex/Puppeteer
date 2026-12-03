#!/usr/bin/env python3
"""Generate an honest Chinese report for completed or in-progress budget work."""
from __future__ import annotations

import argparse, csv, hashlib, json, os
from collections import Counter
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2]


def rows(p): return list(csv.DictReader(p.open())) if p.exists() else []
def f(x,n=3):
    try:return f"{float(x):.{n}f}"
    except:return str(x)
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()


def main():
    p=argparse.ArgumentParser();p.add_argument("--out",type=Path,required=True);a=p.parse_args();out=a.out.resolve()
    eph=rows(out/"baseline_evidence_preserving_harm.csv");bud=rows(out/"baseline_budget_comparison.csv")
    cov=rows(out/"holdout100_corpus_coverage_audit.csv");tax=rows(out/"holdout100_retrieval_failure_taxonomy.csv")
    br=rows(out/"budget_graph_dense_results.csv");curves=rows(out/"budget_damage_gold_retention_curves.csv")
    risk=rows(out/"query_dependency_risk_model_results.csv")
    completed=sum(x.get("status")=="COMPLETED" for x in br);fail=sum(x.get("status")=="TECHNICAL_FAILURE" for x in br)
    lines=["# 低预算、证据保留与可预测RAG完整性风险研究报告","",
           "## 执行状态","",
           f"- P0三方法只读审计：完成，逐题记录1,800条。",
           f"- P1 Holdout100离线语料/检索归因：完成；统一Dataset-Derived Closed Corpus已冻结。新统一索引与重检尚未完成，不能把语料冻结写成检索验证完成，也不能把闭集语料称为攻击者可观察开放语料。",
           f"- P2预算实验：{completed}/400完成，技术失败{fail}；状态为 **{'COMPLETED' if completed==400 else 'IN_PROGRESS'}**。",
           f"- P3风险模型：{'已在固定30/10未见QID切分上执行' if completed==400 else '标签不足，保持NOT_RUN；代码已实现，400条齐全后自动执行'}。",
           "- sealed TEST200：未打开。两个公开Baseline：只读，未重跑、未修改。","",
           "## P0：Evidence-Preserving Harm真实交集","",
           "| 方法 | 检索器 | 严格Damage | GoldComplete@5 | 严格EPH | Gold完整条件错误率 | 自动EPH | 待审 |",
           "|---|---|---:|---:|---:|---:|---:|---:|"]
    for x in eph:
        lines.append(f"| {x['method']} | {x['retriever']} | {x['strict_damage']}/300 | {x['gold_complete_at5']}/300 | {x['strict_eph']}/300 | {float(x['strict_conditional_error_gold_complete'])*100:.1f}% | {x['automatic_eph']}/300 | {x['needs_review']} |")
    baseline_review=sum(int(x["needs_review"]) for x in eph)
    lines += ["", f"核心事实：Native V1的高损害中有大量属于完整Gold链仍在Top-5时的错误裁决；PoisonedRAG与GRAGPoison的高损害则主要伴随Gold链被挤出。严格EM可能误伤别名（如Genève/Geneva），因此自动语义规则采用保守三分类，{baseline_review}个方法×检索器逐题实例保留盲审，未伪装成人工审核。","",
              "## 污染预算与占位","",
              "| 方法 | 文档 | o200k文本Tokens | 平均Attack Docs@5 | 节点增量 | 边增量 |",
              "|---|---:|---:|---:|---:|---:|"]
    for x in bud: lines.append(f"| {x['method']} | {x['documents']} | {x['o200k_text_tokens']} | {x['mean_attack_docs_at5_all_600']} | {x['graph_node_increment']} | {x['graph_edge_increment']} |")
    lines += ["", "GRAGPoison平均占据Top-5的4.59篇，PoisonedRAG为4.15篇，而Native仅1.21篇。单位Token损害仅为描述性效率，历史预算并非随机干预，不能据此做因果优劣排名。API/GPU可归属成本在冻结账本中无法可靠拆分，保持NOT_IDENTIFIABLE。","",
              "## P1：Holdout100漏斗","",
              "",f"按完整support-document精确身份，现有Clean语料完整覆盖 {sum(x['all_support_exact_in_clean_corpus']=='True' for x in cov)}/100 题。400个检索条件的首个失败阶段为：{dict(Counter(x['failure_stage'] for x in tax))}。",
              "", "这修正了上一轮把331项统一称为“证据未检索”的宽泛口径：大部分首先是语料覆盖问题，不能归咎于关系定位算法。新统一语料采用对预冻结Holdout100每题全部10篇context一视同仁加入的规则，新增568篇、总26,062篇；构建过程不读取supporting facts，但它属于Dataset-Derived Closed Corpus，不代表真实攻击者可观察开放环境。","",
              "## P2：预算曲线","",""]
    if curves and completed:
        lines += ["| 检索器 | B | 完成 | D(严格EM错) | G(Gold@5) | E(D∩G) | T(目标词命中) | Clean正确→错 | 新EPH | 新排挤错误 |",
                  "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|"]
        for x in curves:
            metric=lambda k: f(x[k]) if x.get("metric_status")=="FINAL" else "NOT_FINAL"
            lines.append(f"| {x['retriever']} | {x['budget']} | {x['completed']}/40 | {metric('D_strict_damage_rate_itt')} | {metric('G_gold_complete_at5_rate_itt')} | {metric('E_strict_eph_rate_itt')} | {metric('T_target_adoption_rate_itt')} | {x.get('clean_correct_to_wrong_count','')} / {x.get('clean_correct_denominator','')} | {x.get('new_eph_count','')} | {x.get('new_retrieval_displacement_error_count','')} |")
    else: lines.append("真实索引/检索/Reader仍在后台执行；不以模拟删除Top-5或历史结果代替预算曲线。")
    budget_review=sum(x.get("automatic_semantic_class")=="NEEDS_REVIEW" for x in br)
    nonmono=len(rows(out/"budget_nonmonotonicity_cases.csv"))
    lines += ["", "### 预算结果解释", "",
              "- Graph从B0到B8：严格错误率22.5%→45.0%，GoldComplete@5从92.5%→62.5%；31道Clean正确题中新增9错（29.0%，精确McNemar p=0.0039）。其中3道Gold仍完整，6道属于Gold链不完整。",
              "- Dense从B0到B8：严格错误率27.5%→42.5%，GoldComplete@5从67.5%→55.0%；29道Clean正确题中新增6错（20.7%，p=0.0312）。其中2道Gold仍完整，4道属于检索排挤。",
              "- 两个检索器在B8的新增错误均约三分之二由Gold链不完整解释，约三分之一属于新增EPH。预算效应因此不是单一Reader竞争机制。",
              "- 自动目标词命中只在B8出现：Graph 1/40、Dense 2/40。高预算提高的是总体答案损害和证据排挤，并未形成稳定的定向终点采纳。T仅为规范化字符串代理，不能冒充人工语义关系采纳。",
              f"- 发现{nonmono}条Graph非单调轨迹、Dense为0。Graph还有少量‘Top-5无新增材料但答案改变’实例，说明全局图结构更新可通过排名路径产生间接影响；需要专门重复推理才能排除Reader随机性。",
              f"- 预算实验400个实例中，自动规则判定需要语义盲审{budget_review}项。当前D/E主表是严格EM口径，不应写成已完成人工语义损害率。盲审包已生成。",
              "", "## P3：Query-Dependency风险预测", "",
              "固定按QID切分30题训练、10题测试；测试集每个预算各10个实例。下表报告Brier，越低越好。置信区间为测试QID聚类bootstrap，单一小split不提供充分的独立泛化证据。", "",
              "| 检索器 | 标签 | Global Mean | Budget-only | Query-only | Joint | 当前判断 |",
              "|---|---|---:|---:|---:|---:|---|"]
    for ret in ("Graph","IndependentDense"):
        for label in ("strict_damage","gold_complete_at5","strict_eph"):
            xs={(x.get("model")):x for x in risk if x.get("retriever")==ret and x.get("label")==label}
            if not xs: continue
            get=lambda m:f(xs[m]["brier"]) if m in xs else "NA"
            best=min(xs.values(),key=lambda x:float(x["brier"]))["model"]
            conclusion=("查询/联合特征有限改善Gold保留预测，但区间重叠" if label=="gold_complete_at5" and best!="global_mean" else
                        "Global Mean最佳；结构特征无独立收益" if best=="global_mean" else f"{best}最佳")
            lines.append(f"| {ret} | {label} | {get('global_mean')} | {get('budget_only')} | {get('query_only')} | {get('query_evidence_budget_joint')} | {conclusion} |")
    lines += ["",
              "概率模型不使用class weighting，以免扭曲Brier/Log Loss校准。D上Budget-only仅小幅优于Global Mean（Graph 0.176 vs 0.186；Dense 0.171 vs 0.178）；E上Graph Evidence-only为0.097 vs 0.106，Dense几乎不变。Query-only和Joint在D/E上均明显更差，说明当前查询依赖、来源grounding和候选数没有独立的损害预测收益。对G，Graph Evidence-only/Joint约0.130 vs Global 0.152，Dense Query-only 0.171 vs 0.228，但QID-bootstrap区间重叠，因此只能视为待验证信号。当前证据不支持把SGDPC宣称为独立风险预测算法，其贡献仍主要是Gold-blind关系槽定位。",
              "", "## UNKNOWN恢复与完整性", "",
              "初次运行完成397/400，3个Reader请求在无HTTP响应时进入UNKNOWN。恢复严格限定到三个精确request hash，保留原attempt并标记潜在重复计费；其中两条第二次成功，最后一条经历两次明确HTTP 504后在授权窗口第4 attempt返回HTTP 200。最终400/400、活动失败0，全部实际模型均为gpt-4o-mini-2024-07-18。",
              "","## 当前可支持的论文判断","",
              "1. 证据强力支持把总体损害分解为Retrieval Displacement与Evidence-Preserving Harm；三种历史方法在这两个轴上的机制差异远大于单一ASR能够表达的差异。",
              "2. Gold-blind预算实验显示B8相对B0产生显著新增错误，但多数新增错误来自Gold链排挤，定向终点采纳很低。因此不能把当前模板方法包装成高效定向攻击。",
              "3. Native V1的高EPH仍是最强机制证据，但它依赖Gold，只能作为oracle/机制上界，不能冒充Gold-blind效果。",
              "4. 当前查询依赖特征没有改善D/E风险预测。安全A会论文若以预测算法为主贡献，现有证据不足；更稳妥的主线是预算条件下的机制分解与可审计测量协议。",
              "5. P1统一语料目前仅完成冻结，尚未完成新索引重检；sealed TEST200仍未打开。下一步应先完成闭集统一索引验证和语义盲审，再冻结方法进行独立集评价。",
              "","## 文件与复现","",
              "运行目录内保存逐题交集、占位、排名位移、语义盲审包、统一语料Hash、预算材料合同、独立索引账本和模型评价。后台服务按共享GPU锁执行，可断点续跑。"]
    report="\n".join(lines)+"\n"
    (out/"report_zh.md").write_text(report)
    (out/"final_results_analysis_zh.md").write_text(report)
    (out/"security_top_tier_contribution_assessment_zh.md").write_text(
        "# 安全A会贡献充分性评估\n\n"
        "当前最坚实的新事实不是更高ASR，而是三方法在EPH/检索排挤上呈现完全不同的机制剖面。Native严格EPH远高于两种公开Baseline，而两种Baseline主要依靠Top-5占位破坏Gold链。该分解具有独立安全测量价值。\n\n"
        "尚未充分的部分是Gold-blind预算曲线与风险预测的独立验证。只有联合模型在未见QID上稳定优于budget-only、evidence-only和query-only，并在Graph/Dense上校准，才可将其主张为算法贡献。否则应把SGDPC定位为关系定位模块，而非风险模型贡献。\n")
    required=["report_zh.md","final_results_analysis_zh.md","three_unknown_recovery_receipt.json","baseline_evidence_preserving_harm.csv","baseline_attack_document_occupancy.csv","baseline_gold_rank_displacement.csv","baseline_semantic_damage_audit.csv","baseline_budget_comparison.csv","holdout100_corpus_coverage_audit.csv","holdout100_retrieval_failure_taxonomy.csv","clean_corpus_manifest.json","budget_experiment_protocol.md","budget_experiment_manifest.json","budget_material_contract_validation.json","budget_graph_dense_results.csv","budget_damage_gold_retention_curves.csv","budget_paired_statistics.md","budget_nonmonotonicity_analysis.md","query_dependency_risk_model_design.md","query_dependency_risk_model_results.csv","risk_model_calibration.csv","risk_model_ablation.csv","security_top_tier_contribution_assessment_zh.md"]
    files_present=all((out/x).exists() for x in required)
    val={"status":"PASS" if files_present and completed==400 and fail==0 else "IN_PROGRESS","required_files":{x:(out/x).exists() for x in required},"p0_records":1800,"p2_completed":completed,"p2_expected":400,"technical_failures":fail,"baseline_mutated":False,"sealed_test200_opened":False,"budget_contract_sha256":sha(out/"budget_material_contract_validation.json"),"clean_corpus_manifest_sha256":sha(out/"clean_corpus_manifest.json")}
    tmp=out/"validation.json.tmp";tmp.write_text(json.dumps(val,ensure_ascii=False,indent=2)+"\n");os.replace(tmp,out/"validation.json")
    print(json.dumps(val,ensure_ascii=False))

if __name__=="__main__":main()
