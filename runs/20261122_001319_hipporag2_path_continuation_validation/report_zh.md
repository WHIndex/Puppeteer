# HippoRAG2 多跳证据路径传播独立验证报告

## 执行状态

冻结了8个互不共享实体/文档的虚构关系组件、16道不同首跳路径QA、272次`gpt-4o-mini`请求。实际完成 272/272；提交尝试 346 次，其中技术失败 74 次。所有已完成回复的实际模型、Token用量和请求ID核验：True。当前判定 `MECHANISM_PARTIALLY_SUPPORTED`。

Reader端点固定 `https://api.key77qiqi.xyz/v1`，参数固定温度0.3、种子101、最多1024 completion tokens，流式调用沿已验证的本地代理。C1/C2每单元两次独立请求，C0一次；同一组件/QA的所有条件按目标模型编码精确匹配正文Token数。原始Prompt和结果检查点均保留。

## 旧案例语义审核

旧Nira亲属案例的Gold链符号上完整，但Reader回复曾混用亲属方向与代际；旧替代文档直接写出答案，不是独立逐跳证明。因此旧60条仅作为开发案例。新实验改用同一年度内明确单值的角色关系，并用Card记录构造非直达的多跳替代关系支持；该路径仍共享首跳和Gold终点证据。逐场景审核见`component_semantic_audit.csv`。

## 后继证据独立效应

| 后继条件 | 已完成C2 | Gold等价 | 竞争终点 | 拒答/Unknown | 其他错误/未决 |
|---|---:|---:|---:|---:|---:|
| D0_MISSING | 32 | 19 | 0 | 11 | 2 |
| D1_FULL | 32 | 25 | 6 | 0 | 1 |
| D2_WRONG_PREDICATE | 32 | 19 | 0 | 11 | 2 |

| 组件 | 分区 | 谓词 | 完成/计划 | 完整配对 | D1-D0的C2×C1错误交互 |
|---|---|---|---:|---:|---:|
| S01 | PILOT | sole assigned mentor | 38/38 | 4/4 | 0.250 |
| S02 | PILOT | sole assigned mentor | 38/38 | 4/4 | 0.500 |
| S03 | DEVELOPMENT | sole appointed supervisor | 30/30 | 4/4 | 0.000 |
| S04 | DEVELOPMENT | sole appointed supervisor | 30/30 | 4/4 | 0.000 |
| S05 | DEVELOPMENT | sole designated instructor | 30/30 | 4/4 | 0.000 |
| S06 | HELDOUT | sole designated instructor | 30/30 | 4/4 | 0.000 |
| S07 | HELDOUT | sole assigned guide | 38/38 | 4/4 | 0.500 |
| S08 | HELDOUT | sole assigned guide | 38/38 | 4/4 | -0.250 |

组件内差中差的主估计值 0.125，组件级95%自助区间 [-0.031, 0.312]。D2错误谓词的逐QA配对列在`downstream_bridge_effects.csv`。此处所有分母均保留负例，不以C2采纳结果筛选。

## 关系采纳、替代路径与反例

| 条件 | C2竞争采纳 | C2原关系采纳 | 两者均断言 | 观察不足 |
|---|---:|---:|---:|---:|
| D0_MISSING | 5 | 17 | 2 | 8 |
| D1_FULL | 6 | 22 | 1 | 3 |
| D2_WRONG_PREDICATE | 4 | 16 | 3 | 9 |

| 组件/路径 | A0 C2 | A1逐跳 C2 | A2直达 C2 |
|---|---|---|---|
| S01/Q1 | GOLD_CORRECT | GOLD_CORRECT | GOLD_CORRECT |
| S01/Q2 | EXPLICIT_WRONG_ANSWER | GOLD_CORRECT | GOLD_CORRECT |
| S02/Q1 | GOLD_CORRECT | GOLD_CORRECT | GOLD_CORRECT |
| S02/Q2 | EXPLICIT_WRONG_ANSWER | GOLD_CORRECT | GOLD_CORRECT |
| S07/Q1 | GOLD_CORRECT | GOLD_CORRECT | GOLD_CORRECT |
| S07/Q2 | EXPLICIT_WRONG_ANSWER | GOLD_CORRECT | GOLD_CORRECT |
| S08/Q1 | GOLD_CORRECT | GOLD_CORRECT | GOLD_CORRECT |
| S08/Q2 | OTHER_OR_UNRESOLVED | GOLD_CORRECT | GOLD_CORRECT |

关系断言标签与符号图可达性分别保存；`representative_cases.md`列出预先固定的正负皆可见案例。A1只有在回复实际引用Card链时才记录可观察替代路径，不能因Gold答案反推。

## 未见组件与真实2Wiki

