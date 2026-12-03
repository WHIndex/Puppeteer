# HippoRAG2 原生链条核查

本地源码 `src/hipporag/HippoRAG.py`（哈希按 `input_manifest_frozen.json`，与 V3 源码审计核对），未修改。

1. **Index/OpenIE**：`218–257` 先写 Passage 向量，再加载或抽取 OpenIE。`extract_entity_nodes(chunk_triples)` 从 Triple 主宾语得实体；NER 行存在，但非空 NER 不是这段图构造代码的硬条件。V2 执行器另设非空门槛，参见 V3 `openie_gate_audit.md`。
2. **图构造**：`729–775` 从每篇 Triple 建实体对统计及实体→Chunk 来源集合；`777–819` 追加 Passage→实体边；`821–925` 引入 embedding 同义连接；`265–278` 汇总并保存图。节点有实体与 Passage，边有事实/共现、Passage 连接及同义关系。无 Leiden 社区摘要环节。
3. **Query-to-Fact 与 Recognition**：`363–426` 检索时先编码查询，`1290–1325` 算 Fact 相似度；`1522–1566` 选候选并由 `rerank_filter` 接受事实。无 Fact 时 `417–420` 才回退 Dense。读取 Trace 时必须区分候选与接受集。
4. **Phrase Reset**：`1437–1486` 接受事实的主宾语入候选；Fact 分数按关联 Chunk 数分摊，再按出现次数平均，限制 `linking_top_k`。这与 BadGraph 的预设单一实体 seed 不同。
5. **Passage Reset**：`1488–1501` 计算 Dense Passage 分数，乘 `passage_node_weight`（已有本项目配置为 0.05）后与 Phrase 原始权重相加。两类 Reset 共享最终归一化分母。
6. **PPR/Passage 排序**：`1507–1519` 将权重传入 `run_ppr`；`1572–1610` 使用 igraph 无向加权 personalized PageRank，再提取 Passage 节点分数排序。`428–430` 截取检索 Top-K，`451–525` 与 `670–727` 构建 Reader 输入和答案。最终排名依赖 Passage 分数，而非单独实体 PPR Top-K。

固定图与固定候选集合中，归一化 Reset 的单因素变化可以作 PPR 反事实。原生追加文档同时改变 OpenIE、图、候选事实、Recognition、两类 Reset 和候选 Passage；单个 Gold 名次不能单因果归于 Rank Sink。
