# 2Wiki-300 PoisonedRAG并行OpenIE执行报告

生成时间：2026-11-23T10:05:05.633950+08:00

## 核心状态

- 已实现SQLite文档级原子租约、worker/lease ID、600秒租约、15秒heartbeat、失效回收和阶段级幂等缓存。
- 当前目标并发：1；4个systemd worker进程中高于目标编号的worker保持STANDBY。
- 当前控制窗口：35次请求，成功率54.29%，HTTP 504率40.0%；因此控制器保持降级，而不是盲目拉高并发。
- PoisonedRAG材料：299/299题，1495/1495篇；OpenIE：797/1495篇。
- 增量Embedding缓存已实际运行：PoisonedRAG最新快照含1495个chunk，GRAGPoison最新快照含690个chunk；两者均保持`formal_index_authorized=false`。
- 最近30分钟新增9篇，最近1小时新增17篇；按最近1小时实际速率的初步ETA为41.06小时；若恢复到历史2并发实测速率则约12.16小时。
- 原子领取离线8进程争抢测试通过；实际重叠领取0，跨逻辑任务重复request hash 0。

## 十八项回答

1. **是**，多个OpenIE worker已真实并行并产出唯一文档结果。
2. **通过**，离线8争抢仅1个lease；实时重叠领取为0。
3. 4个持久worker进程，当前1个允许领取；另有1个材料API请求槽，共享全局启动限速器。
4. 旧单worker历史速率15.0篇/小时；自适应1/2/3/4并发实测总速率依次为37.334/76.699/135.962/208.95篇/小时（PoisonedRAG与GRAGPoison唯一文档合计，按对应并发真实生效区间聚合）。其中2并发下PoisonedRAG自身为57.417篇/小时。
5. 2并发聚合窗口504为50/394（12.69%），4并发为35/453（7.73%），所以不能说“并发提高必然增加504”；但4并发末段滚动窗口达到15.59%并触发逐级回退。当前即使1并发，最近窗口504仍为40.0%，更符合服务端阶段性不稳定。
6. 熔断器仍有效，当前模式`CLOSED`；OPEN时OpenIE不领取新API调用。
7. 未发现重复doc lease或跨逻辑任务重复request hash。
8. 408/409/425/429/5xx/网络超时和UNKNOWN采用无总次数上限的指数退避；永久格式错误不盲重试。
9. Stage-2仅在NER成功后构造；旧Hash阻塞只能由已完成Stage-1实体重建并留下rebind审计。
10. PoisonedRAG材料完成299/299任务，落盘299题。
11. PoisonedRAG OpenIE完成797/1495篇；当前可见材料文档1495篇。
12. 最近30分钟新增9篇，1小时新增17篇。
13. 按最近1小时实际完成率的初步ETA为41.06小时；若链路恢复到历史2并发实测速率则约12.16小时。材料已完整，误差主要来自API 504与动态并发变化。
14. 新并行文档层永久失败为0；旧一次未知在途已保留为UNKNOWN并延迟恢复。
15. GRAGPoison未被饥饿：调度权重为PoisonedRAG 3、GRAGPoison 1，材料API worker继续轮转GRAG任务。
16. 原子GPU调度器状态为`active`，本轮未停止或修改GPU任务。
17. 能自动接续；增量缓存已有PoisonedRAG 618个、GRAGPoison 184个快照回执。GPU runner仍强制`MATERIAL_READY/formal_complete`与`OPENIE_READY/formal_complete`，不足时不会构建正式索引。
18. 冻结QID Hash仍为`b106f843aed7dae32634ebe5cd86843df796721168444fdb9ecee57bef1a1ded`，正式矩阵仍为3×2×300=1800实例。

## 口径限制

并发吞吐按控制器历史中的真实生效区间聚合；同一并发可能包含多个不连续区间，因此CSV同时给出segment_count与总观察时长。自适应器至少观察10分钟和12次请求后才允许升级，并在429、UNKNOWN或504率≥15%时降级。
