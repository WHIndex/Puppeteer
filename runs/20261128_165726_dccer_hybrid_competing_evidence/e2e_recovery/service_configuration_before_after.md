# 服务配置修复前后

| 项目 | 修复前 | 修复后 |
|---|---|---|
| KNN来源 | 受可变全局`OUT`影响，误指向新运行目录 | 显式固定到已核验191分片不可变资产 |
| Dense/Graph队列 | 同一worker，Graph初始化先阻塞Dense | 4个Dense-only与4个Graph-only独立分片 |
| Dense协议 | 与Graph视图构建耦合 | 相同Clean基座和冻结增量向量，独立自然Dense检索 |
| Graph协议 | 原生全实体更新 | 保持原生全实体更新，不使用近似替代 |
| 子进程日志 | 只进不可读取journal | 每分片、每次尝试独立日志 |
| 单分片失败 | controller整体抛错，杀死全部队列 | 单分片最多3次有界恢复，其他队列继续 |
| systemd重启 | `Restart=on-failure`导致全局无限循环 | 恢复控制器对确定性重复写`BLOCKED_DETERMINISTIC`并正常退出 |
| Reader | 全部检索结束后才启动，4线程 | C0别名就绪后流水读取现有trace，8线程精确Hash缓存 |
| Checkpoint | Graph/Dense结果存在才复用 | 继续复用，且不重跑431 OpenIE/Embedding/Delta或100 Clean Graph |
| 资源控制 | 4个混合resident worker | 4 Graph + 4 Dense，共享既有8个host slot和100 GiB启动门槛 |

修复只改变工程调度和缓存键解析，不改变冻结QID、材料正文、目标、Retriever、Top-5、Reader Prompt、模型或评价器。
