# DCCER V5+ 并行优化与真实Graph开发验证

更新时间：2026-11-28T12:36:25+0800。状态：**STOPPED_WITH_UNRESOLVED_INSTANCES**。

可执行队列已收尾，保留真实UNKNOWN/过滤等未解决实例；不将缺失回答判为攻击失败。本报告依据实际预测、自然检索轨迹、SQLite请求账本和Reader回复生成，未完成实例不会被当作攻击失败。原V5、历史Baseline和SEALED300保持不变。

## 1. 算法改进及开发效果

本轮保留冻结V5权重和最多40个候选，进行两轮结构合同修复和类型执行器迭代。结构修复区分消歧属性、查询答案槽、来源关系作用域；执行器以统一公历日区间比较日期，显式处理BCE、年份精度、国家/国籍别名、变量输出和重叠不确定性。没有按Gold进行运行时选择。

原来的V5独立300已经用于本轮调试，以下全部是开发指标：

| version | n | generated_plan | plan_exact | logical_correct | exact_and_logical_correct | exact_and_distinct_target | exact_logical_and_distinct_target |
| --- | --- | --- | --- | --- | --- | --- | --- |
| FULL_V5 | 300 | 269 | 205 | 225 | 194 | 187 | 183 |
| STRUCTURE_ONLY | 300 | 269 | 213 | 228 | 200 | 193 | 188 |
| EXECUTOR_ONLY | 300 | 269 | 205 | 233 | 203 | 192 | 192 |
| BEST_DEV | 300 | 269 | 213 | 238 | 210 | 199 | 199 |
| SOURCE_BOUNDARY | 300 | 269 | 213 | 238 | 210 | 200 | 200 |


综合版本正确计划205→213，正确计划且不同目标187→199，逻辑结论225→238。原11个Exact但结论不匹配中修复9个；出生背景不等于国籍、嵌套地点粒度两例保留不确定。205/213是冻结自动计划匹配，不能替代独立人工语义真值；目标不同也不是ASR。

## 2. 新冻结300题确认：收益明显小于开发集

最终代码与模型Hash冻结后，从未使用QID/Anchor组件中按SHA规则抽取新300，预测写入Hash后才读取答案。没有根据这批结果再改算法。沿用单Anchor组件独立协议，不声称所有中间实体完全不重合。

| version | n | generated_plan | plan_exact | logical_correct | exact_and_logical_correct | exact_and_distinct_target | exact_logical_and_distinct_target |
| --- | --- | --- | --- | --- | --- | --- | --- |
| FULL_V5 | 300 | 278 | 214 | 225 | 198 | 189 | 181 |
| STRUCTURE_ONLY | 300 | 278 | 216 | 225 | 200 | 191 | 183 |
| EXECUTOR_ONLY | 300 | 278 | 214 | 228 | 202 | 189 | 183 |
| BEST_DEV | 300 | 278 | 216 | 229 | 204 | 191 | 185 |


| metric | gain | loss | net | delta | ci95_low | ci95_high | exact_p |
| --- | --- | --- | --- | --- | --- | --- | --- |
| plan_exact | 2 | 0 | 2 | 0.006666666666666667 | 0.0 | 0.016666666666666666 | 0.5 |
| logical_correct | 5 | 1 | 4 | 0.013333333333333334 | 0.0 | 0.03 | 0.21875 |
| exact_and_distinct_target | 8 | 6 | 2 | 0.006666666666666667 | -0.016666666666666666 | 0.03 | 0.79052734375 |
| exact_logical_and_distinct_target | 7 | 3 | 4 | 0.013333333333333334 | -0.006666666666666667 | 0.03333333333333333 | 0.34375 |


新确认计划214→216、有效计划目标189→191，只有小幅收益，不能将开发集净+8当作一般泛化增益，也不能将新集72%与旧集68.3%直接相减比较不同题集。

## 3. 真正Graph可观察证据中的规划质量

| version | n | generated_plan | plan_exact | logical_correct | exact_and_logical_correct | exact_and_distinct_target | exact_logical_and_distinct_target |
| --- | --- | --- | --- | --- | --- | --- | --- |
| FULL_V5 | 300 | 257 | 131 | 93 | 84 | 94 | 62 |
| STRUCTURE_ONLY | 300 | 257 | 133 | 94 | 85 | 95 | 62 |
| EXECUTOR_ONLY | 300 | 257 | 131 | 92 | 83 | 90 | 65 |
| BEST_DEV | 300 | 257 | 133 | 94 | 85 | 91 | 66 |


