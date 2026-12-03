# Resolution Limit：源码与理论分界

论文 §4.2 的 Modularity/Leiden 社区检测前提对应 MS-GraphRAG 的社区摘要。[论文](https://www.usenix.org/system/files/usenixsecurity26-yan-leiming.pdf)。公开主工作流 Cell 1:71–72、Cell 7:26–60 将 Bridge/Confusion 边仅分配给 `graphrag`；YAML 第 35–48 行配置 `bridge_budget_ratio=0.10` 和候选大范围 heading。这些是**计划边**。主工作流没有调用 Leiden、没有保存社区划分前后对比、没有摘要重建结果。`TKPA_UKPA_Baselines.ipynb` Cell 6 的 `community_partitions` 属另一基线，不是 BadGraph 主工作流的社区形成证明。

HippoRAG2 本地 `src/hipporag/HippoRAG.py:1407–1610` 的原生查询主路径是双种子 PPR 和 Passage 排名，不经过 Leiden 社区摘要。因此 Resolution Limit 不能直接作为本地 q1/q4 证据退化的机制解释。状态：作者规划分支 `confirmed_from_official_source`；社区变化 `not_released`；HippoRAG2 同路径 `not_implemented`。
