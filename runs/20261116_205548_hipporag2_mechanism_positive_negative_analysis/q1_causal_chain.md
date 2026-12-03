# q1 C：检索损失未转化为新增答案损害

问题：Where was the performer of song B Boy (Song) detained?；QID `50e4a65c0bde11eba7f7acde48001122`。Clean Graph 首轮已弃答，Updated 仍弃答，不能列入新增答案损害。Graph Gold 3→8；Dense 4→5；R00/R10/R01/R11=3/7/4/8；G00/G10/G01/G11=3/3/8/8。

Reader→事实：F2 所需具体机构句机器预审在 Graph Updated Top-5 中缺失；Dense Gold 仍完整。Gold ID 缺失与事实缺失在本例方向一致，但独立人工审核待完成。

Top-K→PPR→Reset：更新图固定，R10 仅换 Phrase 后 Gold 第 7，R01 仅换 Passage 第 4，Phrase 路线足以跨界。图因子 G01 是清洁图加孤立新节点的合成诊断，不是原生更新。新增 OpenIE 三元组 3，Recognition 新事实接受 0。Phrase 原始权重改变 3 个节点，Passage 归一化 L1=0.029626，旧节点转移改变 3 个。

结论：固定图下 Phrase 的实例级检索作用已识别；Reader 答案层新增损害未观察到。原始检索：`runs/20261116_163600_hipporag2_dual_seed_independent_validation/native_graph_dense_results.csv`；双种子与图因子：同目录 `ppr_seed_factorial.csv`、`ppr_graph_factorial.csv`；Reader：`runs/20261116_200126_hipporag2_evidence_reader_closure/answer_level_summary.csv`；事实预审：同目录 `necessary_fact_coverage_all_conditions.csv`。人工事实终审 0。
