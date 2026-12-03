# 2Wiki-300 GPU调度器原子热切换报告

状态：`HANDOVER_COMPLETE_LEGACY_CGROUP_DRAINING`  
生成时间：2026-11-22T21:02:31.620392+08:00

## 结论

共享锁已在真实运行时生效。旧主scheduler PID `1293525` 未加载20:24后的锁代码，现已被定向暂停且保持`T`态；其同cgroup的Graph shard0没有被终止。新的单一原子scheduler PID `1732240` 已接管三个既有任务并将其标记为`RUNNING_ADOPTED`。旧Native补位和Baseline补位服务均已停止，不再具有任务领取能力。

本次采用**不中断GPU子进程的热切换**。切换前后GPU任务PID保持为1370149、1430992、1430993；观察窗口内Native Graph从148增长到167，新增19个真实checkpoint，证明计算持续推进。没有重复QID、重复task_id、重复lease或OOM。

## 并发与恢复验证

- 12项GPU-free单元/并发测试全部通过，包括同task双领取、同GPU预留超分、死lease恢复、完成任务防重跑、Graph→Dense依赖、部分Embedding禁止越过正式索引门。
- 临时systemd fixture确认：只向MainPID发送SIGSTOP时，服务仍active且子进程继续存活；因此才对旧主进程执行相同交接。
- 原子scheduler自身由PID 1730153安全重启为PID `1732240` 后，三个任务再次按原PID接管，验证了调度器崩溃/重启恢复。
- `gpu_launch.lock`保护资源检查、CLAIMED提交和显存预留；长任务在释放全局锁后运行。`atomic_scheduler.lock`保证只有一个主领取者。

## 任务与资源

已接管：G7-native-graph-0, G7-native-graph-1, G7-native-graph-2。Native Dense三个分片保持READY，任一GPU释放至少20,000 MiB有效显存后可立即领取。PoisonedRAG/GRAGPoison增量Embedding已进入同一候选队列；正式向量和索引仍受完整材料/OpenIE门控制。

切换期间没有检测到GPU任务空闲：三条原PID始终保留，控制面交接窗口的上界约375.4秒，但期间产生了19个新结果，因此有效GPU空闲时间记为0秒（检测粒度内）。

## 尚存风险

旧scheduler unit仍需暂时保留，因为Graph shard0仍在其systemd cgroup中。旧MainPID已经SIGSTOP、存在`STOP_SCHEDULER`退休标记，并有独立清理服务等待shard0自然结束后再停止旧unit；它当前不能领取任务。状态因此不是“旧unit已删除”，而是安全排空中。若服务器或管理员强制SIGCONT旧PID，存在其完成当前旧循环的短暂风险；保持PID暂停及退休服务active是当前控制措施。未来scheduler重载使用新实现的SIGHUP协作exec，不再需要此类交接。
