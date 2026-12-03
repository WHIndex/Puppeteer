# 已有反事实复核：不是本轮新实验

原生与反事实索引全部来自旧运行的 `query_revalidation/`。本轮只解析存储并重放排序；没有复制索引、编辑图或重新执行原生查询。每个复核序列与历史trace一致。

## 五个层级不能互相代替

| 比较 | A：共有边weight变化 | B：共有关系顺序变化 | C：实体来源候选差分 | D：共有Chunk向量分数变化 | E：Gold覆盖 |
|---|---:|---:|---|---:|---|
| Clean→C local |1条；另新增3条关系|20条|+3 / −0|0|1→1|
| C→恢复共有边weight local |1条|8条|+0 / −0|0|1→1|
| C→仅Clean图source local |0|0|+0 / −3|0|1→1|

顺序变化按两边都出现的关系比较其列表位置，不代表20条边全部由weight单独引起。Clean→C还改了节点/边描述、degree、关系集合和向量；只能对固定C上的weight反事实做更窄的因果归因。mix对应统计见 `causal_stage_changes.csv`。

恢复weight把Lasse边从第3降到第10，未回到Clean第9，因为C的其他图变化仍在。它隔离了该边权重的排序作用，却没有恢复所有新关系或整个Clean图。该边的全部来源已经被实体路选到；关系分支有效新增Chunk为0。故这次排序变化没有机会改变下游候选、余弦或Top5。

来源限制移除三篇新增的**图候选资格**，没有改变其向量。local的T从3变2；mix的T仍3，但第五项C3变成Bag。不能把“关键原文排名不变”写成mix完全无变化。实体source和关系source同时被改，故不能单独识别二者各自的反事实贡献；轨迹能进一步定位实际发生的候选缩减在实体路。

## WEIGHT 的现有差异

WEIGHT不直接把关系数值weight用作Chunk评分。它依赖实体/关系组顺序、组内occurrence和递减配额。上游实体/关系向量检索与0.2阈值仍存在；mix的直接Chunk向量路也仍存在。

C local去重后有三组：

1. Gulîstan组：配额5，但只有G一个Chunk，留下4个未用名额。
2. Collector组：配额3；组内顺序为 `T(9), C1(4), C3(4), O(3), C2(3)`，括号为entity occurrence。
3. Bag组：配额1，拥有Bag一个Chunk。

第一轮输出 `G,T,C1,C3,Bag`，再用剩余配额补上O、C2；最终Top5中T为2。VECTOR对相同7个候选按余弦排序，T为3。两者当前都保留所有KG候选，差异在候选输出顺序，非候选数量。

C mix有五组，配额依次5/4/3/2/1；Danish较早取得O的归属，故实体路顺序为 `G,O,T,C1,C3,Los,Bag,C2`。与直接向量路 `G,C1,T,O,C3` 轮流合并，得到 `G,C1,O,T,C3,...`，T为4。

同一个Chunk被更多实体引用时O增加；同一关系的数值weight变大不会直接让O增加。关系source新增可能改变引用集合，二者有关联但不是同一个量。这里关系路在排除实体已选后为空，所以其数值weight不能通过WEIGHT的关系组间接影响最终Chunk。

证据：[分组配额](weight_group_allocation.csv)、[逐候选VECTOR/WEIGHT差异](vector_weight_comparison.csv)、[逐阶段序列](retrieval_stage_trace.json)。未测试新的WEIGHT参数，不据此推荐为防护。
