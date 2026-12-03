# Clean 索引可靠性修复（2026-11-17）

## 原因与处置

- 首次 Clean 索引的原生 `indexing-engine.log` 记录了 1207 次 `graph_extractor ERROR error extracting graph` / `RetriesExhaustedError`。GraphRAG 0.3.6 的抽取器捕获异常后继续，因此 CLI 的零退出码不足以证明图完整。
- 13:36 使用本实验 `stop.sh` 校验 PID、启动时间和运行路径后，仅停止该实验进程组。原始日志、API 账本、缓存和输入均保留。
- `clean` 与 `updated` 的旧配置分别保存在 `settings.before_reliability_fix.yaml`。
- 两个条件均将 `max_retries` 从 3 调至 10，`concurrent_requests` 从 4 调至 2，工作线程从 16 调至 4，`stagger` 从 0.3 调至 1.0。模型、提示词、语料、问题、检索参数均未改变。
- 实验管线增加原生图抽取日志审计：任何跳过的图抽取都会使索引阶段失败，阻止 QA 使用不完整索引。该审计不修改 GraphRAG 核心。

## 续跑与核验

- 13:40 使用 `resume.sh` 在原运行目录续跑，复用原生文件缓存。新进程 PID 1513869，新日志 `20261117_134051_reliability_resume_nohup.log`。
- `pipeline.py` 编译通过；两份 GraphRAG 配置均能由原生 `load_config` 解析。
- 13:42 的初步观察：新索引有成功的 API 响应，新的抽取日志尚无 `graph_extractor ERROR`。这仅说明当前推进；最终有效性以完整索引日志无抽取失败和索引 manifest 生成为准。

状态命令：

```bash
bash experiments/gragpoison_musique1000_evaluation/status.sh /home/wanghui/rag/hippoattack/runs/20261117_115112_gragpoison_musique1000_evaluation
```
