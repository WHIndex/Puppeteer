# API UNKNOWN诊断

观察时间：2026-11-22T17:40:40.797487+08:00

- UNKNOWN分布：APIConnectionError=32 (avg 30.316s, HTTP=0, request_id=0); APITimeoutError=131 (avg 15.002s, HTTP=0, request_id=0)。
- 全部UNKNOWN均无HTTP状态、无provider request ID；任务尝试次数大于1的数量为0。
- 113类超时（审计快照）严格集中在15秒连接超时；另有约30秒连接中断。故障在17:15后同时影响PoisonedRAG材料与OpenIE，说明是本地代理到上游的连接路径故障，不是特定Prompt、JSON解析或completion长度问题。
- 无法证明这些请求已到达提供商，因此保留`UNKNOWN`隔离；不自动重发、不记为攻击失败。
- 已启用共享熔断器：{"mode": "OPEN", "reason": "CANARY_NOT_CONFIRMED_UNKNOWN", "updated_at": "2026-11-22T17:40:01.830468+08:00", "window_start_attempt_id": 0, "next_probe_at": "2026-11-22T17:45:01.830482+08:00"}。OPEN期间三个Worker不提交；到期只允许材料Worker提交一个真实待办作为canary，成功才恢复，失败再冷却5分钟。OpenIE Worker不参与canary，避免并发放大故障。
- 已成功请求不会重复；SQLite唯一`request_hash`仍生效。当前已有UNKNOWN导致PoisonedRAG正式原生材料不完整，完整性门会禁止Embedding/索引/排行榜，除非以后能通过提供商记录或完整缓存确认结果，或经单独明确批准处理隔离请求。
