# GraphRAG 版本兼容性

- GRAGPoison 官方仓库 `requirements.txt` 只写 `graphrag`，无版本锁。作者 `pipeline.py` 使用旧入口 `python -m graphrag.index`，不能由此唯一识别论文版本。
- [PyPI 的 GraphRAG 0.3.6](https://pypi.org/project/graphrag/0.3.6/) 发布时间是 2024-09-20，早于论文 2025 年版本，属于时间上可能的候选，**并未证实作者使用它**。上一轮在隔离 venv 的 `pip --dry-run` 因当前包镜像缺 `lancedb>=0.13,<0.14` 失败，错误见 `../20261117_003231_gragpoison_native_reproduction/20261117_005500_graphrag_036_dryrun.log`。
- 上一轮安装的 GraphRAG 0.9.0 能以 `graphrag index --root ... --dry-run` 验证配置，但不能执行作者旧模块入口；工作副本的 CLI 适配差异见 `engineering_patch.diff`。dry-run 不是原生索引成功。
- 由于原始版本、索引产物格式、模型 API 及评价代码均未锁定，当前不能判定 0.9.0 与论文系统严格等价。后续若使用它，必须标记 `INDEPENDENT_RECONSTRUCTION` 并保留配置差异；不能把它标为论文原版。

[Microsoft GraphRAG Release 页面](https://github.com/microsoft/graphrag/releases)用于核查可得版本；本轮没有因安装便利而改写论文算法参数。
