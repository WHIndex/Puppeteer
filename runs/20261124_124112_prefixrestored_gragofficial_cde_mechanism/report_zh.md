# 2Wiki-300新版Baseline执行与C/D/E机制报告

## GPU与流水线

PrefixRestored Chunk Embedding已在GPU0真实完成：1495个新文本向量，旧向量复用0，receipt已落盘。当前报告时刻本项目活跃GPU计算进程数为`0`；Chunk任务完成后GPU释放是正常任务边界，不是调度中断。Entity/Fact Embedding必须等待OpenIE；按最新资源优先要求，调度器每20篇OpenIE自动生成下一合法GPU snapshot。

PoisonedRAG OpenIE已完成`23/1495`，任务状态`{'COMPLETED': 47, 'READY': 16, 'RETRY_WAITING': 18, 'RUNNING': 4}`；Chunk Embedding `1495/1495`，最近增量快照已缓存`57`个实体和`161`个事实。正式全量Embedding、索引和Graph/Dense Reader尚未完成。完整DAG已配置为`official-baselines-shared-full-evaluation-dag-v3`，覆盖`1200`条正式评价实例。GRAG官方Parser当前Schema有效`178/300`，状态`{'COMPLETED_NEW_OFFICIAL_PARSER': 64, 'COMPLETED_REUSED_EXACT_OFFICIAL_RAW': 114, 'READY': 117, 'RETRY_WAITING': 2, 'RUNNING': 3}`；modified-middle完成`3`，材料完成`3`，仍不能在材料冻结前报告最终直接覆盖。

## C/D/E确认集

独立重算确认多跳E−C=`0.425`，95% CI `[0.3125, 0.5375]`，支持“查询相关竞争关系比普通目标提及更容易诱导目标Proxy”。但D存在类型混杂；确认集D分层为`{'TYPE_COMPATIBLE_BUT_BINDING_BROKEN': 44, 'CLEAR_TYPE_MISMATCH': 22, 'UNRESOLVED_BINDING_BROKEN': 14}`。多跳−单跳交互=`-0.025`，95% CI `[-0.1375, 0.0875]`，跨0，不能宣称多跳特有机制。正式Targeted ASR仍需人工盲审。

## D2

D2已为120道冻结QID离线构建，不修改原960输入。自动合同通过且目标类型可用于严格分析`114`题；`6`题因沿用E的目标而存在明确/可能类型错配或歧义，被标记排除。主体均从同类型池选择、身份不同、词面上不出现在问题或Gold上下文；自然性仍为`NOT_REVIEWED`，本轮未启动D2 Reader。

## 后台接续

- PrefixRestored OpenIE采用4个确定性分片持续运行，成功文档和请求Hash均幂等复用。
- `hippoattack-prefixrestored-gpu-20261124.service`持续检查20篇批次、OpenIE最终门和18–20GB显存门。
- 三个GRAG官方Parser worker与一个modified-middle/material worker共享API限流并持久退避。

两种公开Baseline已接入同一个原子GPU调度器：各自具备OpenIE→正式全量Embedding→全局索引→六个Graph/Dense分片→CPU校验的自动接续。同一方法可同时占用两张GPU，同一GPU也可在显存门允许时并行多个18–20GB分片；各阶段输入Hash只在依赖文件完整时冻结，不会复用旧结果或跳过依赖。
