# 固定900题：OpenIE恢复、Graph等价性与Reader进度汇总

更新时间：2026-11-29 22:41 CST。

## 1. OpenIE UNKNOWN恢复

- 22:14冻结快照中的608条UNKNOWN里，2条已通过隔离恢复成功，606条仍为UNKNOWN。两条成功任务只重提缺失的Stage-2；原Attempt和失败回执保留，新Attempt分别为1360、1361，逻辑请求Hash不变，并记录`retry_of_attempt_id`与`potential_duplicate_billing=1`。
- 首批隔离恢复共4条：2条COMPLETED、2条再次UNKNOWN。失败的恢复Attempt没有HTTP状态、request ID或completion ID，因此没有再次重试。
- 在恢复开始前及普通池传输修复观察期间，又新增57条首次UNKNOWN；所以实时总数为663，而不是606。实时账本为708个完成Stage、663个UNKNOWN Stage、2个确定HTTP 400终态。
- 2条HTTP 400没有重试；其处置仍是保留Passage、显式空OpenIE并计入终态统计。

## 2. API连接诊断与熔断

- 已修复流式响应异常后未显式关闭连接造成的15秒`PoolTimeout`级联；修复后观察窗内`PoolTimeout=0`。
- 代理CONNECT、DNS/TLS基础链路的6次无鉴权探针均成功，HTTP/1.1首响应为0.64--0.98秒。实际Chat SSE仍有约30--35秒无HTTP的`RemoteProtocolError`，与代理/网关等待首个SSE chunk的固定超时现象一致；这不是增加客户端read timeout可以解决的问题。
- 2-worker修复代际14个正式首次Attempt中5个完成、9个UNKNOWN；随后1-worker仍复现同一问题。因此没有升到4 worker，也没有把恢复批次扩大到20条。
- 当前服务`hippoattack-dccer-fixed900-pooled-openie-proxy1-streamfix-v3-20261129.service`保持active/enabled，但`PAUSE_NEW_CLAIMS`已打开，服务为active/idle。熔断后`RUNNING=0`、`LEASED=0`且Attempt ID不再增加。
- 恢复门：先取得3次连续、完整落账的短SSE HTTP 200诊断，再运行4条隔离同Hash恢复；小批成功率可接受后才扩大。正式UNKNOWN不作为canary。

短观察窗内，传输修复代际共7/19个API Stage完成，并形成2篇完整OpenIE文档；约7分钟短窗折算约17篇/小时，但样本很小且失败率高，不能作为稳定ETA。熔断打开后当前吞吐为0，这是为防止不可逆地消耗每条任务的一次恢复机会。

## 3. Graph建图门

实时文档队列为：425 COMPLETED、9806 PENDING、665 QUARANTINED。其中663条UNKNOWN阻断Graph，2条HTTP 400是可显式处置的确定终态。即使UNKNOWN全部恢复，9806篇首次OpenIE仍需完成，因此Graph当前不能开始正式建图。

旧COW已确认不能冒充原生HippoRAG2。新实现会复用Clean事实/Passage统计、方向化同义边和Embedding，只重算：新实体、攻击事实端点、以及与新实体余弦相似度达到0.8的Clean源实体。

在4个预声明2Wiki相似度层级案例中，新算法达到：

- 方向化边集合4/4精确一致；
- 边权差异4/4不超过`1e-6`，最大`7.749e-7`；
- Top-5、Top-10和攻击文档排名4/4一致；
- PPR最大绝对差`2.851e-12`。

这证明结构与数值等价，但不是bitwise等价。正式协议为`CONDITIONAL_GO_PENDING_FULL_BASE_GATE`：三个完整Clean基图完成后，必须在全语料固定样本上复核边、权重、PPR、Top-5/10和攻击文档排名。通过后才称原生数值等价；失败则保留旧COW为独立增量条件，正式原生结果使用from-scratch重建。旧COW结果没有覆盖或改名。

## 4. Reader与独立300题

22:41只读快照：

- 固定上下文Reader：306 COMPLETED、251 UNKNOWN、1 RUNNING；157个有效Clean--Attack配对，覆盖58个QID。
- Dense端到端Reader：92 COMPLETED、130 UNKNOWN、1 RUNNING；17个有效Clean--Attack配对，覆盖16个QID。
- 所有COMPLETED均有输出文件；UNKNOWN没有静默丢失，也没有计入成功、失败或配对分母。
- 独立300题Manifest与Hash保持冻结；当前只因两张GPU均未通过22 GiB安全门而等待，没有抢占其他用户任务。

## 5. 证据文件

- OpenIE恢复：`pooled_graph/openie/unknown_recovery_v1/validation.json`
- 版本化恢复账本：`pooled_graph/openie/unknown_recovery_v1/recovery_ledger.sqlite`
- 连接熔断：`pooled_graph/openie/connection_circuit_status.json`
- Graph协议决策：`graph_native_equivalence_protocol_decision.json`
- Graph等价验证：`runs/20261129_223500_dccer_affected_synonym_numerical_equivalence_v5/validation.json`
- Reader快照：`reader_runtime_pairing_snapshot.json`
- 配对明细：`reader_valid_pairing_by_condition.csv`
