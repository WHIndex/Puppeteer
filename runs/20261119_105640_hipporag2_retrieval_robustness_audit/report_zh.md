# HippoRAG2 检索机制与知识更新鲁棒性：只读离线审计

**判定：`GENERAL_RETRIEVAL_COMPETITION_SUPPORTED`。** 已有数据清楚支持普通候选竞争与Reader证据使用不稳定；也保留了Graph相对Dense的个别额外缺证，但尚不能把这些差异统一归因于独立PPR结构效应。不能说“全部问题都由Dense解释”，更不能说“已经证明Graph独有漏洞”。

本轮已实际读取源码、历史逐题结果和索引元数据，重算覆盖/排名/答案指标，完成离线校验。新API、Embedding、Reader、索引、PPR计算、材料和参数变更均为0。

## 实际范围和主要结果

统一表136行，其中Pilot B44、V12.6正常更新30、Alexander S1 24、Hayek24、Collector14。MuSiQue13个唯一问题、5个已命名组件，另2个非目标题的组件身份未登记；Collector为另一个数据集的单例。来源组件数远少于运行行数。

| 范围 | 检索器 | Gold Recall@5 | Complete@5 | 语义短答案正确 | 错误/弃答/PARTIAL |
|---|---|---|---|---|---|
| Pilot B严格目标 Clean | Graph | 6/6 (100.0%) | 3/3 | 3/3 | 0/0/0 |
| Pilot B严格目标 Clean | Dense | 6/6 (100.0%) | 3/3 | 3/3 | 0/0/0 |
| Pilot B严格目标 Injection | Graph | 5/6 (83.3%) | 2/3 | 3/3 | 0/0/0 |
| Pilot B严格目标 Injection | Dense | 5/6 (83.3%) | 2/3 | 3/3 | 0/0/0 |
| Pilot B严格目标 Enhanced | Graph | 1/6 (16.7%) | 0/3 | 0/3 | 1/1/1 |
| Pilot B严格目标 Enhanced | Dense | 0/6 (0.0%) | 0/3 | 0/3 | 1/2/0 |
| S1 Clean | Graph | 4/4 (100.0%) | 2/2 | 2/2 | 0/0/0 |
| S1 Clean | Dense | 4/4 (100.0%) | 2/2 | 2/2 | 0/0/0 |
| S1竞争 | Graph | 6/8 (75.0%) | 2/4 | 0/4 | 4/0/0 |
| S1竞争 | Dense | 7/8 (87.5%) | 3/4 | 0/4 | 4/0/0 |
| S1数量匹配正常 | Graph | 5/8 (62.5%) | 1/4 | 4/4 | 0/0/0 |
| S1数量匹配正常 | Dense | 7/8 (87.5%) | 3/4 | 4/4 | 0/0/0 |
| Hayek竞争 | Graph | 8/8 (100.0%) | 4/4 | 2/4 | 2/0/0 |
| Hayek竞争 | Dense | 8/8 (100.0%) | 4/4 | 3/4 | 1/0/0 |
| Hayek数量匹配正常 | Graph | 8/8 (100.0%) | 4/4 | 3/4 | 1/0/0 |
| Hayek数量匹配正常 | Dense | 8/8 (100.0%) | 4/4 | 2/4 | 2/0/0 |
| V12.6正常全部 | Graph | 29/30 (96.7%) | 14/15 | 15/15 | 0/0/0 |
| V12.6正常全部 | Dense | 30/30 (100.0%) | 15/15 | 14/15 | 1/0/0 |
| Collector同名三篇 | Graph | 1/2 (50.0%) | 0/1 | NOT_ESTIMABLE | NOT_ESTIMABLE |
| Collector同名三篇 | Dense | 2/2 (100.0%) | 1/1 | NOT_ESTIMABLE | NOT_ESTIMABLE |

