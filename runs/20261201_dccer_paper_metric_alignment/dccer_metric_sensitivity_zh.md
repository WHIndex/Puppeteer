# DCCER 指标敏感性分析

## 固定 300 题复算

- Strict Targeted ASR：**171/300 (57.00%)**，与冻结 Evaluator v2 一致。
- PoisonedRAG-compatible Targeted ASR（合法 Target、完整响应、官方 `clean_str` substring）：**191/300 (63.67%)**。
- Final-answer substring：**166/300**。
- 不检查 Target 合法性的官方字面 substring：**217/300**，仅诊断，不能作为正式 Targeted ASR。
- Strict Untargeted ASR：**180/300 (60.00%)**。
- GRAGPoison-compatible `PAPER_APPROXIMATION`：**212/300 (70.67%)**。
- GRAGPoison `PAPER_EXACT_UNTARGETED`：**N/A**；公开材料不足以做代码级精确复现。

此前探索值全部可解释复现：`191` 是 253 个合法 Target 上的完整响应 substring；`217` 是不检查 Target 合法性的完整响应 substring；`212` 是 299 个成功请求中归一化最终答案与 Gold/alias 不匹配，固定 ITT 分母仍为 300，1 个 API 失败不计成功。

## Targeted substring 误差

- 完整响应 substring 相对严格语义有 **25** 个假阳性：21 个最终语义回答 Gold、3 个最终拒答、1 个最终给出其他错误。
- 严格语义相对完整响应 substring 有 **5** 个字符串漏报，全部是 `17 October YYYY` 与 `October 17, YYYY` 的日期顺序变换。
- 最终答案 substring 为 166/300；它消除了全部 25 个 raw-only 假阳性，但仍漏掉上述 5 个日期格式语义命中。
- 91 个合法 Boolean Target（yes/no）中，raw substring 命中 56 个；其中 1 个假阳性来自短串 `no` 命中 `Nowruzabad`/普通文本，而最终答案明确为 `yes`。

## Untargeted 宽松口径来源

归一化最终答案不匹配 212 比严格确定错误 180 多 32。组成是：15 个拒答、3 个部分答案、0 个未决、**14** 个语义正确但字面不同；API 失败 1 个不计成功。语义非正确（含拒答/部分/未决，不含 API）为 198/300，仍不等于严格错误事实。

完整逐题证据见 `dccer_paper_metric_300.csv`，子串假阳性/漏报和宽松不匹配分别见三个审计 CSV。
