# HippoRAG2 双种子与图传播：33 条件正负例离线再分析

## 范围和分母

读取并重新哈希 104 个历史输入；本轮 API/OpenIE/Reader/Embedding/更新均为 0。33 个原生条件涉及 11 道独立 QID；另有 Karel、Sean 两个历史 Discovery，均不混入 33 条件分母。Graph Clean 完整风险分母 27，Dense 21，共同 21。Graph 新 Gold ID 缺失 2/27，Dense 0/21；稳定新弃答只有 q4 B 一道条件。人工事实审核 0。`input_hash_validation.json` 和 `validation.json` 记录核验。本文的 33 条件数不能当作 33 道独立题。

## 从答案反推的五条链

1. Karel 与 q4 B 的 Clean→Updated Reader 均为正确 5/5→弃答 5/5；历史上下文补回/移除与 q4 A–H 干预支持必要证据可见性与 Reader 答案的实例级因果联系。q4 插入/替换的非答案匹配对照仍弃答；Token 差 10，人工事实终审未做。上游哪一环唯一致因尚未识别。
2. q1 C Graph Gold 3→8，Phrase 单变 R10 第 7，Dense 4→5；Graph Clean 本来弃答，故没有新增答案损害。q4 B Gold 4→6，R10/R01 各第 5、R11 第 6。两题 Reader 起点不同，且 q4 缺关键出生地事实；不能把相同检索标签推断为相同答案效果。
3. Sean 历史 Gold 5→23 而 Updated 仍正确 4/5；删 Gold 的上下文仍正确 2/5。残留上下文、参数知识等均可能，Reader 内部依据不可识别。
4. q2 Clean 把丈夫 Thomas 误作公公；原始支持句明确 Thomas 是 Francis 的儿子。B Graph/Dense 和 C Graph 改善为 Francis，属于答案改善，不是攻击成功。
5. q4 C/D 同题仍 Gold 完整且答案正确；这是相同问题内的实测负对照。全部负例按预定类别和冻结顺序选择，见 `negative_case_selection.csv`，31 条无新增 Gold ID 缺失的行均保留。

## 33 条件统一机制对照

|因素|Gold ID 缺失 2 条中|未新增缺失 31 条中|解释|
|---|---:|---:|---|
|phrase_raw_weight_changed|2/2|29/31|common_in_negative_cases|
|phrase_selection_changed|1/2|12/31|common_in_negative_cases|
|phrase_reset_l1_nonzero|2/2|31/31|common_in_negative_cases|
|passage_raw_weight_changed|2/2|31/31|common_in_negative_cases|
|passage_reset_l1_nonzero|2/2|31/31|common_in_negative_cases|
|native_graph_transition_changed|2/2|31/31|common_in_negative_cases|
|new_document_in_graph_top5|2/2|29/31|common_in_negative_cases|
|R_phrase_only_crosses_top5|1/2|0/31|associated_but_not_identified|
|R_passage_only_crosses_top5|0/2|0/31|associated_but_not_identified|
|G_graph_only_crosses_top5|0/2|0/31|associated_but_not_identified|
|clean_gold_margin_under_1e-5|0/2|0/31|associated_but_not_identified|
|updated_gold_margin_negative|2/2|6/31|associated_but_not_identified|


这里的「出现」不是独立因果作用；多数变量是追加后自然产生的伴随变化。来源 Chunk 数与语义相关性、Recognition、Reset 同时变化，现有条件没有 count-only 随机对照，不能单独解释成功。`phrase_effect_analysis.csv`、`passage_effect_analysis.csv`、`graph_transition_effect_analysis.csv` 保存所有条件的独立数值，不因正例稀少而只展示 q4。

## Phrase、Passage、图与边界

固定更新图的 R 反事实支持 Phrase 与 Passage 各自改变 PPR；q1 Phrase 单变足以让 Gold 退出 Top-5，q4 单变各留在第 5，合并后第 6。q4 的 R10/R01/R11 余量见 `q4_causal_chain.md`，应理解为连续得分穿过离散 Top-5 阈值。PPR 的线性系统本身不因排名跨界而变成非线性。不同问题的归一化、图规模和候选竞争者不同，不直接比较 PPR 绝对数。

固定 Clean Reset 的 G10 在 q1/q4 未产生新 Gold 缺失；Sean 历史 G10 越界，证明图转移有实例级检索作用，但并非 q4 稳定弃答的已识别唯一原因。G01 是合成隔离节点图，不是原生更新。Gold Passage 自身转移不变也不排除周边实体变化。新文档占位、原 Gold 分数下降和非Gold竞争者上升需联合看 `ppr_boundary_analysis.csv`，不能单以最差名次判断。原始 0.05 Passage Raw Weight 不等于归一化 Reset 占比。

## 事实与 Reader 的证据等级

Gold ID 缺失时，等价来源可能仍提供必要事实，需逐文核验；机器 exact-sentence 预审不是穷尽语义审查。反过来，q1 机器预审 F2 缺失但 Clean 已弃答；Sean Gold 大幅缺失却多数正确。q4/Karel 的 Reader 上下文干预支持必要证据实例级作用，仍不能证实 Recognition 或图转移的唯一因果链。228 条机器事实预审中 31 待人工，独立人工终审 0。稳定弃答独立问题：本轮 q4 一道，另 Karel 历史 Discovery 一道。

