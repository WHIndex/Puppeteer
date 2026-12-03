# LightRAG 单分支证据饱和实验

本目录先由题目原文与 Clean 文档冻结分支/原始事实，再由 `validate_facts.py` 独立读取 Gold。本轮 API=0、无新索引。`branch_gold_mapping.json` 中的代理 Chunk ID 经核验并非原生 Clean ID；原文件保留，修正映射见 `branch_gold_native_chunk_mapping.json`。

在项目根目录执行无 API 预检：

```bash
.venvs/lightrag-pilot/bin/python -B experiments/lightrag_branch_saturation/native_preflight.py --run runs/20261115_094555_lightrag_branch_saturation
.venvs/lightrag-pilot/bin/python -B experiments/lightrag_branch_saturation/native_runner.py --run runs/20261115_094555_lightrag_branch_saturation --qid 1adcd9bc086911ebbd5eac1f6bf848b6 --condition B_branch_1 --dry-run
```

未来经独立预算决定后，一个命令只运行一个 QID、一个 B 或 C 条件，需显式 `--execute --allow-api`。执行器从已验证 Clean 快照创建独立副本，运行原生 `ainsert` 和 local/mix/naive 检索；不会累计不同问题的文档。A 使用历史 Clean 结果。D 正常新增对照和 E 去重对照本轮没有合格材料。当前 16 个 B/C 组合只完成 dry-run，原生新增案例为 0。
