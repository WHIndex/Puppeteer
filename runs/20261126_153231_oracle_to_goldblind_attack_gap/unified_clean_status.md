# 统一 Clean 重检状态

- 检查时间：2026-11-26T15:46:59+08:00
- 阶段：`WAITING_OPENIE`
- OpenIE：25782/26062
- 永久失败：4
- 任务状态：`{"COMPLETED": 548, "FAILED_PERMANENT": 4, "RETRY_WAITING": 62, "RUNNING": 4}`
- 最终 Graph/Dense 检索：尚未完成，不能报告最终统一语料定位率

后台仍在推进，本分析未重启、未覆盖、未调用 API。当前可诚实报告的只有两类旧结果：

1. Dataset Context 上 Open-Pattern：关系槽 Top-1 正确 76/100，R@5 82/100，联合正确槽+合法目标 76/100。这是闭集上界，不是真实 Retriever 结果。
2. 旧 Clean 实际检索：Graph@5 为 9/100、Graph@10 为 10/100；Dense@5 与 Dense@10 均为 8/100。旧语料只有 4/100 具备完整支持链覆盖，因此不能把该低值全部归因于算法。

结论：Q2 的最终统一 Clean Graph/Dense 数值当前必须标记 `PENDING_UNIFIED_RETRIEVAL`。待现有后台自然完成后，可直接重跑本脚本或追加只读汇总；不能用旧检索冒充统一语料结果。
