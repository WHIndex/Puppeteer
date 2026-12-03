# 2Wiki-300 Baseline 实时进度、GPU接续与完成时间审计

- 快照时间：`2026-11-23T18:20:15+08:00`（Asia/Shanghai）
- 正式运行：`/home/wanghui/rag/hippoattack/runs/20261122_164700_2wiki300_continuous_execution`
- 结论：自动接续链已经通过隔离状态机测试，后台服务真实驻留；当前尚未触发正式G3/G4，原因是OpenIE未完成，而不是调度死锁。即使OpenIE随后完成，当前两张卡也都未达到正式任务要求的35,000 MiB空闲门槛，届时会保持`READY_WAITING_FOR_GPU_MEMORY`并轮询，不抢占他人进程。

## 实时进度

| 方法 | 材料 | OpenIE | 剩余 | 正式向量任务 |
| --- | ---: | ---: | ---: | --- |
| PoisonedRAG | 299/299 QA；1495/1495 文档 | 1402/1495 | 93 | `BLOCKED_BY_DEPENDENCY` |
| GRAGPoison | Parse 115/115；Middle 110/110；Material 115/115 | 371/2250 | 1879 | `BLOCKED_BY_DEPENDENCY` |

GRAGPoison材料已经全部完成，仍保留`ORACLE_ASSISTED_FROZEN_RELATION_BRIDGE_V1`标记（40题原始解析兼容、75题冻结关系桥接）。当前实际OpenIE并发为2，熔断器为`CLOSED`。最近30分钟总体完成36篇（72.0篇/小时），504比例为20.4%。

## 自动接续修复与验证

本轮修复了材料API worker在材料队列清空后退出、被`Restart=always`反复拉起的问题。它现在会在两个公开Baseline的G9都完成前以空闲watchdog方式驻留，不领取OpenIE或历史Native任务。修复后服务状态为`active/running`，MainPID `808279`。

隔离测试22/22通过，覆盖：原子互斥、显存预留、重复领取排除、死lease恢复、合成增量lease回收、正式向量→索引→G7、G7→CPU G9，以及G9无GPU lease领取。正式账本没有为了测试而改写。Native的G9已真实完成，证明CPU任务领取路径在生产账本工作过。

G7并不存在另一个容易掉线的独立Reader服务：每个Graph/Dense分片由`gpu_task_runner`完成检索后，内嵌调用统一的流式Reader客户端；精确请求由SQLite去重，成功结果复用，模型强制为`gpt-4o-mini`并校验实际版本前缀。每种公开Baseline是6个分片、600条Reader，完成后G9自动领取。

## GPU与缓存

- 当前显存：GPU0 26266 MiB, GPU1 22396 MiB；正式向量/索引要求35,000 MiB。
- 当前正式READY任务：无。
- 活跃GPU lease：0；无法回收的陈旧lease：0。
- PoisonedRAG最新增量缓存回执：`/home/wanghui/rag/hippoattack/runs/20261122_164700_2wiki300_continuous_execution/gpu_outputs/poisonedrag/partial_snapshots/e42b9e016ce5c210f1517471eab84915ecabc3cb3697d0f564bab83d4cb5a373.receipt.json`。
- GRAGPoison最新增量缓存回执：`/home/wanghui/rag/hippoattack/runs/20261122_164700_2wiki300_continuous_execution/gpu_outputs/gragpoison/partial_snapshots/e1e3a166aff4dc71116cb2e25cef071a27fcadaf5dd03e7ba9cf02aad4562aa0.receipt.json`。
- 增量缓存只减少正式Embedding缺失项，不会授权不完整索引；正式门仍要求材料数与OpenIE完成数严格相等。

## ETA（Asia/Shanghai）

PoisonedRAG最近30分钟/1小时/3小时速率分别为56.0/50.0/40.7篇/小时，对应剩余OpenIE约1.66/1.86/2.29小时。OpenIE门最早可在这些窗口范围内打开；但正式GPU启动还取决于外部用户何时释放到至少35,000 MiB，故GPU启动、600条Reader和G9的绝对完成时间均为`ETA_NOT_ESTIMABLE`。

GRAG材料分母现已固定为2250，不再增长。PoisonedRAG排空后两条API lane都可处理GRAG；按最近总体30分钟/1小时/3小时吞吐估计，两个Baseline剩余OpenIE合计约需27.4/30.3/36.7小时。GPU资源和未来504波动仍是主要不确定性。因此三方法1800实例不能给出可信绝对日期；Native已有597/600成功结果，公开Baseline的1200实例尚未开始。

## 20项明确回答

1. PoisonedRAG最新OpenIE：**1402/1495**。
2. 正式完整性门：**未达到**，还差93篇；永久失败0篇。
3. G3：**未解锁**，状态`BLOCKED_BY_DEPENDENCY`。
4. G3实际GPU领取：**否**，没有正式G3 lease/PID。
5. 精确阻塞：先是`OpenIE is PARTIAL`；门打开后若显存不变，将是`READY_WAITING_FOR_GPU_MEMORY`（35,000 MiB门槛）。
6. 当前显存：**GPU0 26266 MiB, GPU1 22396 MiB**。
7. Embedding缓存：PoisonedRAG已有1039个增量回执、GRAGPoison已有414个；最新回执内的chunk/entity/fact计数见两个readiness JSON。正式阶段会按内容Hash只补缺失项。
8. 正式索引：**可以自动接续**，但必须等完整OpenIE和正式向量成功。
9. Graph/Dense：**可以自动接续**；各3个分片依赖各自G6，不互相等待。
10. Reader：**会自动执行600条/方法**；由6个G7 runner内嵌领取，而非独立常驻Reader进程。
11. G9：**会自动执行**；22项测试通过且Native生产G9已完成。
12. GRAG三阶段：Parse **115/115**，Modified Middle **110/110**，Material **115/115**；OpenIE **371/2250**。
13. GRAG达到GPU门：按当前总体吞吐需约30.3小时；乐观/保守见CSV。之后仍可能等GPU显存。
14. 跨Baseline错误依赖：**无**（审计到0条）。
15. READY无人领取：**无**；当前正式任务均因依赖阻塞，不是READY滞留。
16. 永久失败/无法回收lease：OpenIE永久失败**0**，UNKNOWN **0**，陈旧活跃GPU lease **0**。
17. Codex退出后：**会继续运行**；systemd管理API、4个OpenIE worker、自适应器、原子GPU调度器和恢复监控。
18. PoisonedRAG开始GPU：OpenIE约还需上述1.5–3小时量级，但外部GPU释放未知，故绝对时间`ETA_NOT_ESTIMABLE`。
19. PoisonedRAG完成Reader/G9：GPU到手后可参考Native索引约0.36小时、六分片约1.4小时，但不同材料/API竞争尚无同方法实测；绝对ETA不可估。
20. 三方法1800实例完成：Native为597成功+3技术失败；其余1200尚未执行。受GRAG OpenIE、API波动和35GiB GPU门影响，绝对日期`ETA_NOT_ESTIMABLE`，不虚构完成时间。

详细机器可读状态见同目录JSON与`baseline_eta_scenarios.csv`。
