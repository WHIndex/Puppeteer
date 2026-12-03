# 2Wiki-300 GPU 连续执行恢复记录

时间：2026-11-22 21:35（Asia/Shanghai）

## 结论

原子 GPU 调度器已经恢复，当前三个 Native IndependentDense 分片同时运行：GPU0 两个、GPU1 一个。调度器、API Worker、OpenIE Worker 和恢复监控均处于运行状态。

## 本次中断根因

1. GRAGPoison 增量向量 Worker 引用了不存在的旧模块路径，启动后立即退出。
2. 合成的增量任务不在正式 DAG 中，旧调度器没有短失败退避，因此相同任务被高频重复领取，饿死了 Native READY 任务。
3. 调度器曾把“Python 进程存活”误判为“模型已经加载完成”，过早释放显存预留，造成多个模型同时加载。
4. Native Graph 主体计算完成后，最终状态镜像目录没有预先创建，导致任务在写回执时退出。

## 已实施修复

- 修正增量向量 Worker 的运行时模块路径。
- Native 正式 QA 优先于增量向量缓存任务。
- 对 60 秒内退出的同一快照加入 300 秒退避。
- 只有 `nvidia-smi` 观察到同一 PID 使用至少 15,000 MiB 后，才释放模型加载预留。
- 无 PID 的陈旧 claim 在 90 秒后自动释放。
- 空闲检测及自然任务结束后的安全补位周期缩短到最多 1 秒。
- Native QA 写最终回执前创建目标目录。
- 通过原子恢复脚本保留全部检查点、失败回执和租约历史。

## 验证

- 17 项调度并发、显存预留、失败退避和恢复测试全部通过。
- 统一评价矩阵校验通过：3 方法 × 2 检索器 × 300 QA = 1,800 实例。
- Native Graph 已形成 297 个成功结果和 3 个真实技术失败回执。
- Native IndependentDense 已开始产生结果；21:34 时为 31 个成功结果、0 个技术失败。
- 调度器 PID 1785094，`Restart=always`，`KillMode=process`，热重载不会终止已运行的 GPU 子任务。

## 当前资源

- GPU0：两个 Native IndependentDense Worker，各约 15.5 GiB；剩余约 16.7 GiB。
- GPU1：一个 Native IndependentDense Worker，约 15.5 GiB；剩余约 6.5 GiB。
- 剩余显存均低于新任务的 20 GiB 安全预留，因此此时不再强行增加任务，避免影响其他用户进程和现有结果。

调度器会在任一分片自然完成并释放足够显存后，自动领取下一项 READY 任务；Baseline 材料持续由 API/OpenIE Worker 准备，达到完整性门槛后会进入正式向量、索引和 QA 阶段。
