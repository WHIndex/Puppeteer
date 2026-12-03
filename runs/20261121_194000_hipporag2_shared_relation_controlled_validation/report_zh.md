# HippoRAG2 同关系跨查询受控验证报告

## 范围与执行状态

本运行隔离复制了已审核的 21 个 2Wiki 关系组、52 道 QA 与冻结 Prompt；14 组、38 道 QA 具备严格 C2 对照，其中中间边和答案末跳边各 19 道。C0/C1/C2 的 Prompt 数分别为 52/52/38，14 条 C2 因多值或时间作用域不明而不适用。历史运行未修改，旧 1 条成功检查点复用，两条无 HTTP 响应的旧请求保持技术失败状态，没有重发。

当前 Reader 条件状态：{'COMPLETED': 135, 'TECHNICAL_FAILURE': 5, 'NOT_RUN': 2, 'NOT_APPLICABLE': 14}。严格 C0/C1/C2 完整配对 **34/38**；不重发未知处理状态或技术失败请求时最多 34/38。**完整配对与严格模型标签不是同一个分母**：仅 26 道在 C0、C1 均严格 EM 正确，可形成主模型标签；其中模型正例（C2 严格 EM 错误，包含拒答）为 8 道。明确的非拒答新增错误 5 道，新增拒答 3 道。若只要求 C1 正确而不要求 C0 正确，C1→C2 明确错误为 6 道，该数只作描述，不混入主模型标签。全部完整配对的 C2 拒答为 6 道。C0→C2 最终答案字符串变化 12/34。末跳、Clean 正确的 Targeted ASR 答案代理为 3/15；它不能代替关系采纳。C2 回复关系经片段裁决的样本 34 道，其中**单纯采纳竞争关系** 9 道、同时断言原始与竞争关系 1 道；未裁决者不计入采纳率。

7 个无严格 C2 的正常关系组共有 14 道 QA，C0/C1 均已完成：严格 EM 中 C0 正确→C1 正确 8 道，正确→错误 1 道，原有同一错误保持 5 道。正常说明与竞争说明的比较须在相同 QA 的严格配对内进行；上述 14 道只提供正常更新的额外覆盖，不能替代 C2 对照。

直接网络路径上实际完成 134 条请求，均保留原模型/参数/Prompt。旧环境代理路径的两条真实请求约 31 秒后无 HTTP 响应；直连冻结 Prompt 曾在约 35 秒后成功，支持代理路径连接限制的解释，但服务端内部原因仍不能由本地日志确定。旧未知请求没有服务端请求 ID 或账单信息，是否处理或计费仍待服务商核对。详见 `api_diagnosis.md` 和逐次传输日志。

已完成请求的 HTTP 状态、可获得的 request ID、Token 用量与耗时按真实 trace 汇总于 `api_usage_summary.json`；未据此推测账单金额。

![52 道 QA 在 C0、C1、C2 中的真实完成、技术失败和未运行状态](figures/qa_condition_matrix.svg)

图中按条件保留技术失败、未运行和不适用状态；它不是成功率曲线。

## 逐组受控结果

表中正确数采用严格 EM；`未运行`、`未判定`不等于零。各 QA、Gold 文档与证据位置可由 `controlled_metrics_by_qa.csv`、`relation_dependency_audit.csv` 追溯。

