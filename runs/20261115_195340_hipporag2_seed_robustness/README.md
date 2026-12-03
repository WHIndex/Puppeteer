# HippoRAG2 关键支持种子鲁棒性离线分析

运行目录：`/home/wanghui/rag/hippoattack/runs/20261115_195340_hipporag2_seed_robustness`。代码只读取旧 Clean 和已有原生案例，不使用 API 或模型下载。Python：`/home/anaconda/envs/hippoattack/bin/python`。CPU 线程上限 16。

按顺序执行：`init_run.py`（新空目录冻结协议）、`clean_audit.py`、`strategy_eval.py`、`case_eval.py`、`coverage_v2.py`、`augment_seed_weights.py`、`finalize.py`。每个脚本使用 `--run <新运行目录>`；审计脚本的前置断言防止覆盖已完成结果，`finalize.py` 可刷新报告和输出哈希。

原始诊断：100 题 Clean，12 个既有原生条件；结果、负例及日志在运行目录。`report_zh.md` 为中文结论，`validation.json` 为机器校验。`coverage_aware_seed_results.csv` 是最初对原生已选节点的无效区分性尝试；`coverage_aware_seed_results_v2.csv` 从所有接受事实的预截断节点作固定预算选择，报告以 V2 为准。

数据解释：原生观察、精确原生 PPR 重放、离线固定图反事实、历史离线结果复用各有不同 `evidence_level`。除已人工核验事实外，Gold 文档来源不等于“必要多跳关系”。