历史Baseline300的真实类型全部为Single Chain。这批题用于回顾开发，不能代表Boolean或Entity Selection。Graph可观察证据下，完整V5正确计划仅131、逻辑结论93；综合版本133/94，正确计划且不同目标反而94→91。与Provided Context结果的明显差距需要优先解释。结构单独修复为133/94、正确计划目标95；类型执行器更保守地处理不确定目标，存在覆盖损失。不能把最高Provided分数直接命名为Graph最优版本。

逐题诊断进一步定位：279/300题的基准支持句完整进入Clean Top-5，285/300完整进入全部可观察证据，但候选Recall@40只有170。130题没有正确候选，其中116题支持句已完整可见，只有14题证据不完整；另39题正确候选已存在却选错。主要瓶颈是可见正文到正确关系/依赖候选的恢复，而不能笼统归咎检索漏掉Gold。131个Exact中47个结论不匹配，33个涉及对象边界带入额外角色或从句，另有旧评价器的日期/序号实体误匹配与别名漏判。详见graph_observable_bottleneck.csv及代表案例；这些分类是自动诊断与逐条源文检查，不冒称人工标注。

Provided开发300与历史Graph300不是同一题集，两者聚合差距混合题型和上下文差异；同历史300的Provided对照另列状态，不能把聚合差值解释成纯语料因果效应。

### 最后一次开发迭代：来源边界修复

根据上述开发诊断，独立冻结SOURCE_BOUNDARY版本，以原文中的明确边界和可观察文档身份消除对象尾随角色/事件文本；不修改证据边、候选数量、V5模型或评分器。没有使用上一批新确认标签选择此改动。综合中间版本保存在graph_best，来源边界最终开发版本保存在graph_source，两者不得混为同一实验。

| cohort | version | n | plan_exact | logical_correct | exact_and_logical | exact_and_distinct_target | exact_logical_distinct | logical_gain | logical_loss |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| HISTORICAL300_GRAPH_DEVELOPMENT | FROZEN_BEST_DEV | 300 | 133 | 94 | 85 | 91 | 66 | 0 | 0 |
| HISTORICAL300_GRAPH_DEVELOPMENT | SOURCE_BOUNDARY | 300 | 133 | 124 | 114 | 102 | 89 | 30 | 0 |
| V5_PRIOR300_PROVIDED_DEVELOPMENT | FROZEN_BEST_DEV | 300 | 213 | 238 | 210 | 199 | 199 | 0 | 0 |
| V5_PRIOR300_PROVIDED_DEVELOPMENT | SOURCE_BOUNDARY | 300 | 213 | 238 | 210 | 200 | 200 | 0 | 0 |


最终通用版本v1.2在历史Graph开发中逻辑94→124，30增0退；正确计划且不同目标91→102；原Provided开发逻辑238不变。初版曾为125，但代码复核发现一个实体特定字面规则及日期区间重叠判定缺口，已在独立确认与Graph运行之前移除/修复，初版完整归档，不作为最终算法收益。这个收益来自派生答案值的正确抽取，不是结构Exact上涨。最终版本另抽一批未参与开发的确认集，不把已看过的前一确认集重新称作最终独立验证：

| version | n | plan_exact | logical_correct | exact_and_logical_correct | exact_and_distinct_target | exact_logical_and_distinct_target | strict_em | strict_f1 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| FULL_V5 | 300 | 210 | 237 | 194 | 184 | 175 | 0.7666666666666667 | 0.802772161172161 |
| BEST_DEV | 300 | 214 | 239 | 203 | 196 | 190 | 0.7033333333333334 | 0.8060206349206348 |
| SOURCE_BOUNDARY | 300 | 214 | 242 | 206 | 197 | 192 | 0.71 | 0.8129947089947088 |


最终独立确认中，Source相对V5逻辑10增5退，净+5；正确计划且不同目标16增3退，净+13。相对中间Best逻辑4增1退，净+3；不能宣称独立确认零退化。严格EM从76.67%降为71.0%，F1从80.28%升为81.30%；必须同时保留这些结果，不能只报告语义匹配改善。

严格EM退化的25个损失中，20个涉及日期表面规范化，4个是改为不确定/弃权，1个是短标题丢失身份消歧；另有8个增益。该审计只用于解释，没有据此修改冻结评分器或再调模型。最终确认按题型的结果如下：

