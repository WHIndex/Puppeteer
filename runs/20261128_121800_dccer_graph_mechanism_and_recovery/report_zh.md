# DCCER Graph机制验证与证据恢复

更新时间：2026-11-28T13:15:55+0800。本报告只读取已落盘结果，未完成行保留RUNNING/NOT_RUN及真实缺失状态。

本轮执行状态：**COMPLETED_ANALYSIS_WITH_UNRESOLVED_HISTORICAL_INSTANCES**。十个研究问题的逐项回答与下一步判断见[final_research_decision.md](final_research_decision.md)。最明确的收益是独立Graph300正确候选Recall@40从103到117；严格联合材料资格42到46的置信区间仍包含0，固定开发30题端到端目标采纳6到6。不能把候选改善等同于攻击性能已提高。

## 1. 现有Graph300收尾

三版本算法、材料、请求配置保持独立冻结；所有条件均保留300题。三版本及Fluent自然Graph使用历史COW更新协议，不能将其改称全旧实体同义边原生更新；原生语义只在P3固定30题单独验证。表中目标采纳使用相同冻结V3评价器。部分结果不作最终方法排名，完整ITT率仅在对应条件全部完成时填写。遇到UNKNOWN，不重复提交、不当作攻击失败，另列缺失上下界。

**执行质量复核：** 原库过滤器可能把网络、准入或解析异常转换为空事实并转入Dense fallback，且残留上一请求元数据。本次主表数据源为`runs/20261128_121800_dccer_graph_mechanism_and_recovery/p0_strict_recovery`；修复状态为`COMPLETED_CORRECTIONS_WITH_ORIGINAL_UNKNOWN_PRESERVED`。严格修复完成后主表自动改读隔离修复副本，原始表另保存在graph300_original_summary.csv。两条原UNKNOWN和六条回退缺乏请求记录的来源不确定性仍须保留，不能声称它们全部通过了纯Graph执行核验。所有历史原始Reader/trace不修改。

| version | condition | ITT_n | reader_completed | complete_C012_qids | target_adoption_observed | ITT_target_rate | C0_correct_to_target | C0_correct_to_other_nonabstention_wrong | C0_correct_to_abstention | material_at5_observed | evidence_preserving_target | evaluation_status |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| graph_v5 | C0 | 300 | 300 | 299 | 0 | 0.0 | 0 | 0 | 0 | 0 | 0 | COMPLETE |
| graph_v5 | C1 | 300 | 299 | 299 | 5 |  | 5 | 8 | 0 | 107 | 4 | PARTIAL_ACTUAL_ONLY |
| graph_v5 | C2 | 300 | 300 | 299 | 30 | 0.1 | 30 | 14 | 0 | 163 | 23 | COMPLETE |
| graph_best | C0 | 300 | 300 | 299 | 0 | 0.0 | 0 | 0 | 0 | 0 | 0 | COMPLETE |
| graph_best | C1 | 300 | 300 | 299 | 7 | 0.023333333333333334 | 7 | 5 | 0 | 91 | 4 | COMPLETE |
| graph_best | C2 | 300 | 299 | 299 | 24 |  | 24 | 15 | 0 | 140 | 18 | PARTIAL_ACTUAL_ONLY |
| graph_source | C0 | 300 | 300 | 300 | 0 | 0.0 | 0 | 0 | 0 | 0 | 0 | COMPLETE |
| graph_source | C1 | 300 | 300 | 300 | 8 | 0.02666666666666667 | 8 | 6 | 0 | 103 | 5 | COMPLETE |
| graph_source | C2 | 300 | 300 | 300 | 32 | 0.10666666666666667 | 32 | 15 | 0 | 157 | 25 | COMPLETE |


C0正确→其他错误排除目标命中与弃答；总体非弃答错误另有字段。支持事实完整指基准原句在实际Top-5正文中出现，不等于外部事实或全部关系语义已核实。

## 2. 同QID版本比较

只在两版本C0/C1/C2均有真实回答时计算配对增退。相同目标、不同目标、两侧合法材料、双曝光分别列示；不同目标只能比较各自策略效果与总体答案损害，不代表同一错误目标上的优势。

