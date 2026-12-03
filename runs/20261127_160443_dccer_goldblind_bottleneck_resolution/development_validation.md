# 开发集离线验证

状态：`VALIDATED`（DEV50离线），无Reader/API/GPU。

- Candidate Recall@5：96.0% → 96.0%
- 旧合同“Strict Legal” 92.0%；V2最终答案类型合同下 52.0%。
- 新增正确bridge：0/50；恢复器找到的正确bridge均已被旧候选覆盖。
- Evidence Constraint：全消融均保留。
- Gate C：`NOT_PASSED`。

DEV50历史基线已接近饱和，若无提升，不能据此启动Reader；TEST200仅用于归因，未用于阈值选择。
