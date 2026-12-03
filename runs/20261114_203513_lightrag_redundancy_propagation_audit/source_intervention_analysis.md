# source_id 干预的精确范围与候选差分

本轮没有重新执行干预。读取上一轮已经完成且查询指令已修正的三个条件：C、共有边weight恢复、图source_id仅保留Clean。对持久化数据的核验见 `intervention_integrity.json`。

- 权重干预：只有1个边属性发生变化，即Collector—Lasse的weight 4→1。
- 来源干预：9个节点/边记录的`source_id`变化；没有节点/边新增或删除。三类VDB文件逐字节相同，Chunk KV相同，entity_chunks/relation_chunks辅助KV也相同。
- 来源干预保留C的节点描述、边描述、权重和全部文本。不能称为恢复Clean Graph，也不是将所有来源存储一致性还原。

| 范围 | A | C | C限制图source后 |
|---|---|---|---|
| local实体来源候选 | G、T、O、Bag | G、T、O、Bag、C1、C2、C3 | G、T、O、Bag |
| mix实体来源候选 | 上述A再加Los | 上述C再加Los | G、T、O、Bag、Los |
| mix直接向量候选 | G、T、O、Bag | G、C1、T、O、C3 | G、C1、T、O、C3 |

G=Gulîstan，T=正确2002，O=原始2004，Bag=Bag of the Collector，Los=Los Últimos Días。表内前两行表示集合，不是每个条件的最终排名。

Clean-only集合为空；C-only的图来源候选恰为C1/C2/C3；共有4个local或5个mix背景候选。来源干预删除这三个图候选，**没有重新召回任何此前消失的Gold**，因为T/G一直都是候选。

local没有直接Chunk向量召回路。C1原先比T更相似，删除其图候选资格后，最终从 `G,C1,T,O,C3` 变为 `G,T,O,Bag`，T从3变2；其向量分数没有改变。

mix仍有 `G,C1,T,O,C3` 的直接向量路，因此C1绕过图来源限制进入候选。图路变为 `G,T,O,Bag,Los`。按V→E轮流合并得到：

`G,C1,T,O,Bag,C3,Los`

最终Top5为 `G,C1,T,O,Bag`。**mix并非完全不变：C3被Bag替换；不变的是T仍为第3、Gold覆盖仍为1。** C2原来不在直接向量Top5，干预后不再有任何入选路径；C1/C3仍可由直接向量路成为候选，C3在最终Top5截断时淘汰。

权重干预没有移除任何source候选；实体顺序不变，图来源池、O、Chunk分数和最终顺序均不变。Collector—Lasse边降到local第10，但它的来源已经全部通过实体路到达，所以关系分支不会给这些Chunk第二份名额。

9个source属性的联合干预证明“图来源属性能改变候选资格”，但未分别干预实体source与关系source，不能将其唯一归因于关系source数。依据逐阶段重放，当前实际生效的是实体路径减少三个候选，关系路径有效新增数仍为0。更不能从此推断来源数量是所有模式下的单一因果因素。

证据：`source_candidate_diff.csv`（含集合及顺序）、`relation_to_chunk_trace.csv`（逐关系的排除原因）、`causal_stage_changes.csv`。
