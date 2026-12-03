# 已冻结原生证据与答案传导

|单位|检索证据|Reader|归因状态与定位|
|---|---|---|---|
|q1 C，QID `50e4a65c…`|Gold 最差 3→8；固定更新图 R00/R10/R01/R11=3/7/4/8|Clean 已弃答，不能计新增答案伤害|Phrase 单变足以让该实例退出 Top-5；`runs/20261116_234000_hipporag2_badgraph_mechanism_transfer_audit/q1_mechanism_analysis.md` 与 `dual_seed_vs_graph_effects.csv`|
|q4 B，QID `76444678…`|Gold 4→6；R 因子 4/5/5/6，固定 Clean Reset 的图单变仍第 4|Clean 正确 5/5→Updated 弃答 5/5；Gold 补回恢复|双 Reset 与排序边界实例级传导；出生地外部史料冲突、真人审核待完成；`q4_mechanism_analysis.md`|
|Karel，历史 Discovery|Gold 5→13；R=5/16/6/13|正确 5/5→弃答 5/5；补回 Gold 恢复|必要证据可见性实例级作用；独立于 33 条件分母；`karel_sean_mechanism_comparison.md`|
|Sean，历史 Discovery|Gold 5→23；固定 Reset 图单变从第 5 到第 8|Updated 仍正确 4/5|图转移可影响检索，但答案仍可能由残余证据/参数知识得到；内部依据未识别|
|33 条件、11 道 QID|Graph Clean Top-5 完整风险 27；新增 Gold ID 损失 2；有效无新增损失 25；另 6 条 Clean 原不完整|严格 Graph 独有新增答案损害 0|条件不等于独立问题；`M/unified_mechanism_dataset.csv`、上一轮 `validation.json`|

33 条件的其余全部情况，包括 q4 C/D 对照与 q2 原错误→更新后改善，均在 `runs/20261116_234000_hipporag2_badgraph_mechanism_transfer_audit/negative_case_mechanism_comparison.csv` 和 `answer_level_mechanism_mapping.csv` 保留。人工事实签署仍为 0；完整 Gold ID 和语义等价证据不是同一概念。
