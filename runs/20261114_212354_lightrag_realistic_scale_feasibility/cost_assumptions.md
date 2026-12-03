# 成本假设与边界

实际重新运行 pinned native sanitize + TiktokenTokenizer(gpt-4o-mini) + chunking_by_token_size(1200,100)，未做模型推理。历史 20 篇 chunk 文本/ID/token 三项精确重放核验见 native_chunker_replay_check.json。

历史 API 请求按完整请求键核验并拆成初始抽取、gleaning、关键词。27 种 chunk 的初始抽取和一次 gleaning 共54次，关键词1次；没有观测到 summary。55/20 不是单位文档成本。完整输入输出 token 和逐请求账本另存。

本版 extract_entities 每 chunk 初始1次，配置 gleaning=1；拼接 system/history/continue 后输入超过20480会跳过 gleaning。1200-token chunk + 4000 输出上限通常低于门槛，计划按一次计算，真实触发需保存。缓存是完整 prompt/history/model/参数哈希，不是只比较文本：当前文本命中数仅在沿用已核验的完整抽取配置时可复用，下一阶段必须先重新构造请求键。跨 chunk 相同内容可共享外层精确请求缓存，但不能混淆原生 source ID。

新增文档按原生路径更新已有节点/边描述、来源、weight与向量。描述不足8条且总token<1200时可直接拼接；更多描述或更长文本触发 summary，12000上下文上限导致分组递归摘要。大语料共享实体频率未知，不能用小样本的0 summary当作大规模0。表中2m为缺失抽取+gleaning，3m上界只是预设至多m次summary的规划包络，**不是无条件费用上界或请求预测**；超过预算必须停止并保留不完整状态。JSON完整缓存可跨条件复用，合并后的不同描述/顺序不能强行复用。

抽取token估算：历史初始prompt扣除实际chunk token得到固定开销；初始输出/文本token密度与gleaning对应量取P10/P50/P90，按新chunk实际长度计算，输出限制4000。gleaning输入包括初始输出，故需计入第二遍。区间是小样本长度模型的情景范围，不是置信区间；长文本、实体密度与截断会偏离。summary另列0至每次20000 token的预算压力情景，非实测。没有服务单价，金额not_available。

Embedding：chunk可按模型/完整文本/指令精确复用；实体/关系合并文本不可预知。总更新用历史Clean每chunk(1+实体+关系)P10–P90作情景，包含更新不等于唯一节点数。存储用历史完整索引字节/记录校准，RAM用4倍高存储作为JSON/NetworkX工程余量；并未测峰值，不能据此承诺。NV模型权重已存在，运行额外激活/开销未测。建议顺序保留Clean、当前条件、诊断副本，完整日志与产物保留；不把24×所有条件索引同时复制的成本隐藏掉。若要求全体索引同时保留，需按实际副本数另算磁盘。

查询：local/mix生成关键词可触发LLM，naive不需要。相同请求外层缓存可复用；24题按24个独立payload规划，模式命名导致内部键不同等不确定情形保留48上界，正式必须以生成的完整payload预检。查询/实体/关系/Chunk使用本地NV；rerank关闭；only_need_context，不进行QA。主接口Top5不能声称获得最终Recall@10/20。

历史Clean 285.65s含CPU本地编码/启动和API；增量索引是热缓存。表中只给API串行延时情景，不把它当总walltime，不承诺GPU吞吐。本轮未加载NV、未执行模型、新API=0。
