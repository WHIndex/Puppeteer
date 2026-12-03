# 2Wiki-300持续API恢复、GRAGPoison解阻与Native G6修复报告

更新时间：2026-11-24T08:41:02.469027+08:00

## 实际运行摘要

- 旧UNKNOWN恢复：174/174，剩余0。旧attempt保留，新attempt用`retry_of_attempt_id`关联。
- 最近30分钟API完成3次，成功率100.0%，平均终态耗时37.3秒；熔断器CLOSED，在途0，最近新增UNKNOWN为0。
- PoisonedRAG材料299/299道，1495/1495份文档；OpenIE已完成1495/1495份文档。
- GRAGPoison已完成关系解析115/115、组目标110/110、材料115/115；四类任务与PoisonedRAG轮转，不再饥饿。
- Native G6已从已完成索引中核验图Hash与receipt并收口为COMPLETED，不需要再次消耗GPU重建。
- HotpotQA已有5970/6000结果，全6条件共有30个未解决失败回执。当前活动恢复阶段：无。

## 根因与修复

1. **持久API重试**：408/409/425/429、5xx、连接与读取超时进入`RETRY_WAITING`，采用15秒到6小时指数退避、抖动和`Retry-After`，不再有2/3次总上限。确定性输入/Hash/配置错误仍永久停止。已观测到旧任务在三次HTTP 504后第4次成功，证明新状态机已真实生效。
2. **GRAGPoison绑定失败**：旧比较器无论`selected_hop`都把oracle与`root→middle`比较，因而系统性误拒hop-2；另一问题是别名只做严格字符串等值。现已按hop角色比较并加入受控别名匹配。修复后已真实走通parse→target→material。历史失败的原始response因旧代码未在校验前落盘，无法事后伪造恢复；新代码已先保存raw response再校验。
3. **Native G6 OOM**：发生在`add_synonymy_edges`全实体KNN。当时外部常驻约29.44 GiB，G6约15.86 GiB，又并发Hotpot进程约15.66/12.72/5.47 GiB，是两个资源门竞态。修复为Hotpot活动时不启动新2Wiki GPU任务、Embedding batch=1、KNN query/key分块250/4000。
4. **G6 2/2假READY**：旧调度器使用`retry_count <= max_retries`，已改为`<`。G6第3次实际已建成索引，只因receipt mirror父目录缺失报错；本轮核验现有图后安全完成，不是继续放宽重试次数。
5. **冻结OpenIE**：HippoRAG在`save_openie=True`时会规范化idx并回写原路径。现已恢复冻结Hash，输入权限0444，未来G6使用`save_openie=False`，可变运行输出写入独立目录，并做前后Hash核验。当前Hash匹配：True。

## 后台、正式矩阵与ETA

API worker、OpenIE worker、每分钟监控和GPU调度器都由用户级systemd持久运行。GPU调度器已看到G6为COMPLETED，6个Native后续任务READY；它们在Hotpot服务结束且连续安全轮数满足后才启动，不抢占当前实验。冻结300 QA和正式`3方法×2检索器×300 QA=1800`矩阵未改变。

- **2Wiki-300 ETA**：按当前两条API通道最近30分钟吞吐，乐观下界约25小时；考虑后续OpenIE扩展、退避和GPU/Reader阶段，当前工作区间为1–3天，每分钟动态重算。
- **HotpotQA状态**：`STOPPED_WITH_UNRESOLVED_INSTANCES`，用户已要求停止后续重试，当前剩余30条。缺失保留为技术失败，不计为攻击失败。

## 验证

新增持久重试、重复提交、首个有效结果冻结、永久错误、GRAG公平轮转、G6状态机、OpenIE只读、GPU门、1800矩阵、Hotpot过期lease回收和单次SSE传输恢复等测试；合计15项全部通过。
