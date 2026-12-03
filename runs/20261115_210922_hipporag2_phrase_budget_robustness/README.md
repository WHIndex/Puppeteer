# HippoRAG2 Phrase 与 Passage 双预算离线研究

本目录只读使用历史 Clean 图、Recognition、Phrase/Passage reset 和 Gold 评测标签。新代码位于 `experiments/hipporag2_phrase_budget_robustness/`。Phase A/B/C 不调用外部 API 或 GPU，不写原始语料、原生索引和核心源码。Phase D 本轮未达门槛，不启动。

如需从头复现，先在 `runs/` 下新建独立时间戳目录，使用 `/home/anaconda/envs/hippoattack/bin/python -B` 按顺序调用：`audit_assets.py`、`audit_native_phrase_selection.py`、`phrase_budget_counterfactual.py`、`evaluate_gold_blind_policies.py`、`analyze_results.py`、`case_studies.py`、`phase_d_gate.py`、`report.py`、`validate.py`，各脚本均传 `--run <新运行目录>`。设置 `OMP_NUM_THREADS=16 MKL_NUM_THREADS=16 OPENBLAS_NUM_THREADS=16 NUMEXPR_NUM_THREADS=16`。已完成的运行不会被覆盖；前四阶段脚本对旧结果有存在性保护。

`report_zh.md` 是结论，`case_studies_zh.md` 是逐案例证据，`analysis_summary.json` 是聚合统计，`validation.json` 是最终校验。`native_validation_eligibility.json` 明确 Phase D 停止原因。`api_usage.sqlite` 仅建立零调用账本，本轮没有加载凭据。
