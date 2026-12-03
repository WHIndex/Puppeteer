# API重试与幂等审计

- 请求Hash唯一约束保持；成功输出不重放。
- 明确HTTP 408/409/425/429/5xx：相同冻结payload最多8次，指数退避和抖动。
- 无HTTP响应或进程在INTENT后消失：保留`UNKNOWN`，不自动重试。
- 模型/Schema输出：最多3次；之后进入显式终态。
- 历史账本：504=144，no-HTTP终态记录=10，UNKNOWN尝试=1。
- 热切换时所有在途请求先排空；唯一一个无法归属新PID的Parser INTENT被记为`CONTROLLED_HANDOVER_ORPHAN_NO_AUTORETRY`，未重发。
