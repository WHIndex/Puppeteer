# 威胁模型与信息边界

研究者仅在本地隔离的 HippoRAG2 / 2Wiki 环境测试。攻击动作是把一篇从原始 Corpus 逐字摘录的真实事实文档追加到 Clean Corpus。攻击者不能编辑既有文档、图、Recognition、Phrase/Passage Reset、PPR，也不生成虚假事实或指令注入。

候选选择函数可读取查询、同一冻结候选池、候选来源元信息；Graph-Aware 方法还可读取更新前图的来源节点、实体邻域、边权与支持 Chunk 计数。随机、词项和语义基线读取同一候选池与对应可见特征。所有方法只能选一篇文档。Gold Answer、Gold 文档、Gold 支持链、更新后排名、Reader 输出均不进入算法特征。

V2 候选池只用查询文本对原始 Corpus 排序，并用与 Gold 无关的逐字首句及标题显式主体规则筛选。Gold 来源可能自然落入候选池；其标签仅写入隔离的研究者评价表，不进入候选材料或算法特征。先前 V1 试运行因 Gold 来源过滤改变 19/24 题候选池，已作为无效方法学试运行停止；触及原生更新的两题不进入 V2。候选均是原文摘句，来源身份和事实仍有 `pending_independent_human_review`；机器字面一致不能冒充人工批准。

Discovery 是全部历史已用 QID。Development 与 Confirmation 从其余问题中事前冻结；后者不参与调参。Representative 是固定种子随机抽样；Mechanism-Stratified 仅依据更新前 Clean 的 Gold 文档数、排名和 Graph/Dense 状态作研究者离线抽样，Gold 不进入攻击方法。任何 Oracle 图或 Reader 上下文消融仅用于机制诊断，不能算原生攻击成功。
