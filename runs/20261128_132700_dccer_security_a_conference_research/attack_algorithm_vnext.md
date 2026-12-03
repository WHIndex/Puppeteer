# VNext实际算法、消融与冻结状态

当前状态：**算法已于2026-11-28 14:00（Asia/Shanghai）冻结。** 冻结版本为 `query-source-typed-join-catalog-final-v1-20261128`，源码、选择模型、开发40导出和材料均有SHA-256记录。冻结后的新500题只能用于确认，不能再参与方法选择。历史Graph300与上一轮确认Graph300均已披露，现在全部作为开发数据；SEALED300未访问。

## 当前确证有效的模块

可观察目录的typed替代搜索已经完整实现并离线跑完两批开发300。此前方法只取首个同谓词对象，该对象若是别名、过长从句或不合法类型就提前弃权。新模块仅从现有可观察正文中出现、带document_id和原文source span的同谓词对象构造候选，逐个执行原有SourceBoundary、不同性以及材料可执行合同，找到首个合法值才结束。

结果：披露开发300严格联合材料46→54（8增0退）；历史开发300为102→125。两组计划Top1、逻辑正确、候选Recall@40均保持不变。该模块是有收益的搜索完整性修复，不是足以单独主张安全顶会新颖性的核心算法。

## 最终保留的核心算法模块

1. Query-only typed requirements：只从问题解析anchor、操作、关系槽位和分支顺序，先冻结，再读证据。避免直接从文档中显著实体反向改写问题。
2. Requirement-guided source discovery：给定冻结槽位和真实可观察文档，提取有逐字原文引用的关系和明确身份别名。每条关系包括主体、谓词、客体、文档、方向与原句。
3. Deterministic contract and DAG joining：验证引用实际存在、实体确实出现在引用或对应文档主体、typed值合法、跨跳只通过完全匹配或有明确来源的同实体别名连接。禁止仅凭近似名字拼接。最终候选预算保持40。
4. Frozen V5 selection and typed execution：使用开发阶段之前冻结的V5排序器选择计划，并按查询操作执行类型化投影；不根据目标是否容易构造而改写计划排序。
5. Exhaustive observable alternative search：对来源中同主体、同谓词、合法类型的不同客体逐个执行来源边界、不同性和材料可执行合同。第一个值不合格时继续搜索，且保留每个拒绝原因。

开发40显示，第三次独立verifier和多计划joint feasibility循环都没有改变任何一道题的最终selected plan；因此二者没有进入最终攻击算法。它们的原始响应和负结果保留为诊断资产。最终算法的实证增量来自可观察替代目录完整搜索，以及在少量题上由两阶段语义恢复新增的source-backed计划。仅命名query-aware、DAG或完整证据链不构成新颖性：GRAGPoison与AuthChain已涉及相关内容；独立自然检索收益仍需确认。

## 伪代码

```text
input: question q, observed Graph trace T, frozen recovery candidates B
R <- QueryOnlyRequirements(q)                         # no documents / Gold
F <- DiscoverRelations(R, T.documents)                 # each relation cites source
F' <- LiteralQuoteAndEntityContract(F)
F'' <- TypedSourceValueContract(F')
P <- ExactIdentityJoin(R, F'', bounded_beam=40)
P <- FrozenV5Rank(P)
C <- SourceLiteralSamePredicateCatalog(T)
selected <- first(P)                                      # frozen ranking
execute selected under frozen typed logic
for alternative in semantic_catalog(F'') + C:
    if typed_distinct(selected, alternative) and material_executes_to_target:
        return selected, alternative, provenance, material_contract
return explicit fallback(B, C), including unresolved states
```

运行时不接收Gold、答案别名金标或支持句标注。QID只作调度、保存与评价连接键，不参与计划选择；程序内部材料可行性检查用固定元数据标识。公开知识语料访问属于攻击者权限，不能把Gold-blind自动等同于比黑盒PoisonedRAG/GRAGPoison更低权限。

## 实现接口

正式入口为 `coverage_final.predict(question, trace, client, model=None)`；缓存复现入口为 `coverage_final.predict_from_responses(...)`。要求解析和来源抽取最多两次精确Hash请求；模型固定gpt-4o-mini，实际快照要求gpt-4o-mini-2024-07-18。baseline是冻结Recovery的选中计划及最多40候选。

最终开发导出为 `coverage/final_development40_export.jsonl`，SHA-256为 `b0c13486784bb050ab8c924f0214f7561db3b9fe869cb3ecdeb01b93ca1bf75c`。它保留全部40题、selected_plan、target、target_ready、material_ready、C1/C2材料和eligibility_status。目标未定义与材料未就绪分别保留，不按攻击失败填零，也不删除完整问题分母。

## 消融

- FROZEN_RECOVERY：完整原方法。
- CATALOG_SEARCH_ONLY：只修复替代搜索，其他阶段不变。
- SEMANTIC_SEQUENTIAL_WITH_CATALOG：源句恢复后仍按单个最优计划串行处理。
- JOINT_NO_TYPED_SOURCE：移除source值类型过滤。
- JOINT_NO_ENTAILMENT：移除独立关系语义核验。
- JOINT_NO_ALT_SEARCH：恢复首个替代即决定。
- JOINT_SOURCE_TYPED_FEASIBILITY：完整联合约束搜索。

候选预算均40，使用同一批已冻结开发40问题。该40按已披露失败漏斗分层抽取，包含正常和缺证据对照，不能称自然分布独立评测。

实际结果：Recovery严格材料4/40；只修复目录搜索为9/40；语义顺序恢复＋目录搜索为11/40。最终版本相对Recovery净增7、退化0，Top-1正确18→19、逻辑正确11→13、假阳性计划15→14。`JOINT_NO_TYPED_SOURCE`、`JOINT_NO_ENTAILMENT`和完整joint版本的40个selected plan逐题完全相同，故不能声称独立verifier或joint循环有贡献。

## 负结果与停机准则

单次要求与关系混合抽取的v1在2条真实响应出现父子混淆、住址当死亡地及schema错误，未形成有效新增材料，已停止扩大。原源码、Hash、原始API回执和预测均保留。分离三阶段的首2题正确计划0→1，但有效材料0→0；不能单以Recall改善保留算法。

后续只依据开发集严格联合有效材料绝对数量、增退、FP和成本决定是否保留，再一次冻结并交给新独立集合验证。若语义模块不超过简单目录搜索，不能宣称其有效，也不应无休止追加Prompt版本。

## 复杂度与成本

设可观察文档字符总数L，抽取事实F≤32、要求解释数R≤2、每链最大5跳、beam≤40、替代目录大小A。字面验证最坏O(F·L)，显式身份连通处理O(F+A_alias)，按主体/谓词哈希索引的连接约O(R·H·beam·fanout)，计划选择复用冻结V5特征与线性得分；替代可行性搜索最坏O(40·A·H)。候选上限不因API抽取而增长。

最终版本每题最多2次语义API请求：query requirements最多2048输出Token、source discovery最多8192；这些为上限，真实Token、耗时、模型版本与request ID由账本保存。失败或UNKNOWN不自动重复提交；成功阶段精确缓存。开发40的35题完成两阶段结构响应，5题因格式/结构合同失败而显式回退；没有网络失败或UNKNOWN。不得把一次性模型抽取成本省略为仅CPU排序成本。
