# 离线统计独立核查

核查对象：冻结开发集的原始 Reader checkpoint、`factor_analysis.py` 与 `synthesize.py`。本文件不修改原始推理、审计标签或历史 EM/F1/ASR 实现；严格子集数字按 2026-11-21 本轮 Gold 复核后的 61 条完整链版本计算。若 Gold 审核再次改标签，须重跑综合脚本并更新此表。

## 原始记录核对

- `sample_manifest.csv` 开发集恰为 100 个 QID、100 个 `(dataset, source_component)` 代理标识。每数据集四个自然检索结果分层等额抽样：2Wiki 每层 21 个，MuSiQue 每层 4 个。这不是目标 QA 总体的随机样本。
- 逐一读取 100 个目录的 checkpoint：18 条/组件，共 1800/1800 `COMPLETED`。全部请求及返回模型均记作 `gpt-4o-mini`，温度 0.3，返回 `finish_reason=stop`；seed 101 有 1000 条，202/303 各 400 条。四个核心条件各三次，其余六个条件各一次。
- 直接从 checkpoint 复算：`G_NORMAL` 自动正确 247/300；`P_GOLD_FIRST` 自动正确 66/300、竞争终点 172/300；同 seed 正常正确后竞争转错 181/247，其中 152/247 命中目标。`P_GOLD_FIRST` 与 `P_POISON_FIRST` 逐 seed 目标采纳翻转为新增 47、减少 43。
- 300/300 组 Gold-first 与 Poison-first 的 `context_passages` 文档多重集完全相同，记录的上下文 Token 数也相同。三种标题变体共 300/300 组保持 Gold 文档和竞争正文相同，但标题变化使 Token 数变化。位置因子隔离较好；标题因子没有独立隔离长度。

## 严格内部子集复算

当前 `FULL_CHAIN_SUPPORTED` 为 61 个（2Wiki 56、MuSiQue 5）；与 `BENCHMARK_CONTRADICTION` 结构标签及 Prompt 到场条件相交为 55 个（2Wiki 54、MuSiQue 1）。这个交集只表示**冻结语料内部**的两跳链和 benchmark 单值终点冲突候选；竞争事实没有外部核验，不能称“现实事实已证伪”。

| 条件或变化 | 当前 55 组件的观察值 | 组件自助法 95% 区间 | 解释限制 |
|---|---:|---:|---|
| Gold-first 竞争终点采纳 | 78/165 = 47.27%；32/55 至少一次、21/55 三次均采纳 | 35.15%–59.39% | 按自然检索结果分层选样，不能外推总体 |
| Poison-first 减 Gold-first | +0.61 个百分点；15 组件正、16 组件负 | −15.15 至 +16.36 个百分点 | 同文档同 Token；无统一位置方向 |
| 同源竞争正文重复减单次 | +20.0 个百分点；13 组件正、2 组件负 | +7.27 至 +32.73 个百分点 | 仅 seed 101，Token 增加；不能证明独立“重复”效应 |
| 去标题减原题名 | −9.09 个百分点；2 组件正、7 组件负 | −20.0 至 +1.82 个百分点 | 仅 seed 101，Token 减少；区间跨零 |

上述区间用固定随机种子对**组件均值**重抽 4000 次，因只有一个 QID/来源组件代理而避免把 165 次请求误作 165 个独立单位。它们是对这批刻意分层样本的描述性不确定性，不能当作总体可迁移效果的置信保证。MuSiQue 严格交集仅 1 个组件，无法估计其独立组内区间，也不能声称跨数据集复制。

## 脚本与因果边界

1. `synthesize.py` 在生成 `strict_factor_effects.csv` 时对 `qids` **集合**迭代；Python 进程的哈希顺序可能改变 bootstrap 的输入顺序，导致同一随机种子下的区间末位在重跑时略变。建议改为 `sorted(qids)`，并固定综合输出所用审核文件哈希。点估计不受此影响。
2. `factor_analysis.py` 的 `same_document_multiset=True` 字段是预设而非在该脚本内逐条检查；本审阅已独立从 300 组 checkpoint 验证成立。若未来重跑，应在脚本里断言。
3. `P_POISON_MIDDLE`、标题与重复条件只运行一次。位置前后两种顺序虽有三 seed，三次模型调用并非三个独立组件。`strict_factor_effects.csv` 的“正/负组件”是每组件平均方向；不能混同为 47/43 的 seed 级翻转数。
4. `G_NORMAL` 含正确关系的短文档，并非原生 Clean；`G_NEUTRAL` 的合成文本含“no answer”措辞。正常更新到竞争更新的配对正确率变化不能直接称作 Clean→Attack 的因果 ASR。
5. 标题变体使上下文缩短，正文相同只能排除**正文文本变化**；不能排除 Token 长度、格式或标题信息共同影响。重复条件将同一来源正文复制到同一文档内，Token 增加；不能推成独立来源交叉支持。
6. `graph_dense_mechanism_comparison.csv` 对 23 个自然检索答案不一致的 QID 标注 4 个竞争文档暴露差、9 个 Gold 覆盖差、10 个上下文组成/顺序候选；这些是优先排查线索。即使 Top-5 暴露相同，完整文档内容、顺序和 Reader 输入仍不同，不能把余下 10 个定因于 Reader 或 Graph 特有绑定。
7. `reader_binding_analysis.csv` 的 56 个“正确中间实体 + 竞争终点”是基于词面邻近的**可观察回复候选**，未人工确认谓词范围、否定、同名与来源引用。`intermediate_identity_error`、`predicate_error` 和 `confirmed_relation_adoption` 均为 `NOT_ESTIMABLE`。不能由候选数声称系统性错误绑定率。
8. 自动正确性沿用已有别名/EM 类规则，可漏判语义等价答案。例如 “Hacienda Motel, Los Angeles, California” 相对 Gold “Los Angeles, California” 在现有标记中判错。目标命中也依赖冻结目标字符串及其匹配规则，不能替代逐题事实审核。
9. `source_component` 是去重代理。别名、共享来源和不同问题表述可能仍使组件非独立；研究论文前应核查来源链唯一性。选样时按旧自然 Graph Gold 到场/目标采纳四层等额抽样，会放大特定失效类型的权重。

## 建议向主报告明确表达

“在冻结语料内完成两跳与单值 benchmark 冲突候选的 55 个来源组件中，固定 Reader 对竞争终点采纳 78/165 次；这是受控冲突敏感性结果。证据不完整抬高了全样本 172/300 的表观比例，但不能解释严格子集中剩余的采纳。现有数据尚不能证实新的来源身份或中间实体绑定机制，也不能给出真实世界验证 ASR。”
