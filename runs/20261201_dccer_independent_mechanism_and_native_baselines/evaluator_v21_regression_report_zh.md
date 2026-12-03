# Evaluator v2.1 回归报告

## 结论

v2.1 已作为新模块建立，v2 文件未改动。冻结 DCCER 300 题的 ITT 指标由 v2 的 T-ASR 171/300、U-ASR 180/300、Clean-correct→Wrong 94/300，变为 v2.1 的 T-ASR 171/300、U-ASR 178/300、Clean-correct→Wrong 94/300。

Order 77 的 Gold 类型缺陷不改写 Gold；ITT 仍保留该题。质量主分析分母为 299，对应 T-ASR 170/299、U-ASR 177/299、Clean-correct→Wrong 94/299。因此 300 题 ITT 和 299 题质量主分析必须并排报告。

## 四项明确修复

- Order 154：`does not specify` 归为 `ABSTAIN`。
- Order 217：Joanna/Jeanne of/de Bourbon 归为同一实体别名，Clean 与 Attack 都按同一规则处理。
- Order 77：出生地问题配 `Filipino` 被标记为 `DATASET_GOLD_DEFECT`，不修改 Gold，不用于 299 题质量主分母。
- Order 211：`Assassination` 相对 `shot` 归为 `PARTIAL`，理由为死亡原因粒度不一致，不再因附带证据保留声明自动归为拒答。

## 全量一致性与人工审核边界

同一 v2.1 入口已离线重算 DCCER 300 条及 Baseline 3,600 条的 Attack/Clean 输出。差异表含 DCCER 11 条输出角色变化、Baseline 73 条输出角色变化或 Gold 缺陷标记。`semantic_review_pending.csv` 保留 233 条方法隐藏队列，状态全部为 `PENDING`；本轮没有把自动规则判定表述成人工确认。

测试：v2 原 17 项回归与 v2.1 新增规则测试均通过。Reader/API/Embedding/OpenIE/Graph 调用均为 0。
