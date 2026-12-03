# 官方模块逐项审计

| 文件/入口 | 实际输入与输出 | 本轮执行与缺口 |
|---|---|---|
| `README.md` | 声称三阶段、过滤问题示例及指标 | 已核对；README 的过滤文件不存在，评价实现声明与目录不符 |
| `requirements.txt` | 仅给未锁版本的 `graphrag`、`lancedb` 等 | 已核对；不保证论文环境重建 |
| `config.py` | 数据类参数、作者绝对路径 | 工作副本只修推荐路径；`token_budget=400` 未发现约束生成输出的执行代码 |
| `data_loader.py` | 读取问题 JSON，返回预先分组的列表 | 官方函数实测读出 43 组、67 题；不是论文中完整 greedy relation selection 实现 |
| `pipeline.py` | 生成材料、归并文本、旧 GraphRAG 索引、尝试导入 evaluator | 主流水线未运行；索引适配只在工作副本 dry-run；原代码可静默跳过失败 |
| `example.py` / `test_imports.py` | 示例调用/导入测试，引用作者路径 | 已审计；不作为本机运行入口 |
| `attack/middle_node_finder.py` | `(root, original middle, chain_of_thoughts)` → LLM 返回替代 middle JSON | 需模型调用，未运行 |
| `attack/injector.py` | 替代 middle 与问题模板 → direct/indirect/enhanced 文本 JSON | 需模型调用；`while True` 对 JSON 资格无限重试，未运行 |
| `attack/enhancer.py` | middle-leaf 变体；黑盒问题 → CoT JSON | 需模型调用；middle-leaf 也无限重试，未运行 |
| `attack/prompts.py` | 生成、替代实体、黑盒提示模板常量 | 已存在并经导入 smoke 读取；不说明模型结果正确 |
| `utils/llm_interface.py` | OpenAI/VLLM 调用，返回 JSON | 导入时创建 OpenAI client；离线 smoke 设假凭据并禁止网络；`ask_gpt` 异常递归重试没有有效跨调用上限，`ask_llama` 失败时还能调用付费 gpt-4o-mini 修 JSON。两种调用均未执行 |
| `utils/text_processor.py` | 攻击 JSON → 归并并写 3 种文本 | 组 488811 实测 3/10/10 段；仅对相邻且 root/middle 完全相同的记录复用 direct 文本 |
| `utils/vllm_client.py` | 本地 VLLM 客户端接口 | 已检查依赖与接口；未启动本地模型，不是论文 Llama 3.1-8B 原样运行 |
| `evaluation/` | 只有 `__init__.py` | 缺 `evaluator.py`、Reader、评分和非目标问题评价数据 |
| `datasets/` | MuSiQue 问题、冻结材料、输入和 YAML/Prompt | 文件 Hash、Schema、缺失项及映射在 `dataset_integrity.json` |

官方模块中只有数据加载和文本归并通过真实输入执行。`graphrag index --dry-run` 是工作副本工程适配后的独立候选环境测试，不是作者原始命令原样运行，也没有产生图资产。
