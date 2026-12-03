# 与 BadGraph 的重合与边界

论文机制分类原始审计：`runs/20261116_155638_badgraph_reproduction_hipporag2_analysis/badgraph_method_taxonomy.md`。一般图检索竞争与 BadGraph 的 PPR 概率流问题有重合；因此「PPR 排名受新文档影响」并非新方法。HippoRAG2 的 Recognition 和 Phrase/Passage 双 Reset 提供额外可分解环节：q1 C 的固定更新图 R10 越界、q4 B 的 R10/R01 单变未越界而 R11 越界，都需要考察种子组成。系统计算细节不同不自动构成新失效机制。

BadGraph 的 Resolution Limit/社区报告不适用于当前 HippoRAG2 原生主检索流；现有数据没有可核验低外流集合、滞留概率或陷阱阈值，故 Rank Sink 未识别。q1 的 G01 是人为孤立新节点的离线图，不是原生更新，更非 Rank Sink 证据。Sean 历史图转移独立越界说明图作用存在，但不识别拓扑陷阱。GMEI 与 Semantic 24 题同选 20 题，且 9 道风险题 0 新错/弃答：`runs/20261116_153044_hipporag2_v3_methodology/report_zh.md`、`negative_findings.md`。
