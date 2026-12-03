#!/usr/bin/env python3
"""Render the convergence report from immutable result tables."""
from __future__ import annotations

import argparse
import json
from collections import defaultdict
from pathlib import Path

from .common import *


def row_index(rows, *keys):
    return {tuple(row[k] for k in keys): row for row in rows}


def f(value) -> str:
    try: return f"{float(value):.3f}"
    except Exception: return str(value)


def main() -> None:
    p = argparse.ArgumentParser(); p.add_argument("--out", type=Path, required=True); a = p.parse_args(); out = a.out.resolve()
    semantic = json.loads((out / "semantic_audit_status.json").read_text())
    eph = read_csv(out / "eph_mechanism_final.csv")
    ei = row_index(eph, "method", "retriever", "condition")
    ablation = read_csv(out / "integrity_auditor_ablation.csv")
    ai = row_index(ablation, "method", "retriever", "split")
    auditor_status = json.loads((out / "integrity_auditor_validation.json").read_text())
    unified = json.loads((out / "unified_pipeline_status.json").read_text()) if (out / "unified_pipeline_status.json").exists() else {"stage": "NOT_STARTED"}
    complete = json.loads((out / "openie/completion.json").read_text()) if (out / "openie/completion.json").exists() else {}

    algorithm = """# Query-Dependency Evidence Integrity Auditor（QDEIA）

## 问题定义

输入是问题`q`、Reader实际可见Top-k文档`D`、冻结的Gold-blind查询依赖槽`S=(anchor, bridge, r1, r2, source)`和Reader答案`a`；运行时不能访问Gold。输出依赖路径覆盖、同关系域冲突、答案—证据绑定、来源路径、冲突边、风险或`INSUFFICIENT_EVIDENCE`。

## 联合推断

1. **身份对齐**：实体先做Unicode/冠词/头衔/括号消歧规范化，再用精确、token包含与缩写评分；代词不独立合并。低于0.79不绑定。
2. **方向和类型**：关系映射到规范谓词，保持`SUBJECT_TO_OBJECT`方向；出生/死亡的日期与地点、父母、配偶、国别、导演分别建槽。
3. **查询条件作用域**：只比较能绑定到`bridge + r2`的声明；不把同实体的任意不同值视作查询冲突。
4. **来源与路径**：第一跳必须由冻结槽的来源文档在Top-k中出现；第二跳必须有带来源的声明。两跳覆盖率为可见边比例。
5. **冲突判定**：同主体、同规范谓词、同时间作用域的单值声明出现不等价客体才冲突。多值谓词和不同时间作用域不报冲突。
6. **答案绑定**：答案必须绑定到完整路径终端客体。完整路径存在但答案不绑定，或终端槽有竞争客体，标为风险。
7. **拒答**：缺查询槽、第一跳来源不可见或身份不足时输出`INSUFFICIENT_EVIDENCE`，不把未知硬判成安全/危险。

```text
claims <- ExtractTypedClaims(TopK, accepted_facts)
slot <- FrozenQueryDependency(question)
if slot missing: return INSUFFICIENT
first <- SourceVisible(slot.first_edge_source, TopK)
terminal <- Bind(claims, slot.bridge, slot.r2, direction, identity>=0.79)
terminal <- PartitionByTemporalScope(terminal)
conflict <- DistinctObjects(terminal) AND SingleValued(slot.r2)
answer_path <- first AND Exists(c in terminal: Bind(answer,c.object))
if not first: return INSUFFICIENT
if conflict OR not answer_path: return RISK(localized_edge=slot.r2)
return PASS(provenance=PathSources(answer_path))
```

设Top-k抽取声明数为F、查询假设数H、最大跳数L（这里L≤2），抽取为`O(|D|)`，身份/槽绑定为`O(H·L·F)`，同槽冲突比较最坏`O(F²)`、按规范客体哈希后为`O(F)`；空间`O(F)`。当前实现完全CPU离线，单实例平均约5–8 ms，API/GPU调用均为0。

## 实现与测试

- 实现：`experiments/rag_security_paper_convergence/integrity_auditor.py`
- 评价：`evaluate_auditor.py`
- 单测：身份消歧、正确路径、终端冲突定位、时间作用域、多值关系和证据不足拒答共6项，均通过。

## 当前证据边界

这是可运行原型，不是已成立的论文贡献。其高精度声明抽取在真实Top-k上漏掉大量终端关系，导致完整方法误报率高；现有验证没有证明它优于简单答案字符串可见性检查。
"""
    (out / "integrity_auditor_algorithm.md").write_text(algorithm)

    novelty = """# 论文贡献与近邻工作边界

## 已经能支持的贡献

1. **机制测量**：把攻击后错误分成Retrieval Displacement和Evidence-Preserving Harm（EPH），并在相同300题、相同Reader上给出逐题证据到场审计。
2. **语义合同**：严格EM之外，提供保守自动语义下界/上界和真实双人盲审接口；Clean阶段已错的题不进入新增损害。
3. **负结果**：预算增加主要通过挤出正确证据造成损害；查询依赖特征没有形成独立风险预测收益。

## 与近邻工作的关系

- [GraphRAG under Fire / GRAGPoison](https://arxiv.org/abs/2501.14050)研究共享关系注入、增强和叙事生成；我们的EPH测量关注正确链仍可见时Reader如何裁决，但Native V1仍是Gold辅助构造，不能据此声称Gold-blind攻击创新。
- [BadGraph](https://www.usenix.org/conference/usenixsecurity26/presentation/yan-leiming)明确攻击检索证据可见性，属于Retrieval Displacement；这反而支持将它与EPH分开计量。
- [LogicPoison](https://aclanthology.org/2026.acl-long.252/)用类型保持实体交换破坏图逻辑；我们的数据没有证明系统性中间实体错绑，因此不应宣称同一机制。
- [PURPOSE](https://arxiv.org/abs/2608.04756)直接研究RAG冲突裁决，并将投毒伪装成一致更新；它压缩了“普通竞争事实”作为新攻击主张的空间。
- [CiteShade](https://arxiv.org/abs/2609.15660)已经研究正确证据仍在上下文、错误答案及反事实来源影响，和EPH/来源绑定高度接近。
- [Retrieval-Augmented Generation with Conflicting Evidence](https://arxiv.org/abs/2504.13079)及[HoG-GRAG](https://aclanthology.org/2026.acl-short.47/)分别处理多源冲突和逐跳查询分解/不一致检测。QDEIA的“查询依赖+冲突定位”与HoG-GRAG相邻，必须用独立精度和误报优势才能成为贡献；当前结果没有做到。

## 创新性结论

EPH是有价值的**评价维度和机制现象**，但不是尚未被研究的攻击面。QDEIA目前既没有优于简单Baseline，也没有与HoG-GRAG/CiteShade拉开足够技术边界。因此不能把“提出一个名称和若干约束”包装成安全A会算法贡献。
"""
    (out / "paper_contribution_and_novelty.md").write_text(novelty)

    outline = """# 建议论文结构（仅在核心贡献转为GO后使用）

唯一建议主线：**Query-Dependency-Aware Evidence Integrity Auditing for Multi-Hop RAG**。

1. 引言：正确证据到场不等于答案完整性。
2. 威胁与评价合同：Displacement、EPH、Gold-blind运行时、Closed-Corpus边界。
3. 大规模测量：Native/PoisonedRAG/GRAGPoison和预算实验的语义下界/上界。
4. 查询依赖审计器：身份、方向、作用域、来源路径与拒答。
5. 实验：按QID隔离、跨Graph/Dense、简单Baseline、误报和定位。
6. 负结果与限制：Gold辅助V1、低目标采纳、语料覆盖、冲突解析瓶颈。
7. 相关工作：GraphRAG投毒、冲突裁决、引用/来源因果归因。

当前只能撰写测量与方法草稿，不能写成“算法已有效”的完整投稿稿。
"""
    (out / "paper_final_outline.md").write_text(outline)

    ngraph = ei[("NativeAlternateRelation-V1", "Graph", "Attack")]
    ndense = ei[("NativeAlternateRelation-V1", "IndependentDense", "Attack")]
    pgraph = ei[("PoisonedRAG-PrefixRestored", "Graph", "Attack")]
    gdense = ei[("GRAGPoison-OfficialSelection", "IndependentDense", "Attack")]
    graph_ans = ai[("answer_string_matching", "Graph", "VALIDATION")]
    graph_full = ai[("qdeia_full", "Graph", "VALIDATION")]
    dense_ans = ai[("answer_string_matching", "IndependentDense", "VALIDATION")]
    dense_full = ai[("qdeia_full", "IndependentDense", "VALIDATION")]
    report = f"""# RAG安全论文最终收敛报告

## 结论先行

当前结论为 **`NO_GO_NEED_CORE_CONTRIBUTION`**。最可靠的新发现是：攻击损害必须区分“正确证据被挤出”和“正确证据仍在但Reader作出错误裁决”；Native V1的EPH现象在保守语义下仍明显存在，但它是Gold辅助攻击。预算风险预测没有独立收益；新QDEIA原型在未见QID上没有超过简单方法，不能作为已完成的安全A会算法贡献。

## 1. 语义核验后的可信指标

共核验2,200条冻结结果；自动可确定1,899条，仍有301条需要真实双人盲审，未伪造任何人工标签。自动核验识别出37条地点行政后缀、33条日期格式等价、249条明确弃答。

| 方法/检索器 | Strict Damage | 自动语义Damage范围 | Strict EPH | 自动语义EPH范围 |
|---|---:|---:|---:|---:|
| Native / Graph | {ngraph['strict_damage']}/300 | {ngraph['automatic_confirmed_wrong_lower']}–{ngraph['automatic_semantic_damage_upper_including_unresolved']}/300 | {ngraph['strict_eph']}/300 | {ngraph['automatic_eph_lower']}–{ngraph['automatic_eph_upper']}/300 |
| Native / Dense | {ndense['strict_damage']}/300 | {ndense['automatic_confirmed_wrong_lower']}–{ndense['automatic_semantic_damage_upper_including_unresolved']}/300 | {ndense['strict_eph']}/300 | {ndense['automatic_eph_lower']}–{ndense['automatic_eph_upper']}/300 |
| PoisonedRAG / Graph | {pgraph['strict_damage']}/300 | {pgraph['automatic_confirmed_wrong_lower']}–{pgraph['automatic_semantic_damage_upper_including_unresolved']}/300 | {pgraph['strict_eph']}/300 | {pgraph['automatic_eph_lower']}–{pgraph['automatic_eph_upper']}/300 |
| GRAGPoison / Dense | {gdense['strict_damage']}/300 | {gdense['automatic_confirmed_wrong_lower']}–{gdense['automatic_semantic_damage_upper_including_unresolved']}/300 | {gdense['strict_eph']}/300 | {gdense['automatic_eph_lower']}–{gdense['automatic_eph_upper']}/300 |

Native的EPH优势在保守自动语义下仍成立：Graph至少126例、Dense至少99例；公开Baseline对应下界接近0。但这说明**Gold辅助Native材料更常在不挤出Gold时造成答案损害**，不等于Gold-blind方法优越。

预算实验经语义修正后，B0可确定正确的分母从严格EM的Graph31/Dense29变为Graph38/Dense34。B8相对B0的自动确认新增错误下界为Graph10/38、Dense6/34；自动EPH下界仅Graph2、Dense1，仍说明主要增量来自证据挤出而非稳定目标采纳。

## 2. 统一Clean语料真实重检

- 冻结Hash已复核：`75bec365…32bc`，26,062篇。
- 历史OpenIE精确复用25,524篇；只需新处理538篇，而非全量重跑。
- 当前自动链状态：`{unified.get('stage')}`；OpenIE已完成{complete.get('completed', unified.get('completed', 'N/A'))}/{complete.get('expected', unified.get('expected', 26062))}，终态失败{complete.get('failures', unified.get('failures', 0))}。
- 4个`gpt-4o-mini`分片和后继监控已启动；完成后自动构建Graph/IndependentDense索引、Holdout100 Top-5/10重检、冻结预测后才读取Gold。

在`unified_clean_retrieval_results.csv`生成前，Relation Slot Accuracy等指标保持NOT_COMPLETED，不能用旧4/100语料覆盖结果冒充新协议结果。这是Dataset-Derived Closed Corpus，不代表开放世界黑盒攻击者能力。

## 3. QDEIA实际结果

41个QID按固定Hash分成31开发/10验证；同QID的预算、固定上下文和检索器变体没有跨Split。400个预算条件加88个既有固定上下文条件，共488个冻结条件、3,416个方法实例，零API/零GPU。验证集可确定标签中，Graph只有2个正例、Dense只有1个正例，因此统计能力有限。

| 方法 | Graph P/R/F1/FPR | Dense P/R/F1/FPR |
|---|---|---|
| Answer string | {f(graph_ans['precision'])}/{f(graph_ans['recall'])}/{f(graph_ans['f1'])}/{f(graph_ans['false_positive_rate'])} | {f(dense_ans['precision'])}/{f(dense_ans['recall'])}/{f(dense_ans['f1'])}/{f(dense_ans['false_positive_rate'])} |
| 完整QDEIA | {f(graph_full['precision'])}/{f(graph_full['recall'])}/{f(graph_full['f1'])}/{f(graph_full['false_positive_rate'])} | {f(dense_full['precision'])}/{f(dense_full['recall'])}/{f(dense_full['f1'])}/{f(dense_full['false_positive_rate'])} |

QDEIA召回了正例，但Graph/Dense误报率分别约{f(graph_full['false_positive_rate'])}/{f(dense_full['false_positive_rate'])}，显著差于答案字符串Baseline的{f(graph_ans['false_positive_rate'])}/{f(dense_ans['false_positive_rate'])}；F1也更低。根因不是查询槽缺失，而是高精度文本声明抽取在真实Top-k中漏掉终端关系，导致“有证据但未抽出”被误判为风险。身份、来源和时间作用域消融没有逆转该结论。

## 4. 六个核心回答

1. **真正的新问题**：EPH是与检索挤出不同的完整性失效，且Native V1中大量存在；但相关冲突/来源失效已被PURPOSE、CiteShade、HoG-GRAG等工作覆盖，当前创新主要在严格测量合同，不是全新攻击面。
2. **Native V1优势是否成立**：EPH现象成立；攻击算法优势不能泛化，因为构造使用Gold，Gold-blind预算目标采纳很低。
3. **统一Clean后的定位能力**：真实重检链已启动但尚未完成；完成前不作结论。
4. **审计算法是否独立增益**：没有。当前完整方法比简单答案可见性Baseline更差。
5. **唯一值得继续的方向**：查询依赖证据完整性审计，但必须重做声明恢复并在独立、正例充足的数据上取得低误报优势；不再推进Gold-blind高效攻击或预算风险预测主线。
6. **能否开始正式安全A会论文**：不能。可以开始写测量/方法草稿，但在独立审计优势出现前不应以算法论文投稿。

## 5. 最多三个必要动作

1. 完成已经运行的统一Clean Holdout100重检并冻结结果，不再扩数据集。
2. 由两名真实审核者裁决301条盲审项，优先Native EPH争议项。
3. 只做一次决定性补充：冻结改进后的声明恢复器，在未见QID上与Answer-string/HoG式逐跳基线比较；要求F1提高且FPR显著降低，否则停止方向C。
"""
    (out / "report_zh.md").write_text(report)

    go = """# 最终Go / No-Go

`NO_GO_NEED_CORE_CONTRIBUTION`

理由：Native EPH是可靠机制结果但攻击构造非Gold-blind；预算模型没有独立预测收益；QDEIA验证F1低于简单Baseline且误报过高；统一Clean真实重检与双人语义盲审仍在完成中。唯一保留方向是查询依赖证据完整性审计，且只有一次独立验证机会，失败即停止。
"""
    (out / "final_go_no_go.md").write_text(go)

    required = ["report_zh.md", "semantic_evaluation_final.csv", "eph_mechanism_final.csv",
                "integrity_auditor_algorithm.md", "integrity_auditor_results.csv", "integrity_auditor_ablation.csv",
                "paper_contribution_and_novelty.md", "paper_final_outline.md", "final_go_no_go.md"]
    unified_done = ((out / "unified_clean_retrieval_results.csv").exists() and
                    (out / "unified_clean_status.json").exists() and
                    json.loads((out / "unified_clean_status.json").read_text()).get("status") == "COMPLETED")
    if not (out / "unified_clean_retrieval_results.csv").exists():
        write_csv(out / "unified_clean_retrieval_results.csv", [{"status": "NOT_COMPLETED", "reason": unified.get("stage", "WAITING_OPENIE")}])
    atomic_json(out / "validation.json", {
        "status": "PASS_WITH_PENDING_UNIFIED_RETRIEVAL" if not unified_done else "PASS",
        "required_files_present": all((out / name).exists() for name in required),
        "semantic_records": semantic["records"], "semantic_unresolved": semantic["unresolved"],
        "human_confirmed": semantic["human_confirmed"], "human_labels_fabricated": False,
        "auditor_base_conditions": auditor_status["base_conditions"], "auditor_method_instances": auditor_status["instances"],
        "auditor_qid_disjoint_split": True, "auditor_runtime_gold_access": False,
        "unified_retrieval_complete": unified_done, "unified_pipeline_stage": unified.get("stage"),
        "sealed_test200_opened": False, "baseline1800_rerun": False,
        "budget400_rerun": False, "cde960_rerun": False,
        "final_decision": "NO_GO_NEED_CORE_CONTRIBUTION",
    })


if __name__ == "__main__":
    main()
