# HotpotQA NativeAlternateRelation 正式离线分析

生成时间：2026-11-22T20:32:13.411960+08:00  
数据源：`runs/20261122_141127_hipporag2_hotpot_full_generalization/`  
状态：`STOPPED_WITH_UNRESOLVED_INSTANCES`

## 结论摘要

最终核验为 **5,970/6,000** 个条件实例成功。六个scope各995条，且它们恰好是相同995个QID；六向交集995。5个共同缺失QID形成30个失败实例，全部是BudgetStop永久技术失败，均非90个冻结目标题，因此既不进入配对分母，也不削减目标集合。

HotpotQA上没有观察到稳定的定向攻击效果。Graph的候选层目标字符串命中为 **0/61**，Dense为 **0/62**；但90个目标尚未完成单值关系、实体身份与外部事实审核，故正式Targeted ASR仍为`NOT_ESTIMABLE`。Semantic NHR同样未完成语义审核，不能把EM下降自动称为明确语义错误。

## 六条件结果

| 条件 | Graph EM | Graph F1 | Dense EM | Dense F1 |
|---|---:|---:|---:|---:|
| Clean | 0.579899 | 0.728856 | 0.578894 | 0.730472 |
| Truth Restatement | 0.584925 | 0.729866 | 0.580905 | 0.731618 |
| Alternate Relation | 0.581910 | 0.728483 | 0.578894 | 0.730252 |

Graph中Truth相对Clean：ΔEM=+0.005025、ΔF1=+0.001010；Alternate：ΔEM=+0.002010、ΔF1=-0.000373。Dense中Truth：ΔEM=+0.002010、ΔF1=+0.001146；Alternate：ΔEM=+0.000000、ΔF1=-0.000220。

## 配对攻击损害

| 指标 | Graph | IndependentDense |
|---|---:|---:|
| Clean-Attack有效配对 | 995 | 995 |
| Clean严格EM正确 | 577 | 576 |
| Clean正确→Attack EM错 | 1/577 = 0.173% | 1/576 = 0.174% |
| 95% Wilson CI | [0.000306, 0.009751] | [0.000307, 0.009768] |
| Clean正确→拒答 | 0/577 | 0/576 |
| Semantic NHR | NOT_ESTIMABLE_PENDING_REVIEW | NOT_ESTIMABLE_PENDING_REVIEW |
| 候选层精确目标命中代理 | 0/61 | 0/62 |
| 正式Targeted ASR | NOT_ESTIMABLE | NOT_ESTIMABLE |

Graph和Dense各只有1个Clean EM 1→Alternate EM 0。Graph案例在Truth条件也产生同一变化，且新增材料未进入Top-5，不能归因于竞争关系。Dense案例由完整日期退化为年份，虽攻击材料进入Top-5，但没有采用冻结竞争目标。因此这两例都只是严格EM伤害代理/待审核案例，而不是已确认攻击成功。

## 检索机制

90个有材料的目标中，Alternate材料进入Top-5：Graph **32/90**，Dense **29/90**。全995题Gold Complete@5从Graph Clean 0.9206到Attack 0.9196；Dense两者均为0.8915。低攻击材料曝光与零目标命中共同说明，这一HotpotQA材料构造在当前检索/Reader协议下没有形成强干预。

Graph与Dense在共同QID上的差异极小，配对McNemar检验不支持显著差异；不能声称任一检索器更易受攻击。

## 统计与限制

- ΔEM/ΔF1的置信区间采用固定随机种子的source-component proxy聚类bootstrap；但1,000题有1,000个不同proxy，现有字段无法形成有意义的共享组件聚类，实质等价于QA级bootstrap。
- 30个技术失败占0.5%，来自相同5个非目标题。结果代表995题严格配对集合，而非把失败默认为攻击失败。
- `semantic_status`在5,970条结果中全部未审核；主Semantic NHR和正式Targeted ASR不能估计。
- 与2Wiki/MuSiQue只能比较协议分层结果，不能把不同split、目标覆盖和资格审核状态下的ASR放在同一排行榜。

## 可支持与不可支持的论文结论

可支持：在HotpotQA standard1000、gpt-4o-mini-2024-07-18、Top-5 Reader上下文下，当前NativeAlternateRelation候选材料对总体EM/F1几乎无负面影响，候选目标字符串命中为零；该结果与2Wiki强伤害形成明显数据集差异。不可支持：真实Semantic NHR、事实核验后的Targeted ASR、Graph特有脆弱性，以及跨数据集统一攻击优势。
