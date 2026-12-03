# 固定900题 pooled OpenIE UNKNOWN 恢复报告（v1）

更新时间：2026-11-29 22:40 CST。

## 1. 恢复前逐层核对

- 实时审计得到 653 个 UNKNOWN 逻辑请求，分别属于 653 篇文档；其中 143 篇已有 Stage-1 NER 成功，仅 Stage-2 UNKNOWN，510 篇尚无成功阶段记录。
- 653 个 UNKNOWN attempt 均没有可用的 provider request ID、completion ID 或 HTTP 状态；本地账本和现有回执无法证明远端已完成。
- 对现有历史 `openie/generated` 精确检查 document ID、Passage 和输出 Schema，没有发现可直接回收的精确缓存。
- 两条确定 HTTP 400 保持 `FAILED_PERMANENT`，没有进入授权队列，也没有重新提交。
- 恢复前错误由 `RemoteProtocolError`（450）、`ConnectTimeout`（80）、`PoolTimeout`（121）、SSL/其他连接异常（2）组成。

## 2. 已定位并修复的客户端问题

旧代理 client 每个 worker 只有一个连接。流式响应异常时，SDK stream 没有在 `finally` 中显式关闭，连接会一直占在池内；该 worker 后续请求因此固定在约 15 秒触发 `PoolTimeout`。

已完成两处仅限传输资源管理的修复：

1. `Stream.call` 无论成功还是异常均显式关闭当前 stream/HTTP response；
2. 普通 worker 复用成功隧道，但任一异常立即关闭并重建整个 Stream/client，避免坏连接跨文档传播。

Prompt、`gpt-4o-mini`、temperature、JSON Schema、Passage、逻辑 request hash 均未改变。

修复后 2-worker 观察窗共 14 个首次 attempt：5 COMPLETED、9 UNKNOWN，`PoolTimeout=0`。这证明 15 秒连接池级联已消失；但 9 个失败仍在 30–35 秒出现无 HTTP 的 `RemoteProtocolError`，说明代理/网关上游仍间歇断连，而不是客户端 read timeout。

## 3. 隔离恢复执行

- 恢复队列使用独立 SQLite 账本 `recovery_ledger.sqlite`，没有把任务重新放回普通 PENDING 队列。
- 每个恢复 stage 使用新的 Stream/httpx client；恢复成功后，才执行尚未完成的后继阶段。
- 原 UNKNOWN attempt 全部保留；新 attempt 具有新 attempt ID、`retry_of_attempt_id`、相同 request hash，并设置 `potential_duplicate_billing=1`。
- 原失败回执复制到版本化归档；没有覆盖历史账本或结果。

首批按“已有一个成功阶段优先”授权 4 个 Stage-2：

- 2 个恢复成功（attempt 1360、1361，HTTP 200，均记录 request/completion ID）；
- 2 个再次成为 UNKNOWN（attempt 1362、1363，约 34.8 秒 RemoteProtocolError，无 HTTP/ID）；
- UNKNOWN 逻辑请求在该批次内净减少 2；没有发生普通队列重复领取。

由于短 SSE 探针和真实恢复均只有约 50% 成功，未扩大到 20 条，避免消耗每条仅有一次的恢复授权。

## 4. 普通池代际切换

- 旧 4-worker 服务在任务边界自然排空，保留为 inactive；没有杀死在途进程。
- 新 2-worker 代际启动前确认 `LEASED=0`、`RUNNING=0`，未重复领取；观察到 14 次中 9 次无 HTTP 后未升到 4 worker。
- 当前守护服务为 `hippoattack-dccer-fixed900-pooled-openie-proxy1-streamfix-v3-20261129.service`，MainPID 2068958，active/enabled。由于上游仍不稳定，`openie/PAUSE_NEW_CLAIMS` 已打开；服务保持 active/idle，但不领取正式文档。连续观察超过30秒，attempt ID 保持 1382，`RUNNING/LEASED=0`，确认不会继续扩大 UNKNOWN。

## 5. 结论与门状态

最终实时账本为 708 COMPLETED、663 UNKNOWN、2 FAILED_PERMANENT；文档队列为 425 COMPLETED、9806 PENDING、665 QUARANTINED。Graph 建图仍被 UNKNOWN 阻断。客户端连接泄漏已修复，但当前 API 链路尚不能称为稳定；真正剩余问题是代理/网关在等待首个 SSE chunk 期间约 30–35 秒断开。HTTP 400 两条维持确定终态，不重试。

恢复门固定为：不用正式 UNKNOWN 充当 canary，先取得三次连续短 SSE HTTP 200（均有 request/completion ID、正确模型和完整 usage），再执行一批4条隔离恢复；该批成功率可接受后才能扩大。所有原记录、失败回执、请求 Hash 和潜在重复计费标记均已保留。
