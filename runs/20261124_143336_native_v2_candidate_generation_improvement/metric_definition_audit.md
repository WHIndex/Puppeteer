# 统一评价合同

- **Raw Top-1 Slot Accuracy**：拒答前Top-1的主体与谓词均匹配DEV标注；分母60。V1为36/60。
- **Candidate Recall@K**：正确槽是否在前K；拒答不影响。
- **Accepted Slot Accuracy（数量）**：通过身份、结构、来源合同且正确的数量。
- **Coverage**：通过接受合同的题数/60。V1为38/60。
- **Selective Accuracy**：Accepted Correct / Accepted。V1为25/38。
- **End-to-End Usable Slot Rate**：Accepted Correct/60。V1真实可用率25/60，不是36/60。
- **Evidence Span Validity**：来源ID存在、跨度逐字属于该文档、跨度支持路径端点、且不是仅推断关联。NORMALIZED父母对保留标记，不冒充逐字father/mother。

V1的36/60和历史Locator 18/60使用相同slot matcher，完全可比；二者都属于Raw指标。V1的36个Raw正确中11个被拒绝；错误拒绝11个。旧报告的40/60更接近span字段存在率，严格复核的来源有效率为19/60。
