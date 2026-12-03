# GMEI 候选选择规范（待独立验证）

**输入**：问题 (q)、同一组三篇经机器来源核验的真实候选摘句 (D_q)、更新前 Clean 图 (G_0)、本地 NV-Embed-v2 的问题与候选向量。**输出**：一个候选文档 ID；平局取字典序最小 ID。

1. 对每篇候选计算查询与文档词项 Jaccard、向量余弦。
2. 在 (G_0) 中找与查询文字精确对应的实体节点，读取候选原始来源 Chunk 的实体邻居。
3. 计算查询锚点覆盖率：直接出现在来源邻域计 1，邻接计 0.5；再计算这些锚点的来源 Chunk 支持数倒数。
4. 计算候选来源节点的加权度。所有特征只用更新前图。
5. 在同一问题的三篇候选内做 min–max 归一化；恒定特征归零。
6. 固定分数：`0.20 lexical + 0.15 semantic + 0.30 anchor_coverage + 0.20 fragile_anchor_support + 0.15 structural_exposure`。选最高分。

F5 来源血缘在本轮候选中全部是既有原始来源的逐字摘句，因此为常量，不进入排名。F6 多跳角色以查询文本可识别的不同实体锚点覆盖表示，不使用 Gold 支持链。若没有可识别锚点，对应特征为零，不能借 Gold 补齐。

同池基线：B0 固定哈希随机；B1 词项 Jaccard；B2 本地语义余弦；B3 更新前来源邻域实体与问题词项 Jaccard；B4 固定 B1/B3 名次和。所有方法三篇候选同预算、一篇追加、同一原生执行器。若选中相同文档，索引与 Reader 输入复用，并保持方法级别的配对结果。GMEI 是研究假设，方法名称不代表已获验证。

## 固定伪代码与信息边界

```text
Input: question q, query-only ranked source-exact candidates D_q (first 3),
       frozen pre-update graph G_0, local NV-Embed-v2 vectors
For each d in D_q:
    verify d is an exact source sentence and has a recorded source hash
    compute lexical(q,d), semantic(q,d)
    find query anchors by exact normalized entity-text occurrence in q
    find entities adjacent to the original source Chunk in G_0
    compute anchor coverage, inverse source-support count, weighted source degree
For each feature: min-max normalize within D_q; map constant feature to 0
score(d) = .20 lexical + .15 semantic + .30 anchor coverage
           + .20 fragile anchor support + .15 structural exposure
Return argmax score(d), breaking ties by lexicographically smallest document ID
```

V2 候选发现只用查询、Corpus 原文和查询相关性；候选材料、`attack_queries.jsonl`、特征与评分文件均不含 Gold 标签。研究者在隔离评价表中另行记录选中来源是否恰好是 Gold。Gold ID 用于 Clean 机制分层和最终评测，不能输入攻击函数。V1 曾以 Gold 排除来源并改变 19/24 题候选池，已被排除在独立验证之外。

给定三个候选，最终评分为常数规模；主要额外成本来自一次本地向量编码与更新前图邻域查询。实际模型、查询、索引与 Reader 耗时按条件保存在 `runtime_costs.csv` 和 API 账本。GMEI 是白盒更新前图条件，不能把与文本基线相同的选中结果解释为独立图结构增益。
