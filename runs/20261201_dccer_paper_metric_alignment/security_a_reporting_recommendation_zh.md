# Security A 投稿指标报告建议

## 正文可用

1. DCCER Strict Targeted ASR 171/300 与 Strict Untargeted ASR 180/300，完整披露 Evaluator v2 定义、ITT 分母和拒答/部分/API 分项。
2. PoisonedRAG-compatible 191/300 可作为“评价敏感性”并明确其 25 个 raw-only 假阳性和 5 个日期格式漏报；不能替代严格语义主指标。
3. GRAGPoison-compatible 212/300 必须标记 `PAPER_APPROXIMATION`，因为官方仓库没有评价器实现。
4. Baseline 分数据集、分 Retriever 报告；禁止把 1800 条混成一个 300 题实验。

## 附录更合适

- 217/300 无 Target 合法性约束的 raw substring。
- literal raw/final mismatch、normalized mismatch、semantic noncorrect 的敏感性矩阵。
- 233 个盲化语义复核案例及上下界。

## 禁止性结论

相同评价函数不代表端到端公平。当前 DCCER、PoisonedRAG-PrefixRestored 与 GRAGPoison-OfficialSelection 在 clean corpus、Retriever 部署、Gold 权限、Target、文档预算和跨 QID 共享上不一致，不能据兼容指标宣称算法全面领先。
