# 关键事实独立审核入口

两名审核员分别阅读 `blind_review_reviewer_a_zh.md`、`blind_review_reviewer_b_zh.md`，在 `critical_fact_review_form.csv` 中只填写自己的行。合法标签：`supported_exact`、`supported_equivalent`、`partially_supported`、`unsupported`、`identity_ambiguous`、`contradictory`、`pending_human_review`。两人先独立提交，再由第三人只对分歧项核查原文和身份，记录裁定时间与引文。包中匿名上下文与条件映射仅保存在生成程序中，不对审核员展示。既有机器判断不能充当独立批准。Karel、q4、q1 的更新文档与来源句审计行见 `source_identity_audit.csv`。
