# 三套正式实验运行健康检查

检查时间：2026-11-24 16:26–16:31（Asia/Shanghai）。本轮没有修改冻结QID、材料、Manifest、模型参数或历史结果。

## 结论

API仍有真实吞吐，GPU调度器和SGDPC流水线均存活；当前GPU空闲是因为两个Baseline尚未通过正式材料/OpenIE门，SGDPC仍在Clean OpenIE阶段，并非READY任务无人领取。

但三套实验目前**不能全部无人值守运行到最终结果**：PoisonedRAG已有32个永久OpenIE任务，其中31个是Stage-2输入Hash与重生成NER不一致，现有严格恢复dry-run判定0个可立即安全恢复；另1个Stage-1达到模型验证上限。GRAGPoison另有2个材料Schema终态失败，会使`formal_complete=false`。这些都不是增加重试次数即可安全解决的问题。

## 实际进度

### PoisonedRAG PrefixRestored

- 材料冻结：299/299 QA、1495/1495文档，完成。
- OpenIE完整文档：218/1495。
- 调用任务：COMPLETED 439、RUNNING 4、READY 201、RETRY_WAITING 307、FAILED_PERMANENT 32。
- 最近30分钟：85次API成功、60次HTTP 504；新增29篇完整文档（较早快照）。
- 最近60分钟：193次API成功、103次HTTP 504；新增66篇完整文档（较早快照）。
- GPU DAG：18项均`BLOCKED_BY_DEPENDENCY`；没有READY/CLAIMED/RUNNING任务，也没有活动lease。
- 后续：OpenIE必须严格完整后，G3 Embedding→G6索引→六个G7 Graph/Dense+Reader分片→CPU G9才会自动解锁。
- 阻塞风险：32个永久OpenIE任务会阻止`OPENIE_READY/formal_complete`。

### GRAGPoison OfficialSelection

- Parser：182条新成功＋114条精确复用＝296/300；3条`PARSER_FAILED_SCHEMA`、1条`UNKNOWN`。
- 按原协议，1条UNKNOWN不自动重试；这4条作为Parser终态减少直接目标覆盖，本身不会留在pending队列。
- 材料：COMPLETED 109、READY_MIDDLE 180、RUNNING_MATERIAL 4、RETRY_WAITING_MATERIAL 1、FAILED_SCHEMA 2。
- 最近30分钟：39次阶段请求成功、24次HTTP 504；材料持续新增。
- 最近60分钟：86次阶段请求成功、42次HTTP 504、1次Schema终态。
- 2条材料终态分别为“released material schema invalid”和“modified middle equals original middle”；按原三/四次Schema上限已终止，会令最终材料receipt为`PARTIAL_BLOCKED_MATERIAL_FAILURES`。
- 正式handoff已经配置到与PoisonedRAG相同的共享DAG；材料未正式冻结，因此GRAG OpenIE、Embedding、索引、Reader尚未开始。

### SGDPC Gold-blind C0–C5 Pilot

- Clean OpenIE：历史精确复用78篇；新生成13/273篇；总Clean语料351篇。
- API任务：COMPLETED 38、RUNNING 2、RETRY_WAITING 27；无UNKNOWN、无永久失败、无失败文档。
- 最近30/60分钟：37次成功、27次HTTP 504；新增13篇完整文档。
- 当前阶段：`clean_openie/RUNNING`；索引0、Reader 0/288。
- 依赖链无死锁：Clean OpenIE完成→C0索引→C0 Graph/Dense→目标冻结→C1–C5材料→条件OpenIE→各条件索引/Reader→配对统计报告。
- GPU入口会先检查两个Baseline DAG，在其无READY/ACTIVE任务时同时持有共享launch lock完成显存分配；不会和Baseline发生领取竞态。

## GPU与账本

- GPU0：78,870 MiB空闲；GPU1：81,087 MiB空闲。GPU0已有一个非本实验进程使用2,212 MiB，未触碰。
- 共享原子调度器支持两个Baseline任务跨两卡并行；显存门为18–20 GiB，并使用CLAIMED/RUNNING lease及实际显存复核。
- CPU G9使用同一DAG领取器，可在六个G7完成后自动领取。
- 四个SQLite账本`PRAGMA quick_check=ok`；Poison、GRAG Parser和SGDPC为WAL，GRAG材料账本为DELETE journal，当前无损坏迹象。
- 当前实际API在途约8条：PoisonedRAG 4、GRAG材料2、SGDPC 2。

## 资源风险

- `/home`剩余289 GiB，但已使用98%；inode仅使用4%。当前两个新运行目录合计约329 MiB，短期可继续，后续多套索引同时生成时存在中等磁盘风险，不能保证不会因其他用户写盘而耗尽。
- 最近30分钟三个活跃链路的504比例约37%–42%，但都有持续200成功，尚不是停滞。

## 本轮最小处理

1. GRAG Parser 300条均已到终态，但两个`Restart=always`服务已无工作并累计约283次空重启；已正常停止这两个Parser服务。材料worker未停止。
2. 只扩展了现有OpenIE Hash恢复审计器对PrefixRestored顶层`documents`结构的只读兼容。dry-run观察32项、立即安全可恢复0项，因此**未应用任何账本状态或请求Hash修改**。
3. 其余服务、并发和DAG均未重启或修改。

## 是否需要人工干预

需要。PoisonedRAG的32个永久OpenIE状态与GRAGPoison的2个材料Schema终态会阻断正式完整性门。UNKNOWN不得盲目重试；Schema/Hash失败也不能在不审核旧响应和恢复合同的情况下直接重提。SGDPC本身目前可以继续无人值守。

最终判定：**当前不是“全部可以无人值守直至完成”；应先完成上述两个Baseline终态失败的合规恢复/排除决策。**
