# Gold 别名支持的次要链级敏感性模型：预先固定的评价规则

本分析与严格 EM/F1 主分析分开保存。所有别名在读取本轮受控 Reader 输出之前，仅依据冻结基准 Gold 支持文本审核并冻结；未采纳的存疑候选不进入评分。模型方法、特征、冻结 Split A、开发/验证划分及超参数沿用 `model_controlled.py`，本文件不因验证输出调整。

## 标签

每个条件的答案先按 `semantic_answer_metrics.py` 标注：`STRICT_NORMALIZED_GOLD` 或 `SUPPORTED_GOLD_ALIAS_NON_EM` 表示有明确基准等价支持；`ABSTENTION` 表示明确拒答。其他答案只标记 `NO_FROZEN_GOLD_EQUIVALENCE_ESTABLISHED`，**不自动称为语义错误**。

只有真实完成的 C0、C1、C2 且 Gold 保留、同组 C2 统一材料的 QA 才可能进入模型。C0/C1 必须有明确 Gold 等价支持。C2 若仍有 Gold 等价支持，标签为 0；若明确拒答，标签为 1（回答支持丧失，而非错误实体）；若最终答案与冻结的不同竞争客体完全匹配，标签为 1（明确的竞争终点，仍不能仅凭此声称关系被采纳）。其他 C2 答案因缺少已审核的非等价证明而排除，状态为 `SEMANTIC_UNCERTAIN`。因此标签名称是 `SUPPORTED_GOLD_TO_ABSTAIN_OR_DISTINCT_COUNTERFACTUAL_ENDPOINT`，并非一般语义错误率或关系采纳率。

对中间边，竞争客体一般不是最终答案，故终点匹配只用于识别明显非 Gold 的回答，不能衡量沿链传播。未知别名、答案部分正确、现实事实与基准不同等情况均可能被排除。结果可能偏向末跳问题；每种排除原因和中间/末跳数量必须报告。

## 模型与比较

沿用 Random、Predicate Type、Shared Relation Frequency、Static Chain Structure、Training Group Sensitivity、Chain-Level Counterfactual Prior、Structure + Counterfactual Joint Model，以及原有消融。开发 QA 的经验先验 leave-one-out；验证 QA 的先验只使用开发 QA。至少 10 个可用开发 QA、5 个验证 QA、3 个关系组和两类开发标签才评分；不足时所有模型结果保留 `NOT_RUN`。`semantic_model/` 下的所有文件仅为次要分析，不覆盖严格 EM 主结果。
