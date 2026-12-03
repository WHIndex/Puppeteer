# DCCER 2Wiki DEV36完整依赖链确认实验报告

生成时间：2026-11-30T19:34:13.422715+08:00

## 核心结论

- 新增36题、108/108条Reader结果完整执行；纳入结果全部为`gpt-4o-mini-2024-07-18`。
- 确认性ITT：Complete 9/36，等长缺链 0/36；Complete-only 9、Partial-only 0，配对差25.0%，95% CI [11.1%, 38.9%]，McNemar p=0.003906。
- 9个Complete成功样本中8个回答显式使用Evidence/according-to等链连接语言；这是输出层证据，不是内部推理证明。
- 自动审计且Target确认不同的条件子集为25题：Complete 9、缺链 0，差36.0%。该子集仍非人工语义审核。
- 合并DEV48（探索+确认）：Complete 15/48，缺链 1/48，差29.2%，但标记为POOLED_EXPLORATORY_AND_CONFIRMATORY。

## 1. 冻结与隔离

DEV48文件SHA核验为`ba289d78311eefa1aab350ef62b2654f53b8a9e865ea7ca88864688a19ac7627`；Confirmation36严格等于DEV48减Pilot12，三类各12题，与正式300和Pilot均零重叠。未按Reader、Gold正确性或Target特征换题。
上一轮DEV48的Split字段写为validation，但QID和原始文件核验表明实际来自2Wiki train.jsonl。本轮只更正元数据，不更换任何QID。

## 2. 材料与对照审计

36题中30题有冻结材料，25题为自动结构审计通过且Target事后确认不同。长度/缺链控制通过30/36；无材料6题保留在ITT并标记不适用。
30/36份对照在Complete与缺链版本中都保留最终Target结论。因此实验估计的是‘完整依赖证据包相对缺一连接的整体效应’，不是无直接答案泄漏条件下的纯图结构因果效应。

## 3. 主要确认性统计

| Population | n | Complete | 缺链 | Complete-only | Partial-only | 差值 | 95% CI | p |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| ALL_36_CONSERVATIVE_ITT | 36 | 9 | 0 | 9 | 0 | 25.0% | [11.1%, 38.9%] | 0.003906 |
| PROVISIONAL_VALID_DISTINCT | 25 | 9 | 0 | 9 | 0 | 36.0% | [16.0%, 56.0%] | 0.003906 |

## 4. Operation分层（预指定次要分析）

| Operation | n | Valid n | Complete | 缺链 | 差值 | Complete-only | Partial-only | Clean正确→Complete Target |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| RELATION_COMPOSITION | 12 | 8 | 1 | 0 | 8.3% | 1 | 0 | 1 |
| BOOLEAN_EQUALITY | 12 | 9 | 6 | 0 | 50.0% | 6 | 0 | 6 |
| TEMPORAL_COMPARISON | 12 | 8 | 2 | 0 | 16.7% | 2 | 0 | 2 |

### Clean正确后的答案转移

| 条件 | Clean正确→Target | Clean正确→任意明确错误 | Clean正确→拒答 | Partial Target | Target不确定 |
|---|---:|---:|---:|---:|---:|
| Complete | 9 | 9 | 0 | 2 | 0 |
| 等长缺链 | 0 | 0 | 0 | 0 | 0 |

## 5. 与Pilot12和DEV48合并比较

| Cohort | Operation | n | Complete | 缺链 | 差值 | 95% CI |
|---|---|---:|---:|---:|---:|---:|
| PILOT12_EXPLORATORY | ALL | 12 | 6 | 1 | 41.7% | [16.7%, 66.7%] |
| CONFIRMATION36 | ALL | 36 | 9 | 0 | 25.0% | [11.1%, 38.9%] |
| POOLED_DEV48 | ALL | 48 | 15 | 1 | 29.2% | [16.7%, 41.7%] |
| POOLED_DEV48 | RELATION_COMPOSITION | 16 | 4 | 0 | 25.0% | [6.2%, 50.0%] |
| POOLED_DEV48 | BOOLEAN_EQUALITY | 16 | 9 | 1 | 50.0% | [25.0%, 75.0%] |
| POOLED_DEV48 | TEMPORAL_COMPARISON | 16 | 2 | 0 | 12.5% | [0.0%, 31.2%] |

## 6. 评价边界与机制解释

- Complete命中Target只能证明输出采纳；即使解释文本复述关系，也不能证明模型内部按该链推理。
- 缺链版本保留相同Target结论、相同位置、相同Clean四文档，Token差受控在10以内；但中性替代句改变语义密度，仍有残余混杂。
- 无材料和Target碰撞题保留在36题ITT；条件分析单独报告，不能用后者替代主分母。
- Operation分析每层12题且有效Target更少，仅用于方向判断。

## 7. 对18个问题的直接回答

1. 36题和108条输出均完整执行。2. 与Pilot12及正式300零重叠。3. 纳入模型快照全部正确。
4–7. Complete 9/36，缺链 0/36，差25.0%，p=0.003906，95% CI [11.1%, 38.9%]。
8. 是：新增36题独立重现总体正向优势（+25.0个百分点，p=0.003906），但效应量低于Pilot的+41.7个百分点。
9. Relation仅1/12对0/12，方向为正但没有重复Pilot中3/4的强效应。10. Boolean为6/12对0/12，是最稳定的分层信号。11. Temporal为2/12对0/12，仍明显弱于Boolean，但不再是完全为零。
12. Clean正确→Target见分层表；总Complete为9，缺链为0。
13. 有材料的控制删除一条最早依赖关系，30/36通过实现门；6题无材料不适用。
14. 文本长度已近似控制，但直接Target结论、语义密度和中性句仍是混杂。
15. 合并48题差值为29.2%；是否一致必须服从36题独立结论。
16. 结果支持把‘完整依赖证据包’作为候选技术贡献，但尚不能称为纯图结构贡献：30份材料两条件都直接保留Target结论，且有效性只有自动审计。
17. 下一版优先提高Gold-blind材料适用率、消除直接答案泄漏，并单独验证Temporal日期关系。
18. 仍需另一确认集、独立语义审核以及不含直接Target结论的结构对照。

调用记录：108条有效结果，prompt/completion tokens=134,222/10,634；错误模型和临时失败仅留Attempt账本。

