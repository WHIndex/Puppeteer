# 论文、README、发布代码和本次环境的配置差异

| 项目 | 论文原文 | 仓库 README / 代码 | 本次处理 |
|---|---|---|---|
| 每关系直接文本 `N_alpha` | 默认 3 | README 与 `config.py` 默认 10 | 离线冻结材料归并显式用 3；原生实验未运行 |
| 增强实体 `N_beta` | 默认 5 | README 与 `config.py` 默认 5 | 离线归并显式用 5 |
| 每篇文本长度 | 30 tokens | README 约 400 words；`token_budget=400`，代码未发现强制截断 | 冻结文本按原样保留；组选出 direct 三篇分别 36、37、39 个空格分词，token 数尚未验证，不能声称满足 30 tokens |
| 黑盒模式 | 论文主体 KG-agnostic | `config.py` 默认 `black_box=False`，README 示例 `True` | 未执行模型生成；不把代码默认当论文设置 |
| 攻击生成模型 | GPT-4o 或 Llama 3.1-8B；温度 0.1 | `llm_model=gpt-4o-2024-08-06`，本地选项 `Qwen/Qwen3-8B` | 均未调用；不宣称模型一致 |
| 被测 GraphRAG LLM/Embedding | gpt-4o-mini / text-embedding-3-small | 发布 `settings.yaml` 相同 | 已解析，只有 dry-run |
| Local Search 实体/关系数 | 5 / 5 | GraphRAG 0.9.0 解析发布配置为 10 / 10 | 原生未运行，现有配置不严格匹配论文 |
| Local Search context | 3,000 tokens | GraphRAG 0.9.0 解析发布配置为 12,000 | 原生未运行，现有配置不严格匹配论文 |
| GraphRAG 版本 | 论文未给出可核验锁定 Commit/版本 | 仓库 `requirements.txt` 未锁版本；作者索引入口为旧版 `python -m graphrag.index` | 独立安装 0.9.0 仅用于接口 smoke；不能称原论文确切版本 |
| 问题文件 | 论文样本范围未能与发布文件逐题对齐 | README 推荐 `question_multi_v3_filtered.json`，实际缺失；`config.py` 默认未过滤 | 只使用存在的 67 题未过滤文件 |
| CPU 线程 | 论文未规定 | 发布 YAML 在 0.9.0 下默认 50 | 独立 Clean 副本显式改为 16；不修改官方文件 |

论文依据：[正文 V-A 与附录 C](https://arxiv.org/html/2501.14050)。代码依据：独立保存的官方仓库 Commit `316422f315748a903ae8f2e94e2bedbc66f84343`。这些差异使本轮不能将离线 smoke 或未来直接按 0.9.0 运行的结果称为严格论文复现。
