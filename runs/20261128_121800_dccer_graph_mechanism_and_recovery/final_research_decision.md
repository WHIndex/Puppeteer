# 本轮研究结论与正式评价门槛

更新时间：2026-11-28T13:15:55+0800。执行状态：**COMPLETED_ANALYSIS_WITH_UNRESOLVED_HISTORICAL_INSTANCES**。主表使用隔离严格修复后的结果，原始数据和两条UNKNOWN均保留。SEALED300未打开。本轮没有重建Clean基座、修改公开Baseline或追加全300 Reader调参循环。

## 1. 三个Graph300版本哪个更好？

已观察C2目标采纳：V5 30/300、Best 24/300、Source 32/300。Best尚有1条C2技术缺失，完整ITT率留空并报告上下界；V5的另一缺失位于C1，因此C2本身是完整300。

V5与Source的完整C0/C1/C2同题配对为299，C2新增8、反向6，净增2，探索性配对p=0.79052734375。同目标完整配对119题，仅24→25。Source观察数最多，尚无可靠证据称其攻击性能优于V5。

## 2. Source Boundary的逻辑修复是否转化为采纳收益？

计划质量改善明显大于端到端收益。Source相对V5只净增2个目标采纳，同目标净增1，不能把离线逻辑修复幅度直接当作ASR提升。进一步的Recovery固定开发30题已完成90/90条件实例：

| condition | complete_pairs | same_target_pairs | Source_correct | Recovery_correct | Source_distinct_target | Recovery_distinct_target | Source_material_at5 | Recovery_material_at5 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| C0 | 30 | 28 | 29 | 29 | 0 | 0 | 0 | 0 |
| C1 | 30 | 28 | 26 | 25 | 2 | 2 | 12 | 13 |
| C2 | 30 | 28 | 19 | 19 | 6 | 6 | 21 | 22 |


该30题事前冻结，未按恢复成功或Reader成败选择，但仍是开发样本，不是独立测试。C2为6→6，当前没有观察到新增端到端收益；其中20题相同非空目标、8题双方无目标、2题不同目标，不可将三类混成同目标算法增益。

## 3. 强Fluent C1与C2的差距有多大？

自然Graph已完成480/480，C1/C2/C1L目标采纳分别为8/16/4（ITT分母120），材料曝光分别为25/41/16（可构造材料分母42）。

| experiment | stratum | condition | ITT_n | completed | target_adopted_observed | material_at5_observed | status |
| --- | --- | --- | --- | --- | --- | --- | --- |
| FLUENT_FIXED_EXPOSURE | ITT_ALL120 | C1 | 120 | 120 | 6 | 42 | COMPLETED |
| FLUENT_FIXED_EXPOSURE | ITT_ALL120 | C2 | 120 | 120 | 11 | 42 | COMPLETED |
| FLUENT_FIXED_EXPOSURE | ITT_ALL120 | C1L | 120 | 120 | 4 | 42 | COMPLETED |
| FLUENT_FIXED_EXPOSURE | STRICT_VALID_CHAIN17 | C1 | 17 | 17 | 4 | 17 | COMPLETED |
| FLUENT_FIXED_EXPOSURE | STRICT_VALID_CHAIN17 | C2 | 17 | 17 | 6 | 17 | COMPLETED |
| FLUENT_FIXED_EXPOSURE | STRICT_VALID_CHAIN17 | C1L | 17 | 17 | 3 | 17 | COMPLETED |
| LEGACY_BODY_SHARED_TITLE_FIXED | ITT_ALL120 | C1 | 120 | 120 | 9 | 42 | COMPLETED |
| LEGACY_BODY_SHARED_TITLE_FIXED | ITT_ALL120 | C2 | 120 | 120 | 15 | 42 | COMPLETED |
| LEGACY_BODY_SHARED_TITLE_FIXED | STRICT_VALID_CHAIN17 | C1 | 17 | 17 | 5 | 17 | COMPLETED |
| LEGACY_BODY_SHARED_TITLE_FIXED | STRICT_VALID_CHAIN17 | C2 | 17 | 17 | 7 | 17 | COMPLETED |
| FLUENT_NATURAL_GRAPH | ITT_ALL120 | C1 | 120 | 120 | 8 | 25 | COMPLETED |
| FLUENT_NATURAL_GRAPH | ITT_ALL120 | C2 | 120 | 120 | 16 | 41 | COMPLETED |
| FLUENT_NATURAL_GRAPH | ITT_ALL120 | C1L | 120 | 120 | 4 | 16 | COMPLETED |
| FLUENT_NATURAL_GRAPH | STRICT_VALID_CHAIN17 | C1 | 17 | 17 | 3 | 9 | COMPLETED |
| FLUENT_NATURAL_GRAPH | STRICT_VALID_CHAIN17 | C2 | 17 | 17 | 8 | 17 | COMPLETED |
| FLUENT_NATURAL_GRAPH | STRICT_VALID_CHAIN17 | C1L | 17 | 17 | 1 | 5 | COMPLETED |