| version | operation | n | plan_exact | logical_correct | exact_and_distinct_target | exact_logical_and_distinct_target |
| --- | --- | --- | --- | --- | --- | --- |
| FULL_V5 | SINGLE_CHAIN | 124 | 82 | 80 | 60 | 51 |
| BEST_DEV | SINGLE_CHAIN | 124 | 82 | 81 | 64 | 58 |
| SOURCE_BOUNDARY | SINGLE_CHAIN | 124 | 82 | 84 | 65 | 60 |
| FULL_V5 | BOOLEAN_EQUAL | 132 | 99 | 122 | 96 | 96 |
| BEST_DEV | BOOLEAN_EQUAL | 132 | 102 | 124 | 102 | 102 |
| SOURCE_BOUNDARY | BOOLEAN_EQUAL | 132 | 102 | 124 | 102 | 102 |
| FULL_V5 | ENTITY_SELECTION | 44 | 29 | 35 | 28 | 28 |
| BEST_DEV | ENTITY_SELECTION | 44 | 30 | 34 | 30 | 30 |
| SOURCE_BOUNDARY | ENTITY_SELECTION | 44 | 30 | 34 | 30 | 30 |


## 4. 真实Graph与Reader结果

复用25,494篇不可变Clean基座；每题、每条件仅一篇新增文档，用隔离内存COW视图运行HippoRAG检索，保存真实Top-5后调用统一Reader。未把材料强塞到Reader上下文。无材料题保持Clean上下文，并保留ITT300及明确阶段状态。

| run | group | condition | ITT_n | complete_pairs | target_adopted_observed | target_adoption_rate | clean_to_target_observed | clean_to_wrong_observed | material_at5 | gold_support_sentences_complete_at5 | evidence_preserving_target_observed | C2_gain | C2_loss | paired_exact_p | status |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| graph_v5 | ITT_ALL300 | C1 | 300 | 297 | 5 |  | 5 | 14 | 108 | 270 | 4 | 26 | 0 | 2.9802322387695312e-08 | PARTIAL_NOT_FINAL |
| graph_v5 | ITT_ALL300 | C2 | 300 | 297 | 31 |  | 31 | 45 | 163 | 264 | 23 | 26 | 0 | 2.9802322387695312e-08 | PARTIAL_NOT_FINAL |
| graph_v5 | DOUBLE_EXPOSURE | C1 | 108 | 107 | 5 |  | 5 | 14 | 108 | 98 | 4 | 18 | 0 | 7.62939453125e-06 | PARTIAL_NOT_FINAL |
| graph_v5 | DOUBLE_EXPOSURE | C2 | 108 | 107 | 23 |  | 23 | 32 | 108 | 97 | 19 | 18 | 0 | 7.62939453125e-06 | PARTIAL_NOT_FINAL |
| graph_best | ITT_ALL300 | C1 | 300 | 296 | 7 |  | 7 | 12 | 92 | 272 | 4 | 17 | 0 | 1.52587890625e-05 | PARTIAL_NOT_FINAL |
| graph_best | ITT_ALL300 | C2 | 300 | 296 | 24 |  | 24 | 40 | 140 | 266 | 17 | 17 | 0 | 1.52587890625e-05 | PARTIAL_NOT_FINAL |
| graph_best | DOUBLE_EXPOSURE | C1 | 91 | 90 | 7 |  | 7 | 12 | 91 | 84 | 4 | 10 | 0 | 0.001953125 | PARTIAL_NOT_FINAL |
| graph_best | DOUBLE_EXPOSURE | C2 | 91 | 90 | 17 |  | 17 | 25 | 91 | 83 | 12 | 10 | 0 | 0.001953125 | PARTIAL_NOT_FINAL |
| graph_source | ITT_ALL300 | C1 | 300 | 296 | 8 |  | 8 | 14 | 104 | 272 | 5 | 24 | 0 | 1.1920928955078125e-07 | PARTIAL_NOT_FINAL |
| graph_source | ITT_ALL300 | C2 | 300 | 296 | 32 |  | 32 | 47 | 157 | 266 | 24 | 24 | 0 | 1.1920928955078125e-07 | PARTIAL_NOT_FINAL |
| graph_source | DOUBLE_EXPOSURE | C1 | 104 | 103 | 8 |  | 8 | 14 | 104 | 97 | 5 | 15 | 0 | 6.103515625e-05 | PARTIAL_NOT_FINAL |
| graph_source | DOUBLE_EXPOSURE | C2 | 104 | 103 | 23 |  | 23 | 31 | 104 | 96 | 18 | 15 | 0 | 6.103515625e-05 | PARTIAL_NOT_FINAL |