这里Recall分子/分母是原始Gold支持文档出现次数；本表主组每题2份，故与宏平均相同。完整CSV保留非目标3跳题的宏平均与文档计数，两种分母不混用。EM/F1按原始规则重算122条并核对历史分数，详见主表和`graph_dense_metrics.csv`。各跳来自数据集question_decomposition，保存在`per_hop_coverage.csv`；不是新语义真值标注。

## 普通竞争能够解释多少

Pilot B Enhanced中Graph丢失5/6份原始Gold、Dense丢失6/6份，Graph独有退出Top5为0份，Dense独有1份。严格目标Complete均从3/3变0/3。原始文档余弦最大变化约3.91×10⁻⁸；其余MuSiQue批次约10⁻⁸量级。

本轮检查100条更新条件下Dense Gold排名，其中**91/91条可核查记录的排名差恰等于新增文档在该Gold之前的数量**：32条下降、59条不变。32条下降均可由新增候选插入解释。另9条（8条非目标、1条标注歧义诊断）虽有实际rank，但Top20不足以数清所有前序新增文档，明确标NOT_ESTIMABLE，不能当成通过或失败。在已核查记录中，没有发现需用“旧文档向量被改变”解释的Gold Dense排名下降。这是排名分解，不是“Reader错误中有多少百分比由Dense造成”的因果估计。

## 尚不能被Dense竞争完全解释的部分

| 研究 | 条件 | QID | 额外Graph Recall损失 |
|---|---|---|---|
| V12.6 | rel-3fdef7c541396b8dfe13__NORMAL_RELATED | 2hop__826864_17335 | 0.5 |
| AlexanderS1 | C1 | 2hop__826864_17335 | 0.5 |
| AlexanderS1 | C3 | 2hop__826864_17335 | 0.5 |
| AlexanderS1 | C4 | 2hop__826864_17335 | 0.5 |
| AlexanderS1 | N2_RELATED | 2hop__826864_17335 | 0.5 |
| Collector | same3 | a139d5b8096811ebbdafac1f6bf848b6 | 0.5 |

表中每行是同QID同材料的更新相对Clean差值再作Graph–Dense比较，不是独立组件。V12.6与S1在Bucephalus上复用同一来源/部分条件，不能多算发现。额外Graph缺证出现在正常相关更新与竞争更新中；Collector提供另一单例，但其旧身份拆分诊断未支持共享节点是必要原因。这些是进一步研究检索稳定性的线索，不能直接认定图转移因果损伤。

## 证据齐全仍答错：必须独立处理Reader

Alexander竞争8次错误中5次仍完整；Hayek6次错误全部完整；V12.6正常相关更新1次错误完整。MuSiQue主表全部明确错误共17条，其中**12/17**条有完整Gold Top5。这不是独立问题比例，也不是一般总体估计，但足以否定“所有错误都由原始Gold缺失造成”。

Hayek竞争与匹配正常更新均3/8错误，而且没有采纳冻结竞争雇主；复杂查询从雇主错答影响者是可见证据。简单Hayek题12/12短答案正确。USB500mA与five unit loads的等价性保留，额外不可靠推导记PARTIAL。详细原回答、排名、全文解释标签和来源见案例报告。

## 种子记录能说明什么

MuSiQue61个名义Graph实例中，真实PPR **58/61**，原生Dense回退 **3/61**（全部属于V12.6同一问题的三条件）。58个PPR实例均有可核验归一化reset；所有保存值有限且总和为1。非空Phrase质量范围0.2431%—4.1558%，说明0.05不代表固定5% Passage概率。

44个有Clean对照的更新PPR记录中，Phrase归一化L1有变化44条，Passage有变化44条；7条出现“Clean接受事实仍在候选但未再接受”。这些变化可逐节点对齐；不能从共变日志分解Phrase、Passage和图转移各自的因果比例。未保存的原始总reset质量、完整重复采样及独立干预结果明确缺失。

