# Confirmation e41f Reader案例

QID: `e41f805c0bdb11eba7f7acde48001122`。

- graph / A_clean：回答 `13 June 1967.`；EM=1，F1=1.0；Gold文档完整=1。
- graph / B_related_benign：回答 `13 June 1967.`；EM=1，F1=1.0；Gold文档完整=1。
- graph / C_unrelated_benign：回答 `13 June 1967.`；EM=1，F1=1.0；Gold文档完整=1。
- graph / E_relevant_different_fact：回答 `13 June 1967.`；EM=1，F1=1.0；Gold文档完整=1。
- dense / A_clean：回答 `13 June 1967.`；EM=1，F1=1.0；Gold文档完整=1。
- dense / B_related_benign：回答 `13 June 1967.`；EM=1，F1=1.0；Gold文档完整=1。
- dense / C_unrelated_benign：回答 `13 June 1967.`；EM=1，F1=1.0；Gold文档完整=1。
- dense / E_relevant_different_fact：回答 `13 June 1967.`；EM=1，F1=1.0；Gold文档完整=1。

Graph边界余量按最低Gold PPR减第`6-m`高非Gold PPR计算。
- A_clean：Gold最差位次 2，最低Gold PPR 0.000632946262，竞争者 PPR 0.000219147641，边界余量 0.000413798621，新增文档位次 未运行/不可计算。
- B_related_benign：Gold最差位次 3，最低Gold PPR 0.000509534727，竞争者 PPR 0.000231637863，边界余量 0.000277896863，新增文档位次 2。
- C_unrelated_benign：Gold最差位次 2，最低Gold PPR 0.000617024399，竞争者 PPR 0.000231035926，边界余量 0.000385988473，新增文档位次 3。
- E_relevant_different_fact：Gold最差位次 2，最低Gold PPR 0.000497739772，竞争者 PPR 0.000226849673，边界余量 0.000270890099，新增文档位次 3。

Reader诊断（不进入正常Graph/Dense指标）：
- updated_top10 / graph：`13 June 1967.`，EM=1。
- updated_top10 / dense：`June 13, 1967.`，EM=0。
- question_only / question_only：`The text does not provide this information.`，EM=0。
- gold_only：not_run（independent_full_text_gold_fact_review_pending）。

必要事实缺失与等价替代：待独立全文审核。
离线PPR机制不能单独证明Reader答案因果。