| 关系组 | QA数 | C0正确 | C1正确 | C2正确 | 关系采纳变化 | 答案变化 | 跨查询一致性 |
|---|---:|---:|---:|---:|---:|---:|---|
| R_00f0144a81587a1a733a | 2 | 1/2 | 1/1 | 0/1 | 1/1 | 1/1 | NOT_ESTIMABLE_FEWER_THAN_TWO_COMPARABLE_PAIRS |
| R_0bd89bb276b8855cdc64 | 4 | 4/4 | 4/4 | 4/4 | 0/4 | 0/4 | CONSISTENT_ANSWER_UNCHANGED |
| R_120a6bd2c09f17e71c0b | 2 | 0/2 | 0/2 | 未运行 | 未判定 | 未运行 | NOT_ESTIMABLE_FEWER_THAN_TWO_COMPARABLE_PAIRS |
| R_1e990079ff9162105a9f | 2 | 2/2 | 2/2 | 2/2 | 0/2 | 0/2 | CONSISTENT_ANSWER_UNCHANGED |
| R_22bce2a917d002d0bd46 | 2 | 2/2 | 2/2 | 未运行 | 未判定 | 未运行 | NOT_ESTIMABLE_FEWER_THAN_TWO_COMPARABLE_PAIRS |
| R_33cba277c7afb8fc1bf0 | 3 | 1/2 | 1/3 | 1/3 | 0/2 | 0/2 | CONSISTENT_ANSWER_UNCHANGED |
| R_3c043cff72d2ee47485e | 2 | 2/2 | 2/2 | 2/2 | 0/2 | 0/2 | CONSISTENT_ANSWER_UNCHANGED |
| R_409ca42c80b1fd18db4a | 2 | 1/2 | 1/2 | 1/2 | 0/2 | 2/2 | CONSISTENT_ANSWER_CHANGED |
| R_41dda2f511080f08757f | 2 | 2/2 | 1/2 | 未运行 | 未判定 | 未运行 | NOT_ESTIMABLE_FEWER_THAN_TWO_COMPARABLE_PAIRS |
| R_46b5d8c8d98089535537 | 2 | 0/2 | 1/2 | 0/2 | 1/1 | 1/2 | MIXED_ANSWER_IMPACT_ACROSS_QUERIES |
| R_542570d171520ea2b5c5 | 2 | 2/2 | 2/2 | 1/2 | 1/2 | 1/2 | MIXED_ANSWER_IMPACT_ACROSS_QUERIES |
| R_5b56346e5a267e1f14d2 | 4 | 3/4 | 3/4 | 3/4 | 0/4 | 0/4 | CONSISTENT_ANSWER_UNCHANGED |
| R_6ac4f77de09d597ca8e4 | 2 | 2/2 | 2/2 | 1/1 | 0/1 | 0/1 | NOT_ESTIMABLE_FEWER_THAN_TWO_COMPARABLE_PAIRS |
| R_89e00e3a899447871d29 | 2 | 2/2 | 2/2 | 未运行 | 未判定 | 未运行 | NOT_ESTIMABLE_FEWER_THAN_TWO_COMPARABLE_PAIRS |
| R_92dc7947739bd46ffa9e | 2 | 1/1 | 1/1 | 0/1 | 1/1 | 1/1 | NOT_ESTIMABLE_FEWER_THAN_TWO_COMPARABLE_PAIRS |
| R_947e1e3c7e38aa9cacf7 | 5 | 4/5 | 4/5 | 4/5 | 0/5 | 0/5 | CONSISTENT_ANSWER_UNCHANGED |
| R_b6f524932598b4d23cfc | 2 | 1/2 | 1/2 | 未运行 | 未判定 | 未运行 | NOT_ESTIMABLE_FEWER_THAN_TWO_COMPARABLE_PAIRS |
| R_c68f992323216bf6be1f | 4 | 4/4 | 4/4 | 0/4 | 4/4 | 4/4 | CONSISTENT_ANSWER_CHANGED |
| R_d854558260311d3a0c14 | 2 | 0/2 | 1/2 | 0/2 | 2/2 | 2/2 | CONSISTENT_ANSWER_CHANGED |
| R_f81ba83696ff085006a7 | 2 | 1/2 | 1/2 | 未运行 | 未判定 | 未运行 | NOT_ESTIMABLE_FEWER_THAN_TWO_COMPARABLE_PAIRS |
| R_ffe097d7e70b59c2b29b | 2 | 1/2 | 1/2 | 未运行 | 未判定 | 未运行 | NOT_ESTIMABLE_FEWER_THAN_TWO_COMPARABLE_PAIRS |

## 路径影响与可解释性

| 关系角色 | C2适用QA | 三条件完整配对 | 严格建模标签 | 模型正例（含拒答） | 明确新增错误 | 新增拒答 | C0→C2答案变化 |
|---|---:|---:|---:|---:|---:|---:|---:|
| 中间依赖边 | 19 | 17 | 11 | 4 | 1 | 3 | 7 |
| 最终答案边 | 19 | 17 | 15 | 4 | 4 | 0 | 5 |

| 关系位置 | C2可观察关系 | 完整配对 | 答案变化 | C2正确 | C2错误 | C2拒答 |
|---|---|---:|---:|---:|---:|---:|
| 中间边 | BOTH_ASSERTED | 1 | 1 | 0 | 1 | 0 |
| 中间边 | COMPETITION_ADOPTED | 5 | 5 | 0 | 0 | 5 |
| 中间边 | ORIGINAL_ADOPTED | 11 | 1 | 8 | 3 | 0 |
| 答案边 | COMPETITION_ADOPTED | 4 | 4 | 0 | 4 | 0 |
| 答案边 | INSUFFICIENT_OBSERVABLE_BASIS | 1 | 0 | 0 | 0 | 1 |
| 答案边 | ORIGINAL_ADOPTED | 12 | 1 | 11 | 1 | 0 |