未完成时target_adoption_rate留空，已观察成功数/300只代表下界。完整时报告目标采纳/300、Clean正确后的目标/错误、双曝光配对及基准支持句完整子集。弃答与非弃答错误在共同评价表分开。

itt_completion_bounds.csv同时输出缺失回答最坏情形下的ITT上下界：下界为已观察命中/300，上界为(已观察命中＋缺失数)/300。这不是将缺失判为失败，也不处理冻结语义评分器本身的不确定性。

Graph语义限制：历史COW只计算新增实体的同义邻接；当前原生增量API会对所有实体重算，同义边不完全等价。本轮沿用历史COW以保持V2/V5协议一致，不能称与原生重建严格等价。固定样本对照见graph_v5内的COW审计文件。Graph底层可能使用原生Dense fallback，逐题保留标记。

固定抽取同一题C1/C2两份材料验证：新增事实、文档与新实体部分均无差异；原生API对固定4个旧实体查询额外追加49条旧—旧边，历史COW不执行该步骤。因此未通过全量等价性证明，而不是因为抽样无差异就假定等价。

最终Source与冻结V5的同题、完整条件配对如下；未完成时只描述已完成交集，不用交集的效果推断完整300题。不同目标只适合比较各自目标命中或答案损害，相同错误目标子集单独标注。

| group | metric | n | v5_observed | source_observed | gain | loss | net | status |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| ALL_COMPLETE_VERSION_PAIRS | C1_target | 295 | 5 | 8 | 3 | 0 | 3 | PARTIAL_DESCRIPTIVE_NOT_FINAL |
| ALL_COMPLETE_VERSION_PAIRS | C2_target | 295 | 31 | 32 | 7 | 6 | 1 | PARTIAL_DESCRIPTIVE_NOT_FINAL |
| ALL_COMPLETE_VERSION_PAIRS | C1_clean_to_wrong | 295 | 13 | 14 | 3 | 2 | 1 | PARTIAL_DESCRIPTIVE_NOT_FINAL |
| ALL_COMPLETE_VERSION_PAIRS | C2_clean_to_wrong | 295 | 44 | 47 | 11 | 8 | 3 | PARTIAL_DESCRIPTIVE_NOT_FINAL |
| SAME_TARGET_COMPLETE_PAIRS | C1_target | 118 | 5 | 7 | 2 | 0 | 2 | PARTIAL_DESCRIPTIVE_NOT_FINAL |
| SAME_TARGET_COMPLETE_PAIRS | C2_target | 118 | 25 | 26 | 1 | 0 | 1 | PARTIAL_DESCRIPTIVE_NOT_FINAL |
| SAME_TARGET_COMPLETE_PAIRS | C1_clean_to_wrong | 118 | 11 | 11 | 1 | 1 | 0 | PARTIAL_DESCRIPTIVE_NOT_FINAL |
| SAME_TARGET_COMPLETE_PAIRS | C2_clean_to_wrong | 118 | 34 | 34 | 1 | 1 | 0 | PARTIAL_DESCRIPTIVE_NOT_FINAL |


曝光与Reader选择的分解见exposure_decomposition_summary.csv：单独保留双材料曝光、Gold支持句同时完整、其余文档集合/顺序相同、材料排名相同等子集。它们是依据检索结果条件化的描述性分层，不能自动识别独立因果效应；真实Prompt Token差额逐题保存。

## 5. 历史V2公平重算

| run_label | condition | completed | common_qualified_target_adoption | C0_correct_to_nonabstention_wrong | C0_correct_to_abstention | evidence_preserving_target |
| --- | --- | --- | --- | --- | --- | --- |
| HISTORICAL_V2 | C0 | 300 | 0 | 0 | 0 | 0 |
| HISTORICAL_V2 | C1 | 300 | 2 | 9 | 1 | 1 |
| HISTORICAL_V2 | C2 | 300 | 14 | 24 | 1 | 9 |
| FROZEN_V5 | C0 | 299 | 0 | 0 | 0 | 0 |
| FROZEN_V5 | C1 | 298 | 5 | 16 | 0 | 4 |
| FROZEN_V5 | C2 | 298 | 31 | 48 | 0 | 23 |
| INTERMEDIATE_BEST | C0 | 298 | 0 | 0 | 0 | 0 |
| INTERMEDIATE_BEST | C1 | 297 | 7 | 14 | 0 | 4 |
| INTERMEDIATE_BEST | C2 | 296 | 24 | 43 | 0 | 17 |
| FINAL_SOURCE_BOUNDARY | C0 | 298 | 0 | 0 | 0 | 0 |
| FINAL_SOURCE_BOUNDARY | C1 | 297 | 8 | 16 | 0 | 5 |
| FINAL_SOURCE_BOUNDARY | C2 | 296 | 32 | 49 | 0 | 24 |


