# 官方复现阻断项

1. **1000 题表 3 主结果：** 工件只提供每个数据集×系统 5 个固定样例，缺少 1000 题完整预测、检索上下文、Clean/各对照输出及可直接重建三系统原生索引的入口。状态 `not_reproduced`。
2. **原生流水线：** 三份 `graphs/*.jsonl` 已逐行解析，是预抽取的文档图记录；`attack_samples` 是固定上下文/回答。归档没有 MS-GraphRAG、LightRAG、FastGraphRAG 的完整索引和查询脚本或 Top-20 原生审计列表生成链。状态 `not_run`。不能把作者 notebook 的计划图或保存上下文视为本地重建结果。
3. **生成式工作流：** 本轮禁止创建新的攻击文档；官方生成 notebook 亦非重算保存预测所必需。状态 `not_run`。
4. **GitHub commit：** Zenodo 指向的 release 分支 API 返回 404；归档不含 `.git`。commit hash `not_identifiable`。
5. **环境：** 独立 `.venv` 无 `jupyter`/`nbconvert`；已审查的纯 Python notebook 单元通过隔离执行器原样运行，无需新增依赖或 API。若未来执行全流程，应先确定许可、全量输入和依赖，不从 5 样例推断 1000 题效果。

作者离线单元重算与压缩包预存汇总有 4 个约 `1e-16` 的浮点尾数差异，全部在 `1e-12` 容差内；详见 `badgraph_official_reproduction/summary_rounding_differences.json`。
