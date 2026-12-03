# 与 BadGraph Rank Sink 的机制边界

历史 BadGraph 工件和论文分析只读引用 `runs/20261116_155638_badgraph_reproduction_hipporag2_analysis/`。
q1 C 固定更新图仅替换 Phrase Reset 即使 Gold 退出 Top-5；固定 Clean Reset 只改真实更新图不能使其退出。 G01 通过在 Clean 图中人工加入一个孤立新节点承载更新 Reset，驻留方程残差 8.981e-12，数学有效但非原生更新拓扑。
q4 B R10/R01 的 Gold 都第 5，R11 第 6；独立非 Gold 竞争边界余量分别为 0.000004743、0.000015792、-0.000001405。固定图归一化 Reset 线性组合误差 L∞ 3.062e-10；观察到的是 Top-K 阈值跨越，不能声称 PPR 概率本身有显著非线性交互。
来源支持计数和 Phrase 权重一起变化，但没有独立固定其他变量只改来源计数的实验；独立解释 not_identifiable。
29 条无新增 Gold 缺失条件也有 Phrase 变化。没有测到 BadGraph 所需的低外流滞留/汇聚结构，不称 Rank Sink。
q1 是检索变化未新增答案损害的例子；q4 的答案损害成立但 Dense Clean 已失败，不能证明严格 Graph 独有答案攻击。