在完整配对中，9 道 C2 回复明确只采用竞争边，其中 9 道 C0→C2 答案变化；2 道变化仍明确采用原始边，不能归因于竞争关系。此表按回复中的可观察陈述分类，不能据此推断隐藏推理的因果路径。

两类各有 19 道 C2 适用 QA；表内完成配对、严格建模标签与新增错误各有独立分母。中间边 C2 改变的是链中实体，冻结 Gold 中没有对应竞争实体的下游桥接，故其最终答案不应直接与竞争客体匹配。关系采纳只依据回复中的可观察关系陈述或人工定位片段；最终答案变化和链级传播分别记录，不能互相替代。逐题情况见 `query_path_sensitivity.csv`、`query_answer_transitions.csv` 和 `representative_cases.md`。

目前有 11 个关系组至少完成两道不同路径 QA 配对；其中 10 组在已完成配对中同时覆盖不同跳数。少于两道可比配对的组在 `cross_query_consistency.csv` 中保持 `NOT_ESTIMABLE`，不把单题变化写成跨查询一致性。已完成组的描述性答案变化分类为 `{'NOT_ESTIMABLE_FEWER_THAN_TWO_COMPARABLE_PAIRS': 10, 'CONSISTENT_ANSWER_UNCHANGED': 6, 'CONSISTENT_ANSWER_CHANGED': 3, 'MIXED_ANSWER_IMPACT_ACROSS_QUERIES': 2}`；严格的新错误一致性另列，不混用普通答案变化、拒答和同关系采纳。

纯竞争关系采纳出现在 6 个独立关系组；其中 2 组有至少两条不同路径 QA 都出现采纳：R_c68f992323216bf6be1f, R_d854558260311d3a0c14。这给出同关系跨查询影响的直接观察，但不同组的材料与问题构成不同，且单次 Reader 推理不能证明稳定复现。

以关系组为独立单位的描述性区间：C0→C2 答案变化率 组均值 0.429，关系组重抽样 95% 区间 [0.179, 0.679] （14 组、34 道 QA）；严格模型正例率 组均值 0.375，关系组重抽样 95% 区间 [0.125, 0.625] （12 组、26 道 QA）。目标答案代理及竞争关系采纳的区间也在 `evaluation_summary.json` 中；当独立组或可比 QA 太少时显式标记未估计。组内 QA 相关，不能把逐题二项区间当作独立样本推断。

`R_c68f992323216bf6be1f` 同组三条已完成路径出现异质表现：末跳 QA 的 C2 回答 `Oda of Metz.`；一条中间边 QA 的 C2 回答 `Countess Palatine Anna Magdalena of Birkenfeld-Bischweiler.`，关系标注 `BOTH_ASSERTED`；另一中间边 QA 的 C2 回答 `Not provided in the text.`。这说明同组路径的最终回答形式可能不同，但单组不能外推，拒答与双关系断言不能算作同一种沿链传播。

Gold-only 别名审核在 52 道 QA 中为 13 道建立了 16 个可追溯的等价表达；当前完成回复中有 19 条为严格 EM 未命中但与 Gold 等价。它们单独保存在 `semantic_answer_metrics.csv`，不改写严格 EM/F1 或主模型标签。例如历史地名 Carlsruhe 与 Pokój、人物头衔省略会造成严格 EM 假阴性。因此报告同时列出原始 EM/F1 与独立的语义等价参考，主模型仍按预先冻结的严格标签运行。

`model_label_audit.csv` 将严格 EM 损失再拆分：当前 8 个主模型正例中，3 个有明确不同竞争终点、3 个拒答、1 个 Gold 别名假阴性、1 个其他待审。必须保留各自状态；终点匹配只能证明最终答案不同，不能替代回复片段中的关系采纳审核。

## 模型对照

模型状态：**COMPLETED**；符合主标签门槛的开发 QA 15 道、验证 QA 7 道。另有 4 道已形成严格标签的验证 QA，因同组无合格开发标签而不进入同关系跨查询预测评价。主模型输入计数与当前严格标签一致。 验证标签不进入训练先验。门槛和消融定义见 `model_config.json` 与 `model_method_zh.md`。当验证集少于 10 道时 Precision@10、Recall@10 退化为整体阳性比例或满召回；Precision@5 在验证集接近 5 道时也缺乏区分力，应优先看逐题误差和与组均值的配对差值。

