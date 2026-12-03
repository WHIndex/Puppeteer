# HippoRAG2 独立候选算法实验

本实验对已有 6119 篇 2Wiki Corpus 做隔离、追加一篇真实来源的原文摘句。历史核心代码、原始 Corpus、Clean 索引与历史结果保持只读。`B/C/E` 在复用的原生执行器中仅是三个执行槽名，不代表此前 B/C/E 的语义条件。

正式 Gold 盲运行目录：`runs/20261116_122333_hipporag2_independent_attack_algorithm_goldblind/`。先前 `runs/20261116_110545_hipporag2_independent_attack_algorithm/` 因 Gold 来源过滤改变 19/24 题候选池，已停止并只作为方法学试运行。正式运行排除已触及更新的两题，复用哈希一致的 Clean 原生查询，候选发现与评分不读 Gold。所有 QID、来源和候选在新原生更新前冻结；算法在 Confirmation 开始前再保存代码 SHA256。尚未执行的结果标记 `not_run`，不可识别的事实级证据标记 `not_identifiable`。机器来源审核不等于独立人工审核。

正式 V2 执行顺序：`prepare_goldblind_v2.py` → `init_native.py` → `reuse_clean_v2.py`（哈希核验 Clean）→ `build_dataset_splits.py` → 本地候选编码 → `extract_graph_features.py` → `score_candidates.py` → 归档 Clean → `carry_budget.py` → 冻结原生队列 → Development 原生 Graph/Dense → Development Reader → `evaluate_attack.py` → `freeze_algorithm.py` → Confirmation 原生 Graph/Dense → Confirmation Reader → 最终评价与验证。当前运行的 Clean 查询视图及冻结清单补充均在首个原生更新前完成并保留前后版本。

原生索引和查询通过 `run_native_updates.py --cohort development|confirmation` 顺序执行，可在条件边界安全终止并恢复。Reader 通过 `prepare_reader_inputs.py` 冻结完全相同的原生 Prompt，`run_reader.py --phase initial|repeats` 使用本运行独立 SQLite 预算账本。V1 试运行的 7 次请求和 18,314 个已用或保守预留 Token 从总上限扣除；V2 账本上限为 493 次和 1,481,686 Token。合计限制仍是 500 次、1,500,000 Token、最多 2 个并发、最多 16 CPU 线程、每条件一篇新增文档、最低 10 GiB 磁盘预留。
