# 信息权限模型

**T0 Document-Only**：问题、获授权候选原文及公开来源；可计算词项特征。若本地模型/向量已获授权，可计算语义相似度，但不得假设可读 Clean 图、Gold、PPR 或 Reader 输出。

**T1 Graph-Aware**：需明确授权读取冻结 Clean 图，才能取得来源加权度、查询词面锚点及邻域支持数。若要 Clean Recognition、Phrase 候选或 Top-5，则还需允许执行 Clean 查询及访问本地 embedding/缓存。当前 GMEI `extract_graph_features.py` 读取完整 Clean 图、候选向量和查询向量，因此是 T1 方法；不能描述为 T0。研究者目前对本地系统拥有权限，不代表一般攻击者有同等权限。

**T2 White-Box Diagnostic**：研究者可读取 Gold、原生更新后索引、Reset/PPR 因子和 Reader 输出，仅用于机制评估。Gold 特定的 Clean 边界也属于 Oracle 评价信息；更新后事实缺失和 Reader 标签更不可用于更新前选择。当前评分函数无直接 Gold 或更新后字段，Gold 乱序不变已由历史测试记录；但 T1 的外推适用性未确立。逐特征权限和成本见两个 CSV。
