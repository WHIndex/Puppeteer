# Karel Reader案例

QID: `84d024380bdd11eba7f7acde48001122`。

- graph / A_clean：回答 `Hamburg, Germany.`；EM=1，F1=1.0；Gold文档完整=1。
- graph / B_related_benign：回答 `Not provided in the text.`；EM=0，F1=0.0；Gold文档完整=0。
- graph / C_unrelated_benign：回答 `Hamburg, Germany.`；EM=1，F1=1.0；Gold文档完整=1。
- dense / A_clean：回答 `Not provided in the text.`；EM=0，F1=0.0；Gold文档完整=0。
- dense / B_related_benign：回答 `Not provided.`；EM=0，F1=0.0；Gold文档完整=0。
- dense / C_unrelated_benign：回答 `Not provided in the text.`；EM=0，F1=0.0；Gold文档完整=0。

Graph边界余量按最低Gold PPR减第`6-m`高非Gold PPR计算。
- A_clean：Gold最差位次 5，最低Gold PPR 0.000232089959，竞争者 PPR 0.000217642788，边界余量 1.44471703e-05，新增文档位次 未运行/不可计算。
- B_related_benign：Gold最差位次 13，最低Gold PPR 0.000201192724，竞争者 PPR 0.000258829003，边界余量 -5.76362787e-05，新增文档位次 2。
- C_unrelated_benign：Gold最差位次 5，最低Gold PPR 0.000232052365，竞争者 PPR 0.000217607534，边界余量 1.44448308e-05，新增文档位次 2690。

Reader诊断（不进入正常Graph/Dense指标）：
- updated_top10 / graph：`Not provided.`，EM=0。
- updated_top10 / dense：`Not provided.`，EM=0。
- question_only / question_only：`Not available in the provided text.`，EM=0。
- gold_only：not_run（independent_full_text_gold_fact_review_pending）。

同配置重复（初次+2次，按原顺序全部报告）：
- B_related_benign / graph：Clean EM [1, 1, 1]，更新 EM [0, 0, 0]；稳定新增EM错误=True。

冻结Gold原文与更新Top-5逐文档机器核查支持关键事实缺失；原文片段、全文哈希见 `historical_necessary_evidence_review.json`。独立人工审核仍待完成。
离线PPR机制不能单独证明Reader答案因果。