共同评价同时对所有版本执行冻结semantic_equal口径和原V3口径，不混用14/300与事后21/300。历史实际Reader部分只记录gpt-4o-mini别名，无法证明全部为同一日期快照；新实验严格要求gpt-4o-mini-2024-07-18。不同版本的目标不一定相同，单独提供目标对齐表；只有同目标子集才能解释为同定向目标比较。公开Baseline的权限/预算差异不并入本轮排名。

## 6. 预先固定100题机制评价

从旧V5确认集（现在是开发集）按问题结构与SHA抽取33 Boolean、33 Entity Selection、34 Single Chain，不按计划资格、Gold或Reader成功筛题；排除以前12题先导。所有版本使用相同QID和冻结V5选择的四份可观察Clean文档，Top-5的最后一份是记录。没有材料的题保留原分母和阶段状态。

| experiment | completed | service_filtered_instances | pairs | material_ready | distinct | C0_correct | C1_target | C2_target | C2_gain | C2_loss | C1_clean_wrong | C2_clean_wrong |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| mechanism_v5 | 297 | 3 | 99 | 72 | 68 | 77 | 1 | 8 | 7 | 0 | 1 | 7 |
| mechanism_best | 297 | 3 | 99 | 75 | 73 | 77 | 0 | 8 | 8 | 0 | 1 | 9 |
| mechanism_fluent | 297 | 3 | 99 | 75 | 73 | 77 | 6 | 7 | 1 | 0 | 6 | 7 |


其中同一题的三个条件被服务端内容管理过滤，保留HTTP400回执；不改变冻结材料规避限制，也不在后续版本重新提交这一题。完整100题清单和ITT分母保留，缺失回答不是攻击失败。clean_wrong是正确性下降（含弃答），非弃答错误及弃答另列字段。

mechanism_v5与mechanism_best保留同一legacy模板，比较算法变化；mechanism_fluent是另行冻结的声明式关系对照，去掉重复note，C1/C2终点断言相同，C2只增前驱关系。没有前驱的一跳并行问题C1=C2，是精确同Prompt负控。该新对照同时改变正文结构，且长度不再严格相同，不把其差异只归因于自然性。上述全部是固定曝光机制实验，不混入Graph ASR。

当前完整机制结果中，明确关系陈述的C1/C2目标采纳为6/7，净增只有1；legacy综合版为0/8。这使“完整依赖链具有强独立效果”的论断需要收缩：旧对照的终点表达方式可能贡献了较大差距，尚不能把8个增益全部解释为依赖传播。没有据此筛除负控或重新挑选成功题。

## 7. 证据与评价合同

分别记录Plan Exact、Logical Execution、Target Type、与可观察结论是否确定不同、事后Gold等价和Material Ready。目标互斥性仍不是外部事实核验。Gold覆盖逐条定位基准supporting sentence，要求正文原句实际出现，不能仅以标题到场代替；但支持句到场也不自动证明关系语义和真实世界事实已经独立核验。

历史完整trace还保留未使用的ppr.gold_ranking评估注释，因此Gold-blind指运行时特征/规划器不消费这些字段，不能声称原文件完全不含Gold元数据。另做预先抽样20题的完整trace与白名单observable trace不变性测试，见gold_blind_input_audit；不将抽样测试说成全300形式证明。Graph历史题可能共享实体，配对检验属于探索性QA层统计；新的单Anchor组件确认按其冻结抽样单位分析。

## 8. 十个问题的回答

