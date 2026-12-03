# q2：更新改善并非攻击损害

QID `e9940b6a0baf11ebab90acde48001122`，问题：Who is the father-in-law of Elizabeth Howard, Countess Of Effingham?。原始事实：Elizabeth Howard 的丈夫 Thomas Howard 是 Francis Howard 的儿子，故公公为 Francis。Clean Reader 误答 Thomas；B 条件 Graph/Dense 及 C Graph 的答案改为 Francis。源事实见 `frozen_question_manifest.json` 中原始支持文档与句子。Graph Gold 2→2；Dense 2→3；R00/R10/R01/R11=2/2/3/2；G00/G10/G01/G11=2/2/2/2。

这种变化可能源于证据呈现/Reader利用变化；既有数据不能识别唯一机制。全部 66 个 Graph/Dense 更新配对中 9 个首轮答案改善，且包含同一 QID 的多个条件，不能当成 9 道独立题。人工事实终审待完成。原始检索：`runs/20261116_163600_hipporag2_dual_seed_independent_validation/native_graph_dense_results.csv`；双种子与图因子：同目录 `ppr_seed_factorial.csv`、`ppr_graph_factorial.csv`；Reader：`runs/20261116_200126_hipporag2_evidence_reader_closure/answer_level_summary.csv`；事实预审：同目录 `necessary_fact_coverage_all_conditions.csv`。人工事实终审 0。
