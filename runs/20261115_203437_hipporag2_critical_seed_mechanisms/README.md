# HippoRAG2 Critical Seed Mechanisms

离线研究运行：`/home/wanghui/rag/hippoattack/runs/20261115_203437_hipporag2_critical_seed_mechanisms`。本轮外部 API、LLM、OpenIE、Embedding、Reader、新文档和新索引均为 0。历史资产只读。

代码依次运行：`audit_assets.py`、`audit_critical_facts.py`、`audit_support_preservation.py`、`audit_order78.py`、`joint_seed_ablation.py`、`normalization_counterfactual.py`、`analyze_margin.py`、`audit_recognition_losses.py`、`generate_report.py`、`validate.py`，各自传 `--run <新运行目录>`。`audit_assets.py` 必须先冻结协议与 248 个 Pair。

逐条原文和图路径：`critical_19_fact_audit_zh.md`；两个补种负例：`support_preservation_two_failures_zh.md`；顺序 78：`order78_reproducibility_audit.md`；顺序 57/58：`recognition_loss_cases_zh.md`；联合消融：`joint_seed_ablation.csv`；最终结论：`report_zh.md` 和 `final_decision.json`。

所有新 PPR 数值均为固定原图及 Passage reset 的离线反事实。对旧 40 道 Confirmation 的再次查看是事后机制分析，不构成新独立验证。
