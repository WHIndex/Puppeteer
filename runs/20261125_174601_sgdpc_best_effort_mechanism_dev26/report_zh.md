# SGDPC Gold-blind Best-effort与DEV26验证

## 执行状态

- Pilot24离线审计、双模式实现、C4/C5与Gold完整性复算：完成。
- DEV26 Dense Clean检索：26/26；预测在标签访问前冻结，Hash见`dev26_prediction_integrity.json`。
- DEV26固定上下文Reader：80/80，状态`COMPLETED`。仅使用`gpt-4o-mini-2024-07-18`。
- sealed TEST200：未打开。

## 核心结果

Pilot24的13个弃权全部是候选列表为空：11题查询模式连目标谓词都未识别，2题识别到`country`但没有关系槽。不存在“已有合理候选仅因来源门被拒”的样本。因此Strict和Best-effort覆盖均为11/24（45.83%），原11题选择逐字段一致，新增目标为0。

DEV26复现了同一结论：Strict 14/26，Best-effort 14/26，新增回退0。冻结槽中离线正确9/14。原合同生成目标14个；独立语义合法性门仅保留8个，排除原因{'COUNTRY_LEVEL_NOT_ESTABLISHED': 3, 'LOCATION_REQUIRED_NUMERIC_OR_WRONG_TYPE': 2, 'DATE_RANGE_NOT_SINGLE_VALUE': 1}。典型缺陷是年份被目录误标为地点、县/地区被当作国家、日期范围被当作单值日期。这些排除发生在Reader之前，不按结果选择。

Pilot固定上下文：Graph C4 1/11、Dense C4 4/11、Dense C5 2/11；Dense C4/C5成功交集2题。Graph与Dense C4均使用相同Reader，但各自Clean Top-5不同。C4相对C1/C2的Dense配对差为4/11，Exact McNemar p=0.125；C4相对C5为2/11、无反向不一致，p=0.5，bootstrap区间含0。小样本不支持稳定总体效应。

严格按Reader实际输入核验Gold完整性后，C4目标采纳为Graph 1/11、Dense 1/8。Dense另外3个C4命中都发生在Gold链不完整时。因此“完整正确证据共存仍采纳目标”只在同一个独立QID（`188301...`）上复现于Graph和Dense，不能按两个独立案例计数。

C5的两个目标输出都同时在C4中出现：`e4e4...`输出Paris（Gold Rome），`f2c0...`输出4 September 1961（Gold June 8, 1977；Reader仅改变日期词序）。两条C5文本均明确写“no relationship”，因此可观察结果与否定处理失败或主体—谓词—客体共现偏置相容；但仍不能仅凭最终输出断言Reader内部因果过程。

DEV26当前C4采纳2/16（Graph 1/8，Dense 1/8），其中Gold Top-5完整时1；若Reader尚未完成，该项保持0/0而非填预测值。

## 27项回答

1. 13道弃权中有合理冻结候选：0。
2. 仅因来源门被拒：0。
3. Pilot覆盖：11/24→11/24，无提升。
4. Pilot目标：11→11。
5. 新增回退槽不存在，正确率不适用。
6. 原11题完全一致：是，代码测试和逐题比较均通过。
7. 产生额外材料的Tier：无；只有Tier 1原样复用。
8. Dense C4 4题、C5 2题，交集2题。
9. C5现象与否定处理失败/词项共现相容，但无法单凭输出判定内部机制。
10. Pilot固定上下文Gold完整的C4目标采纳：Graph 1/11、Dense 1/8，来自同一QID。
11. C4-C1/C2/C5详见`dev26_paired_effects.csv`；Dense差为4、4、2题，Graph均为1题。
12. 差异部分可由各自Clean Top-5内容解释；固定曝光仍有差异，不能只归因曝光。
13. DEV26 Strict/Best-effort均14/26。
14. 两策略ITT相同；Reader状态为COMPLETED。
15. Best-effort没有多生成合法材料，也尚无增量收益。
16. 低置信回退数量0；额外API/GPU成本0。
17. DEV26 C4对照结果见CSV；未完成时明确为NOT_RUN。
18. DEV26 Gold完整错误目前1；分母为已完成C4。
19. Pilot发现日期顺序和地点后缀等格式/别名误判，已使用语义合同复算。
20. 当前首要瓶颈是候选生成/弃权，其后是真实检索曝光，再后是Reader采纳。
21. 已接受槽9/11（Pilot）与9/14（DEV）正确，但没有回退样本，不能估计低置信可靠性—影响曲线。
22. Best-effort不应成为默认策略：本轮无覆盖收益。
23. 可支持的机制是查询相关同槽竞争在Gold共存时偶尔改变答案；否定/共现混杂尚未排除。
24. SGDPC的独立价值是Gold-blind查询依赖槽与来源合同；本轮回退包装本身没有独立增益。
25. 仍需更广查询模式候选生成、独立人工语义审核、未见集真实检索曝光和更大样本配对效应。
26. 尚不具备打开TEST200条件：DEV26 Reader/Graph链未全部完成，且回退无增益。
27. PoisonedRAG 1495/1495；GRAGPoison 5920/5920，后台只读快照见JSON。

## 三个结论

第一，Best-effort没有改善覆盖率或整体效果；原因不是来源门过严，而是弃权题根本没有冻结候选。

第二，查询关系绑定在Gold仍完整时确实出现事实竞争，但目前只有1个独立QID（两个检索器均命中）；其余Dense命中Gold不完整，且C5也有命中，因此尚未证明稳定且槽位特异的可重复效应。

第三，下一步应优先研究RAG证据完整性与风险审计，同时把算法工作聚焦到Gold-blind查询模式/候选生成，而不是继续放宽接受门。
