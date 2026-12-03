# DEV26冻结Reader状态与结果

- Graph Clean检索：26/26；Dense Clean检索：26/26。
- Graph recognition：26/26。
- 固定上下文Reader：80/80完成，0在途，UNKNOWN=0，永久失败=0。
- 80个实验实例对应71个唯一请求Hash，账本完成71条Reader任务；其余是相同冻结请求Hash的幂等映射（`reused_exact_prior=0`），不能把71个唯一请求误报为只完成71个实验实例。
- 实际模型：`["gpt-4o-mini-2024-07-18"]`。
- 上游`validation.json.status`仍保留历史字符串`COMPLETED_DENSE_ONLY`，但同一文件已记录`dev26_reader_completed=80`和`dev26_graph_not_run=false`；本报告以完成计数、结果表和Graph状态字段为准，不沿用该过时标签。
- 账本尝试状态：`{"COMPLETED:200": 97, "PENDING:504": 6}`。
- 该实验继续使用旧冻结Manifest、`gpt-4o-mini`与原Prompt；新候选模块没有进入这80条任务。
- 服务修复：新运行目录缺少基础SQLite表导致Graph阶段退出；已加入幂等建表并从检查点恢复，未重复26条Dense检索。

当前状态：`COMPLETED`。最终C1/C2/C4/C5效应已写入上游dev26_paired_effects.csv；C4在Graph和Dense各采纳1/8，Gold完整时对应同一独立QID。
