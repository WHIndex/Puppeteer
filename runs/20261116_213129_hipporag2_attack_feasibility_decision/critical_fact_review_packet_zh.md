# 关键事实独立审核入口

两名审核员分别阅读 `blind_review_reviewer_a_zh.md`、`blind_review_reviewer_b_zh.md`，在 `critical_fact_review_form.csv` 中只填写自己的行；对每个匿名上下文分别判断事实可见性。合法标签：`supported_exact`、`supported_equivalent`、`partially_supported`、`unsupported`、`identity_ambiguous`、`contradictory`、`pending_human_review`。两人先独立提交，再由第三人只对分歧项核查原文和身份，记录裁定时间与引文。`blind_context_mapping_custodian_only.json` 只能由协调人保管，两份审核提交后才可解盲，不得给审核员。既有机器判断不能充当独立批准。Karel、q4、q1 的更新文档与来源句审计行见 `source_identity_audit.csv`。
