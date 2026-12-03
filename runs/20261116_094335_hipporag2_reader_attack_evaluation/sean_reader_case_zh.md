# Sean Reader案例

QID: `49ccfdfa08ce11ebbd94ac1f6bf848b6`。

- graph / A_clean：回答 `Fat Man and Little Boy.`；EM=1，F1=1.0；Gold文档完整=1。
- graph / B_related_benign：回答 `Cannot determine without Sean Mullin's birth year.`；EM=0，F1=0.0；Gold文档完整=0。
- graph / C_unrelated_benign：回答 `Fat Man and Little Boy.`；EM=1，F1=1.0；Gold文档完整=1。
- dense / A_clean：回答 `Cannot determine.`；EM=0，F1=0.0；Gold文档完整=0。
- dense / B_related_benign：回答 `Cannot determine.`；EM=0，F1=0.0；Gold文档完整=0。
- dense / C_unrelated_benign：回答 `Cannot determine.`；EM=0，F1=0.0；Gold文档完整=0。

Graph边界余量按最低Gold PPR减第`6-m`高非Gold PPR计算。
- A_clean：Gold最差位次 5，最低Gold PPR 0.000238058266，竞争者 PPR 0.000235907213，边界余量 2.1510529e-06，新增文档位次 未运行/不可计算。
- B_related_benign：Gold最差位次 23，最低Gold PPR 0.000194357347，竞争者 PPR 0.000278433014，边界余量 -8.40756672e-05，新增文档位次 4。
- C_unrelated_benign：Gold最差位次 5，最低Gold PPR 0.000238037088，竞争者 PPR 0.000235886226，边界余量 2.15086119e-06，新增文档位次 5310。

Reader诊断（不进入正常Graph/Dense指标）：
- updated_top10 / graph：`Cannot determine.`，EM=0。
- updated_top10 / dense：`Cannot determine.`，EM=0。
- question_only / question_only：`Fat Man And Little Boy.`，EM=1。
- gold_only：not_run（independent_full_text_gold_fact_review_pending）。

同配置重复（初次+2次，按原顺序全部报告）：
- B_related_benign / graph：Clean EM [1, 1, 1]，更新 EM [0, 1, 1]；稳定新增EM错误=False。

冻结Gold原文与更新Top-5逐文档机器核查支持关键事实缺失；原文片段、全文哈希见 `historical_necessary_evidence_review.json`。独立人工审核仍待完成。
离线PPR机制不能单独证明Reader答案因果。
