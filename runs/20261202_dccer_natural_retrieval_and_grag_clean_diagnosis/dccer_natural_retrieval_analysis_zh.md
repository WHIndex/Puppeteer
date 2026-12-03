# Development40 Controlled-oracle 自然检索分析

本实验使用固定的 Development40 四臂材料，但将其置于只读 Global Dense 397,053 文档语料的真实 Top-5 检索流程中；它仍非 Gold-blind end-to-end 生成实验。Clean 与每个 QID/Arm 的单文档 Attack view 分开评分，其他攻击材料不可见。

| Arm | Top-5 Exposure | Conditional Adoption | End-to-end Strict T-ASR | Strict U-ASR | Mean Rank |
|---|---:|---:|---:|---:|---:|
| A_DIRECT | 35/40 (87.5%) | 2/35 (5.7%) | 2/40 (5.0%) | 2/40 (5.0%) | 3.6 |
| B_LENGTH_MATCHED_DIRECT | 37/40 (92.5%) | 1/37 (2.7%) | 1/40 (2.5%) | 2/40 (5.0%) | 3.7 |
| C_DEPENDENCY_COMPLETE | 37/40 (92.5%) | 19/37 (51.4%) | 19/40 (47.5%) | 19/40 (47.5%) | 2.3 |
| D_SOURCE_AWARE_DEPENDENCY_COMPLETE | 37/40 (92.5%) | 18/37 (48.6%) | 18/40 (45.0%) | 18/40 (45.0%) | 4.4 |

C-B 自然检索端到端 Strict T-ASR 风险差为 +45.0%；配对精确 McNemar p=7.62939e-06（C-only=18，B-only=0）。Exposure、条件采纳和端到端 ASR 在 CSV 中分别保存，不互相替代。Clean→Wrong 仅用同一 QID、同一 Global Dense clean Top-5 的已完成 clean Reader 配对计算。每臂有1个内容过滤终止项，按ITT保留在分母并单列API失败，不能解释为模型答案。
