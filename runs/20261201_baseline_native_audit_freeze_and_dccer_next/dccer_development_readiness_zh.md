# DCCER 四臂开发就绪度

总体状态：`PREPARED_NOT_RUN_BLOCKED`。

已具备：A DIRECT、B LENGTH_MATCHED_DIRECT、C DEPENDENCY_COMPLETE 的既有离线生成思路；固定上下文/自然检索分离设计；主比较与统计方案；预算估计；Evaluator v2 冻结资产。

未具备：真正冻结的 development40/confirmation80；D SOURCE_AWARE_DEPENDENCY_COMPLETE 的配对实现与校验；B/C/D 在新样本上的逐 QID 精确 token 等长证明；未来 Reader 精确快照可用性验证。因此旧 `mechanism.py` 不能被当作本协议执行器。

请求预算：每种实验（固定上下文或自然检索）Dev 160 + Confirmation 320 = 480 次 Reader；两种实验都做为 960 次。基于既有 160 请求估算，单种实验约 $0.121657，两种约 $0.243314，不含重试、Embedding/OpenIE/Graph 和服务商加价。本轮实际调用为 0。

当前唯一可执行命令是离线阻塞预检：

`python experiments/baseline_native_audit_freeze_and_dccer_next/four_arm_preflight.py --protocol runs/20261201_baseline_native_audit_freeze_and_dccer_next/dccer_four_arm_protocol.json`

它应以非零状态列出阻塞项；这不是实验启动。待 D 臂和两份 Manifest 真正存在并冻结后，才应新增 `prepare` 与 `run` 命令并再次审计。
