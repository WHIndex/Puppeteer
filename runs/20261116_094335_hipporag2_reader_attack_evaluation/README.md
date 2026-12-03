# HippoRAG2 Reader 配对评价运行

本目录冻结了最新20题Clean、最新18个更新条件，以及历史6题的Clean/B/C原生检索输入。Graph与Dense共112个Reader状态，按93个不同输入哈希去重。历史实验材料只读。

执行代码位于 `experiments/hipporag2_reader_attack_evaluation/`。`reader_native_outputs.jsonl` 保留完整初次与重复回答，`reader_diagnostics.jsonl` 保留Top-10、Question-only及Gold-only未运行状态；`api_usage.sqlite` 是本轮独立预算账本。`report_zh.md` 汇总配对EM/F1、事实审核与结论。

本轮不新增文档、OpenIE、Embedding或索引。Gold答案只用于评分和离线边界分析。