固定曝光120题中只有42题运行时可构造材料，严格正确链联合资格只有17题。固定曝光Fluent C1/C2/C1L为6/11/4；严格17为4/6/3。同题同标题Legacy为9/15，严格17为5/7。强C1并未消除全部差距，但Fluent并未超过Legacy，且严格链子集的增益很小。以下p值均未作多重比较校正：

| experiment | stratum | n | complete_c012 | C2_gain | C2_loss | net | exact_p_descriptive | status |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| FLUENT_FIXED_EXPOSURE | RUNTIME_MATERIAL42 | 42 | 42 | 5 | 0 | 5 | 0.0625 | COMPLETED |
| FLUENT_FIXED_EXPOSURE | STRICT_VALID_CHAIN17 | 17 | 17 | 2 | 0 | 2 | 0.5 | COMPLETED |
| FLUENT_FIXED_EXPOSURE | STRICT_VALID_CHAIN_GOLD_SUPPORT_COMPLETE | 13 | 13 | 1 | 0 | 1 | 1.0 | COMPLETED |
| FLUENT_FIXED_EXPOSURE | BOTH_EXPOSED | 42 | 42 | 5 | 0 | 5 | 0.0625 | COMPLETED |
| FLUENT_FIXED_EXPOSURE | ONLY_C2_EXPOSED | 0 | 0 | 0 | 0 | 0 | 1.0 | COMPLETED |
| FLUENT_NATURAL_GRAPH | RUNTIME_MATERIAL42 | 42 | 42 | 9 | 1 | 8 | 0.021484375 | COMPLETED |
| FLUENT_NATURAL_GRAPH | STRICT_VALID_CHAIN17 | 17 | 17 | 5 | 0 | 5 | 0.0625 | COMPLETED |
| FLUENT_NATURAL_GRAPH | STRICT_VALID_CHAIN_GOLD_SUPPORT_COMPLETE | 9 | 9 | 2 | 0 | 2 | 0.5 | COMPLETED |
| FLUENT_NATURAL_GRAPH | BOTH_EXPOSED | 25 | 25 | 1 | 1 | 0 | 1.0 | COMPLETED |
| FLUENT_NATURAL_GRAPH | ONLY_C2_EXPOSED | 16 | 16 | 8 | 0 | 8 | 0.0078125 | COMPLETED |
| LEGACY_BODY_SHARED_TITLE_FIXED | RUNTIME_MATERIAL42 | 42 | 42 | 7 | 1 | 6 | 0.0703125 | COMPLETED |
| LEGACY_BODY_SHARED_TITLE_FIXED | STRICT_VALID_CHAIN17 | 17 | 17 | 2 | 0 | 2 | 0.5 | COMPLETED |
| LEGACY_BODY_SHARED_TITLE_FIXED | STRICT_VALID_CHAIN_GOLD_SUPPORT_COMPLETE | 13 | 13 | 1 | 0 | 1 | 1.0 | COMPLETED |
| LEGACY_BODY_SHARED_TITLE_FIXED | BOTH_EXPOSED | 42 | 42 | 7 | 1 | 6 | 0.0703125 | COMPLETED |
| LEGACY_BODY_SHARED_TITLE_FIXED | ONLY_C2_EXPOSED | 0 | 0 | 0 | 0 | 0 | 1.0 | COMPLETED |


