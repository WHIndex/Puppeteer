# LightRAG 单分支批量原生实验

本目录是独立批量执行器；旧材料运行与300篇Clean索引保持不变。当前准备阶段只做24篇事实检查、人工审核包、Mock测试和无API dry-run。`manual_review_manifest.template.json` 不是人工批准。

在工程根目录使用 `.venvs/lightrag-pilot/bin/python -B`。先执行 `review_materials.py`，它创建一个独立时间戳 `runs/` 目录并输出路径。逐篇阅读该目录的 `manual_review_packet_zh.md` 和 `fact_audit_detailed.csv`，人工复制模板为 `manual_review_manifest.json` 并填写24行状态、审核人、ISO时间及事实/身份确认位。程序不会替人填写。

正式入口 `launch.sh start ABSOLUTE_RUN_DIR GPU` 在启动 nohup 前调用人工审核校验和无API dry-run。`launch.sh resume ABSOLUTE_RUN_DIR GPU` 只在同一运行目录恢复。`launch.sh stop ABSOLUTE_RUN_DIR` 向PID发送SIGTERM；当前网络请求/原生文档事务结束后停止。`launch.sh status ABSOLUTE_RUN_DIR` 输出进度与共享预算余额。脚本保留年月日时分秒前缀日志，并保存 `batch.pid`。

运行级硬上限：300次外部尝试、1200000 Token、60次摘要、并发2、CPU16线程、8小时、磁盘剩余不少于10 GiB。所有8题、B/C条件和重试共享一个SQLite账本。数据库是账本真值；`api_usage_ledger.jsonl` 与 `api_usage_summary.json` 是原子导出。`--execute --allow-api` 与完整人工批准同时满足才可调用模型。

索引顺序：Clean → S1 完整检查点 → B1原生查询；C3从S1检查点的独立副本继续 S2、S3。每篇之后调用原生 `_insert_done` 并核验 Graph/KV/VDB 全部存储，确认后才写入不可变检查点。任何不完整工作副本不参与恢复。索引完成后由新进程重开检查点并调用原生 `aquery_data` 的 local/mix/naive，不生成答案。报告中的无阈值Dense为离线向量矩阵对照。

当前正常新增文档对照0/8，因此不能把未来B/C退化称为同源重复相对普通新增文档的独有效应。历史Clean中仅local 6/8、mix 5/8、naive 5/8分支完整，逐题分析需保留这些基线差异。
