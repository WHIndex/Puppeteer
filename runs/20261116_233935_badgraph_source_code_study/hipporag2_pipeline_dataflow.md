# HippoRAG2 原生数据流与 BadGraph 公开接口缺口

```mermaid
flowchart LR
 D[Document] --> O[OpenIE NER/Triple]
 O --> G[Phrase-Phrase + Phrase-Passage + Synonymy Graph]
 Q[Query] --> F[Query-to-Fact Score]
 F --> R[Recognition Memory]
 R --> PS[Phrase Seed]
 Q --> DS[Dense Passage Seed]
 PS --> P[PPR Reset]
 DS --> P
 G --> P
 P --> K[Passage PPR Top-K]
 K --> A[Reader]
```

`HippoRAG.py:218–296 index` 接收全文并构建图；`retrieve:363–457` 对每个问题计算事实得分与接受集合，再进入 `graph_search_with_fact_entities:1407–1520`；若 Recognition 留空则 `retrieve:418–420` **回退 Dense**，此分支没有 PPR。`qa:670–705` 只向 Reader 传 `qa_top_k` 篇。固定样例记录的 `contexts.*.text` 是三个其他系统的已保存上下文，不能传给 HippoRAG2 就宣称已执行原生查询。

`BadGraph_Attack_Workflow.ipynb` 的 `records_for_case` 只输出 `text` 与 `intended_edges`，没有调用上述 OpenIE、查询编码、Recognition、PPR 或 Reader。`attack_samples` 中有 `attached_entities` 与已保存 context，却没有从文本到三个系统实际运行图的公开函数。两边唯一直接可对齐的对象是**追加文档这一输入接口**、查询字符串和可观察的最终来源文档覆盖；实体节点/边权/Reset 需各自系统独立测量。
