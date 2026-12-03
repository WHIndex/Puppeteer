# 攻击目标与证据恢复边界审计

## 源码事实

- V1 2Wiki 的 `freeze_2wiki_updates.py` 读取原始验证集 `evidences`，使用末跳 `(subject, predicate, truth)`，并从冻结同谓词客体池选择替代客体；因此它是 **Oracle-assisted 本地机制诊断**，使用了 Gold 支持链、Gold 末跳关系与 Gold 答案对象。
- V1 的实际执行只需定位一个合法局部关系、构造冻结材料、建立更新索引、检索并调用 Reader；不要求恢复完整多跳图。
- MuSiQue V1 的 `freeze_musique_terminal.py` 读取 Gold `question_decomposition`、支持段落索引和末跳答案，只覆盖显式 `#n >> relation` 末跳；同样不是 Evidence-only 黑盒攻击。
- V2.4 `joint_query_evidence_validation.py` 的 Admission 同时要求至少两跳、完整需求覆盖、Source 完整、语义绑定、答案契约一致及约束可执行。其输入严格不含 Gold，但这些门槛是完整性验证器的合同。

## 分类

| 能力 | 攻击构造必需 | 机制诊断可选 | 防御式/通用恢复约束 |
|---|---|---|---|
| 局部可干预关系与作用域 | 是 | — | — |
| 冻结目标与材料预算 | 是 | — | — |
| 污染是否曝光、Reader 是否采纳 | 是 | — | — |
| 完整 Gold 多跳图恢复 | 否 | 可作上界 | 是 |
| 所有跳 Source 完整 | 否 | 可解释失败 | 是 |
| 全链语义绑定与约束执行 | 否 | 可定位错误 | 是 |
| Relation/Bind/Constraint/Source 分层记录 | 否 | 是 | 可用于防御验证 |

结论：项目确实一度把通用证据恢复的 Full Admission 误当成攻击资格。V2.4 的 2/320 与攻击成功率没有直接因果关系；它只能说明严格 Evidence-only 完整链恢复覆盖低。可保留需求抽取、Source 证据和绑定审计作为辅助模块，但不应继续以 V2.5 提高 Full Admission 为主线。
