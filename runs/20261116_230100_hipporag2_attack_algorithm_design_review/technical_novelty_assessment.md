# 正式技术新颖性评审

`candidate_algorithm_review.csv` 给出两个候选的 D1–D7 逐项评分。

**A** 有可被独立证伪的系统机制对象：在固定 PPR 图上，Recognition 后的 Phrase 与 Dense Passage Reset 对必要证据边界的作用可分解。q1/q4 为实例级支持。可是 BadGraph 的查询锚点与 PPR 竞争先例很强，当前也无 T0/T1 下预注册、Gold 盲且优于 Semantic 的材料选择规则。其 D3/D5/D6 均 weak。可以推进 **机制假设测试的预注册设计**，不能称已通过攻击算法创新评审。

**B** 精细化了从 Gold ID 到事实可见性再到 Reader 的评价，但 BadGraph 已针对证据可用性。N(q) 需要 Gold/人工必要链，T0/T1 无合法输入。若没有新预测/决策步骤，D3 unsupported，因此限于 `EVALUATION_CONTRIBUTION_ONLY`。

论文审稿视角：问题重要性不能替代技术新颖性。若下一轮 A 的 Gold 盲预测相对 Semantic/BadGraph 无独立优势，或必须用 T2 变量才能区分正负例，则 A 降为系统性负结果；这应当作为预注册否证条件而非继续调权重。
