# DCCER-R7-Dependency-Conflict-Aware算法设计

M1把Question IR、计划事实和自然语言材料统一为带类型/方向/来源的Dependency Graph，实施Anchor、Join、Domain/Range、Reference grounding及材料逐原子一致性门。候选选择不读取Gold、QID或Reader结果；无法通过时UNRESOLVED。

M2按Operation执行合同：Boolean要求同类型操作数并执行EQUAL；Temporal要求同一日期槽及ARGMIN/ARGMAX；Relation Composition要求连续Join及终点投影；Numeric要求可解析数值。它验证“路径可执行”是否真的回答问题。

M3不伪造来源或权威性，只把Clean/竞争事实按atom对齐，分解Fact Selection、Entity Binding、Relation Execution和Projection，并标记需要固定上下文实验的冲突。M3当前是诊断/不确定性层，不声称已改变Reader决策。

R6.10合法Target为253。其中实体/关系/投影合同分别通过253/253/253，但严格Reference grounding只有140题，因此M1同Target通过140，M2通过140，M3可分析140。M1实际过滤了113个R6.10合法Target，M2没有额外恢复；Target改变数为0。这是保守质量门造成的覆盖收缩，尚不是性能改进。
