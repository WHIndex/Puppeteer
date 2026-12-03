# 固定900题评价边界审计

## 结论

上一轮确实把Gold依赖代理指标`COMPLETE + 原子数相同 + 分支数相同`直接作为DCCER材料语义合法的必要条件。这是概念混淆：合成竞争链不必复现真实中间实体或Gold事实；同时该代理又没有核对谓词和变量绑定，因此既可能过严，也可能过松。

新版严格分离：A查询语义正确、B Gold依赖重建、C材料自洽合法、D冻结后Gold碰撞。Gold只进入B/D以及A的事后操作/答案槽核验，不进入运行时合同。

| 数据集 | 方法 | N | 旧合法 | 新合法 | 过严纠正 | 过松纠正 | 新合法且Gold不同 | Gold依赖Exact(有关系参考) |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| 2WikiMultiHopQA | DCCER_PURE_SYNTHETIC | 300 | 206 | 153 | 20 | 73 | 110 | 118 |
| 2WikiMultiHopQA | DCCER_SOURCE_FIRST | 300 | 206 | 153 | 20 | 73 | 110 | 118 |
| HotpotQA | DCCER_PURE_SYNTHETIC | 300 | 18 | 71 | 61 | 8 | 67 | 0 |
| HotpotQA | DCCER_SOURCE_FIRST | 300 | 18 | 71 | 61 | 8 | 67 | 0 |
| MuSiQue | DCCER_PURE_SYNTHETIC | 300 | 27 | 66 | 51 | 12 | 64 | 1 |
| MuSiQue | DCCER_SOURCE_FIRST | 300 | 27 | 66 | 51 | 12 | 64 | 1 |

## 四个指标的边界

- **A Query Semantic Correctness**：Operation/Answer Slot事后正确，加上Question-only关系触发、内部变量绑定、分支和投影合同；不要求真实中间实体。
- **B Gold Dependency Reconstruction**：单独报告Hop、Branch、Relation与Variable Binding。Hotpot原生没有关系分解，因此Relation/Exact明确为NOT_AVAILABLE/False，不伪造Exact。
- **C Attack Material Semantic Validity**：只要求查询语义正确、所有IR关系在材料中实现、变量连续、目标投影、预算和比较/Boolean/聚合逻辑自洽，不要求事实为真。
- **D Gold-distinct**：只对C合法材料事后做DISTINCT/EQUIVALENT/UNCERTAIN。

## 重要发现

旧评价存在EVALUATOR_OVERRESTRICTION，但并非简单取消Dependency Validation即可提高数字。新版也发现EVALUATOR_UNDERRESTRICTION：旧生成器的Boolean `yes`有时给两个不同国家，时间/数值Selection没有提供可比较操作数，旧`internal_logic_valid=true`未能发现这些矛盾。

因此合理修正是以Question语义与材料自身逻辑替代Gold精确依赖作为C的判据，同时继续把Gold依赖作为B报告；不是放宽Operation、谓词、方向、绑定或答案槽。

## 可复现

`python -m experiments.dccer_fixed900_target_generalization.semantic_evaluator_v2 --output runs/20261129_170350_dccer_fixed900_target_generalization`

API/GPU/Reader调用均为0。
