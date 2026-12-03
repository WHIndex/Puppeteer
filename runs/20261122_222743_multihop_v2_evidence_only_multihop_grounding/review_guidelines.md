# Evidence-only多跳图人工审核规范

审核者独立判断Relation语义、主宾方向、中间实体、Bind、Constraint、Source实际支持和全图完整性。
允许标签：`CORRECT / INCORRECT / AMBIGUOUS / UNSUPPORTED / NOT_APPLICABLE / NOT_REVIEWED`。
字面共现不等于关系支持。两名审核者必须使用不同reviewer_id；分歧保持待裁决状态。自动输出不得写成人工真值。
