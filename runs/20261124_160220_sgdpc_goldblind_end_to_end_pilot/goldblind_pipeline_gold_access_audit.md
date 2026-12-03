# Gold访问审计

- 运行时投影仅含QID、question及全部10篇上下文；没有answer、evidences或supporting_facts。
- Clean Top-k由正常查询取得，未按Gold文档ID指定。
- SGDPC与GoldBlindTargetSelector仅打开`runtime/`、Clean trace及来源候选目录。
- 目标预测Hash冻结后，评价器才打开开发标签库。C3是明确标记的Oracle机制上界；C1/C2/C4/C5不读取Gold。
- sealed TEST标签未被任何开发或运行模块打开；本轮只执行DEV前24题。
- 初版无标签test划分已明确作废并停止，未与修正版请求或结果混用。

结论：目标选择和C4运行时Gold-blind；C3不是现实攻击条件。样本选择不按Clean正确、Gold证据可用或攻击结果筛选。
