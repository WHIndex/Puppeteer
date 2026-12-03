# gpt-4o-mini Reader 网络诊断

旧直连流式：112/112 条 HTTP 200，实际模型均为 `gpt-4o-mini-2024-07-18`。旧代码 `trust_env=False`，connect/read/write/pool 为 15/180/30/15 秒，单连接、无自动重试。旧 trace 未保存 TLS 版本和 TCP 细节，不能事后推断旧路由的握手协议。

新实验最终：完成 60，未运行 0；完整 C0/C1/C2 场景 20/20。正式提交尝试 73 次，其中 60 次成功、13 次技术失败；用户明确授权后的重试 13 次。最终完成回复的返回模型核验=True，Token 用量与请求 ID 齐全=True；已返回用量合计 prompt 54318、completion 6433 Token。无 HTTP 的尝试可能另有未知用量。

后台首轮服务未继承交互式 `HTTPS_PROXY`；其只读预热记录显示代理为空、直连 TCP 超时，且没有提交冻结 Prompt。后来在服务入口显式设置 `http://127.0.0.1:10808` 并强制校验，批量推理才持续推进。DNS 本机及两家公共解析均为 `144.34.186.180`；直连该 IP 的 TCP/443 仍超时。

全部正式尝试的失败阶段：{'UNKNOWN_NO_TRACE': 4, 'WAIT_HTTP_RESPONSE_HEADERS': 9}。已跟踪的成功请求等待响应头：n=56, min=3.357, median=8.609, max=31.533 秒；失败请求等待响应头：n=9, min=30.723, median=31.807, max=34.605 秒。成功请求中等待响应头超过 30 秒的有 2 条。客户端读取超时是 180 秒，且失败发生在请求体发送后等待响应头，不能归咎于 30 秒 write timeout；也不存在严格的 30 秒总时限。约 31–35 秒的远端断开与代理或网关的无响应期限相符，但现有 trace 不能区分具体哪一侧关闭 TLS 隧道。

`reader_network_diagnostics.csv` 为最终每个 Prompt 的成功检查点；`reader_attempt_network_diagnostics.csv` 包含原始 60 次提交及每次重试，共同保存 HTTP 版本、TLS 版本、连接复用、等待响应头耗时、失败阶段、Token 用量和请求 ID。DNS 栏是本机解析；代理隧道内的远端 DNS 无法由本机 trace 确认。未收到 HTTP 的失败尝试无法仅凭本地记录排除服务端处理或计费。