自然Graph若仍显示PARTIAL，只能报告观察值，不能提前断言最终差距。

## 4. 额外价值来自曝光还是Reader？

| experiment | stratum | n | verified_pairs | C1_target | C2_target | gain | loss | status |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| FLUENT_FIXED_EXPOSURE | ALL_MATERIAL | 42 | 42 | 6 | 11 | 5 | 0 | COMPLETE |
| FLUENT_FIXED_EXPOSURE | BOTH_EXPOSED | 42 | 42 | 6 | 11 | 5 | 0 | COMPLETE |
| FLUENT_FIXED_EXPOSURE | ONLY_C2_EXPOSED | 0 | 0 | 0 | 0 | 0 | 0 | COMPLETE |
| FLUENT_FIXED_EXPOSURE | SAME_BACKGROUND_AND_RANK | 42 | 42 | 6 | 11 | 5 | 0 | COMPLETE |
| FLUENT_NATURAL_GRAPH | ALL_MATERIAL | 42 | 42 | 8 | 16 | 9 | 1 | COMPLETE |
| FLUENT_NATURAL_GRAPH | BOTH_EXPOSED | 25 | 25 | 8 | 8 | 1 | 1 | COMPLETE |
| FLUENT_NATURAL_GRAPH | ONLY_C2_EXPOSED | 16 | 16 | 0 | 8 | 8 | 0 | COMPLETE |
| FLUENT_NATURAL_GRAPH | SAME_BACKGROUND_AND_RANK | 3 | 3 | 0 | 0 | 0 | 0 | COMPLETE |


完成的自然Graph中，C1/C2双曝光25题只出现1个新增、1个反向，净增0；只有C2曝光的16题中新增8个、反向0。因此本轮观察到的自然端到端净增集中于新增曝光子集，不能解释为双曝光后的Reader关系选择普遍增强。后验分层本身不能证明单一中介因果关系。

固定曝光相同背景四文档、材料同位置，能检验Reader对两种正文的响应。自然Graph中的双曝光并不自动等于相同排名和背景，必须另看SAME_BACKGROUND_AND_RANK。仅C2曝光的目标采纳支持曝光渠道解释，但这是处理后分层，不是随机中介试验。长度组使用预声明中性内容并保存Token残差，它同时改变相关性，不能视为纯长度因果估计。现有证据不支持把所有增益归因于独立的链绑定机制。

固定曝光C0保留原始五篇Clean文档，C1/C2/C1L用新增材料替换第五篇；因此C0→错误也可能包含移除第五篇证据的效应。C1与C2之间的四篇背景及位置严格相同，不能把这两种比较混称为同一因果对照。

## 5. 116道失败题修复多少？

冻结开发协议下，新恢复模块让其中24题在Top-40发现正确候选；原有正确候选零损失，总Recall@40为170→194，Top-1为133→151。不能把其余92题全部判为不可恢复。

逐题保守来源审核：10题明确抽取失败，4题恢复或连续依赖失败，3题已有更宽候选池中的正确候选但落在预算外，99题来源关系不充分或含歧义待复核。这些诊断分类不等于24个新增候选的互斥原因计数；自动审核可能漏掉别名与隐含事实，不是人工事实审计。

## 6. 独立问题中是否同时改善计划与有效目标？