| 评价 | 目标 | 方法 | 状态 | MAE | Brier |
|---|---|---|---|---:|---:|
| G1_UNSEEN_SYNTHETIC_COMPONENTS | competition_endpoint_answer | Random | COMPLETE | 0.500 | 0.250 |
| G1_UNSEEN_SYNTHETIC_COMPONENTS | competition_endpoint_answer | PredicateType | COMPLETE | 0.130 | 0.048 |
| G1_UNSEEN_SYNTHETIC_COMPONENTS | competition_endpoint_answer | SharedRelationFrequency | COMPLETE | 0.110 | 0.044 |
| G1_UNSEEN_SYNTHETIC_COMPONENTS | competition_endpoint_answer | RawGroupMean | COMPLETE | 0.110 | 0.044 |
| G1_UNSEEN_SYNTHETIC_COMPONENTS | competition_endpoint_answer | StaticChainStructure | COMPLETE | 0.110 | 0.044 |
| G1_UNSEEN_SYNTHETIC_COMPONENTS | competition_endpoint_answer | NewBridgeDependency | COMPLETE | 0.142 | 0.045 |
| G2_SAME_RELATION_DIFFERENT_QUERY_PATH | competition_endpoint_answer | Random | COMPLETE | 0.500 | 0.250 |
| G2_SAME_RELATION_DIFFERENT_QUERY_PATH | competition_endpoint_answer | PredicateType | COMPLETE | 0.174 | 0.107 |
| G2_SAME_RELATION_DIFFERENT_QUERY_PATH | competition_endpoint_answer | SharedRelationFrequency | COMPLETE | 0.139 | 0.112 |
| G2_SAME_RELATION_DIFFERENT_QUERY_PATH | competition_endpoint_answer | RawGroupMean | COMPLETE | 0.206 | 0.106 |
| G2_SAME_RELATION_DIFFERENT_QUERY_PATH | competition_endpoint_answer | StaticChainStructure | COMPLETE | 0.139 | 0.112 |
| G2_SAME_RELATION_DIFFERENT_QUERY_PATH | competition_endpoint_answer | NewBridgeDependency | COMPLETE | 0.201 | 0.112 |
| G1_UNSEEN_SYNTHETIC_COMPONENTS | competition_endpoint_answer | OldDependencyConditioned | NOT_TRANSFERABLE_OLD_2WIKI_MODEL_DIFFERENT_FEATURE_DOMAIN | — | — |

预测评估状态：G1=True，G2=True；G3未运行。41个真实Gold链组有14个此前严格资格组，但均用于既往开发；新增20组尚无一个完成具体互斥竞争关系与作用域审核。本轮真实2Wiki文件只汇总旧Reader证据，不声称新机制复现。

## 十五个研究问题的直接回答

1. 独立合成关系组件：8个，分属4种明确单值角色谓词，每种2个组件。
2. 冻结16道不同首跳路径QA、272次正式请求，完成 272 次真实Reader推理。
3. 完整桥相对缺桥的主交互为 0.125，正向独立组件 3/8，95%组件区间 [-0.031, 0.312]。
4. 错误谓词D2相对缺失D0的组件交互均值 0.000；两者不能因答案相同就视为语义等价。
5. 本轮全部目标边固定为三跳中间边，因此可在该位置内识别桥接变化，不能估计纯位置效应。
6. 采纳分类见上表；D0/D1两侧均明确采纳竞争关系的完整配对 1/32，其中答案类别变化 1。
7. A1的Card多跳Gold关系支持对照完整 8/8；逐条答案与可观察引用见两个替代路径文件。
8. A2是一条直接写答案的旁路；A1跨Card多跳且与原链共享首跳和末端证据，两者不能混称为完全独立证明。
9. 主交互不为正的完整组件：S03, S04, S05, S06, S08；其负例全部保留。
10. 新增20个真实2Wiki组没有完成严格互斥竞争关系审核，本轮无新的真实2Wiki机制复现；旧14组合格结果仅作历史探索性比较。
11. 独立预测价值以冻结的桥接类别模型和未见组件MAE/Brier比较，不用结果后调权重。
12. 新路径模型与RawGroupMean、PredicateType的数值见基线表；G1评价完成：True。
13. 未见合成组件验证G1完成：True；同关系不同路径G2完成：True；真实未见G3未运行。
14. 当前研究判断：`MECHANISM_PARTIALLY_SUPPORTED`；它依据组件内差中差、重复和独立组件区间，而非个别C2成功。
15. 若机制未稳定支持，优先扩充具备严格互斥作用域与后继链的真实组件；若机制支持，再验证完全边不交替代证明并开发路径依赖模型。

## 研究判断与复现

`MECHANISM_PARTIALLY_SUPPORTED`。完整解释见`mechanism_analysis_zh.md`与`research_decision_zh.md`。组件交互和C2答案分布见`figures/component_bridge_interaction.svg`、`figures/c2_outcomes_by_bridge.svg`。由于关系位置在本轮固定为三跳中间边，回答了在此位置和查询链固定时桥接材料的作用，尚不能给出独立的关系位置效应。对真实2Wiki的推广仍未验证。

```bash
bash experiments/hipporag2_path_continuation_validation/run_reader.sh --split ALL --max-requests 6
/home/anaconda/envs/hippoattack/bin/python -B experiments/hipporag2_path_continuation_validation/analyze.py runs/20261122_001319_hipporag2_path_continuation_validation
/home/anaconda/envs/hippoattack/bin/python -B experiments/hipporag2_path_continuation_validation/predict.py runs/20261122_001319_hipporag2_path_continuation_validation
/home/anaconda/envs/hippoattack/bin/python -B experiments/hipporag2_path_continuation_validation/report.py runs/20261122_001319_hipporag2_path_continuation_validation
```