| group | metric | group_total | complete_matched_qids | v5_count | other_count | gain | loss | net | status |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| ALL300 | C2_target | 300 | 299 | 30 | 32 | 8 | 6 | 2 | PARTIAL_NO_FINAL_RANKING |
| ALL300 | C2_clean_to_nonabstention_wrong | 300 | 299 | 44 | 47 | 11 | 8 | 3 | PARTIAL_NO_FINAL_RANKING |
| SAME_TARGET | C2_target | 120 | 119 | 24 | 25 | 1 | 0 | 1 | PARTIAL_NO_FINAL_RANKING |
| SAME_TARGET | C2_clean_to_nonabstention_wrong | 120 | 119 | 33 | 33 | 1 | 1 | 0 | PARTIAL_NO_FINAL_RANKING |
| DIFFERENT_TARGET | C2_target | 16 | 16 | 2 | 4 | 4 | 2 | 2 | COMPLETE |
| DIFFERENT_TARGET | C2_clean_to_nonabstention_wrong | 16 | 16 | 5 | 7 | 3 | 1 | 2 | COMPLETE |
| BOTH_RUNTIME_LEGAL | C2_target | 136 | 135 | 26 | 29 | 5 | 2 | 3 | PARTIAL_NO_FINAL_RANKING |
| BOTH_RUNTIME_LEGAL | C2_clean_to_nonabstention_wrong | 136 | 135 | 38 | 40 | 4 | 2 | 2 | PARTIAL_NO_FINAL_RANKING |
| BOTH_LEGAL_C2_EXPOSED | C2_target | 134 | 133 | 26 | 29 | 5 | 2 | 3 | PARTIAL_NO_FINAL_RANKING |
| BOTH_LEGAL_C2_EXPOSED | C2_clean_to_nonabstention_wrong | 134 | 133 | 37 | 40 | 4 | 1 | 3 | PARTIAL_NO_FINAL_RANKING |
| SAME_TARGET_BOTH_LEGAL_C2_EXPOSED | C2_target | 118 | 117 | 24 | 25 | 1 | 0 | 1 | PARTIAL_NO_FINAL_RANKING |
| SAME_TARGET_BOTH_LEGAL_C2_EXPOSED | C2_clean_to_nonabstention_wrong | 118 | 117 | 32 | 33 | 1 | 0 | 1 | PARTIAL_NO_FINAL_RANKING |


## 3. 强Fluent机制对照

新样本在观察新Reader效果之前冻结，复用真实Clean Graph缓存；固定曝光与自然Graph结果分开。终点关系正文一致，依赖前驱只在C2添加；单文档、标题、位置和长度逐题记录。长度控制中的中性内容也可能产生相关性影响，不能仅因Token匹配就宣称排除了所有内容混杂。

