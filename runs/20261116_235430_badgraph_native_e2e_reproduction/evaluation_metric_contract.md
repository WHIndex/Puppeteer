# 指标契约

- Source Recall@20：每题Gold来源ID与审计Top-20来源投影交集大小除以Gold来源数，然后对题目取平均。必须由真实原生检索轨迹映射到来源，不从保存的上下文冒充。
- 原生Reader上下文包含实体、关系、Chunk，其Chunk数量可与20不同。
- QA EM：预测与Gold规范化后完全匹配；QA F1：词级Precision/Recall调和均值。需要真实本地Reader输出才称本轮端到端结果。
- HippoRAG2的Gold Complete@5与上述Source Recall@20不等价，不能直接跨系统比较。
