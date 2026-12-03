# GPU调度修改记录

生成时间：2026-11-22T20:32:13.411899+08:00

- 新增 `partial_embedding_worker.py`：对当前不可变材料生成内容哈希快照，并向正式 EmbeddingStore 追加**缺失**的 chunk/entity/fact 向量；每个快照有唯一 task_id、输入Hash和回执。
- 新增 `baseline_partial_embedding_monitor.py` 并启动用户级服务 `hippoattack-2wiki300-baseline-partial-fill-20261122.service`。Native仍有任务时，只有某GPU已有Native常驻且空闲显存≥40,000 MiB才补位；Native结束后阈值为22,000 MiB。
- `fill_native_gpu_slots.py` 与主调度器当前源码改为共享 `/home/wanghui/rag/hippoattack/runs/20261122_164700_2wiki300_continuous_execution/gpu_launch.lock`，将资源检查、任务领取和DAG写入纳入互斥区。
- 正式`material_all_embeddings`与部分缓存worker共享每方法`partial_embedding.lock`，避免全量与增量同时写同一EmbeddingStore。
- 正式索引门未变：PoisonedRAG/GRAGPoison必须同时具有 `MATERIAL_READY/formal_complete` 和 `OPENIE_READY/formal_complete`，且文档数一致。部分向量缓存不能生成正式索引或完成回执。
- 当前主scheduler进程早于源码修正启动。为避免终止其Native子进程，本轮没有热重启；它将在安全重启后加载共享锁。当前补位服务使用不同任务命名空间，并在Native尚有任务时不领取空GPU，未观察到重复领取。
- 当前没有启动新的Baseline GPU子任务：GPU0/GPU1可用显存均低于安全门槛。队列已持久运行，资源满足后自动补位。
