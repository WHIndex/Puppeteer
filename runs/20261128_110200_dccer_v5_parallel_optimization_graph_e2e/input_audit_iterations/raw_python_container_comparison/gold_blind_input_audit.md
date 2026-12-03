# Gold-blind 输入边界抽样不变性审计

结果：DISCREPANCY，固定 SHA256 抽样 20 道历史 Graph QA。抽样在重跑前冻结，没有按答案或成功情况选择。

原始 trace 存在 `ppr.gold_ranking` 等事后评估元数据，因此不能声称原始输入文件完全没有 Gold 注释。本审计删除全部非白名单字段，重新执行候选恢复、V5 冻结选择器、Best 与 SourceBoundary，再与原始 trace 的重跑结果和已冻结预测逐项比较。

| 核验项 | 一致数 |
| --- | ---: |
| candidate_hash | 20/20 |
| feature_hash | 20/20 |
| score_hash | 20/20 |
| plans | 20/20 |
| targets | 20/20 |
| frozen_candidate_match | 20/20 |
| frozen_feature_match | 20/20 |
| frozen_score_match | 20/20 |
| frozen_plan_match_FULL_V5 | 17/20 |
| frozen_plan_match_BEST_DEV | 17/20 |
| frozen_plan_match_SOURCE_BOUNDARY | 17/20 |
| only_allowed_keys_consumed | 20/20 |

实际读取的 trace 字段：`accepted_facts, candidate_facts, doc_ids, docs`。模型 SHA256：`245f6fe8b5b0d1f99f56dcc7bf07bcd3aa478e86d121665aa8a3477904e585a3`。

这是 20 题的可复现动态不变性证据，不是全 300 题或任意未来输入的形式化证明。训练选择器曾使用旧开发集标签，Gold-blind 仅指当前推理特征与计划生成不读取评价标签。没有调用 API、GPU，也没有打开 benchmark 标签文件。
