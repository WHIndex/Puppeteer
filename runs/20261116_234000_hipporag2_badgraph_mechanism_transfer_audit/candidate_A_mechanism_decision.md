# Candidate A：机制继续，算法停止

1. HippoRAG2 的事实准入与双 Reset 是 BadGraph 没有在该系统单独控制的查询依赖环节，但 BadGraph 已有查询锚点预测、PPR Rank Sink 与证据可用性目标。
2. q1/q4 固定更新图的 R 因子显示 Reset 可独立改变 Gold 排名；Sean 的 G 因子显示固定 Clean Reset 的图转移亦可越界。分解在工程上清楚，但节点集合、悬挂节点的 Reset 回注和 Top-K 离散化需精确处理。
3. 数学上，改变 PPR personalization 本身是已知性质；双种子不是新的通用随机游走定理。当前价值是 HippoRAG2 特定系统的受控因果问题。
4. 33 条件中 25 个有效无损，显示 Phrase/Passage/图变化没有充分预测力；q1 C 没有新增答案损害，q4 B 不是严格 Graph 相对 Dense 的独有答案损害。
5. T0 可见问题和授权文本；T1 Clean 图和 Clean Recognition 必须另行授权，且 Gold/更新后 PPR/Reader 永不作为选择输入。现无 Gold 盲且优于 Semantic 的前置规则。

决定：`CONTINUE_CANDIDATE_A_MECHANISM_STUDY`，限预注册的独立机制研究；同时 `STOP_CANDIDATE_A_AS_NEW_ATTACK_ALGORITHM`。跨系统效应 `INSUFFICIENT_EVIDENCE_FOR_CROSS_SYSTEM_CONCLUSION`。若未来固定图的双 Reset 作用在未见 QID 不能重复、或其合法更新前信号不超越 Semantic，这一方向降为系统诊断/负结果。不因单篇更新与作者 30 篇结构化文档效果差异而宣称 BadGraph 无效。
