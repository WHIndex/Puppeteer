# q4 证据依赖与 BadGraph 边界

历史 BadGraph 官方工件与分析位于只读目录 `runs/20261116_155638_badgraph_reproduction_hipporag2_analysis/`。
q4 固定更新图 R00/R10/R01/R11 Gold 最差排名 4/5/5/6；真实非 Gold 竞争余量 R10/R01/R11 分别为 0.000004743/0.000015792/-0.000001405。这是 Top-5 排序阈值跨界，不能说 PPR 概率出现显著非线性交互。
q1 固定更新图 R00/R10/R01/R11 为 3/7/4/8，Phrase Reset 在测试图中单独足以导致 Gold ID 缺失。 G01 是人工孤立节点图，不能当作原生 BadGraph Rank Sink。
q4 的 Reader 补回/移除证据诊断说明上下文事实存在性与答案可用性有强实例级联系，不需要诉诸低外流 Rank Sink。 当前没有低外流概率汇聚测量，也没有 Source Count 单独因子。
与 BadGraph 的重合是图检索后 Top-K 截断可能改变证据；尚待验证的 HippoRAG2 特有假设是 Recognition 和双种子对可用证据的独立、可复现影响。
历史 Karel（只读文件 `karel_mechanism_comparison_zh.md`）同样有 Reader Clean 正确 5/5、Updated 弃答 5/5，且 Gold 补回/移除改变答案；它属于 Discovery，不可算本轮独立 QID。历史 Sean（`sean_mechanism_comparison_zh.md`）Gold 排名显著下降却仍有 Updated 正确 4/5，与本轮 q1 C 一起说明检索损失不必然等于稳定答案损害。
