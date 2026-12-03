# 2026-11-17 原生 QA 中断诊断与修复

截至复查时，本轮未完成。`clean_index_status.json` 为 `COMPLETED`（331.86 秒），`clean_qa_status.json` 为 `FAILED`（8.87 秒），Poison 索引、Poison QA 和配对评估均未启动。旧进程已退出；历史日志和三条失败记录保留。

原始 `clean_native_qa.jsonl` 记录了第一题 `ZeroDivisionError: integer division or modulo by zero`，第二、三题 `TypeError: Query column vector must be a vector. Got list<item: double>.`。旧 `query.py` 未显式指向原生索引向量表，GraphRAG 0.9.0 的兼容分支会在查询时重建 LanceDB 表；该分支创建的 `list<double>` 列无法由已安装的 LanceDB 0.17.0 检索。第一题的具体除零位置未在旧日志保留完整调用栈，因此该错误与同一兼容分支的关系属于修复前后对照推断，不把它当作已定位的源码行。

修复限于独立复现实验的 `subset/query.py` 和流水线恢复检查。查询显式使用 Clean/Poison 原生索引阶段生成的 `output/lancedb/default-entity-description.lance`，其列类型为 `fixed_size_list<float>[1536]`；缺表即报错，不静默改用其他检索。查询层级固定为 1，Clean/Poison 一致；Clean 原生索引只有 0、1 两级。索引恢复现同时要求阶段状态 `COMPLETED` 和原生向量资产存在，防止中断后把部分 Parquet 误认成完整索引。

验证：`diagnostic_clean_q1_level1.jsonl` 与 `diagnostic_clean_q2_level1.jsonl` 分别对原失败题做了一次真实 GraphRAG local_search 与 Reader 调用，两题均为 `COMPLETED`，耗时 19.84 秒、19.00 秒。这两个独立诊断文件不计入 67 题正式 QA；原失败记录未删。Python AST 和启动脚本 Bash 语法检查通过。

仍需重新启动流水线才能验证全部 67×2 题及 Poison 索引。本次已证实修复前两题，但不承诺其他题都成功。完整四数据集论文复现仍受官方发布资产缺口限制，本运行只覆盖公开 MuSiQue 67 题子集。
