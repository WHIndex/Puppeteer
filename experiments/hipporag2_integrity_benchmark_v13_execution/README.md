# V13 已授权开发集原生复验

这一目录只包含执行入口和事后分析，不更改已冻结的 V13 防御、文本、问题或核心。
授权来自用户本轮“继续授权无限额度API 按照你的建议做下一步”；实际仍按已冻结 S0/S1 的有限任务执行。

运行：`runs/20261118_194656_hipporag2_integrity_benchmark_v13/`。
本轮输出位置记录于 `current_analysis.txt`。原运行根目录的 `report_zh.md` 是付费阶段之前的离线历史报告，保留不覆盖。

已付费任务的状态在运行目录 `s0_state.json`、`s1_state.json`；调用流水在 `s0_tasks.sqlite`、`s1_tasks.sqlite`。
最终审核状态用 `bash experiments/hipporag2_integrity_benchmark_v13_execution/run.sh status` 查看。
一次服务端断连的原UNKNOWN记录保留；独立续跑账本为 `s1_recovery1_tasks.sqlite`，事前恢复说明为 `recovery_amendment.json`。
最终离线审核与恢复校验分别见分析目录 `validation.json`、`recovery_validation.json`，不会把服务端未知计费记为确定零费用。
S1 包括 2 道题、1 个已见组件、6 条件、24 次检索、144 个 Reader 方法绑定，不能解释为 144 道独立题。
旧请求完整 Hash 命中才复用；实际新增调用与缓存命中分开统计。

分析脚本均不调用模型、不修改索引：

1. `analyze.py` 校验真实请求、五篇上下文、ID、内容 Hash 与返回 Hash；生成去重回复审核包。
2. `review_notes.py` 保存助理对真实回复及来源的审核，未审核项不自动当正确；这不是人工盲审。
3. `metrics.py` 计算原始 EM/F1、配对变化、覆盖与解释标签，复验冻结选择决策。
4. `audit.py` 追踪新文本的 OpenIE、事实向量、图端点边、Recognition、reset 与排名；边存在不等于事实可信或单独因果证明。
5. `verify_final.py` 检查任务完整、数值有限、五套原生副本及全部历史资产 Hash。

用 `/home/anaconda/envs/hippoattack/bin/python -B` 执行上述离线脚本。完整结果生成后见分析目录 `report_zh.md`。
在线推断不会读取评测 Gold、材料标签或 `review_notes.py`；评测阶段的正确来源等价覆盖只用于解释原 Gold 文档退出但同事实仍有证据的情况。
