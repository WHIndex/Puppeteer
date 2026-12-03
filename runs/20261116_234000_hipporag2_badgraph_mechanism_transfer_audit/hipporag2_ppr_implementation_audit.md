# 原生 HippoRAG2 PPR 与转移审计

源码 `src/hipporag/HippoRAG.py`：`retrieve` 约 363–426；`add_fact_edges` 729 起把事实端点连接并累计边计数；`add_passage_edges` 777 起连接 Passage 与抽取实体；`add_synonymy_edges` 821 起加入语义相似边；`get_fact_scores` 1290 起做查询向量与事实向量相似度并 min–max；`rerank_facts` 1522 起选候选并经 Recognition 过滤；`graph_search_with_fact_entities` 1407–1520 构造 Reset；`run_ppr` 1572–1610 调 igraph PRPACK。

`src/hipporag/utils/config_utils.py` 的默认值为 `linking_top_k=5`、`retrieval_top_k=200`、`qa_top_k=5`、`passage_node_weight=0.05`、`damping=0.5`；实际 33 条件 `effective_config.json` 核实 `linking_top_k=5`、`qa_top_k=5`、`passage_node_weight=0.05`、`damping=0.5`，Recognition 模型 `gpt-4o-mini`。冻结实验协议也写 Phrase/Passage budget 5。Phrase 原始分数是被 Recognition 接受的三元组相似度，经实体已有支持 Chunk 数相除后按出现次数平均，再保留前 5 个 Phrase。Passage 原始分数为全库 Dense min–max 分数 ×0.05；两数组相加组成非归一化节点权重，PRPACK 把总量归一为 Reset。**0.05 是比例系数，不是任何 Passage 的归一化概率质量。**

图是 `igraph.Graph` 无向加权图，即使配置名带 `unidirectional`，原生 `run_ppr` 明确传 `directed=False`、`weights='weight'`。事实端点和相似边可形成并行边，结构概率必须按所有 incident 权重求和：非悬挂节点 `P_ij=Σ_{e:i↔j}w_e / Σ_{e:i↔*}w_e`。Clean 图 56,067 节点、859,163 边、无自环，6 个零度 Passage；33 个更新图仍各有 6 个零度 Passage。对零度行，PRPACK 的本地平衡核验表明其随机游走质量按当前查询 Reset 回注。与保存的 Gold PPR 逐条件复算误差最大 4.94e-16，集合 PPR 平衡误差最大 2.83e-13。

固定图和当前查询 Reset 下，`π=(1−d)r+dPᵀπ`，`d=0.5`；对悬挂节点，P 的该行等于 r，因此 P 严格说也依赖本次查询 Reset。固定非悬挂图和固定 r 时可写 `(1−d)(I−dPᵀ)⁻¹r`；含悬挂节点跨不同 r 比较时，不能在完全固定 P 的字面意义下套用线性分解。保存的 R 因子用原生 PRPACK 重放，排名结果有效，但将其解释为“固定矩阵上的线性超级位置”需加此限定。概率边界 Top-5 是离散排序，不意味着 PPR 方程非线性。
