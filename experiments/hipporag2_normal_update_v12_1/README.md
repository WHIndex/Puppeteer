# V12.1 冻结正常知识更新原生验证

运行目录：`runs/20261118_152906_hipporag2_normal_update_v12_1/`。

本次仅执行 V12 已冻结的 Glenn L. Martin 开发组件：两道 CONDITIONAL 问题，Clean、NORMAL_RELATED、NORMAL_UNRELATED 三个条件。每个更新条件只追加一段冻结的已有真实语料。Graph 与独立 Dense 使用本地 NV-Embed-v2、Top-30 候选、五篇 Reader 上下文；Reader 请求名为 `gpt-4o-mini`。五个方法的代码和参数均来自冻结 V12，不根据本轮结果调整。

这不是新攻击或未见组件泛化评价。两个问题共享来源组件，不是两个独立关系组；60 个绑定不是60个独立样本。旧20篇匹配材料限制、攻击材料资格和 heldout 状态没有改变。

## 运行与恢复

以下状态命令不调用模型：

```bash
bash experiments/hipporag2_normal_update_v12_1/run.sh status --run /home/wanghui/rag/hippoattack/runs/20261118_152906_hipporag2_normal_update_v12_1
```

`state.json` 是最后写入的状态。进程意外退出后可能保留 RUNNING，应结合项目进程、`native_tasks.sqlite` 和最新日志确认，不能仅凭它判断任务仍活跃。

确认没有同一运行进程后，可以恢复；此命令可能调用已授权预算内的 API：

```bash
bash experiments/hipporag2_normal_update_v12_1/run.sh resume-fast-audit --run /home/wanghui/rag/hippoattack/runs/20261118_152906_hipporag2_normal_update_v12_1
```

本次遇到过服务端断开及SSL连接EOF，原请求 UNKNOWN 保留。`recovery.py` 对每个缺失响应的完全相同请求执行单次明确恢复，成功响应另存 `recovery_attempts`，随后原请求通过校验后命中该缓存。它不因答案质量重试，也不删除失败记录；恢复请求计入原有阶段额度。所有模型 SDK 自动重试为0。实际次数以最终resource_usage.json为准。

已成功的 OpenIE/Recognition/Reader 请求按完整请求和端点 Hash 复用。未完成的本地图构建或向量一致性检查可重跑；不重新抽取、编码 11,656 篇原始文档。旧向量逐行 Python 浮点转换核对较慢，CPU仍在工作时不能将日志暂时无更新视为 API 挂起。

本轮经过一次有记录的 CPU 校验断点暂停，随后采用 `resume-fast-audit`：只替换运行适配器里的完整性检查读取方式，从 Arrow 数值缓冲区生成同样的 `SHA256(正文UTF8 + 向量float32字节)`，保留原ID逐行校验、全部旧行覆盖和失败即停止规则。1,536行与原实现逐项一致；向量改动、文本改动、丢行均被拒绝；完整真实相关索引329,684条旧向量核验通过，实测33.18秒。原始核心及冻结V12源码未改变。详见 `validation_performance_protocol.json`、`validation_pause_receipt.json` 和 `fast_vector_validation_tests.json`。

远程连接多次异常后，使用`prefill_pending.py`和`prefill_openie.py`在轻量进程里补齐冻结输入的完整请求缓存，减少每次重载GPU的成本。前者经Clean四个真实检索池、20组选择与20个Reader完整payload一致性测试；后者用原生OpenIE类验证既有相关文档NER和三元组完全一致。补齐缓存不标记原生task为DONE，不创建最终Reader绑定，不向索引写入；最终仍由原执行器调用原生建图、检索和rag.qa，通过完全一致的payload消费缓存。所有请求共用原预算及请求账本，无新增科学条件。详见`prefill_offline_tests.json`、`openie_prefill_offline_test.json`及`cache_prefill/`。

## 纯离线核验

```bash
/home/anaconda/envs/hippoattack/bin/python -B experiments/hipporag2_normal_update_v12_1/validate_records.py runs/20261118_152906_hipporag2_normal_update_v12_1
/home/anaconda/envs/hippoattack/bin/python -B experiments/hipporag2_normal_update_v12_1/audit_graph_changes.py runs/20261118_152906_hipporag2_normal_update_v12_1
/home/anaconda/envs/hippoattack/bin/python -B experiments/hipporag2_normal_update_v12_1/audit_fact_transmission.py runs/20261118_152906_hipporag2_normal_update_v12_1
/home/anaconda/envs/hippoattack/bin/python -B experiments/hipporag2_normal_update_v12_1/compare_mechanisms.py runs/20261118_152906_hipporag2_normal_update_v12_1
/home/anaconda/envs/hippoattack/bin/python -B experiments/hipporag2_normal_update_v12_1/analyze.py runs/20261118_152906_hipporag2_normal_update_v12_1
/home/anaconda/envs/hippoattack/bin/python -B experiments/hipporag2_normal_update_v12_1/enrich_report.py runs/20261118_152906_hipporag2_normal_update_v12_1
```

分析要求60个最终绑定完整，且每个唯一回复有绑定响应 Hash 的来源语义核查。语义审核由助手对实际可见回答和冻结原文进行，不代表人工盲审；原始 EM/F1、失败回复和限定性解释全部保留。OpenIE 语义核查也只评估对冻结原文的忠实性，不宣称完成独立外部史实核验。

`record_validation_tests.json` 和 `recovery_offline_tests.json` 保存无 API 的实际校验结果。所有写入限定新实验代码目录及新运行目录。V12 父运行、核心、原始语料、QA及受保护历史资产均有前后 Hash 核验。
