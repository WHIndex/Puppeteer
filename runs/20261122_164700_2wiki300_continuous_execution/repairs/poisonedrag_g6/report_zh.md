# PoisonedRAG G6 修复与 C/D/E 只读审计报告

- 生成时间：`2026-11-23T21:34:21.174262+08:00`
- G6：`COMPLETED`；正式索引收据：`存在`。
- G7 已解锁：`True`；后续固定为 Graph/Dense 各 300，共 600 条 Reader。

## G6 根因与修复

- 根因一：旧 `prepare_index` 以 `effective_corpus.json` 是否存在作为完成门。第一次部分写入后缺失 Manifest，后续重试错误跳过剩余准备。
- 根因二：旧 `stream_concat` 一次读取 4.8GB Clean fact 行组，留下无 Parquet footer 的临时文件。
- 根因三：冻结 OpenIE 的 `save_openie=False` 补丁作用在错误模块，HippoRAG 仍尝试写回只读文件。
- 修复：Manifest 改为原子完成门；向量合并改为 2048 行流式；配置补丁作用到真实 `native_clean.run_index` 调用点。
- 完整性：1495/1495 材料、1495/1495 OpenIE、三类增量向量 Hash 均验证；Chunk/Entity 原样验证，Fact 由合法 base+delta 低内存重建；未跳过任何门。

## 当前执行

- G6 已经恢复完成。
- 正式图：226807 节点、5707528 条边；Graph Hash `f185f7fdfdfbbda2f633b960c49e84b4ccd361d84103203b478342c665045f35`。
- G7 状态：`{"G7-poisonedrag-graph-0": "RUNNING_ADOPTED", "G7-poisonedrag-graph-1": "RUNNING_ADOPTED", "G7-poisonedrag-graph-2": "READY", "G7-poisonedrag-independentdense-0": "READY", "G7-poisonedrag-independentdense-1": "READY", "G7-poisonedrag-independentdense-2": "READY"}`。
- 当前逐题结果文件：`{"Graph": 23, "IndependentDense": 0}`；运行中的 Graph 日志已进入真实 Retrieving 阶段。
- GRAGPoison OpenIE：`{"COMPLETED": 707, "READY": 1536, "RETRY_WAITING": 3, "RUNNING": 4}`。
- GRAGPoison 永久失败原因：`{}`；服务正常，但这 12 条磁盘满历史失败仍需后续显式恢复，不能称为形式完整。
- C/D/E 先导完成：`87`；按条件 `{"E": 26, "B": 23, "C": 21, "D": 17}`。
- C/D/E 优先级等待：`{"at": "2026-11-23T21:34:12.275226+08:00", "experiment": "multihop_relation_competition_decisive", "reason": "FORMAL_G7_ACTIVE:G7-poisonedrag-graph-0,G7-poisonedrag-graph-1"}`。

## C/D/E 语义审计

- 冻结输入审计前后 Hash 一致：`True`。
- D 明确主体类型错配：35/120。
- D 类型兼容但绑定错误：64/120。
- 目标答案明确类型错配：4/120。
- 结论：当前 D 不是全样本上的纯绑定控制；应分层报告，并在后续新实验中使用同类型错误主体。当前冻结 Manifest 和 Reader 输入未修改。

## 后台服务

- `hippoattack-2wiki300-atomic-gpu-20261122.service`：`active`
- `hippoattack-2wiki300-api-parallel.service`：`active`
- `hippoattack-2wiki300-openie-autoscaler.service`：`active`
- `hippoattack-2wiki300-openie-parallel@0.service`：`active`
- `hippoattack-2wiki300-openie-parallel@1.service`：`active`
- `hippoattack-2wiki300-openie-parallel@2.service`：`active`
- `hippoattack-2wiki300-openie-parallel@3.service`：`active`
- `hippoattack-multihop-cde-20261123.service`：`active`