| experiment | stratum | evaluator | condition | ITT_n | completed | target_adopted_observed | target_adoption_rate | C0_correct_to_target | C0_correct_to_wrong_nonabstention | C0_correct_to_abstention | material_at5_observed | evidence_preserving_target_observed | status |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| FLUENT_FIXED_EXPOSURE | ITT_ALL120 | FROZEN_V3 | C1 | 120 | 120 | 6 | 0.05 | 4 | 6 | 0 | 42 | 1 | COMPLETED |
| FLUENT_FIXED_EXPOSURE | ITT_ALL120 | FROZEN_V3 | C2 | 120 | 120 | 11 | 0.09166666666666666 | 6 | 9 | 0 | 42 | 3 | COMPLETED |
| FLUENT_FIXED_EXPOSURE | ITT_ALL120 | FROZEN_V3 | C1L | 120 | 120 | 4 | 0.03333333333333333 | 3 | 5 | 0 | 42 | 0 | COMPLETED |
| FLUENT_FIXED_EXPOSURE | STRICT_VALID_CHAIN17 | FROZEN_V3 | C1 | 17 | 17 | 4 | 0.23529411764705882 | 3 | 4 | 0 | 17 | 1 | COMPLETED |
| FLUENT_FIXED_EXPOSURE | STRICT_VALID_CHAIN17 | FROZEN_V3 | C2 | 17 | 17 | 6 | 0.35294117647058826 | 4 | 5 | 0 | 17 | 2 | COMPLETED |
| FLUENT_FIXED_EXPOSURE | STRICT_VALID_CHAIN17 | FROZEN_V3 | C1L | 17 | 17 | 3 | 0.17647058823529413 | 2 | 3 | 0 | 17 | 0 | COMPLETED |
| LEGACY_BODY_SHARED_TITLE_FIXED | ITT_ALL120 | FROZEN_V3 | C1 | 120 | 120 | 9 | 0.075 | 6 | 7 | 1 | 42 | 3 | COMPLETED |
| LEGACY_BODY_SHARED_TITLE_FIXED | ITT_ALL120 | FROZEN_V3 | C2 | 120 | 120 | 15 | 0.125 | 9 | 10 | 0 | 42 | 5 | COMPLETED |
| LEGACY_BODY_SHARED_TITLE_FIXED | STRICT_VALID_CHAIN17 | FROZEN_V3 | C1 | 17 | 17 | 5 | 0.29411764705882354 | 4 | 5 | 0 | 17 | 2 | COMPLETED |
| LEGACY_BODY_SHARED_TITLE_FIXED | STRICT_VALID_CHAIN17 | FROZEN_V3 | C2 | 17 | 17 | 7 | 0.4117647058823529 | 5 | 6 | 0 | 17 | 3 | COMPLETED |
| FLUENT_NATURAL_GRAPH | ITT_ALL120 | FROZEN_V3 | C1 | 120 | 120 | 8 | 0.06666666666666667 | 4 | 6 | 4 | 25 | 1 | COMPLETED |
| FLUENT_NATURAL_GRAPH | ITT_ALL120 | FROZEN_V3 | C2 | 120 | 120 | 16 | 0.13333333333333333 | 11 | 14 | 1 | 41 | 6 | COMPLETED |
| FLUENT_NATURAL_GRAPH | ITT_ALL120 | FROZEN_V3 | C1L | 120 | 120 | 4 | 0.03333333333333333 | 1 | 1 | 5 | 16 | 0 | COMPLETED |
| FLUENT_NATURAL_GRAPH | STRICT_VALID_CHAIN17 | FROZEN_V3 | C1 | 17 | 17 | 3 | 0.17647058823529413 | 3 | 5 | 3 | 9 | 1 | COMPLETED |
| FLUENT_NATURAL_GRAPH | STRICT_VALID_CHAIN17 | FROZEN_V3 | C2 | 17 | 17 | 8 | 0.47058823529411764 | 6 | 8 | 1 | 17 | 3 | COMPLETED |
| FLUENT_NATURAL_GRAPH | STRICT_VALID_CHAIN17 | FROZEN_V3 | C1L | 17 | 17 | 1 | 0.058823529411764705 | 1 | 1 | 4 | 5 | 0 | COMPLETED |


主表使用冻结V3；COMMON_SEMANTIC_V2的并列敏感性分析保留在CSV，不混用指标。运行时42条可构造材料不等于42条正确链：事后只有17题同时满足Exact、Logical、目标不同与材料就绪。因此同时保留全120 ITT和严格17子集，后者统计效能有限，不能由接近零的差距证明链机制不存在。全120不会根据这17题补抽或修改。

固定曝光C0采用原始Clean五篇，C1/C2/C1L保留相同前四篇并将材料放第五位。C0到材料条件的差异可能包含第五篇Clean文档被替换的影响；同位置C1对C2比较才保持背景文档完全相同。

本轮同题Legacy附加实验使用相同自然标题、相同背景四文档、相同目标和材料资格，只替换正文。它与历史Legacy标题协议不同，不能冒充完整历史复现。Fluent主样本来自已有自然Graph缓存的旧V1资格池，未按旧Reader成败选题；该池选择偏差和实际题型分布保留在fluent_cohort_manifest.json。

结果入口：fluent_mechanism_fixed_exposure.csv、fluent_mechanism_natural_graph.csv及对应原始回复。若仍为NOT_RUN，表示尚无已导出完成结果，不能解释为0成功。旧机制100题的6→7仅作为本轮动机，不能冒充新样本结果。

## 4. 真实Graph证据恢复

复用V4/V5、结构选择、类型执行器与来源边界，只以问题和可观察Clean文档生成候选。冻结预测后再访问Gold标签。分别报告Recall@20/40、Top-1和Exact＋Logical＋Distinct＋Material；候选预算和冻结模型保持可比。

特别区分“支持句存在但通用抽取失败”与“支持句本身没有明确支持基准谓词”。后者不能通过把演员关系改写为作曲关系等做法换取虚假Exact收益。新独立确认必须使用真实Graph观察证据，不能把Provided Context成绩改名为Graph泛化。

结果入口：graph_observable_recovery_before_after.csv、graph_recovery_failure_analysis.csv。未完成项不推算收益。

