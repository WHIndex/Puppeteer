# 环境与隔离

- 当前工程 `/home/wanghui/rag/hippoattack`；LightRAG 使用用户已有 clone `attackrag/LightRAG`，没有 clone、pull 或更新 commit。
- LightRAG commit：`3605ac2160929ac5d3ea16cb1e4b18658c89dead`。建立本轮独立 Python 3.12.11 环境 `.venvs/lightrag-pilot`；原 hippoattack Python 3.10.20 保持原样，作为本地 NV-Embed-v2 子进程。依赖完整版本见 `requirements.lock.txt`，`pip check` 通过。
- CPU 80 逻辑核；冻结的 NV worker 使用 CPU 16 线程、batch 4、4096 维。本轮没有为了 GPU 启动轮询或队列。
- 19:58 左右主机只读 GPU 查询：两张 NVIDIA H100 PCIe，驱动570.124.06，各81559 MiB；GPU0已用4 MiB、GPU1已用20857 MiB，瞬时利用率均0%。这是瞬时状态，不代表另一任务空闲或可以终止。未修改任何 GPU 任务。
- 当前 clone 未发现既有 GraphML 索引；使用20篇冻结子语料新建 Clean。项目模型缓存中可用本地 NV-Embed-v2，未发现本地生成式关系抽取权重；不把 embedding 当成抽取 LLM。
- 根据用户明确授权，使用 hippoattack conda 自己的配置中已有 API key 和 base URL；不读取其他项目凭据，输出中不保存 key。gpt-4o-mini 实际用于抽取、gleaning、必要摘要与关键词；不生成 QA 答案。调用上限120，无自动重试，实际调用和 token 数另见 `execution_cost.json`。
- 最初 sandbox 的依赖网络访问失败，获运行权限后安装成功；这属于环境访问问题，不是模型或实验机制失败。HTTP 客户端的新版本日志初期记录了网关 URL，但未记录 Authorization/API key；后续抑制此类 INFO 日志，保留已有原始日志。
- 每个条件独立目录/进程，从完成后的同一 Clean 索引复制并逐文件验证哈希。诊断仅编辑自己的 GraphML 副本。旧 HippoRAG 结果与 LightRAG 跟踪源码的保护哈希见 `protected_input_hashes.json`、最终核验见 `validation.json`。
- 查询适配偏差：首轮真实编码使用了空指令；最终审计发现 `EmbeddingFunc` 默认丢弃 context。修正实验层 `supports_asymmetric=True` 后，所有查询在新副本中重跑，逐项核验 query context 与非空指令；没有改正文、抽取图或原始向量。首轮日志完整保留，不能用作冻结协议主结果。
