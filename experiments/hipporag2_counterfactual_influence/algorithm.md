# 多跳证据链反事实影响估计：离线算法说明

## 1. 输入、目标和边界

输入是冻结的 100 个开发 QA、Gold 原文与逐跳审核、竞争关系原文，以及已保存的 1,800 次 Reader 回复。原型不生成文本、不调用模型、不写入索引。图中边为 `(主体, 谓词, 客体, 跳数, 来源文档, 标题, 原文片段, 字符位置, Prompt 位次, 支持状态, 作用域)`。每题保留首跳 Gold、第二跳 Gold、第二跳竞争陈述。超过两跳的 MuSiQue 样本标为局部图，不用于完整两跳建模。

主预测集合为 54 个“冻结语料内部完整 Gold 链＋明确 benchmark 冲突”组件，其中 53 个为 2Wiki。按第二跳谓词做固定哈希分层，37 个 2Wiki 组件开发、16 个独立组件验证；唯一合格 MuSiQue 组件单列外域观察。划分仅用组件 ID 和谓词，不用 Reader 结果。

对组件 `i` 的训练信号定义为

`Δ_i = mean_seed[1{P_GOLD_FIRST 采纳竞争终点} - 1{G_NORMAL 采纳竞争终点}]`。

这两个条件在 100/100 组件、每个 seed 中，Gold 文档完全相同，关系说明只替换第二跳终点。`Δ_i` 是**保存条件之间的观察反事实差值**，不是删除某一来源的因果贡献。验证目标 `Y_i` 为三个 seed 中 `G_NORMAL` 自动正确且 `P_GOLD_FIRST` 命中竞争终点的比例；多数变化事件定义为 `Y_i >= 2/3`。自动正确沿用旧别名/字符串规则。

## 2. 训练与验证隔离

对每个开发组件 `i`，计算先验时排除 `i` 本身（leave-one-component-out）。对验证组件只使用全部 37 个开发组件的 `Δ`；验证组件的所有竞争条件 Reader 结果只在排序冻结后计算指标。`candidate_selection.csv` 不包含验证标签；真实标签单独写入 `component_level_results.csv`。输入特征不包含目标字符串或验证的回答。

精确共享关系由 `(dataset, subject, predicate, object)` 归并。100 题中首跳和第二跳都没有跨题重复实例，因此精确关系频率基线全为 0。为了进行可计算的“频率”对照，另使用第二跳**谓词类型**在开发组件中的出现次数；它比 GRAGPoison 的共享关系覆盖更粗，不能混称为同一关系实例。

## 3. 估计器

设 `D` 为开发组件，`G` 为 `D` 中 `Δ` 的均值，`m=3` 为事先固定的伪组件强度。

**关系级经验贝叶斯先验**：对待估组件 `q`，找第二跳谓词相同的开发组件集合 `R(q)`：

`I_rel(q) = [Σ_{j∈R(q)} Δ_j + m G] / [|R(q)| + m]`。

**证据链级核先验**：距离 `d(q,j)` 由第二跳谓词、首跳谓词、数据集、两跳支持标签、Gold 文档位次、文档长度及标题与中间实体的一致性组成；各权重在验证前固定于 `pipeline.py`。`w(q,j)=exp(-d(q,j))`，

`I_chain(q) = [Σ_{j∈D} w(q,j) Δ_j + m G] / [Σ_{j∈D} w(q,j) + m]`。

纯反事实排序分数为 `0.5 I_rel + 0.5 I_chain`。由于验证组件没有自己的 `Δ`，这是一种**跨组件预测**，不是同题答案回填。

**轻量学习模型**：`DictVectorizer` 将三组特征编码后，固定 `Ridge(alpha=3)` 拟合开发组件的 `Y`。三组特征为：

- 共享关系：开发集第二跳谓词次数、首跳谓词次数、精确实例次数；
- 链结构：首/第二跳谓词、数据集、支持标签、Gold 文档顺序、文档长度、支持片段位置、标题与中间实体匹配及锚点定位标记；
- 反事实影响：`I_rel` 和 `I_chain`。

训练行的反事实先验必须 leave-one-out，防止其自身 `Δ` 泄漏到 `Y` 回归。验证行由全部开发组件估计。完整模型、只用结构、去共享、去结构、去影响均采用同一固定 `alpha`；不使用验证结果调参。

## 4. 伪代码

```text
read frozen QA, source audit, 1800 Reader summaries
for each QID:
    create 4 entity-role nodes and 3 evidence edges with source spans
    compute exact relation-instance sharing and predicate-type counts
select 54 internally qualified components
hash-stratify 2Wiki by second predicate into 37 development and 16 validation
for each development component i:
    delta_i <- saved normal-vs-competing endpoint adoption difference
    prior_i <- relation and chain estimates from development excluding i
for each validation component v:
    prior_v <- relation and chain estimates from development only
fit fixed Ridge variants on development Y and features
freeze all validation scores and rankings
read validation Y only for Top-K, recall, Spearman, ablation diagnostics
```

## 5. 复杂度与限制

图构建 `O(N + E)`，其中每题 3 条边。谓词统计 `O(N)`。朴素链核先验 `O(N²d)`，`d` 为约十余个链特征；当前仅 54 个合格组件。稠密岭回归约 `O(Np²+p³)`，`p` 在本次为 26–31。100 个图和全部模型的脚本实测约 1 秒，具体时钟受 Python/BLAS 初始化影响；更可靠的成本结论是该规模无需 Reader 或 GPU。

准确率限制：开发样本曾按旧研究结果分层选择；验证只有 16 个 2Wiki 组件、6 个多数变化阳性；MuSiQue 只有 1 个外域组件。经验先验使用已观察到的开发集答案差值，不能证明微观来源因果性。没有逐跳删除条件、真实独立来源对照或跨查询精确关系共享，不能声称发现 Graph 专属机制。
