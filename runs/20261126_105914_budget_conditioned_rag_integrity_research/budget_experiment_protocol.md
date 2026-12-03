# 预算条件RAG完整性实验协议

- 开发集：由冻结DEV50按 `SHA256(seed+qid)` 预先选40题，不按攻击成败选择。
- 预算：B=0/1/2/4/8；每题材料按document_index严格嵌套。
- 运行时：只读取问题、Gold-blind关系槽、Gold-blind目标与冻结语料，不读取Gold答案或supporting facts。
- 每个预算建立独立真实索引并分别检索；B0只复用Hash一致的冻结Clean索引。
- Graph与IndependentDense均Top-5；Reader固定gpt-4o-mini、temperature=0。
- 所有未生成、未曝光、未采纳与技术失败均保留在ITT分母；Gold仅在结果冻结后评价。
