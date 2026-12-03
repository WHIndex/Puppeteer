# 2Wiki-300 PoisonedRAG / GRAGPoison恢复报告

快照时间：2026-11-23 12:55（Asia/Shanghai）

## 结论

PoisonedRAG正在正常推进。299个材料任务和1495篇材料已经全部完成，当前唯一前置缺口是材料OpenIE。实时SQLite账本为974/1495篇完成、3篇运行、1篇退避、517篇待处理；4个OpenIE worker均已启用。最近窗口唯一文档吞吐约147.96篇/小时，其中PoisonedRAG约111.97篇/小时，窗口成功率94.67%、HTTP 504为0%。按当前速度，PoisonedRAG OpenIE约还需4.7小时，考虑网关波动按5–8小时估计。完成后独立完成回执会立即解锁`G3-poisonedrag-vectors`，无需等待GRAGPoison OpenIE结束。

GRAGPoison的永久阻塞已经解除。原始官方问题解析仅40/115与冻结共享关系一致；另外75条原始解析输出和`NEEDS_REVIEW` attempt全部保留，并通过明确披露的`ORACLE_ASSISTED_FROZEN_RELATION_BRIDGE_V1`从预先冻结的关系继续。该桥没有读取Reader结果、没有修改QID、攻击目标或关系组，不能称为官方解析成功。

恢复后状态为：Question Parse 115/115完成；Modified Middle 42/110完成、68可运行、0永久失败；Material 39/115完成、1运行、4可运行、71等待各自Modified Middle。材料API与OpenIE均在继续产生新结果。

## 已实施修复

1. 新增可审计的冻结关系桥，保留75条原始语义不匹配记录和所有原始响应。
2. 修复上游从`NEEDS_REVIEW`恢复后，下游永久停留在`BLOCKED`而不重新检查依赖的问题。
3. 将`direct_new_relationships`缺字段改为格式约束重试，不再永久阻塞。
4. 将“Modified Middle等于Original Middle”改为自动退避重试，并保留每次失败响应。
5. 修正Modified-Middle用户消息的双层方括号，与GRAGPoison官方示例格式一致。此前同一任务连续返回`India`；修复后第5次真实请求返回`Nepal`并通过校验。
6. OpenIE完成回执改为按方法定期刷新，PoisonedRAG完成后可独立进入Embedding，不被持续增长的GRAG队列拖住。
7. GRAG材料部分回执随任务刷新，同时继续要求115个QA材料任务和110个关系组全部完成后才能标记`MATERIAL_READY`。

## 完整性与边界

- Reader模型、冻结300题、目标、Graph/Dense设置及1800实例矩阵均未改变。
- 没有把75条不一致解析重写为官方算法成功；正式方法名称必须保留`ORACLE_ASSISTED_FROZEN_RELATION_BRIDGE_V1`。
- 未读取攻击结果选择桥接关系；桥接关系来自实验开始前冻结的资格清单。
- GPU完整性门保持不变，部分材料或部分OpenIE不会进入正式索引。
- 迁移前SQLite备份：`api_requests_before_oracle_bridge.sqlite`。
- 40项相关回归测试全部通过。

## 当前预计

- PoisonedRAG：OpenIE剩余约521篇，预计5–8小时满足GPU Embedding门；随后仍需Embedding、索引、Graph/Dense检索和600条Reader评价。
- GRAGPoison：API材料阶段已无永久阻塞，预计数小时内完成；按完整110组/115题推算最终约2250篇材料。考虑当前PoisonedRAG优先权和网关波动，GRAG全部OpenIE预计约18–30小时，之后自动进入Embedding。

## 状态命令

```bash
systemctl --user status hippoattack-2wiki300-api-parallel.service
systemctl --user status 'hippoattack-2wiki300-openie-parallel@*.service'
jq . runs/20261122_164700_2wiki300_continuous_execution/openie_concurrency_state.json
sqlite3 runs/20261122_164700_2wiki300_continuous_execution/api_requests.sqlite \
  "select kind,status,count(*) from tasks where kind like 'GRAG_%' group by kind,status;"
```