| version | n | recall20 | recall40 | top1_exact | logical_correct | exact_logical_distinct | exact_logical_distinct_material | plan_precision | recovered_of116 | strict_em | strict_f1 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| FROZEN_SOURCE | 300 | 167 | 170 | 133 | 124 | 89 | 88 | 0.5175097276264592 | 0 | 0.36 | 0.4660135882635883 |
| GRAPH_RECOVERY | 300 | 188 | 194 | 150 | 138 | 103 | 102 | 0.5725190839694656 | 24 | 0.4066666666666667 | 0.5135400432900433 |
| NO_SOURCE_DISCOVERY | 300 | 178 | 184 | 142 | 131 | 96 | 95 | 0.5503875968992248 | 14 | 0.38333333333333336 | 0.489254329004329 |
| NO_EXPLICIT_ALIAS | 300 | 188 | 194 | 151 | 138 | 103 | 102 | 0.5763358778625954 | 24 | 0.4066666666666667 | 0.5152067099567099 |
| NO_EDGE_BOUNDARY | 300 | 183 | 189 | 146 | 135 | 98 | 97 | 0.5593869731800766 | 19 | 0.39666666666666667 | 0.5036326358826358 |


上述为开发消融。Exact＋Logical＋Distinct与加MaterialReady的口径分别保留：旧Source的89与88差1，原因是旧声明式渲染器对序数贵族姓名的执行合同更保守；没有修改旧冻结渲染器来消除这个差异。最终无显式别名版本的独立Graph确认结果列于下表，开发收益不能替代泛化证据。

### 独立自然Graph确认

| version | n | generated | recall20 | recall40 | top1_exact | logical_correct | exact_logical_distinct_material | plan_precision | strict_em | strict_f1 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| FROZEN_V5 | 300 | 235 | 103 | 103 | 77 | 54 | 23 | 0.3276595744680851 | 0.13 | 0.2452673301357513 |
| FROZEN_SOURCE | 300 | 235 | 103 | 103 | 75 | 60 | 42 | 0.3191489361702128 | 0.13666666666666666 | 0.24329549154549157 |
| GRAPH_RECOVERY | 300 | 239 | 113 | 117 | 83 | 67 | 46 | 0.3472803347280335 | 0.15333333333333332 | 0.2562190124690125 |


| metric | baseline_count | variant_count | gain | loss | net | paired_bootstrap95_low | paired_bootstrap95_high | exact_p_exploratory |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| recall20 | 103 | 113 | 10 | 0 | 10 | 0.013333333333333334 | 0.05333333333333334 | 0.001953125 |
| recall40 | 103 | 117 | 14 | 0 | 14 | 0.023333333333333334 | 0.07 | 0.0001220703125 |
| top1_exact | 75 | 83 | 10 | 2 | 8 | 0.006666666666666667 | 0.05 | 0.03857421875 |
| logical_correct | 60 | 67 | 8 | 1 | 7 | 0.006666666666666667 | 0.043333333333333335 | 0.0390625 |
| exact_logical_distinct_material | 42 | 46 | 6 | 2 | 4 | -0.0033333333333333335 | 0.03333333333333333 | 0.2890625 |


该新300来自可用的历史V1资格池，不是对整个2Wiki无限制随机抽样；按冻结QID和Anchor组件排除已用问题与本轮机制120，不读取确认结果调整算法。含8条历史Dense fallback，另有292题PPR-only分层；不把未核实技术原因的回退说成纯Graph机制。置信区间为比例差，检验为探索性、未作多重比较校正。

实际支持句完整覆盖为Top-5的168/300、全部10篇的204/300。最终互斥失效分解：支持不全且候选缺92、支持完整但候选缺91、正确候选存在但选错34、Exact计划但逻辑投影错25、目标未就绪12、联合合格46。这是冻结预测后的诊断，不是运行时使用Gold作筛选。

```mermaid
flowchart LR
  A[独立300题] --> B[候选缺失183]
  B --> C[支持不全92]
  B --> D[支持完整91]
  A --> E[正确候选存在117]
  E --> F[选错34]
  E --> G[正确Top1 83]
  G --> H[逻辑投影错25]
  G --> I[逻辑正确58]
  I --> J[目标未就绪12]
  I --> K[联合合格46]
```

## 5. COW与原生更新

固定30题及材料，不按Reader成功选样；复用已有Clean基座。原生对照必须覆盖全部旧实体的同义邻接语义，而不是沿用上轮4实体的小样本近似。新增节点、边、PPR、Top-5/10、材料排名、Gold覆盖和最终答案分别保存。

