# ORACLE_ASSISTED 与 EVIDENCE_ONLY 权限合同

## ORACLE_ASSISTED

允许读取数据集Gold答案、分解步骤答案、Gold supporting facts、Gold支持文档标记及冻结OpenIE，用于离线结构审计和来源核验。输出必须标记`ORACLE_ASSISTED`，不得宣称可部署黑盒能力。

## EVIDENCE_ONLY

只允许问题文本和部署时规定可见的普通语料；不得读取Gold答案、Gold支持索引、最终评价结果或攻击成败。可恢复引用变量和语言模板，但不能把Gold实体填入Bind，也不能用Gold标记选择Source。

本轮MuSiQue V2结构模板本身不依赖Gold答案；`resolved_entity`与`BOUND_LITERAL`来源状态只在Oracle输出出现。Evidence-only来源覆盖本轮标为`NOT_RUN/UNAVAILABLE_EVIDENCE_ONLY`，不能用Oracle数替代。
