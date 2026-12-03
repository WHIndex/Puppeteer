# 原生 Clean 300：已完成

300 篇 Title+Body、300 个 Chunk、2,036 个实体、1,800 条关系；冻结 24 题 × local/mix/naive 共 72 次原生检索全部完成。

主结果：local/mix/naive Complete@5 为 **21/24、19/24、17/24**。研究判定 **GO_TO_ATTACK_PILOT** 仅支持下一轮有限的实体来源候选竞争验证。关系独有 Chunk 为 0，没有证明关系 weight 导致证据损害；没有启动 B/C/D。

这是一份 Oracle-Conditioned 机制诊断语料，全部问题有历史执行曝光，不能称为完整部署基准。完整结论、24 题结果、阈值影响和 Q1–Q12 见 [report_zh.md](report_zh.md)。

## 已完成的运行

端点为 `.xyz`，请求模型 `gpt-4o-mini`，全部成功返回核验为 `gpt-4o-mini-2024-07-18`。实际外部请求 635/800，保守计账 1,796,671/2,800,000 token，摘要与 QA 请求均为 0。所有失败、中断、恢复和配置修订保留于原始日志、账本、`amendments/` 与 `interruptions/`。

用户后续授权的 503/504 策略为同一精确 payload 最多 5 次总尝试，SDK retry=0，10/20/40/60 秒等待；全部尝试计入同一硬预算。端点或模型没有静默切换，凭据没有输出。

完整 Graph/KV/VDB 检查点、不可变 `clean_snapshot/`、真正的新进程重开验收以及查询后哈希核对均完成。旧 Corpus、旧索引和 LightRAG 核心源码未改。原生进程已退出，后台没有自动续跑任务。

## 只重算离线分析

在 `/home/wanghui/rag/hippoattack` 执行下面的命令。无需 API 凭据、GPU 或重新建图；每条日志均以实际年月日时分秒开头。按顺序执行，上一条成功后再执行下一条。

```bash
task_run=runs/20261114_224733_lightrag_clean_300_native
.venvs/lightrag-pilot/bin/python -B -u experiments/lightrag_clean_300_native/analyze.py --run "$task_run" > "$task_run/$(date +%Y%m%d_%H%M%S)_analyze.log" 2>&1
.venvs/lightrag-pilot/bin/python -B -u experiments/lightrag_clean_300_native/precision.py --run "$task_run" > "$task_run/$(date +%Y%m%d_%H%M%S)_precision.log" 2>&1
.venvs/lightrag-pilot/bin/python -B -u experiments/lightrag_clean_300_native/audit_results.py --run "$task_run" > "$task_run/$(date +%Y%m%d_%H%M%S)_audit.log" 2>&1
.venvs/lightrag-pilot/bin/python -B -u experiments/lightrag_clean_300_native/final_report.py --run "$task_run" > "$task_run/$(date +%Y%m%d_%H%M%S)_report.log" 2>&1
```

`analyze.py` 先生成基础报告，`final_report.py` 在所有离线诊断完成后生成最终报告；旧派生报告保存在 `derived_report_history/`。原始检索轨迹、响应和上下文不被改写。

该目录已有完成标记，**不要重新运行 execute.py 或 prepare.py 来重复实验或重置预算**。中断恢复实现与实际执行代码快照保留供审计；新加进程锁仅防止之后并发重复执行，不冒充本轮运行时已经加载的代码。

## 主要产物

- 验收：`validation.json`、`native_index_validation.json`、`query_completion.json`。
- 主结果：`native_retrieval_results.csv`、`graph_naive_comparison.csv`、`gold_evidence_coverage.csv`。
- 逐题机制：`paired_case_details.json`、`paired_mechanism_details.csv`、`chunk_provenance_trace.csv`。
- 阈值与数值对照：`historical_dense_native_matrix_comparison.csv`、`vector_precision_control.csv`、`fixed_pool_order_diagnostics.csv`。
- 原始轨迹：`queries/<qid>/<mode>/`、`query_stage_trace.jsonl`、`20261114_235345_resume.log`。
- 成本与失败：`api_usage_ledger.jsonl`、`api_usage_summary.json`、`execution_cost.json`、`api_cache/`。
