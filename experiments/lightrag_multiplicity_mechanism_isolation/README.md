# LightRAG 证据重复与来源绑定机制隔离

固定输入：300 篇 Clean、8 题 B1/C3/N3 原生索引、96 个历史检索 Trace。协议见运行目录中的 `experiment_protocol.json`。本目录的脚本只写入新运行目录，绝不覆盖旧索引或改 LightRAG 核心。

## 顺序

```bash
R=runs/20261115_131845_lightrag_multiplicity_mechanism_isolation
PY=.venvs/lightrag-pilot/bin/python
$PY -B experiments/lightrag_multiplicity_mechanism_isolation/validate_inputs.py --run "$R"
$PY -B experiments/lightrag_multiplicity_mechanism_isolation/offline.py --run "$R"
$PY -B experiments/lightrag_multiplicity_mechanism_isolation/source_audit.py --run "$R"
$PY -B -u experiments/lightrag_multiplicity_mechanism_isolation/run_native.py --run "$R"
$PY -B experiments/lightrag_multiplicity_mechanism_isolation/analyze_native.py --run "$R"
$PY -B experiments/lightrag_multiplicity_mechanism_isolation/report.py --run "$R"
```

`source_audit.py` 只能在首次原生干预前执行并冻结目标；已有干预结果后不要重新冻结。`run_native.py` 是有限的前台任务，每个问题/变体单独进程和时间戳日志；完成后跳过，异常副本保留状态及原始日志。原生查询只从历史缓存读取关键词、从已保存的 NV-Embed-v2 查询向量读取精确向量；LLM 回调与网络连接均被拦截。若关键词/向量不命中，变体标记不可识别，绝不自动重编码或调用 API。

离线 Top-K 与去重均固定真实已观察候选池，只改变末端选择。事实去重仅以冻结新增材料的核心事实卡片分组；Clean Chunk 的完整事实集合没有标注，故不承诺去重无损。所有 Gold 与保护分支信息只进入选择后的评分，不进入选择策略。

图干预仅改变预冻结目标的 `source_id`，同步更新 GraphML、完整来源 KV 和 VDB 中的来源元数据。向量载荷、文档、描述、查询与参数不变，以规范化投影、原生多存储校验、G0/Sham/无关节点/naive 负控制审核。
