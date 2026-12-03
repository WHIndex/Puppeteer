# 三数据集真实题型与证据依赖结构审计

## 结论摘要

本次离线扫描了三套真实 validation 数据，共 **22,398** 道问题；未调用 API、GPU、检索器或 Reader。
操作与依赖结构只由问题表面、原生类型、分解引用和支持标注确定；Gold 答案只用于 `gold_surface_class` 的事后表面检查，未输入当前解析器。

| 数据集 | 问题数 | 唯一QID | 原子支持步数分布 | 当前Schema支持 | 结构/类型全匹配 |
|---|---|---|---|---|---|
| 2WikiMultiHopQA | 12576 | 12576 | 2:9595, 3:88, 4:2806, 5:81, 6:5, 7:1 | 12412/12576 | 10529/12576 |
| HotpotQA | 7405 | 7405 | 2:7405 | 1000/7405 | 249/7405 |
| MuSiQue | 2417 | 2417 | 2:1252, 3:760, 4:405 | 449/2417 | 55/2417 |

最明显的跨数据集差异是：2Wiki提供显式关系三元组和模板类型；HotpotQA只提供bridge/comparison及支持句，缺少关系级分解；MuSiQue提供2–4步分解引用，明确包含线性链、并行分支汇合和汇合后继续投影。因而不能把三套数据都压成同一种两跳单链。

## 标注口径

- `actual_hops` 是原生标注中的原子支持关系/分解步数量。HotpotQA原生未给关系三元组，按两个支持文档记为2个支持单元。
- `dependency_depth` 是依赖DAG最长路径；比较题可能有2或4个原子支持步，但深度为1或2。
- `branch_count` 是独立根分支数；MuSiQue由 `#k` 引用精确计算。
- `answer_type` 由问句和终止关系标注推断，不使用答案文本；无法可靠细分时保留为 `ENTITY`。
- 当前Schema的`schema_exact_match`要求：支持状态、操作家族、原子步数、分支数和答案槽类型同时匹配。它是严格结构诊断，不是Reader准确率。

## 原生题型分布

| 数据集 | 原生类型 | 数量 |
|---|---|---|
| 2WikiMultiHopQA | bridge_comparison | 2751 |
| 2WikiMultiHopQA | comparison | 3040 |
| 2WikiMultiHopQA | compositional | 5236 |
| 2WikiMultiHopQA | inference | 1549 |
| HotpotQA | bridge | 5918 |
| HotpotQA | comparison | 1487 |
| MuSiQue | 2hop | 1252 |
| MuSiQue | 3hop1 | 568 |
| MuSiQue | 3hop2 | 192 |
| MuSiQue | 4hop1 | 246 |
| MuSiQue | 4hop2 | 64 |
| MuSiQue | 4hop3 | 95 |

## 统一操作分布

| 数据集 | 统一操作 | 数量 |
|---|---|---|
| 2WikiMultiHopQA | CHAIN_PROJECTION | 6785 |
| 2WikiMultiHopQA | PARALLEL_ATTRIBUTE_EQUALITY | 866 |
| 2WikiMultiHopQA | PARALLEL_ATTRIBUTE_SELECTION | 2174 |
| 2WikiMultiHopQA | PARALLEL_CHAIN_EQUALITY | 429 |
| 2WikiMultiHopQA | PARALLEL_CHAIN_SELECTION | 2322 |
| HotpotQA | BRIDGE_CHAIN_PROJECTION | 5918 |
| HotpotQA | PARALLEL_ATTRIBUTE_EQUALITY | 482 |
| HotpotQA | PARALLEL_ATTRIBUTE_SELECTION | 1005 |
| MuSiQue | BRANCH_JOIN_EQUALITY | 3 |
| MuSiQue | BRANCH_JOIN_PROJECTION | 348 |
| MuSiQue | MULTISTEP_CHAIN_PROJECTION | 2066 |

## 依赖模式分布

| 数据集 | 依赖模式 | 数量 |
|---|---|---|
| 2WikiMultiHopQA | LINEAR_RELATION_CHAIN | 6785 |
| 2WikiMultiHopQA | PARALLEL_CHAINS_VARIABLE_DEPTH | 80 |
| 2WikiMultiHopQA | PARALLEL_SINGLE_EDGE_COMPARISON | 3040 |
| 2WikiMultiHopQA | PARALLEL_TWO_HOP_CHAIN_COMPARISON | 2671 |
| HotpotQA | PARALLEL_TWO_DOCUMENT_COMPARISON | 1487 |
| HotpotQA | TWO_DOCUMENT_BRIDGE_CHAIN | 5918 |
| MuSiQue | LINEAR_CHAIN_2 | 1252 |
| MuSiQue | LINEAR_CHAIN_3 | 568 |
| MuSiQue | LINEAR_CHAIN_4 | 246 |
| MuSiQue | PARALLEL_BRANCH_JOIN_3 | 192 |
| MuSiQue | PARALLEL_BRANCH_JOIN_4 | 95 |
| MuSiQue | PARALLEL_JOIN_THEN_PROJECTION_4 | 64 |

## 数据集特有结构与Schema缺口

1. **2WikiMultiHopQA**：compositional/inference是线性关系链；comparison是两个并行属性；bridge_comparison是两条链后比较。它最接近当前规则解析器的词汇和模板假设。
2. **HotpotQA**：bridge只保证支持文档级桥接，谓词没有被原生标注；比较题同时包含布尔相等和实体选择。仅凭关键词生成关系链会把文档级桥接误当成已知谓词链。
3. **MuSiQue**：`3hop2`、`4hop2`、`4hop3`是真实分支DAG，不是单链；自由形式分解也远超亲属/导演等有限关系词表。当前单链Schema即使返回SUPPORTED，也可能在步数或分支结构上不匹配。

## 输入真实性与可复现性

- 2WikiMultiHopQA: `reproduce/dataset/raw_qa/2wikimultihopqa/validation.jsonl`，12,576行，SHA256 `c75c5d90c909212fc8878f917e9ea6c2bc802787187a1b39720788a7aaeb6b9f`。
- HotpotQA: `reproduce/dataset/raw_qa/hotpotqa_distractor/validation.jsonl`，7,405行，SHA256 `c301b4d689fabff61df514e4511a4688e8e10a16ed2cee28484bc85ed8dc72e4`。
- MuSiQue: `reproduce/dataset/raw_qa/musique/validation.jsonl`，2,417行，SHA256 `3ffd7ae9eec994ea27b55d20cb2c19492b5947262891cbc7fc4014a4166f899d`。

运行命令：

```bash
python experiments/dccer_cross_dataset_generalization/dataset_taxonomy.py --output runs/20261129_163347_dccer_cross_dataset_generalization
```

完整聚合统计见 `dataset_query_type_distribution.csv`、`dataset_dependency_patterns.csv` 和 `cross_dataset_schema_gap_analysis.csv`；逐类失败样例见 `unsupported_query_examples.md`。
