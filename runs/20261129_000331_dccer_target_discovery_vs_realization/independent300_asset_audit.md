# DCCER 独立300前置资产与重叠审计

## 结论

- 审计了 15 个不同阶段的2Wiki队列清单；全过程只提取QID、anchor-group ID与Manifest元数据/Hash。
- 已暴露/已用于开发、确认或历史泛化的并集为 **3593 QID / 2993 anchor groups**。
- 保留的 `SEALED300` 为 **300 QID / 300 anchor groups**；与全部已暴露集合的QID重叠 **0**，anchor-group重叠 **0**。
- 因此，若上述两项重叠均为0，现存 `SEALED300` 是当前最可辩护的未见主确认集；但本轮不得打开其问题、上下文、Gold或结果，必须先冻结方法与评价协议。
- 历史 `generalization/2wiki` 300题虽然在当时按question-only规则冻结，但已经产生过预测/评价，且其总体行为先于当前Hybrid方法选择被观察，因此只能称‘以前暴露的泛化队列’，不能再作为当前方法的独立主结果。

## 清单角色

| 清单 | 数量 | 角色 | 当前可称未见 |
|---|---:|---|---|
| `typed_dev200` | 200 | DEVELOPMENT_EXPOSED | 否 |
| `natural_dev400a` | 400 | DEVELOPMENT_EXPOSED | 否 |
| `natural_confirm400b` | 400 | CONFIRMATION_EXPOSED | 否 |
| `paperready_dev200` | 200 | DEVELOPMENT_EXPOSED | 否 |
| `historical_baseline300` | 300 | HISTORICAL_BASELINE_EXPOSED | 否 |
| `dependency_v3_fresh_dev300` | 300 | DEVELOPMENT_EXPOSED | 否 |
| `recovery_v4_confirm300_a` | 300 | CONFIRMATION_EXPOSED | 否 |
| `recovery_v4_confirm300_b` | 300 | CONFIRMATION_EXPOSED | 否 |
| `structural_v5_confirm300` | 300 | CONFIRMATION_EXPOSED | 否 |
| `v5_fresh_confirm300` | 300 | CONFIRMATION_EXPOSED | 否 |
| `v5_source_confirm300` | 300 | CONFIRMATION_EXPOSED | 否 |
| `v5_reader_dev100` | 100 | DEVELOPMENT_EXPOSED | 否 |
| `generalization_2wiki300` | 300 | PREVIOUSLY_EXPOSED_GENERALIZATION | 否 |
| `hybrid_dev100` | 100 | CURRENT_METHOD_DEVELOPMENT | 否 |
| `sealed300_reserved` | 300 | RESERVED_SEALED_PRIMARY | 保留，尚未打开 |

## 推荐的事前总体与排除规则

1. 首选总体：现有 `SEALED300`，不重新抽样。它来自同一2Wiki源Hash、以QID/anchor组件排除开发集后确定性冻结，且本次审计验证与之后所有已暴露队列仍无QID/组件重叠。
2. 若因协议原因不能使用 `SEALED300`：从相同2Wiki问题源中做全验证池、question-only、固定seed的确定性抽样；必须排除 `independent300_exclusion_manifest.json` 中 `fresh_resample_exclusion_union` 的全部QID与anchor groups。
3. 不允许从旧独立500的2Wiki300、V4/V5 confirmation300、NATURAL_CONFIRM400B或历史Baseline300中再次抽题作为新独立证据。
4. 不能按计划成功、目标可生成、检索命中、Reader结果或Gold性质筛选；这些只能在冻结后作为结果报告。

## 安全冻结顺序

1. 冻结算法代码、特征、阈值、弃权规则及配置Hash。
2. 冻结目标发现/材料实现合同、证据预算、Graph/Dense检索与 `gpt-4o-mini` Reader协议Hash。
3. 冻结语义评价器、别名规则、结果分母与缺失处理规则Hash。
4. 固化本审计输出及排除并集Hash，验证QID与anchor-group重叠均为0。
5. 才允许打开确认集的问题文本/可观察Clean证据并运行Gold-blind预测；仍不得读取Gold。
6. 冻结预测、候选目标与材料Manifest Hash。
7. 最后才允许进行Gold事后合法性审核、检索、Reader和语义评价。

## 防泄漏边界

本审计未读取候选新300的Gold答案、supporting facts、Reader回答、攻击目标或成功结果，也未生成任何预测，未调用API/GPU。`SEALED300`只读取了QID、anchor_group_id、状态和Manifest Hash。
