# BadGraph 复现及 HippoRAG2 结构机制分析

`badgraph_official_reproduction/` 保存 USENIX PDF、Zenodo 元数据、作者离线验证 notebook 的隔离副本、6 个固定样例文件和运行日志。`hipporag2_mechanism_analysis/` 保存历史机制研究的只读对照说明。本目录其余文件给出工件核验、论文目标、本地重算及跨系统分析。

分类：`OFFICIAL_RESULT_RECOMPUTED`（作者固定预测的 5 样例/组合重算）；论文 1000 题主结果 `not_reproduced`；原生完整实验 `not_run`。历史输入只读；无新攻击材料、索引、API、Reader 或模型下载。

可复核入口：[研究代码](../../experiments/badgraph_reproduction_and_hipporag2_analysis/build_offline.py)；核心结果 `validation.json`、`report_zh.md`、`badgraph_reproduction_results.csv`、`badgraph_paper_vs_reproduction.csv`。
