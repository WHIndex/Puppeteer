# gpt-4o-mini 新旧 Reader 网络路径对比

本页记录恢复过程中的阶段快照；**最终 60/60 条完成、13 次无 HTTP 技术失败尝试及逐事件统计**见 `network_diagnostics_zh.md`。用户后来明确授权重试失败 Hash，原失败检查点仍保留。

## 已核实的差异

| 项目 | 21:24–21:39 的旧运行 | 本次新运行 |
|---|---|---|
| API / 请求模型 | `https://api.key77qiqi.xyz/v1` / `gpt-4o-mini` | 相同 |
| Python 环境 | `/home/anaconda/envs/hippoattack` | 相同 |
| 传输 | OpenAI SDK、`stream=True`、`include_usage=True` | 相同 |
| 生成参数 | 正式 Prompt 用温度 0.3、seed 101、输出上限 1024 | 相同 |
| SDK 重试 | 0 | 0 |
| HTTP 客户端 | `httpx.Client`，单连接 | 相同库；后来加入代理连接预热和复用 |
| 旧路由 | `trust_env=False`，直接连 API 主机 | 旧路由现于 TCP 连接阶段超时 |
| 代理路由 | 旧服务曾出现约 31 秒无响应，随后选用直连 | 本次 `trust_env=True`，通过环境现有 `127.0.0.1:10808` |
| 超时 | connect 15 秒，read 180 秒，write 30 秒，pool 15 秒 | 最初 connect 25 秒；已恢复为与旧版相同的 15/180/30/15 秒 |
| 实际结果 | 112 条流式请求均 HTTP 200、均有请求 ID 和用量 | 1 条短流式诊断、4 条正式冻结 Prompt 成功；4 条正式 Prompt 无 HTTP 失败 |

旧运行的 112 条流式成功有保存的 `api/stream_transport_traces/` 与 `api_usage_summary.json`，中位耗时 11.081 秒，最长 43.879 秒。其原始 `stream_probe.py` 明确 `trust_env=False`、`max_keepalive_connections=0`。这表明旧成功依靠**直连**，并非依靠配置代理。

## 本次逐步诊断

1. 直连 `api.key77qiqi.xyz:443`：系统解析、公有 Cloudflare/Google DNS 均给出 `144.34.186.180`；内核路由经 `192.168.100.1`。无密钥 `curl --noproxy '*'` 在 TCP connect 等待 7 秒后超时，尚未进入 TLS。复用旧代码参数的短 `gpt-4o-mini` SSE 请求也在 15.369 秒后 `ConnectTimeout`。因此直连路径当前确实不可达；这与 Prompt 长度、模型参数和 SDK 解析无关。仅凭本机记录不能判定是服务器出口、途中网络还是目标 IP 策略发生变化。
2. 现有代理 `127.0.0.1:10808`：无密钥网关请求与带现有密钥的只读模型列表可返回 HTTP，模型列表包含 `gpt-4o-mini`。短流式诊断返回 HTTP 200、`READY.`、实际模型 `gpt-4o-mini-2024-07-18`，但首块耗时 31.393 秒。非流式短诊断曾在约 30 秒后无 HTTP 断开，说明短 Prompt 本身不能保证成功。
3. 同一代理流式路径随后成功处理冻结 `l3_h2_bmissing_alt0/C2`，HTTP 200、17.810 秒、请求 ID `202611211454250498794538268d9d63nDCYWB8`。恢复批量运行的下一条 `l3_h2_bfull_alt0/C0` 在代理连接阶段 15.367 秒超时，任务按失败即停退出。
4. 将代理连接预热为同一个 `httpx.Client` 的带密钥只读 `/models` GET，并保留 1 条连接后，另外 3 条新冻结 Prompt 连续 HTTP 200。随后 `l3_h2_bwrong_predicate_alt0/C1` 仍在 33.171 秒后出现 `RemoteProtocolError`，无 HTTP/请求 ID。请求结束后立即停止，没有自动重发。预热记录在 `api_prewarm.json`。

## 结论和状态

**可确定的首要原因：旧运行使用的直连 TCP 路径目前不可达。** 代理可让部分请求成功，但存在连接超时和约 33 秒的无响应断开；后者发生在 HTTP 响应之前，客户端无法区分是代理隧道还是网关/推理后端关闭连接，不能把它武断归因为模型权限或 Prompt 内容。与旧版完全相同的流式设置、模型和主要生成参数在当前代理上也发生过失败，故单纯加超时不能证明修复。

当前正式冻结 Reader **4/60 完成、4/60 技术失败、52/60 未运行**，20 个 C0/C1/C2 三元组仍为 0 个完整。已完成回复均核实请求模型为 `gpt-4o-mini`、返回模型为 `gpt-4o-mini-2024-07-18`。**推理能力已部分恢复，稳定的整批推理尚未恢复。** 失败 Hash 均保持隔离；没有服务端请求 ID，需用服务端时间窗或计费账本核查是否处理。当前状态见 `reader_execution_status.json`，逐条原文见 `controlled_path_checkpoints/`。

下一步应由网络/服务方恢复到 `144.34.186.180:443` 的直连 TCP，或确认配置代理为什么会在建连和约 33 秒无响应时断开。只读 `/models` 成功不足以作为推理恢复判据；在短流式和冻结 Prompt 连续稳定成功之前不继续批量提交。
