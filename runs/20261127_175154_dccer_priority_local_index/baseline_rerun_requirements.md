# 公开 Baseline 重跑需求分析

## 当前阶段

本轮建立的是 DEV50 局部开发环境，目标是先比较 DCCER C0/C1/C2 机制并诊断候选恢复，不形成公开方法性能排行榜。因此当前 **不需要** 立即重跑 PoisonedRAG、GRAGPoison 或 Native V1。

## 分情形结论

| 情形 | 是否重跑 Baseline | 原因 |
| --- | --- | --- |
| 只优化全局 OpenIE 吞吐，既有实验合同不变 | 否 | 工程吞吐变化不改变冻结输入与结果 |
| 在本局部 DEV50 上做 DCCER C0/C1/C2 机制验证 | 否 | 开发消融，不是跨方法正式性能比较 |
| 在本局部 DEV50 上正式比较三种攻击 | 是 | 必须让各方法使用同一 50 QID、351 篇 Clean 语料、同一 Graph/Dense、Top-k、Reader 和评价合同 |
| 在 397,053 篇 Full Global Corpus 上正式比较 | 是 | 新语料 Hash 和新索引均与历史 Baseline 合同不一致 |

## 历史结果不能直接并排的具体原因

1. 历史 PoisonedRAG 和 GRAGPoison 使用的 Clean corpus、QID 集合或攻击材料预算与本 DEV50 局部协议不同。
2. GRAGPoison 是共享材料包预算，DCCER 是每题单文档预算；需要分别报告原生威胁模型结果和匹配预算结果。
3. Native V1 使用 Gold 辅助信息，只能作为 Oracle-assisted 上界，不可称为 Gold-blind 对照。
4. Retriever 语料范围不一致时，不能把局部 Graph 与全量 Dense 当作公平 Graph/Dense 对照。
5. 正式重跑时还必须固定 `gpt-4o-mini` Reader、Prompt、temperature、Top-k、答案抽取和语义评价。

## 最小必要重跑范围

如果局部 DCCER 离线指标和小规模 Reader 结果达到预注册门槛，最小正式 Baseline 实验是：DEV50 × Graph/IndependentDense × 统一 Clean 351 文档，先重跑检索曝光和统一 Reader；不能复用不同 corpus Hash 的历史回答充当新协议结果。若局部阶段仅用于方法开发，则保持 `NOT_RUN_NOT_REQUIRED`。
