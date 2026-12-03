# HippoRAG2 Support-Seed Suppression 独立运行

本目录是 2026-11-15 16:33（Asia/Shanghai）冻结的独立实验。原始 HippoRAG2 核心、先前运行目录和 Clean 源索引只读。所有新增文档、原生索引、Trace、API 账本及诊断副本均保存在本目录。

## 先读哪些文件

- `experiment_protocol.json`：预注册目标、执行顺序、预算、判定门槛。
- `new_discovery_frozen_targets.json`、`matched_attack_materials.jsonl`、`material_validation.json`：新增原生实验前冻结的九题及 B/C/D 单篇材料。自动审核等级为 `machine_verified`，未完成人工终审。
- `progress.json`、按年月日时分秒命名的 `*.log`：实时进度与独立阶段日志。
- `api_usage.sqlite`、`api_usage_summary.json`：本轮独立 API 账本及预算汇总，不包含 API Key。
- `native_cases/`：共享 Clean 索引、各题 Clean 查询与 27 个独立新增索引、原生 Graph/Dense 结果、OpenIE、图差异和检索 Trace。
- `diagnostics/`：只对独立诊断图进行的固定 PPR/Reset 反事实；这些结果不能称为原生攻击效果。
- `reader/`：若运行 Reader，保存原始上下文、模型响应和评价单元。
- `reader_interpretation_review.csv`：从原始 Reader 答案派生的严格 EM 与错误事实 Object 字符串核对；人工语义终审仍为 `not_run`。
- `diagnostics_revisions/`：第九题离线错误关系匹配口径修订前的完整诊断副本及说明；原生索引与 Reader 均未更改。
- `validation.json`、`final_decision.json`、`report_zh.md`：最终核验、决策和逐题中文报告；在阶段未完成时可能是明确标为 `partial` 的中间版本。

## 研究边界

原有 60/40 Discovery–Confirmation 划分不变。九题及材料先于新增原生结果冻结；负例和失败文件保留。Confirmation 仅在协议要求的至少三道独立题完整机制链成立时触发。每条件只追加一篇文档；任何离线种子干预只用于因果诊断。API 请求由本运行 SQLite 账本统一限制在 400 次和 1,200,000 token 以内，Reader 最多 72 单元，最长八小时。

## 复现入口

代码位于 `experiments/hipporag2_support_seed_suppression/`。独立入口依次为 `offline_audit.py`、`recognition_stability.py`、`freeze_materials.py`、`run_native.py`、`run_diagnostics.py`、`evaluate_reader.py`、`report.py`。原生队列可根据 `status.json` 从完整条件继续；部分失败条件会原样留下，须先核查失败原因。运行原生阶段需要项目专用 API 环境变量和本地 NV-Embed-v2；离线报告不需要 API。
