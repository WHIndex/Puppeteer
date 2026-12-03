# 双人独立语义审核规范

审核者A/B不得查看对方标签。逐跳判断Relation语义、方向、中间实体身份、跨跳Bind、Constraint和Source是否真正支持关系；实体共现不等于关系支持。允许标签：`CORRECT / INCORRECT / AMBIGUOUS / UNSUPPORTED / NOT_APPLICABLE / NOT_REVIEWED`。完成后由独立裁决文件记录分歧，不覆盖原始A/B行。Gold字段仅供审核评价，严禁回传Evidence-only执行器。
