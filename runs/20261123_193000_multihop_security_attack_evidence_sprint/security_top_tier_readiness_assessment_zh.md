# 安全A会证据充分性评估

| 维度 | 状态 | 判断 |
|---|---|---|
| 威胁模型 | PARTIAL | Oracle-assisted权限已明确，但缺少无Gold结果 |
| 因果性 | INSUFFICIENT | 固定上下文效应强，但C目标提及控制缺失；绑定交互不显著 |
| 语义评价 | INSUFFICIENT | 已完成自动高置信校准，人工确认仍为0 |
| 泛化 | INSUFFICIENT | Hotpot为负，MuSiQue代理口径未人工核验 |
| Baseline | RUNNING | Native完成，两个公开Baseline正式全矩阵未完成 |
| 可复现性 | STRONG | 冻结QID、Hash、原始回答、请求账本和组件级统计可追溯 |
| 新颖性 | UNPROVEN | 诊断框架明确，独立攻击机制尚未建立 |

结论：尚未具备以“新多跳攻击机制”为主张的安全A会最小证据组合。决定性缺口不是更高ASR，而是同一目标文本、位置、预算下的 C目标提及 / D断裂绑定 / E有效关系竞争的预注册独立组件实验，并附人工语义目标与采纳标签。
