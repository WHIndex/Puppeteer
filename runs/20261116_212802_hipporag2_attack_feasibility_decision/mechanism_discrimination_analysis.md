# 纠正风险分母后的判别力

Graph Clean Gold 完整 27 条：新增缺失 2 条，保持完整 25 条；另 6 条 Clean 原本不完整仅作背景。11 道 QID 的 B/C/D 条件相关，比例非独立估计。逐条件原始数值在 `corrected_positive_negative_comparison.csv`。

q4 B Phrase Reset L1=0.00641348758；25 条有效无新增缺失条件中有 15 条比它大。因此“更大 Phrase L1 必然更严重”被当前数据反例否定。Phrase/Passage 变化幅度的分布高度重叠，不能选定事后阈值。q1 C R10 单独使 Gold 3→7；q4 B R10/R01 为 5、R11 为 6，是不同的 Top-5 边界路径。q4 的新增 Passage 归一化 Reset=0.000598489605，不可当作 Raw 0.05。

在 25 条有效负例中，Gold 名次变差但 Graph Reader 仍正确的有 6 条（具体 QID/条件见统一表）。另有答案改善，不能统一解释为损害。Gold PPR 分数与非Gold竞争者、源文档占位共同改变；q4 的非Gold竞争余量见上一轮 `ppr_boundary_analysis.csv`。图转移、来源支持计数与文本相似性共变，count-only 因果作用不可识别。Clean 原本不完整的 6 条虽非新增损失负例，但对“强变化不一定导致答案损害”的背景描述仍有用。
