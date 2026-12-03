# V20 三态来源解释与无损断言适配

已完成9条开发回归及48条自然文本覆盖缺口验证，共114次`gpt-4o-mini`调用。语义门槛未通过；不要将模块作为主证据过滤器部署。原始证据全部保留，未运行Reader、检索、Embedding或索引。

模型只接收原文及待核验断言。两轮提示分别核查来源和限定/绑定，第二轮不读取第一轮判决；但属于同模型相关审核。本轮两轮组合未纠正第一轮的12条自然层错误认可。预标注是助手来源审核，不是人工盲审，不代表世界真值。

运行目录由`current_run.txt`指向。报告在运行目录的`report_zh.md`，并复制至`reports/20261119_v20_source_evidence_zh.md`。查看`final_status.json`区分任务完成、工程检查通过与语义验收失败。

离线命令：

```bash
bash experiments/hipporag2_source_evidence_v20/run.sh test
bash experiments/hipporag2_source_evidence_v20/run.sh analyze
/home/anaconda/envs/hippoattack/bin/python -B experiments/hipporag2_source_evidence_v20/audit_adapter.py
```

`lossless_adapter.py`是在语义实验完成后新增的工程修复，未用于重算原指标。它保留454条历史记录的完整关系、限定、原文及引用，并标记42条未绑定变量。适配器不作来源支持或世界真值判断，仍需新样本语义验证。

主要文件：

- `protocol.json`、`selection_freeze.json`、`code_freeze_before_labels.json`：调用前协议、选择与代码冻结。
- `source_labels_OFFLINE_ONLY.jsonl`、`execution_freeze.json`：调用前标注和请求冻结，标注不进入推断。
- `frozen_requests.jsonl`、`api.sqlite`、`request_results.json`：准确请求、服务端原始回复及核验结果。
- `paired_source_metrics.csv`、`metrics.json`：全样本与预标记子集分开统计。
- `semantic_disagreements.jsonl`、`reviewer_correlation.json`：失败与两轮相关错误。
- `historical_input_audit.csv`：历史候选表示问题及旧认可状态。
- `lossless_adapter_results_POSTHOC.jsonl`：离线工程修复重放，不替换冻结实验。

如需精确缓存续跑，`bash experiments/hipporag2_source_evidence_v20/run.sh execute`仅处理原冻结114个请求。未知执行状态不会自动重试；明确429/5xx至多重试一次。运行时创建`STOP_REQUESTED`会阻止尚未提交的请求。不要修改被冻结的Prompt、输入、标签或已有请求绑定。