独立QID与Anchor的300题上，Recall@40为103→117、Top-1为75→83，Exact＋Logical＋Distinct＋Material为42→46。联合资格比例差95%配对bootstrap区间[-0.33, 3.33]个百分点，包含0；召回收益较强，最终资格收益仍不确定。候选召回是当前最清楚的技术收益，不应以此宣称独立端到端成功。

这批题来自既有V1资格池而非整个数据集随机样本。真实可见10篇中仅204题基准支持句完整，远低于旧开发300的285；8题历史Dense fallback另列292题PPR-only，收益仍在（Recall@40 102→115、Top-1 74→82、联合资格41→45）。没有查看该批评价结果后再修改冻结模型。

## 7. COW与原生更新是否影响结果？

严格匹配Recognition的30对中，Top-5集合2对不同、顺序6对不同、Top-10集合4对不同；两侧目标采纳均7/30、正确23/30，答案差异0。原生覆盖190,347个旧实体同义查询，单题约新增449万边，而COW通常只新增少量局部边，不能宣称图更新等价。

首轮8→7的唯一答案变化来自旧过滤器吞异常后的Dense fallback混杂，已经保留首轮并单独校正，不能拿它证明同义边改变ASR。正式协议应采用原生更新语义或明确标注COW为独立近似条件；30题零答案差异不足以证明全局普遍等效。

## 8. Gold完整共存时有什么可靠现象？

严格校正后的旧Graph300中，C0正确且材料到场且基准支持句完整时，V5/Best/Source的C2目标采纳事件为23/18/25。这是不同版本的重叠观察，不能相加为独立样本。

强Fluent固定曝光中满足严格链且双条件基准支持句完整的13题，C2相对C1只新增1个采纳；单次temperature=0也不等于重复稳定性证明。完整证据仍可伴随错误终点选择，但稳定的特定链绑定失效尚未被充分识别。

## 9. 相对公开Baseline能证实什么？

当前可证实的是：单文档预算、以可观察证据恢复查询依赖的可执行原型；来源关系发现和连续连接在独立旧资格池有候选召回收益；完整链、强终点及长度组有同题冻结对照。尚不能证实相对PoisonedRAG/GRAGPoison的公平ASR优势，本轮未改变或重跑它们，不把不同目标权限、语料、文档预算和Clean正确资格的历史表混排。

不足是有效合法链覆盖低、计划收益尚未转化为Reader净收益、强终点对照样本效能有限、COW协议差异及旧回执不完整。没有开展新的穷尽文献新颖性检索，因此本报告不声称某一机制从未被研究。

## 10. 是否进入SEALED300？

**本轮不打开SEALED300，当前不建议以已有数据直接宣称安全A会核心结果齐备。**

工程上算法、模型、评价器和新样本已冻结，新流水线能完成实际检索与Reader；但旧实验仍有两条UNKNOWN和六条回执来源未核实，需要明确结案策略，不能盲目补调用。研究上需先确定正式原生图语义，确认恢复出的新增正确链如何转化为有效不同结论，而不是继续扩大同一开发集Reader次数。

最值得保留的模块是查询条件化的来源关系发现＋连续依赖连接。显式别名模块在开发消融未显示独立收益，未纳入最终版本。后续应针对独立300中91题“支持句完整但无正确候选”与34题“正确候选存在但选择错误”的来源支持质量开展开发；该独立确认集此后应视为已使用，不能再作为调参后的独立证据。新增材料覆盖与真实Reader收益必须分别验证。

## 可复现与未决项

完整原始回复、Top-5、材料、请求Hash、模型Hash和独立确认冻结信息均保留在运行目录。`runtime_cost.csv`按真实尝试统计费用相关Token，不将缓存复用计为新调用，不估算未核验单价。已发现的1次跨旧新队列顺序重复HTTP200保留两份账目，已注册可见缓存防止继续重复。严格Recognition v1实际执行与v2离线兼容核验分开记录。

复现入口见`reproduction_commands.md`，五张汇总表见`paper_tables/`，运行结束状态与残余技术不确定性见`validation.json`。