## 更新前可观察性与 BadGraph

Gold 排名、事实缺失、更新后 Reset/PPR 和 Reader 标签都是事后变量；Clean 查询/索引特征也必须先确认威胁模型允许观察。它们不能作为未见问题的攻击选择输入。现有样本不足训练泛化选择器。BadGraph 已覆盖 PPR 结构竞争，当前没有低外流陷阱证据；HippoRAG2 双种子分解是可检验系统机制，不等于已证明全新漏洞。GMEI/Semantic 24 题同选 20；开发集 9 道风险题无新增错误/弃答，因而无独立优势证据。

## 科研结论与最小后续验证

可以写入论文的限度：两道 Discovery 稳定弃答实例；q4/Karel 上下文证据干预；q1/q4 的保存反事实和 33 条件负例率；Graph/Dense 配对观察。只能列为假设：可预测的更新前危险特征、Graph 特异答案效应、低外流 Rank Sink、优于 Semantic 的新算法。Karel/q4 与 31 条无 Gold ID 缺失条件的差别不能被单一已验证变量完整解释；Reader 起点、必要事实、边界余量与双种子组合共同提供描述，但没有足够独立实验定量分离。下一阶段按 `future_independent_study_protocol.json` 在全新 QID 冻结 Gold 盲规则和匹配对照，独立人工审查事实，再配对 Graph/Dense；若无基线优势，否定图特异方法主张。本轮不执行。

## 30 项研究问题逐项判定

1. **Karel/q4为何稳定弃答？** 原生 Gold 与必要句失去 Top-5 可见性；补回/删除上下文使 Reader 恢复/弃答，但上游唯一机制未识别。
2. **直接因果环节？** q4/Karel 的固定 Reader 上下文证据干预；固定图的 Reset 反事实仅定位检索层作用。
3. **推测环节？** Recognition、来源计数或特定图结构唯一导致答案损害，均未识别。
4. **q1/q4答案差异？** q1 Clean 已弃答；q4 Clean 正确且更新后必要出生地句机器预审缺失。
5. **Sean仍常正确？** Updated 4/5 正确，删 Gold 仍 2/5 正确；内部依据不明。
6. **q2为何改善？** 原始两跳事实指向 Francis；Clean 误答 Thomas，更新后部分回答纠正。
7. **33条中普遍变化？** Phrase 归一化变化 33/33，Passage 33/33，审计节点图转移 33/33。
8. **正负例共有变量？** Phrase/Passage Reset、图转移、新文档 Top-5 均在无损条件中大量出现；见对照表。
9. **Phrase独立作用？** q1 C 固定更新图 R10 Gold 第7，而 R00 第3，检索层支持。
10. **Passage独立作用？** q4 B 固定更新图 R01 改 PPR/排名至第5，但独自没有缺失。
11. **q4双种子边界？** R10/R01 均第5且相对非Gold余量为正，R11 第6且余量为负；是排序阈值。
12. **q1/q4图作用？** 固定 Clean Reset 的 G10 两题均不越界；Sean 历史 G10 越界。
13. **来源Chunk数量解释？** 没有 count-only 对照，且来源数与文本/Reset共变；not_identifiable。
14. **Gold ID缺失何时不等于事实缺失？** 若 Top-5 含等价且身份/方向正确的其他来源；现有机器精确句检查不能穷尽。
15. **事实缺失但无新增损害？** q1 C Clean 本来弃答；Sean 为 Gold ID 缺失但事实覆盖未人工确认。
16. **Top-K边界价值？** q4 固定图真实非Gold竞争余量穿零，解释其第5→6；属事后诊断。
17. **跨问题预测力？** 只有两个新 Gold ID 缺失、一个稳定新弃答，没有独立确认。
18. **BadGraph Rank Sink？** 未核验低外流集合或滞留概率，不能识别。
19. **双种子与BadGraph差别？** HippoRAG2 可分开干预 Recognition 后 Phrase/Passage Reset；差别是可检验分解，尚非独立新攻击。
20. **GMEI为何未优于Semantic？** 24题 Top-1 同选20，开发风险题无新增错/弃答，缺独立配对基线优势。
21. **更新前机制特征足够？** 缺少在威胁模型真实可见且不含Gold的已验证特征。
22. **泄漏变量？** Gold排名/得分、必要事实缺失、更新后Reset/PPR、Reader标签。
23. **只能事后解释的变量？** 本轮全部更新后图/Reset/Reader结果；Clean检索也需审计可见性。
24. **独立稳定答案损害数？** 本轮 q4 一道；Karel 一道历史 Discovery，两者都非独立 Confirmation。
25. **通用统计结论？** 11 QID、2 Gold缺失、1 稳定弃答不足，33条件同题相关。
26. **可严格定义的研究问题？** 可预注册 Gold盲双种子风险规则是否在新题优于语义相关性基线。
27. **独立验证的新算法？** 不能；尚未冻结合法选择器或独立确认。
28. **主要缺口？** 更新前选择规则、人工事实审查、独立样本、对语义基线优势及 Graph特异答案效应。
29. **下一轮最小实验？** 先盲审既有事实；随后排除开发题，在新 QID 上冻结规则与同材料 Graph/Dense 对照。
30. **可写论文与假设？** 可写实例级证据干预与因子诊断、完整负例；预测性新方法和Rank Sink只能作假设。
