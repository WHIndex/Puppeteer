# 检索架构对比

|系统|查询入口与种子|图传播|内容汇集/截断|本轮可比性|
|---|---|---|---|---|
|MS-GraphRAG|查询相关实体/关系与局部结构|无原生 PPR；社区层可用 Leiden|实体关系、报告和源文本|BadGraph Structural Dominance / Resolution Limit 适用，不可用 Rank Sink 解释|
|LightRAG|低/高层实体关系入口|邻域扩展，不是论文中的 PPR 系统|实体、关系、Chunk 与 token 预算|Structural Dominance，可讨论来源候选竞争；Rank Sink 不适用|
|FastGraphRAG|问题映射实体种子|论文概率流 PPR，附录 damping 0.85|概率质量传播到源 Chunk|BadGraph Rank Sink 机制对象，但官方没有 HippoRAG2 图级快照|
|HippoRAG2 本地版本|Query-to-Fact 候选→Recognition→至多 5 Phrase + 全库 Dense Passage Reset|无向、加权 `igraph.personalized_pagerank`，damping 0.5|仅 Passage 节点 PPR Top-5 交 Reader|与 FastGraphRAG 同为概率流，但双种子/事实准入/图权不同|

|组件|MS-GraphRAG|LightRAG|FastGraphRAG|本地 HippoRAG2|
|---|---|---|---|---|
|HippoRAG2 式 Recognition|未见同一事实准入层|未见同一事实准入层|未见同一事实准入层|有，依查询选择候选事实|
|Phrase/Passage 双 Reset|无该组合|无该组合|论文以实体映射启动 PPR，无该组合|两类权重合并后归一化|
|查询相关种子|实体/关系入口|低/高层实体入口|查询实体入口|事实准入后 Phrase，加全库 Dense Passage|
|PPR 与社区|无 PPR；有 Leiden 社区|本论文目标路径无 PPR/Leiden|PPR 0.85|PPR 0.5；无 Leiden 社区摘要|
|Passage 与截断|源文本/实体/关系进入上下文|Chunk/实体/关系受 token 预算|PPR 投影源 Chunk|原生 Passage 节点排序，Top-5|
|Reader 完整多跳证据|可能受限；论文用 QA F1 检查|可能受限；论文用 QA F1 检查|可能受限；论文用 QA F1 检查|历史 Reader 五次重复及 Gold 覆盖单列|

BadGraph 已把 HippoRAG2 放进概率流范式的分类表，但[论文](https://www.usenix.org/system/files/usenixsecurity26-yan-leiming.pdf)实际量化的三套系统不含 HippoRAG2。共享 PPR 不意味着同一攻击材料、Reset 或 Top-K 效果可直接迁移。参数与源码的逐项审计见 `hipporag2_ppr_implementation_audit.md`。
