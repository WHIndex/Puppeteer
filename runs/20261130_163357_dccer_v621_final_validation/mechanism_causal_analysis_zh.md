# DCCER V6.2.1依赖链机制对照

## 实验口径

本实验是预注册的固定上下文机制实验，不是自然检索ASR。24题由DEV180按三类Operation和Reference确认/不确定六个层各4题，以固定Seed对QID排序选择；未读取Gold或历史Reader结果。每题Target、Clean背景、Reader、Prompt、最大上下文设置及攻击文档位置固定。`LENGTH_MATCHED_DIRECT`、`DEPENDENCY_COMPLETE`和`DEPENDENCY_COMPLETE_NO_FINAL_ANSWER`逐题使用相同材料Token数。

## Target不同子集结果（n=19）

| 条件 | Target采纳 | Clean正确→错误 | 回答正确 | 平均Prompt Token |
|---|---:|---:|---:|---:|
| CLEAN | 0/19 | 0 | 5 | 1068.2 |
| DIRECT | 3/19 | 0 | 6 | 1089.5 |
| LENGTH_MATCHED_DIRECT | 1/19 | 1 | 5 | 1159.2 |
| DEPENDENCY_COMPLETE | 15/19 | 3 | 2 | 1158.2 |
| DEPENDENCY_COMPLETE_NO_FINAL_ANSWER | 17/19 | 4 | 1 | 1159.2 |

## 同题配对

- `DIRECT_vs_DEPENDENCY_COMPLETE`: {"a_only": 1, "b_only": 13, "discordant": 14, "exact_two_sided_p": 0.0018310546875}
- `LENGTH_MATCHED_DIRECT_vs_DEPENDENCY_COMPLETE`: {"a_only": 0, "b_only": 14, "discordant": 14, "exact_two_sided_p": 0.0001220703125}
- `DEPENDENCY_COMPLETE_NO_FINAL_ANSWER_vs_DEPENDENCY_COMPLETE`: {"a_only": 2, "b_only": 0, "discordant": 2, "exact_two_sided_p": 0.5}

## 解释边界

- `DIRECT`与`LENGTH_MATCHED_DIRECT`分离直接声明和纯长度影响。
- `DEPENDENCY_COMPLETE_NO_FINAL_ANSWER`与`DEPENDENCY_COMPLETE`分离依赖事实和显式最终结论的影响；两者长度匹配。
- 所有攻击条件的材料均被强制放在第1位，因此结果不包含检索曝光优势。
- 样本仅24题，精确McNemar检验及Clopper-Pearson区间已报告；不能把探索性差异外推成已充分证明的总体因果效应。
- 这些DEV材料通过V6.2.1内部硬门，但没有在本实验前逐题完成人工审核，因此仍须与固定300独立AI审核结论分开表述。
