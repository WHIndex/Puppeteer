# gpt-4o-mini Reader 初次重试诊断（2026-11-21，22:42–22:45）

本页保留初次重试时的状态；后续直连与代理的复核、4 条成功及最终暂停原因见 `api_network_comparison_zh.md`。

本次仅使用原有 `gpt-4o-mini`。消息中显示的 `.xyz` 与链接目标 `.com` 不一致；项目配置、此前成功记录及本次可用的模型列表接口均对应 `https://api.key77qiqi.xyz/v1`。`.com` 经当前代理发生 TLS 握手错误，直连两个域名均超时。

## 实际检查

1. 沙箱内不可连接本地代理，沙箱外可使用环境已配置的 `127.0.0.1:10808`。历史 Reader 强制 `trust_env=False`，因此此前 C0 在连接阶段超时。已把新实验 Reader 改为 `trust_env=True`，冻结 Prompt、模型和生成参数均未改变。
2. 通过现有代理，无密钥 `/v1/models` HEAD 收到网关 HTTP 404；使用项目现有密钥的只读 GET `/v1/models` 收到 HTTP 200、请求 ID `202611211443309844957278268d9d6jXIHiCAx`，列表包含 `gpt-4o-mini`。无密钥 POST `/v1/chat/completions` 立即收到 HTTP 401。凭据内容未输出。
3. 提交尚未运行的冻结场景 `l3_h2_bmissing_alt0/C1`，Prompt SHA-256 为 `9b0d99264081a4faf829a4899db2879b62257bd65952c5e65cc19c518778b488`，使用代理、流式请求。35.490 秒后出现 `APIConnectionError → RemoteProtocolError`，无 HTTP 状态、无服务端请求 ID。检查点保存在 `controlled_path_checkpoints/l3_h2_bmissing_alt0/C1.json`；没有自动重发相同 Hash。
4. 随后以相同模型分别用 OpenAI SDK 和 `requests` 发送一条极短非流式诊断请求，两者都在约 30 秒后因对端无 HTTP 响应而断开。说明问题不限于冻结 Prompt 的长度或流式解析，也没有证据指向 SDK 独有错误。这两条诊断请求不进入实验结果。

## 当前判断和边界

模型列表与鉴权网关可用，但聊天推理 POST 未返回 HTTP。可能是代理隧道的约 30 秒断开、网关到推理后端的路由超时，或后端故障；现有客户端记录无法区分。没有收到 BudgetStop/权限错误的 HTTP 响应，也不能据此断言账户余额正常。由于失败请求没有服务端请求 ID，不能从本地证明它们是否到达或计费。

当前新受控 Reader：**0 完成、2 次技术失败、58 未运行**。此前 C0 直连失败与本次 C1 代理失败的两个 Hash 均已隔离，不会自动重试。20 个三条件组合仍无完整配对，真实路径效应仍不可估计。批量推理应等同模型的极短聊天请求先恢复且收到完整 HTTP 响应后再启动；需要核对服务端在北京时间 22:29–22:45 的请求或计费记录。恢复入口为 `bash experiments/hipporag2_dependency_conditioned_influence/reader_entry.sh 1 --resume-after-failure`，它会跳过已有失败 Hash，继续下一条未运行的冻结 Prompt。
