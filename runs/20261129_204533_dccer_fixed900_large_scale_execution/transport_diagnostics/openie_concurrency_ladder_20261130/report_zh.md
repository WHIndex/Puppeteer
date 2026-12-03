# 固定900题OpenIE并发阶梯实测

观测截止：2026-11-30 01:23 CST。正式QID、语料、Target、Prompt、模型及Graph算法均未改变。

## 结论

当前最优的**已实测**并发级别是2，而不是4。2并发在537秒内完成7篇文档，折算46.93篇/小时；4并发短测在147秒内只完成1篇，折算24.49篇/小时。API尝试成功率从41.67%下降到23.53%，失败主要是约31–35秒时无HTTP响应的`RemoteProtocolError`。

因此4并发未通过“有效文档吞吐提高且UNKNOWN不恶化”的扩容门，已经在任务边界安全回退到2并发。8、16、32、64均未测试，原因是前一级已经失败；把Worker直接增加到64只会放大UNKNOWN和重试账本，现有证据不支持这样做。

| 并发 | 状态 | 文档/小时 | API成功率 | P50/P90耗时 | UNKNOWN | 结论 |
| --- | --- | ---: | ---: | --- | ---: | --- |
| 2 | 实测 | 46.93 | 41.67% | 31.47/35.47秒 | 19 | 持续推进 |
| 4 | 短测、不稳定 | 24.49 | 23.53% | 33.45/34.93秒 | 13 | 回退 |
| 8 | 未测试 | — | — | — | — | 4未过门 |
| 16 | 未测试 | — | — | — | — | 低级别未过门 |
| 32 | 未测试 | — | — | — | — | 低级别未过门 |
| 64 | 未测试 | — | — | — | — | 低级别未过门 |

最近30分钟跨不同并发阶段共完成24篇，即48篇/小时。这个滚动值与2并发独立窗口接近，说明当前瓶颈并非本机Worker数量，而是首响应/传输可靠性。

## 12小时容量差距

观测时尚有10,409篇未完成或隔离文档。12小时完成需要持续约867.4篇/小时，约为当前有效吞吐的18.1倍；粗略需要每小时1,735次成功OpenIE阶段调用。按本次成功调用平均Token估计，需要约103万成功Token/小时（约1.72万TPM），此外还需显著降低UNKNOWN重试开销。

近期没有HTTP 429，也没有服务商返回明确RPM/TPM/并发上限。主要失败是无HTTP响应的`APIConnectionError <- RemoteProtocolError`，所以当前不能把问题解释成已确认的API限流。

## 运行状态

正式队列保留两个systemd Worker继续运行。4并发测试服务已停用，且没有遗留LEASE。所有成功结果、UNKNOWN、重试关系和潜在重复计费标记均保留。

Windows/Linux路径诊断工具位于：

- `experiments/dccer_fixed900_large_scale/run_windows_transport_ab.ps1`
- `experiments/dccer_fixed900_large_scale/transport_route_ab.py`
- `experiments/dccer_fixed900_large_scale/API_PATH_AB_WINDOWS_LINUX_zh.md`

Windows结果返回前，不能判断主要故障位于SSH RemoteForward、夜煞云出口还是API中转站/上游。