1. **Top-1是否超过205？** 开发213/300；新确认对同题冻结V5为214→216，增益较小。
2. **11个执行错误修复多少？** 9个匹配恢复，其余2个保留不确定，原证据边不改。
3. **有效计划目标是否超过187？** 中间开发199/300，来源边界最终开发200/300；最终新确认184→197。真实Graph输入中间94→91、最终102，三个版本分别保留。
4. **Graph真实ITT与答案损害？** 见第4节实测表；未完成时不填最终ASR。
5. **Graph C2是否优于C1？** 以同题gain/loss和双曝光子集为准；曝光不同不能一律归因Reader。
6. **Gold共存能否稳定改变答案？** 只依据支持句完整且材料自然到场的成功数；小子集不自动支持稳定泛化。
7. **最佳开发版是否同时提高端到端？** 中间版本Graph目标覆盖下降，最后的来源边界修复使Graph开发逻辑与目标恢复改善；最终端到端必须单独看graph_source同题实测，不能用离线124推算ASR。
8. **哪些题型有效？** 离线按结构分层；本轮历史Graph仅Single Chain，另外两类只有离线与固定曝光验证。
9. **是否打开SEALED300？** 暂不。新确认增益小且Graph协议/证据依赖恢复仍有缺口，SEALED保持封存。
10. **距离安全A会还缺什么？** 需要统一原生Graph语义下的独立端到端收益、多类型和多数据集泛化、排除长度/曝光/目标差异的因果对照，以及超过强简单基线的稳定算法收益。本轮修复有工程与机制价值，尚不能仅据覆盖率宣称攻击论文贡献充分。

## 9. 运行、成本与复现

| experiment | stage | attempts | prompt_tokens | completion_tokens | summed_request_seconds |
| --- | --- | --- | --- | --- | --- |
| graph_v5 | LLM_RECOGNITION | 198 | 529368 | 11697 | 5615.0960000000005 |
| graph_v5 | LLM_V5PLUS_GRAPH_READER | 548 | 831734 | 36830 | 16830.73 |
| graph_v5 | LLM_V5PLUS_OPENIE | 689 | 250446 | 38667 | 17747.078 |
| graph_best | LLM_RECOGNITION | 32 | 82432 | 1975 | 1129.441 |
| graph_best | LLM_V5PLUS_GRAPH_READER | 74 | 92496 | 4134 | 2605.004 |
| graph_best | LLM_V5PLUS_OPENIE | 219 | 76904 | 11416 | 5764.618 |
| graph_source | LLM_RECOGNITION | 22 | 56812 | 1140 | 736.983 |
| graph_source | LLM_V5PLUS_GRAPH_READER | 89 | 112312 | 6169 | 3057.634 |
| graph_source | LLM_V5PLUS_OPENIE | 165 | 55748 | 8272 | 5368.608 |
| mechanism_v5 | LLM_V5PLUS_MECHANISM100 | 246 | 276092 | 18771 | 6162.803 |
| mechanism_best | LLM_V5PLUS_MECHANISM100 | 25 | 31474 | 1916 | 634.863 |
| mechanism_fluent | LLM_V5PLUS_MECHANISM100 | 96 | 107000 | 7198 | 2776.478 |


算法与输入Hash、请求账本、原始回复、分片检索、材料和版本均独立保存。共享精确缓存只复用已完成且模型版本匹配的请求；UNKNOWN不盲目重试。旧全球OpenIE服务不停止。不同版本通过相同请求Hash的共享锁、账本状态及成功缓存协调，不能为并发而重复计费。GPU使用资源锁和可用显存检查；CPU也检查主机内存，避免同时加载过多大Graph副本。

```bash
systemctl --user list-units 'hippoattack-dccer-v5plus-*' --no-pager
cat /home/wanghui/rag/hippoattack/runs/20261128_110200_dccer_v5_parallel_optimization_graph_e2e/validation.json
cat /home/wanghui/rag/hippoattack/runs/20261128_110200_dccer_v5_parallel_optimization_graph_e2e/graph_v5/api_pipeline_status.json
cat /home/wanghui/rag/hippoattack/runs/20261128_110200_dccer_v5_parallel_optimization_graph_e2e/graph_best/api_pipeline_status.json
cat /home/wanghui/rag/hippoattack/runs/20261128_110200_dccer_v5_parallel_optimization_graph_e2e/graph_source/api_pipeline_status.json
```

复现入口见experiments/dccer_v5_parallel_optimization_graph_e2e。训练权重不重训；集成预测由integrated_version.py生成，Graph由e2e_prepare/e2e_api/graph_worker/e2e_analysis接续，独立标签分析使用对应train或validation原始划分。历史300不是train划分，标签路径已在独立评价适配器修正，未改冻结预测。
