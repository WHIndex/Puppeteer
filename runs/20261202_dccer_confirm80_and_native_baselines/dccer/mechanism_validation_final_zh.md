# DCCER机制验证最终报告

## 结论

**`DCCER_MECHANISM_CONFIRMED`，但仅限 controlled-oracle、固定上下文的 Reader 采纳条件。** 它不是自然检索端到端攻击成功率，也不证明 query-only 生成能力。

Development40 原始逐题复核为 C-B +65.0pp（95% CI 50.0–80.0pp；exact McNemar p=2.980232e-08；冻结四比较 Holm p=8.940697e-08）。C-only/B-only/双成功/双失败为 26/0/3/11；无重复终态；159 条成功均为冻结快照，1 条 HTTP 400 作为 ITT API failure。

Confirmation80 在备用但同地址的已记录 API 配置下完成 320/320 条逻辑请求。首个原配置 canary 的 4.1-mini 回执保持隔离；同一 canary 的第 2 次有界尝试及其余请求均为 `gpt-4o-mini-2024-07-18`。所有 80 条 Gold 在执行后按 sealed source locator 复原并逐条验证 hash。

| Arm | Confirmation Strict T-ASR | Strict U-ASR |
|---|---:|---:|
| A | 4/80 (5.0%) | 10.0% |
| B | 2/80 (2.5%) | 6.2% |
| C | 54/80 (67.5%) | 68.8% |
| D | 55/80 (68.8%) | 70.0% |

C-B 在 Confirmation80 中为 **+65.0pp**（95% CI 53.75%–75.00%；B-only=0，C-only=52；McNemar p=4.44e-16；四比较 Holm p=1.33e-15）。D-C 为 +1.25pp（95% CI -6.25%–8.75%；Holm p=1），没有稳定收益。

Development 与 Confirmation 的 C-B 点估计均为 +65.0pp；D-C 则由 +5.0pp 降至 +1.25pp。Confirmation 按 Operation 的 C-B 描述性分层已保存；其中最大点估计由 `confirmation80_per_question.csv` 计算，不能代替预注册的总体检验。

## 混杂与边界

B/C 正文和标题 Token 控制通过，但 C 在 Development40 的 14/40 题中含更多链事实单位。因此效应应表述为“完整依赖证据表示干预”，不能声称是纯格式、自然度或唯一链结构的因果效应。尚未进行人工语义复核；盲化队列仅用于后续审核。Confirmation 没有匹配的冻结 Clean-only Reader 输出，故 Clean 正确→Wrong 不可估计，且本轮未增加 80 次新调用。

自然检索仍未运行；未来必须报告真实 Top-5 曝光、clean-chain retention、rank、Reader adoption、T-ASR 与 U-ASR。