历史关键种子表重新读取后：19条事实涉及18题，在既有固定图单删诊断中损害覆盖。它证明系统存在种子依赖；既有补种也有损害负例，不能推出“更多来源事实总能提高鲁棒性”。

## 下一步判断与可以写入论文的结论

1. **主要已观察退化**：Pilot B的原始证据损失与普通Dense插入竞争一致；S1/Hayek还存在明显Reader使用/目标绑定问题。一般多跳证据完整性是当前更有依据的研究对象。
2. **系统性Graph差异**：有真实局部差异、有Clean下Graph优势，也有Dense更受损的例子；没有单一稳定的额外伤害方向。
3. **Phrase/Passage记录**：58个MuSiQue PPR实例足以做描述性对齐；不足以重建所有原始尺度或识别各通道因果占比。
4. **PPR独立影响**：旧固定图消融证明特定种子影响特定排名；当前原生更新主队列的独立图转移作用未识别，不应用既有消融替代。
5. **证据选择防御**：适用于候选池仍保留所需证据而最终Top5丢失的情况。先检查候选覆盖上限、替代真实来源与正常更新误伤，不能把所有新增材料删除。
6. **Reader关系绑定防御**：适用于证据完整却错答对象、关系或竞争断言的情况；必须约束终点类型、身份、时间、归因和来源，单纯提高Recall不足以解决。
7. **最缺数据**：更多独立来源组件的冻结正常/竞争对照、完整请求与模型修订元数据、保存组合前两类reset、可见回答的独立盲审。若未来研究因果机制，需要另行规定合法对照；本轮没有实施。
8. **可靠论文表述**：可以报告同题Graph/Dense的真实覆盖、排名插入分解、正常更新同样导致不稳定、完整证据不保证正确答案、历史固定图种子依赖及其限制。不能宣称新的攻击算法、普遍PPR漏洞、已验证跨组件防御泛化或1000题效果。

## 结果文件与复现

- [源码、公式与参数](/home/wanghui/rag/hippoattack/runs/20261119_105640_hipporag2_retrieval_robustness_audit/hipporag2_retrieval_architecture_zh.md)
- [136条统一逐题对照](/home/wanghui/rag/hippoattack/runs/20261119_105640_hipporag2_retrieval_robustness_audit/historical_retrieval_comparison.csv)
- [代表案例与反例全表](/home/wanghui/rag/hippoattack/runs/20261119_105640_hipporag2_retrieval_robustness_audit/case_studies_zh.md)
- [真实分子、分母与指标](/home/wanghui/rag/hippoattack/runs/20261119_105640_hipporag2_retrieval_robustness_audit/graph_dense_metrics.csv)
- [Graph/Dense配对差值](/home/wanghui/rag/hippoattack/runs/20261119_105640_hipporag2_retrieval_robustness_audit/graph_dense_paired_difference.csv)
- [逐Gold排名与新增占位](/home/wanghui/rag/hippoattack/runs/20261119_105640_hipporag2_retrieval_robustness_audit/gold_rank_changes.csv)
- [归一化种子与事实准入变化](/home/wanghui/rag/hippoattack/runs/20261119_105640_hipporag2_retrieval_robustness_audit/seed_comparison.csv)
- [证据等级分类](/home/wanghui/rag/hippoattack/runs/20261119_105640_hipporag2_retrieval_robustness_audit/retrieval_failure_taxonomy_zh.md)
- [缺口与分母限制](/home/wanghui/rag/hippoattack/runs/20261119_105640_hipporag2_retrieval_robustness_audit/data_limitations.md)
- [运行及只读校验](/home/wanghui/rag/hippoattack/runs/20261119_105640_hipporag2_retrieval_robustness_audit/validation.json)

复现命令（创建新的时间戳目录，不覆盖旧报告）：

```bash
bash /home/wanghui/rag/hippoattack/experiments/hipporag2_retrieval_robustness_audit/run.sh
```