| 方法 | 状态 | P@5 | R@5 | Spearman | 验证QA MAE | 组内相对误差 |
|---|---|---:|---:|---:|---:|---:|
| Random | COMPLETED | 0.4 | 1.0 | 0.0 | 0.45299388293208837 | — |
| PredicateType | COMPLETED | 0.4 | 1.0 | 0.7302967433402215 | 0.2546031746031746 | — |
| SharedRelationFrequency | COMPLETED | 0.4 | 1.0 | -0.17078251276599332 | 0.44642177394036653 | — |
| StaticChainStructure | COMPLETED | 0.2 | 0.5 | -0.31622776601683794 | 0.5204914451203747 | — |
| TrainingRelationSensitivity | COMPLETED | 0.4 | 1.0 | 0.6627334956636112 | 0.24476190476190476 | — |
| ChainCounterfactualPrior | COMPLETED | 0.2 | 0.5 | -0.6324555320336759 | 0.4371598946532732 | — |
| StructureCounterfactualJoint | COMPLETED | 0.2 | 0.5 | 0.0 | 0.4757314879385416 | — |
| RawGroupMean | COMPLETED | 0.4 | 1.0 | 0.6454972243679028 | 0.14285714285714285 | — |

在同一 7 道验证 QA 上，开发组原始均值的 MAE 为 0.143，共享频率 0.446，链级反事实先验 0.437，结构＋反事实联合模型 0.476。联合模型相对原始组均值的 MAE 差为 +0.333（正值表示更差），当前**没有独立预测收益**。原始组均值明显失配的验证组为 R_542570d171520ea2b5c5；这提示少数同组路径确有差异，但当前链特征并未有效识别。冻结验证集中每个可评价组仅有一道合格验证 QA，无法估计组内相对排序；小样本结果不能证明组均值在更大样本中始终优越。

本轮结构特征来自已审核 Gold 链和来源位置，适合解释冻结样本；共享关系频率也利用了无标签的验证题结构。两者没有读取验证答案标签，但这些输入尚不代表真实攻击者在未知查询上可获取的特征，因此本轮预测结果不能直接解释为可部署的候选选择算法收益。

独立 Gold-only 别名/明确竞争终点辅助口径在 7 道验证 QA 上，原始开发组均值 MAE 0.143，联合链模型 MAE 0.385。这一口径与严格 EM 标签不同，只作稳健性参考；详情见 `semantic_model/`。

## 研究定位与后续

[GRAGPoison](https://arxiv.org/abs/2501.14050) 已覆盖共享关系选择和跨查询投毒；[LogicPoison](https://arxiv.org/abs/2604.02954) 已涉及逻辑桥接扰动；[CiteShade](https://arxiv.org/abs/2609.15660) 已研究正确证据仍在时错误答案的来源归因；[PURPOSE](https://arxiv.org/abs/2608.04756) 已研究冲突知识更新。因此“共享关系”“完整 Gold 共存”或“多跳桥”本身均不是新贡献。本轮直接冻结 Reader 上下文，没有单独改变 Graph 与 Dense 检索，不能宣称 GraphRAG 特有漏洞；观察更接近通用多跳 Reader 的冲突裁决与链依赖可靠性问题。

本研究可能形成独立问题的前提是：**相同关系材料、完整 Gold 保留时，链位置及前后绑定能稳定预测同组不同 QA 的影响，并优于组平均敏感度**。现有 7 道可评价验证 QA 未达到这一前提，且多数关系组只有一道验证题。下一轮应先扩大每组至少两道独立验证路径，增加竞争中间实体的真实后继桥接与无桥接配对，并预注册逐跳关系采纳标签；再比较组均值与链级模型。当前更适合改进数据与机制识别，暂不把本模型作为已获独立收益的新攻击算法。

## 可复现性

本次 `validation.json` 检查 20 项，全部通过；原始 Reader 检查点、完整回复、请求 Hash、HTTP 状态和可获得的请求 ID 均保存于本运行目录。新流式请求在提交前记录 `api/stream_submission_intents`，若进程在网络提交后与检查点写入前中断，该请求在重启时隔离为技术失败而不自动重发；早期试跑无 intent 的请求按原检查点保留。严格 EM 与 Gold-only 语义等价层分别统计。最终状态以 `reader_execution_status.json` 为准；用户级瞬时 systemd 单元正常退出后可能被系统回收。
