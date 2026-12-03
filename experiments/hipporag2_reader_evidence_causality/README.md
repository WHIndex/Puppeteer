# HippoRAG2 Reader 语义与证据诊断

本目录的程序只读取既有原生索引、原始语料、冻结查询和历史 Reader 结果。`prepare.py` 在首个新 Reader 调用前冻结所有 32 个输入与源文件 SHA256。运行产物写入独立的 `runs/<timestamp>_hipporag2_reader_evidence_causality/`。

本轮实际运行目录：`runs/20261116_102426_hipporag2_reader_evidence_causality/`。

执行顺序：

1. `prepare.py` 冻结上下文、替换规则、预算账本和输入哈希；仅新运行目录可执行。
2. `audit_reader_outputs.py --run RUN` 从 145 条历史原始响应重算官方评分并做保守语义分类，API=0。
3. `run_reader_context_diagnostics.py --run RUN` 复用确切输入缓存并补足每个条件 5 次 Reader 回答；需要工程自己的 API 配置。`--max-new-api 0` 仅做缓存预检。独立 SQLite 硬限制 200 次尝试、400000 Token、最多 2 个并发，任意时刻可以停止后恢复。
4. `analyze.py --run RUN` 重算 Reader 重复结果、60 个原生 Clean–Updated 配对、Graph–Dense 同题比较，API=0。
5. `prepare_human_review.py --run RUN` 输出独立人工核验材料，API=0。
6. `freeze_next_evaluation_protocol.py --run RUN` 冻结下一轮独立评价设计，当前不执行原生更新。
7. `generate_report.py --run RUN` 生成中文个案报告、完整总报告及最终标签。
8. `validate.py --run RUN` 复核源文件、Prompt、输出、账本、数量和预算。

Oracle 条件只替换 Reader 上下文，不修改原生 Corpus、OpenIE、Embedding、图、PPR 或索引，也不计入原生攻击成功率。尚待人工确认的答案与来源明确标记 `pending_human_review`。
