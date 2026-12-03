# 原生 Clean 基线状态：NOT_RUN

已在隔离副本中复制发布的 Clean 输入、Prompt 与配置，调用工作副本的 GraphRAG 0.9.0 适配入口完成 `--dry-run`，命令返回码为 0。此操作验证命令、依赖、输入位置与 YAML 解析；没有执行 LLM 抽取、图索引、原生查询或 Reader。

阻断原生 Clean 实验的直接约束是本轮可验证的新付费 API 预算为 0，而发布材料没有可复用的原生图索引。GraphRAG 版本又未由官方仓库锁定，且目前 0.9.0 解析得到的 Local Search 参数与论文附录 C 不同。Clean EM/F1、GraphRAG 实体和关系、上下文及 Reader 原文均**未知**。

具体状态见 `clean_native_results.csv.NOT_RUN.json` 与 `clean_reader_outputs.jsonl.NOT_RUN.json`。这两个文件名的真实结果文件未创建。
