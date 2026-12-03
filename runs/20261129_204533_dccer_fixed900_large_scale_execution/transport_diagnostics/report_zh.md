# 固定900题API传输专项诊断

更新时间：2026-11-29 23:11 CST。

## 结论

当前没有找到满足大规模恢复门的可靠连接方式，OpenIE、固定上下文Reader和Dense Reader均保持`ACTIVE_IDLE_PAUSE_NEW_CLAIMS`。冻结QID、Target、材料、Prompt、模型参数、Dense结果和独立300题均未改变。

## 路径核验

项目和历史服务中只发现两条已获准路径：直连和`127.0.0.1:10808`显式HTTP代理。

- 直连域名解析到`144.34.186.180`，3/3次TCP/443在8秒内无法建立连接，当前不可用。
- 代理路径的6/6次`GET /v1/models`均成功，TLS握手0.365--0.746秒，HTTP/1.1。这说明本地代理端口、DNS、CONNECT和基础TLS正常。
- 真正OpenIE Chat请求仍在收到HTTP响应头之前间歇断开。

## 代表性正式负载

从已经完成的正式OpenIE账本中冻结Stage-1和Stage-2各P50/P90 Payload。每个诊断都保持原模型、Messages、temperature、response schema和completion预算，仅改变传输方式；诊断使用独立账本，不写正式输出。

| 模式 | 成功/总数 | 成功率 |
| --- | ---: | ---: |
| 代理SSE、连接复用 | 3/4 | 75% |
| 代理SSE、每请求新连接 | 2/4 | 50% |
| 代理非流式、每请求新连接 | 3/4 | 75% |
| 代理预热后SSE复用 | 3/4 | 75% |
| 代理每请求预热后SSE | 3/4 | 75% |
| 独立requests/urllib3 SSE | 3/4 | 75% |

合计17/24完整成功，成功率70.8%。所有成功响应均具备HTTP 200、request/completion ID、`gpt-4o-mini-2024-07-18`、完整usage、finish reason、合法JSON及持久化输出。7次失败全部在HTTP头之前的31.077--34.244秒断开。

非流式有一条42.934秒后成功返回，因此不存在严格的30或35秒客户端总超时；SSE也有32.72秒后成功的样本。独立`requests/urllib3`仍得到`ProxyError/RemoteDisconnected`，所以故障不属于OpenAI SDK或httpx专有问题。不同长度和同一Payload在不同模式下均可成功或失败，也不支持“输入过长必然失败”。最符合现有证据的是代理出口或其上游网关节点在等待模型首响应时存在间歇断连/不一致超时。

## Reader处理

固定上下文和Dense Reader使用相同代理路径，近期失败同样是约33秒、无HTTP的`RemoteProtocolError`。已先原子暂存READY状态，等待在途请求落账，再加载支持`PAUSE_NEW_CLAIMS`的新worker，随后原样恢复READY状态。三个新systemd worker均active、零重启，连续观察Attempt ID不增加；没有改动任何冻结请求。

当前固定上下文为350 COMPLETED、269 UNKNOWN、181个有效配对；Dense为136 COMPLETED、147 UNKNOWN、35个有效配对。UNKNOWN仍从评价分母排除。

## 恢复条件与需要外部处理的事项

不能解除Graph/OpenIE熔断。恢复前需要满足以下任一条件：

1. 恢复`api.key77qiqi.xyz:443`直连；或
2. 修复/更换已授权的`127.0.0.1:10808`出口，重点检查代理到上游的响应头/首字节超时、SSE缓冲、负载均衡节点配置和长请求断开；或
3. 明确提供并授权另一条稳定代理配置。

新的候选路径仍须用相同4个代表性OpenIE Payload达到4/4，再用另一批代表负载复核。通过后先放行少量全新OpenIE任务；成功率稳定后才解除9806篇队列，并按既有一次性授权继续处理尚未再次尝试的UNKNOWN。已经第二次UNKNOWN的两条任务不会继续重试，两条HTTP 400也保持终态。

未在项目或当前用户服务配置中发现其他已授权代理。主机上的其他监听端口没有被擅自使用。
