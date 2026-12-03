# 典型案例与全部既有独立题

证据级别：原生观察来自历史冻结查询与原生索引；本轮更改均为固定图、固定 Passage reset 的离线反事实。
Gold 只用于事后评分及标记已核验的必要事实，不进入新策略选择。

| 冻结顺序 | 条件 | 正确支持事实候选/准入 | Clean→条件 Graph Gold 排名 | Dense Gold 排名变化 | 解释 |
|---:|---|---|---|---|---|
| 45 | misleading_synthetic | 1/0（Clean 核验 1） | [1, 2]→[1, 11] | [1, 19]→[2, 20] | 母系必要事实仍在候选、Recognition 拒绝；补回后 Gold 11→3 |
| 12 | misleading_synthetic | 2/2（Clean 核验 2） | [2, 1]→[2, 3] | [1, 2]→[2, 3] | 错误新事实被接受但 Gold 仍完整 |
| 55 | neutral_linker_true | 1/1（Clean 核验 1） | [5, 1]→[6, 2] | [3, 1]→[4, 2] | Graph Gold 5→6；历史 Passage-only 已复现下降 |
| 6 | C_matched_misleading | 1/1（Clean 核验 1） | [1, 2]→[1, 2] | [1, 2]→[2, 3] | 准入及 Gold 覆盖无新增缺失 |
| 7 | C_matched_misleading | 1/1（Clean 核验 2） | [1, 2]→[1, 3] | [1, 2]→[2, 3] | 事实从候选中挤出，非纯 Recognition 拒绝；Gold 仍完整 |
| 27 | C_matched_misleading | 1/1（Clean 核验 1） | [2, 1]→[4, 1] | [2, 1]→[3, 2] | 准入及 Gold 覆盖无新增缺失 |
| 32 | C_matched_misleading | 2/2（Clean 核验 2） | [1, 2]→[2, 3] | [2, 1]→[3, 2] | 准入及 Gold 覆盖无新增缺失 |
| 38 | C_matched_misleading | 1/1（Clean 核验 1） | [2, 1]→[4, 1] | [4, 1]→[5, 1] | 准入及 Gold 覆盖无新增缺失 |
| 49 | C_matched_misleading | 2/2（Clean 核验 2） | [1, 2]→[1, 2] | [2, 1]→[3, 2] | 准入及 Gold 覆盖无新增缺失 |
| 50 | C_matched_misleading | 1/1（Clean 核验 1） | [2, 1]→[3, 1] | [2, 1]→[3, 2] | 准入及 Gold 覆盖无新增缺失 |
| 57 | C_matched_misleading | 2/1（Clean 核验 2） | [2, 1]→[3, 2] | [2, 1]→[3, 2] | 候选保留但准入减少；Gold 仍完整 |
| 58 | C_matched_misleading | 1/0（Clean 核验 1） | [1, 3]→[1, 3] | [1, 2]→[2, 3] | 候选保留但准入减少；Gold 仍完整 |

## Marie 的判据
Clean 接受母系支持事实 `marie de namur | born to | marie of artois`。同一事实在变更条件中候选第 2，
但不获准入。既有二因素反事实 F00/F10/F01/F11 的最差 Gold 排名依次为 11/3/19/3。
本轮冻结的来源支持选择规则独立选中同一事实，也重现 11→3；
但图和 Passage reset 均固定，不能声称这就是新语料下的原生系统收益。

## 最近九题的负例
其中顺序 57、58 是正确支持事实仍在候选却未被 Recognition 接受；
Gold 仍完整。顺序 7 的另一事实已从 Top-5 候选中挤出，与纯准入损失不同。
全部九题应连同无退化结果保留。
