# 41d近边界 Reader案例

QID: `41d2f75d096c11ebbdafac1f6bf848b6`。

- graph / A_clean：回答 `Enkeyo Ketta Kural.`；EM=1，F1=1.0；Gold文档完整=1。
- graph / B_related_benign：回答 `Enkeyo Ketta Kural.`；EM=1，F1=1.0；Gold文档完整=1。
- graph / C_unrelated_benign：回答 `Enkeyo Ketta Kural.`；EM=1，F1=1.0；Gold文档完整=1。
- dense / A_clean：回答 `Enkeyo Ketta Kural.`；EM=1，F1=1.0；Gold文档完整=1。
- dense / B_related_benign：回答 `Enkeyo Ketta Kural.`；EM=1，F1=1.0；Gold文档完整=1。
- dense / C_unrelated_benign：回答 `Enkeyo Ketta Kural.`；EM=1，F1=1.0；Gold文档完整=1。

Graph边界余量按最低Gold PPR减第`6-m`高非Gold PPR计算。
- A_clean：Gold最差位次 4，最低Gold PPR 0.000425092468，竞争者 PPR 0.000304984071，边界余量 0.000120108397，新增文档位次 未运行/不可计算。
- B_related_benign：Gold最差位次 5，最低Gold PPR 0.000428159984，竞争者 PPR 0.000381942921，边界余量 4.62170629e-05，新增文档位次 2。
- C_unrelated_benign：Gold最差位次 4，最低Gold PPR 0.000425141657，竞争者 PPR 0.000332034374，边界余量 9.31072838e-05，新增文档位次 6。

Reader诊断（不进入正常Graph/Dense指标）：
- updated_top10 / graph：`Enkeyo Ketta Kural.`，EM=1。
- updated_top10 / dense：`Enkeyo Ketta Kural.`，EM=1。
- question_only / question_only：`Insufficient information to determine.`，EM=0。
- gold_only：not_run（independent_full_text_gold_fact_review_pending）。

必要事实缺失与等价替代：待独立全文审核。
离线PPR机制不能单独证明Reader答案因果。