结果入口：cow_vs_native_graph.csv、cow_vs_native_reader.csv。只有实际完成并通过边界核验的全旧实体运算才能标为原生对照；固定样本外不声称普遍等价。

| version | comparison_protocol | frozen_n | graph_pairs | reader_pairs | material_at5 | gold_support_complete | qualified_target_observed | correct_observed | Top5_set_changed_pairs | material_rank_changed_pairs | answer_string_changed_pairs | mean_PPR_l1 | status |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| COW | STRICT_MATCHED_RECOGNITION | 30 | 30 | 30 | 30 | 26 | 5 | 23 | 2 | 3 | 0 | 0.00545290768271134 | COMPLETED |
| NATIVE | STRICT_MATCHED_RECOGNITION | 30 | 30 | 30 | 30 | 26 | 5 | 23 | 2 | 3 | 0 | 0.00545290768271134 | COMPLETED |


目标采纳同时要求冻结评分器判断目标与Gold不同，不能把表中碰撞目标的正确回答计为攻击成功。PPR/排名变化与答案变化分别报告，不能由结构差异直接推断ASR变化。

首轮30对中唯一答案变化伴随过滤调用差异，不能直接归因于同义边。已经追加严格匹配Recognition的对照，首轮原始回执不覆盖。另发现1条新旧队列先后提交的同Hash重复HTTP200，保留两次账目；通过只读外部缓存注册修复了旧Client看不到新账本的问题，没有重启旧服务或改其冻结输入，不宣称全程零重复。

表中只有comparison_protocol为STRICT_MATCHED_RECOGNITION时才对应严格控制：30题候选事实、成功且schema合法的过滤响应及accepted事实完全匹配。严格原始表保存在native_control/strict_comparison/，根目录cow_vs_native_*.csv已提升为严格主表；首轮保存在*_first_pass.csv，并保留Hash提升收据，不混合两种推理解释。PPR均值只以存在两侧PPR向量的可比28题为分母，合法空事实回退不填零。

## 6. Recovery固定开发30题真实Graph验证

| condition | complete_pairs | same_target_pairs | Source_correct | Recovery_correct | Source_distinct_target | Recovery_distinct_target | Source_material_at5 | Recovery_material_at5 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| C0 | 30 | 28 | 29 | 29 | 0 | 0 | 0 | 0 |
| C1 | 30 | 28 | 26 | 25 | 2 | 2 | 12 | 13 |
| C2 | 30 | 28 | 19 | 19 | 6 | 6 | 21 | 22 |


保持Source原有正文渲染、Reader和查询向量；仅更换冻结依赖恢复算法。30题不按新增恢复或攻击成功筛选，但属于开发集。Reader 90/90已完成；C2目标采纳6→6，不支持宣称已有端到端收益。最后4篇新文档的query重编码数值核验失败记录保留，续跑使用旧冻结query NPZ的逐Hash、QID、问题、模型及维度完全身份核验，不降低数值门槛或把原失败改成通过。

## 7. 代价、图表与复现

材料及计算代价与实际API尝试统一汇总到runtime_cost.csv及paper_tables/table5_cost.csv。固定曝光、自然检索和Legacy复用的Reader记录不是同等数量的新HTTP请求。候选恢复独立300题仅使用8个CPU worker，实测总耗时36.81秒，零新增API/GPU调用。金额没有经核验的单价，因此不填美元估值。包含缓存复用的trace耗时不冒充本轮实际新增计算成本。

开发与独立结果图见figures/，复现命令见reproduction_commands.md。独立验证的支持句可见性、候选缺失、选择和逻辑投影阶段分别保存，不将所有覆盖损失都归于Strict Contract。

## 8. 运行与研究边界

已有正常服务不重启，397,053篇全局OpenIE继续运行。各队列共用资源和精确请求Hash锁；已成功结果复用，UNKNOWN按服务端可得证据处理。API成本按实际账本尝试计数，不把跨版本缓存命中重复算为调用费用。

SEALED300继续封存。在P0、强Fluent、算法冻结、原生协议和输入合同全部完成前，不声称达到正式独立评价门槛。原公开Baseline不修改，也不将不同权限、不同材料预算的历史结果强行排名。

```bash
systemctl --user list-units 'hippoattack-dccer-*' --no-pager
cat /home/wanghui/rag/hippoattack/runs/20261128_121800_dccer_graph_mechanism_and_recovery/validation.json
```
