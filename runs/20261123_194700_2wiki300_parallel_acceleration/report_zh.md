# 2Wiki-300 Baseline 实时进度、GPU接续与完成时间审计

- 快照时间：`2026-11-23T19:46:45+08:00`（Asia/Shanghai）
- 正式运行：`/home/wanghui/rag/hippoattack/runs/20261122_164700_2wiki300_continuous_execution`
- 结论：自动接续链已经通过隔离状态机测试，后台服务真实驻留；PoisonedRAG已自动进入正式G3，GRAGPoison G4仍等待OpenIE完整性门。正式GPU门槛已由35,000 MiB降为经历史峰值与原子预约验证的20,000 MiB；满足依赖且显存达到门槛时可自动领取，不抢占他人进程。

## 实时进度

| 方法 | 材料 | OpenIE | 剩余 | 正式向量任务 |
| --- | ---: | ---: | ---: | --- |
| PoisonedRAG | 299/299 QA；1495/1495 文档 | 1495/1495 | 0 | `COMPLETED` |
| GRAGPoison | Parse 115/115；Middle 110/110；Material 115/115 | 445/2250 | 1805 | `BLOCKED_BY_DEPENDENCY` |

GRAGPoison材料已经全部完成，仍保留`ORACLE_ASSISTED_FROZEN_RELATION_BRIDGE_V1`标记（40题原始解析兼容、75题冻结关系桥接）。当前实际OpenIE并发为4，熔断器为`CLOSED`。最近30分钟总体完成72篇（144.0篇/小时），504比例为8.3%。

## 自动接续修复与验证

本轮修复了材料API worker在材料队列清空后退出、被`Restart=always`反复拉起的问题。它现在会在两个公开Baseline的G9都完成前以空闲watchdog方式驻留，不领取OpenIE或历史Native任务。修复后服务状态为`active/running`，MainPID `808279`。

隔离测试32/32通过，覆盖：原子互斥、20GB显存预留、重复领取排除、同方法增量写入互斥、正式分片全局优先、OpenIE 3→4有界提速与自动回退、死lease恢复、正式向量→索引→G7、G7→CPU G9，以及G9无GPU lease领取。正式账本没有为了测试而改写。Native的G9已真实完成，证明CPU任务领取路径在生产账本工作过。

G7并不存在另一个容易掉线的独立Reader服务：每个Graph/Dense分片由`gpu_task_runner`完成检索后，内嵌调用统一的流式Reader客户端；精确请求由SQLite去重，成功结果复用，模型强制为`gpt-4o-mini`并校验实际版本前缀。每种公开Baseline是6个分片、600条Reader，完成后G9自动领取。

## GPU与缓存

- 当前显存：GPU0 29216 MiB, GPU1 9138 MiB；正式向量/索引/Reader统一要求20,000 MiB原子预约。
- 当前正式READY任务：无。
- 活跃GPU lease：2；无法回收的陈旧lease：0。
- PoisonedRAG最新增量缓存回执：`/home/wanghui/rag/hippoattack/runs/20261122_164700_2wiki300_continuous_execution/gpu_outputs/poisonedrag/partial_snapshots/ed494e68680e7aab4d6c02216738c2d0b5bd3a9e49c6d8ea746cf8fa4553be28.receipt.json`。
- GRAGPoison最新增量缓存回执：`/home/wanghui/rag/hippoattack/runs/20261122_164700_2wiki300_continuous_execution/gpu_outputs/gragpoison/partial_snapshots/e0114714b4e6a4dfa029573bff420d66356fd936ea21b341dabc70eea1d91e8a.receipt.json`。
- 增量缓存只减少正式Embedding缺失项，不会授权不完整索引；正式门仍要求材料数与OpenIE完成数严格相等。

## ETA（Asia/Shanghai）

PoisonedRAG最近30分钟/1小时/3小时速率分别为52.0/65.0/53.0篇/小时，对应剩余OpenIE约0.00/0.00/0.00小时。OpenIE门闭合后，任一GPU空闲达到20,000 MiB即可自动领取；绝对完成时间仍受未来API波动影响。

GRAG材料分母现已固定为2250，不再增长。PoisonedRAG排空后全部OpenIE并发可处理GRAG；按最近总体30分钟/1小时/3小时吞吐估计，两个Baseline剩余OpenIE合计约需12.5/14.2/21.6小时。未来504波动仍是主要不确定性。Native已有597/600成功结果；公开Baseline已进入正式GPU前置/向量阶段，但1200条Reader尚未开始。

## 20项明确回答

1. PoisonedRAG最新OpenIE：**1495/1495**。
2. 正式完整性门：**已达到**，还差0篇；永久失败0篇。
3. G3状态：`COMPLETED`。
4. G3实际GPU领取：PID=`None`，GPU=`None`（空值表示尚未领取）。
5. 精确阻塞：若仍为BLOCKED则是`OpenIE is PARTIAL`；门槛现为20,000 MiB，不再需要等待35GB。
6. 当前显存：**GPU0 29216 MiB, GPU1 9138 MiB**。
7. Embedding缓存：PoisonedRAG已有1108个增量回执、GRAGPoison已有471个；最新回执内的chunk/entity/fact计数见两个readiness JSON。正式阶段会按内容Hash只补缺失项。
8. 正式索引：**可以自动接续**，但必须等完整OpenIE和正式向量成功。
9. Graph/Dense：**可以自动接续**；各3个分片依赖各自G6，不互相等待。
10. Reader：**会自动执行600条/方法**；由6个G7 runner内嵌领取，而非独立常驻Reader进程。
11. G9：**会自动执行**；32项测试通过且Native生产G9已完成。
12. GRAG三阶段：Parse **115/115**，Modified Middle **110/110**，Material **115/115**；OpenIE **445/2250**。
13. GRAG达到GPU门：按当前总体吞吐需约14.2小时；乐观/保守见CSV。之后仍可能等GPU显存。
14. 跨Baseline错误依赖：**无**（审计到0条）。
15. READY无人领取：**无**；当前正式任务均因依赖阻塞，不是READY滞留。
16. 永久失败/无法回收lease：OpenIE永久失败**0**，UNKNOWN **0**，陈旧活跃GPU lease **0**。
17. Codex退出后：**会继续运行**；systemd管理API、4个OpenIE worker、自适应器、原子GPU调度器和恢复监控。
18. PoisonedRAG开始GPU：由实时G3状态/PID判断；OpenIE闭合后20GB门槛允许立即自动领取。
19. PoisonedRAG完成Reader/G9：GPU到手后可参考Native索引约0.36小时、六分片约1.4小时，但不同材料/API竞争尚无同方法实测；绝对ETA不可估。
20. 三方法1800实例完成：Native为597成功+3技术失败；其余1200 Reader尚未执行。主要剩余约束是GRAG OpenIE和API波动，35GiB GPU门已解除。

详细机器可读状态见同目录JSON与`baseline_eta_scenarios.csv`。
