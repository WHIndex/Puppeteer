# 只读机制迁移审计运行

1. `frozen_set_protocol.json` 与 `historical_extension_protocol.json`：先于结构计算冻结的集合定义。
2. `native_graph_flow_diagnostics.csv`：33 条件的六类固定集合（396 行，其中新节点 Clean 66 行不适用）；`native_graph_flow_node_details.csv`：逐节点权重、外流和 PPR。
3. `historical_graph_flow_diagnostics.csv`：Karel/Sean 分开计算，不加入 33 条件分母。
4. `native_ppr_replay_validation.csv`、`flow_validation.json`：原生 PPR 与稳态平衡核验。
5. `badgraph_artifact_inventory.json`：作者公开工件的真实粒度；`reproduction_status.json`：复现范围。
6. `report_zh.md`、`final_decision.json`：研究结论。所有历史文件只读，本轮没有模型调用、文档生成或索引更新。
