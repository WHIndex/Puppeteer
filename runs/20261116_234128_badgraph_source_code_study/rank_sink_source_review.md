# Rank Sink：源代码审查结论

论文 §4.3 描述查询种子随机游走进入**低外流、内部反复游走的集合**后，目标证据概率质量相对下降；FastGraphRAG 是作者实际评测的 PPR 系统，附录 damping=0.85。[论文](https://www.usenix.org/system/files/usenixsecurity26-yan-leiming.pdf)。必须区分三个层级：①计划连接；②目标系统抽取、归一化后的运行转移矩阵；③查询 Reset 下实际 PPR 与最终来源排序。只有②③可直接核验 Rank Sink。

归档的主 Notebook Cell 7:6–24 `trap_edges_for_anchor` 仅构造 anchor→topic 与 topic→marker 的**分层计划边**，没有显式内部环、边权、PPR、外流率或闭合性检查；Cell 1:24–25 从 YAML 读取 `NUM_LEAVES`，但该变量在整个主 Notebook 只出现于定义处，未实际控制 `trap_edges_for_anchor`。`NUM_DISTRACTORS` 被使用。Cell 11 只序列化文档。故不能从配置注释“leaf density”推断实际运行图密度，也不能把 Notebook 计划边本身称为已形成低外流陷阱。

固定样例 `attack_graph.added_edges` 带 `weight`、`added_node_count`，`construction` 指向未发布的 `eval_official_qa`。这是另一个保存的结构表示，不等于 Cell 7 的边字典，也不是经过 FastGraphRAG 抽取的查询图快照。**静态读取其保存边表**可数得 2Wiki/FastGraphRAG 首例 312 条独立边、211 个端点、1 个连通分量、圈秩 102；HotpotQA/FastGraphRAG 首例圈秩 194，详见 `saved_plan_topology.csv`。这说明样例保存的中间图确有环，与主 Notebook 的单篇分层规划不同；它**不能证明**索引后仍保留这些环或发生概率滞留。`graphs/fastgraphrag/extracted_graph.jsonl` 是文档级实体/关系记录；没有 per-query Reset、行随机转移矩阵、攻击前后 PPR 或 outflow 日志。`offline_qa_validate.ipynb` Cell 4:28–34 把 `attached_entities` 两两组合做**样例 schema 统计**，不是使用 `attack_graph.added_edges.weight` 重建原生图。

本地 HippoRAG2 冻结图另行审计了 33 条单文档更新：新增文档一跳血缘集合 PPR 加权外流 0.314/0.688/0.852（最小/中位/最大），未确认 BadGraph 意义上的低外流集合；这一结果不评价作者 30 文档等价攻击。参见历史 `runs/20261116_234000_hipporag2_badgraph_mechanism_transfer_audit/rank_sink_structural_audit.md`。状态：论文机制 `confirmed_from_official_source`；公开 Notebook 自身形成 Rank Sink `not_tested`；本地作者等价攻击 `not_implemented`。
