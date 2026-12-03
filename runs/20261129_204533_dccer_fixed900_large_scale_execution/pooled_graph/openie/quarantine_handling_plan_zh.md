# 固定900题OpenIE隔离任务最终处置门

更新时间：`2026-11-30T04:14:07+08:00`；状态：`READY_WITH_EXPLICIT_TERMINAL_DISPOSITIONS`。

- 当前隔离文档：24，其中Clean 24、攻击材料 0。
- 远端执行状态UNKNOWN：0。这些任务不自动重试、不转换为空OpenIE；必须先进行服务商回执核对，或取得针对相同请求Hash的明确恢复授权。
- 已收到确定HTTP 400内容策略响应：24。这些任务不再重试，保留原Passage并以空OpenIE进入最终合并，同时在completion中显式计数。
- 当前阻断Graph的文档：0；`graph_build_allowed=true`。
- `merge_openie`现在同时检查活动队列和本门；即使PENDING清零，只要UNKNOWN尚未完成处置，也不会写出Graph可用的completion。

本次只读分类未修改队列或API账本，API调用数为0。
