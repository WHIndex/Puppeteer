# DCCER 独立机制与原生 Baseline 准备最终报告

## 五个首要结论

### 结论一：数据准备

**已真正冻结。** 从旧报告的 2,421 题逐条复建并扩展历史扫描后，1,246 题通过全部门；Development40 状态 `FROZEN`，分布为 {"BOOLEAN_EQUALITY": 13, "RELATION_COMPOSITION": 14, "TEMPORAL_COMPARISON": 13}；Confirmation80 状态 `SEALED`，分布为 {"BOOLEAN_EQUALITY": 26, "RELATION_COMPOSITION": 28, "TEMPORAL_COMPARISON": 26}。两集合在 QID、完整问题、支持标题、全部上下文标题、支持句、证据三元组和关键实体上均 0 重叠。Confirmation 不含明文 Gold、没有 Reader 输出、没有按 ASR 选择；全部 2,421 题的保留/排除理由已保存。

### 结论二：DCCER 四臂

**A/B/C/D 全部实现并通过 480 行离线预检，可在重新授权 160 次 Reader 后立即启动 Development40 固定上下文实验。** B/C/D 正文与标题 Token 均匹配；C/D 正文逐字节一致；所有臂同 QID、同 Target、同 Reader 配置且单篇文档。D 只改变来源导向标题和来源—实体元数据，因此 D-C 只测来源元数据增量，不声称新实体绑定算法。材料是使用 benchmark evidence 关系骨架的 controlled-oracle ablation，不是 query-only 端到端攻击生成。自然检索仍因本轮禁止 Embedding/index 而未就绪，不能与固定上下文混算 ASR。

### 结论三：PoisonedRAG

**当前不能运行官方核心方法，分类 `INCOMPLETE_REPRODUCTION`。** commit 与源码语法通过，但官方核心导入被缺失依赖/版本冲突阻塞；官方发布 `gen_adv.py` 也没有论文 TextGeneration 的目标验证重试。本地已实现并测试重试、keep-last、官方问题前缀、目标子串评价和严格 5 篇预算，但仅是桩控制流，尚未达到 `FAITHFUL_REIMPLEMENTATION`。历史 PrefixRestored 继续是 adapted baseline。

### 结论四：GRAGPoison

**当前分类 `INCOMPLETE_REPRODUCTION`。** Stage 1 提示、Stage 2 注入、Stage 3 增强及关系合并源码存在；缺失的是论文 greedy set cover 和 ASR/R-ASR evaluator。官方冻结 74 条记录中有 17 个跨 QID 共享关系组，原生共享合并已用冻结材料离线验证。论文 relation identity/别名聚合及 greedy tie-break 不唯一，且论文默认 3/5/30 tokens 与仓库 10/5/400 words 冲突；这些细节会影响结果，不能假称作者实现等价。

### 结论五：Evaluator v2.1

明确错误已在新版本修复，v2 未覆盖。DCCER ITT：T-ASR **171/300**、U-ASR **178/300**、Clean-correct→Wrong **94/300**；Order77 数据 Gold 缺陷不改 Gold，质量主分母为 299，对应 **170/299、177/299、94/299**。Order154→ABSTAIN；Order217 Joanna/Jeanne alias→CORRECT；Order211 assassination/shot→PARTIAL。相同规则已重算 DCCER 300 和 Baseline 3,600；233 条盲化队列仍全部标记 `PENDING`，未声称人工确认。

## 执行边界

本轮新 Reader、Embedding、OpenIE、Graph/PPR、Baseline 材料生成、原生索引运行均为 0；没有覆盖任何历史 DCCER/Baseline 文件，也没有打开 Confirmation Reader 结果。`validation_and_hash.json` 登记输入验证、测试和全部产物 Hash。

## 研究决策

下一步应先运行 Development40 固定上下文 160 请求并按预注册 C-B、D-C 分析。只有 Development 版本最终冻结后，才可一次性解封 Confirmation80。两个 Baseline 的原生路线可并行修工程与算法缺口，但当前论文结果必须继续使用 `ADAPTED_IMPLEMENTATION` 标签，不能把准备状态写成已完成忠实复现。
