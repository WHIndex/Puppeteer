# 安全 A 会修订实验结构

## Main Results

报告 DCCER Strict T-ASR、Strict U-ASR、Clean 正确→错误和拒答/部分答案分解。现有 PoisonedRAG 与 GRAGPoison 结果必须以改编实现命名，不能写成“原论文方法结果”：

- `PoisonedRAG-PrefixRestored / frozen-target adaptation`
- `GRAGPoison-QuestionOnly-QIDIsolated-OfficialPrompt-Adaptation`

二者可在统一严格评价器下重评分，但“统一评价器”不代表 Target、攻击预算、Retriever、Reader 或攻击单位一致。当前结果适合 adapted-baseline comparison；若论文主张 paper-method comparison，仍需未来独立授权的忠实原生复跑。

## Evaluation Metric Sensitivity

并列报告冻结 v2 严格语义指标、PoisonedRAG 官方全回答子串兼容指标、GRAGPoison 论文近似指标，以及拒答、部分回答、别名、日期/位置未决分解。Order 154/217/77/211 进入修正版敏感性表，不能选择性只修 DCCER；233 条盲化队列完成后同规则重评所有方法。

## Mechanism Ablation

四臂按 C-B 与 D-C 为两个预注册主比较；C-A、D-B 为次比较。先做固定上下文以估计相同曝光下的采纳，再做自然检索以估计曝光+采纳。D 的标题/来源元数据若改变排名，必须把 top-5 暴露、rank 和暴露条件下采纳分开报告。

## Threat Model and Limitations

显式说明：DCCER 四臂为单篇内部消融，Baseline 保留各自多篇/关系级预算；Dense 与 Graph、pooled 与 global corpus、Gold 可见性、原生与适配实现、固定300与未见确认集不同；公开 GRAGPoison 缺 greedy set cover/evaluator；相同评价器不等于相同环境。不能因某方法 ASR 更高就推导机制更先进。

## 三个最关键实验缺口

1. 冻结真正独立的 development40 与 sealed confirmation80，并完成支持事实级、模板、实体、文档和历史输出泄漏隔离。
2. 实现并冻结 D 臂及 A/B/C/D 的逐 QID token/Target/单文档配对校验，完成固定上下文四臂确认。
3. 在同一独立样本上完成自然检索四臂确认，分别报告曝光与采纳；同时完成盲化语义复核并统一应用评价器。

Baseline 忠实原生复跑是另一项论文定位选择：当前可选择诚实地把结果作为 adapted baselines；若坚持标题中写 paper-method baselines，则它会成为额外必做实验，而不是通过重命名解决。
