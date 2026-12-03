# 路径传播验证运行状态（2026-11-22，Asia/Shanghai）

本轮已冻结 8 个独立合成关系组件、16 道不同首跳路径 QA、272 个 `gpt-4o-mini` 正式请求单元。以下表格是 **2026-11-22 06:13 CST 的历史快照**：当时完成 119/272；共 160 次正式提交，其中 41 次技术失败、112 个单元从未提交。所有成功回复核验为 `gpt-4o-mini-2024-07-18`，均有用量与 request ID。实时进度以 `controlled_reader_results.csv` 为准。

| 分区 | 完成 | 技术失败 | 未提交 |
|---|---:|---:|---:|
| 试点 | 76 | 0 | 0 |
| 开发 | 40 | 41 | 9 |
| 未见组件 | 3 | 0 | 103 |

当前只有 8/32 个主桥接配对、4/8 个替代路径配对完整，均来自两个试点组件。试点组件的 D1-D0 交互均值为 0.375，但不能代表全部 8 组或未见组件；G1/G2/G3 预测泛化均未完成。

网络故障从等待 HTTP 响应头约 30–36 秒断开，发展到代理 CONNECT 后 TLS 握手约 15 秒超时。连续三轮只读 `/models` 预热失败后，开发 Runner 按无进展上限停止，没有继续提交正式请求。未收到 HTTP 的提交是否已在服务端处理或计费，本地无法确认。

**2026-11-22 06:17 CST 更新：**已使用 `nohup setsid -f` 启动持久续跑，主进程 PID 为 `2486427`（启动器输出的 PID `2486426` 只负责派生它）。一次工具会话与 systemd 的短暂并发造成一个账本写入冲突；已停止 systemd，并仅用本地已有的 HTTP 200 检查点恢复该条回复，**没有为它再次调用 API**。检查点对账见 `checkpoint_reconciliation.json`。目前只保留一个 `nohup` 续跑实例。原始 Prompt、提交意图、失败检查点和回复均在本目录中；恢复脚本先预热代理、保留失败版本并限制重试次数。

当前离线分析与中文报告仍为阶段结果，`validation.json` 在全部结果完成前保持 `IN_PROGRESS_OR_PARTIAL`。查看正在运行的任务：

```bash
ps -p 2486427 -o pid,etime,stat,args
tail -f runs/20261122_001319_hipporag2_path_continuation_validation/background_resume.log
cat runs/20261122_001319_hipporag2_path_continuation_validation/reader_execution_status.json
cat runs/20261122_001319_hipporag2_path_continuation_validation/validation.json
```

脚本内部明确设置已验证的代理路径，正式请求继续固定使用原 `gpt-4o-mini` Prompt 和参数。若仍有不明用量的无 HTTP 失败，请先核对服务端账单，再决定是否增加当前三次尝试的上限。
