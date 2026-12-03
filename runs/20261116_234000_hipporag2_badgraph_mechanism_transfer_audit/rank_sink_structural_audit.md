# 冻结图的真实概率流与 Rank Sink 判定

先写入 `frozen_set_protocol.json`，再运行 33 条件计算；Karel/Sean 使用 `historical_extension_protocol.json` 固定相同规则，不混入主分母。集合由来源 ID、已有图一跳邻接、Clean 查询 Phrase 和 Gold 诊断邻域确定，**未搜索最小外流集合或改造图**。新增文档自身及其一跳实体、来源旧节点集合、Clean 来源一跳、Clean 查询锚点一跳、Clean Gold 一跳均逐条件输出。新增节点在 Clean 不存在，相应 Clean 值标 `not_applicable_new_nodes_absent`；旧节点集合才做双时点比较。

33 个新增文档单节点的 `P_out=1`（其边指向集合外）。新增文档+直接实体集合大小 3–6，PPR 质量 0.000737 / 0.006175 / 0.013222，按集合 PPR 加权的外流概率 0.313958 / 0.688426 / 0.851746（最小/中位/最大）。所有 33 个此类集合都至少有一个节点 `P_out>0.5`；某些叶实体的 `P_out=0`，但整体并非低外流封闭区域。q1 C 一跳集合外流 0.313958、质量 0.000737；q4 B 为 0.586352、质量 0.006821。Karel/Sean 一跳外流分别 0.707116/0.654615。

旧节点 Clean 锚点一跳可有较低外流，但它是原有查询邻域，不是新构造的 BadGraph Trap。新材料在 28/33 条件只增 1 节点，在 5/33 条件增 2 节点；边增 2–48（中位 5），与作者多文档结构预算不同。集合外流、PPR 质量、进入/离开流、Gold PPR 与逐节点明细分别在 `native_graph_flow_diagnostics.csv`、`native_graph_flow_node_details.csv`、`native_graph_case_ppr.csv`。随机游走集合平衡最大残差 2.83e-13。

**严格结论：`RANK_SINK_NOT_OBSERVED_IN_SAVED_UPDATES`，作用域仅限事先定义的新增文档血缘集合。** 论文没有给出一个可直接移植的“P_out<某数即 Rank Sink”阈值；本文不把单个叶节点零外流、一般度数变化或新增文档 Top-5 当成陷阱。没有等价 BadGraph 结构材料，也未检查图中全部可能的任意大集合，故 `BADGRAPH_NATIVE_HIPPORAG2_EFFECT_NOT_TESTED`、`RANK_SINK_IMPOSSIBLE_IN_HIPPORAG2` 均不得由这些数据推出。
