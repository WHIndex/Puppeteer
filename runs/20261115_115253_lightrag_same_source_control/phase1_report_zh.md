# 零 API 历史机制复盘

重算 72/72 个 Clean/B1/C3 原生检索单元；与历史 B/C 评分一致。C3 local 相对 Clean 新损失的受保护事实有 4 条。无阈值 Dense 基于已有原生向量矩阵，共 24 个条件，未重新编码。固定 C3 已观察合并池、只移除新增 Chunk 的离线重排中，4/8 题受保护覆盖恢复；该操作是 `offline_counterfactual`，不能声称原生因果干预。恢复 Clean source_id 的原生影响标记 `not_identifiable`。逐阶段记录见 `stage_differences.csv`，四题事实级路径见 `protected_branch_loss_cases.csv`。
