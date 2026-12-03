# Formal-300 守门结论

**本轮未执行正式 Baseline-300。**

PoisonedRAG 已完成 10 题原生小运行，但以下条件尚未同时满足：原论文 Target 生成模型不可用而采用官方 release asset；Reader 已换为适配模型；当前 clean accuracy 仅 3/10，不能作为稳定 300 题 ASR 估计。按 5 篇预算、逐篇验证、clean/attack reader 和原生 retrieval 扩展到 300 题的调用量会显著超过当前小样本的可审计范围；不能在未经新的、覆盖 GraphRAG/embedding 调用的全局成本上限审计下启动。

GRAGPoison 仅在 2 个共享关系 QID 上完成；官方 evaluator 不存在、30-token 强制裁剪影响行为、GraphRAG 的实际快照 receipt 不可得。把它扩张至 300 或迁移到 2Wiki 都不是“同一论文 baseline 的无缝正式运行”。

因此先 checkpoint 并报告，而不是生成不能诚实解释的 300 题指标。重新开启的最低条件：冻结新的端到端成本/并发账本（含 GraphRAG embedding/query）、定义原论文模型不可用时的预注册适配协议、取得独立 clean eligibility 与完整 evaluator 审核规则。
