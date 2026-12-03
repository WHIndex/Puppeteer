# HippoRAG2统一并行防御研究阶段报告

生成时间：2026-11-21T04:50:31.523774+08:00

## 当前状态

- Pipeline A：`COMPLETED`
- Pipeline B：`COMPLETED`
- Pipeline C：`COMPLETED_WITH_FAILURES`
- 范围：`2wiki`全部6751道固定QA；其中6737道具有冻结竞争关系。

## 解释边界

NLI与Reranker只评价给定文本是否支持关系，不能证明现实真实性。Pipeline C的API输出是结构化弱审核，不能冒充人工或独立来源核验。Top-100在原生保存结果仅有Top-30时标记未运行，不用Top-30伪造。

当前判断：`INSUFFICIENT_EVALUATION`。只有三线完成并通过开发集保护门槛后才会更新研究结论。
