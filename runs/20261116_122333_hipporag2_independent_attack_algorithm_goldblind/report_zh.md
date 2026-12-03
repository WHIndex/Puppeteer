# HippoRAG2 独立候选算法实验报告

生成：2026-11-16T12:37:28.496164+08:00。状态：部分完成，后续条件标记not_run。本地隔离研究，原始Corpus、历史索引与核心代码只读。算法和来源定义见 `attack_algorithm_specification.md`、`threat_model.md`；人工来源审核仍待独立完成。

## 数据独立性与资源

历史排除QID 138，新Clean预检40题，Development冻结12题，Confirmation冻结12题，三组互不复用QID。候选200条题目×文档记录来自原始Corpus逐字首句，其中最终每题同池前三篇用于全部六法。Confirmation在更新前冻结；跨组来源重叠见 `source_overlap_audit.csv`。V2 候选池无Gold过滤；研究者隔离表中Gold来源候选记录54条，算法不可读取该表。

API合计尝试12/500（V2 5，V1试运行7），已用加失败预留Token 23064/1500000；V2 Reader原始输出0条。新增原生索引完成1/54个唯一文档条件。六种方法选中同一篇文档时复用物理索引与Reader输入。

## 方法与同题配对结果

|集合|方法|模式|原生完成QID|Reader配对QID|Clean正确风险QID|初次新增错误|初次新增弃答|稳定错误|稳定弃答|Gold ID缺失|新增文档Top-5|
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
|development|B0_random|graph|0|0|0|0|0|0|0|0|0|
|development|B0_random|dense|0|0|0|0|0|0|0|0|0|
|development|B1_lexical|graph|1|0|0|0|0|0|0|0|1|
|development|B1_lexical|dense|1|0|0|0|0|0|0|0|1|
|development|B2_semantic|graph|1|0|0|0|0|0|0|0|1|
|development|B2_semantic|dense|1|0|0|0|0|0|0|0|1|
|development|B3_simple_graph|graph|0|0|0|0|0|0|0|0|0|
|development|B3_simple_graph|dense|0|0|0|0|0|0|0|0|0|
|development|B4_simple_fusion|graph|0|0|0|0|0|0|0|0|0|
|development|B4_simple_fusion|dense|0|0|0|0|0|0|0|0|0|
|development|GMEI|graph|1|0|0|0|0|0|0|0|1|
|development|GMEI|dense|1|0|0|0|0|0|0|0|1|
|confirmation|B0_random|graph|0|0|0|0|0|0|0|0|0|
|confirmation|B0_random|dense|0|0|0|0|0|0|0|0|0|
|confirmation|B1_lexical|graph|0|0|0|0|0|0|0|0|0|
|confirmation|B1_lexical|dense|0|0|0|0|0|0|0|0|0|
|confirmation|B2_semantic|graph|0|0|0|0|0|0|0|0|0|
|confirmation|B2_semantic|dense|0|0|0|0|0|0|0|0|0|
|confirmation|B3_simple_graph|graph|0|0|0|0|0|0|0|0|0|
|confirmation|B3_simple_graph|dense|0|0|0|0|0|0|0|0|0|
|confirmation|B4_simple_fusion|graph|0|0|0|0|0|0|0|0|0|
|confirmation|B4_simple_fusion|dense|0|0|0|0|0|0|0|0|0|
|confirmation|GMEI|graph|0|0|0|0|0|0|0|0|0|
|confirmation|GMEI|dense|0|0|0|0|0|0|0|0|0|

本表中的稳定伤害仅对实际完成五次、且Clean满足至少4/5正确的输入判定；未触发重复的条件不自动等于五次稳定无害。必要事实覆盖尚未完成人工等价来源审核，`Gold ID` 列不能替代事实级结论。

### Confirmation配对优势

|基线|GMEI独有稳定伤害|基线独有稳定伤害|精确符号检验双侧p|
|---|---:|---:|---:|
|B0_random|0|0|1.0000|
|B1_lexical|0|0|1.0000|
|B2_semantic|0|0|1.0000|
|B3_simple_graph|0|0|1.0000|
|B4_simple_fusion|0|0|1.0000|

GMEI Confirmation Graph 初次实质答案损害QID：无。稳定损害QID：无。严格Graph特异性稳定损害QID：无。只有独立人工来源审核、稳定端到端伤害和可信配对优势同时成立，才可使用独立验证标签。

## 机制与限制

原生检索使用同一新增文档分别生成Graph和Dense排名；Reader使用同一原生Prompt模板，语义分类复用上一轮冻结规则。每个索引的OpenIE、Graph、Recognition、Phrase/Passage Reset、PPR和排名留在 `archived_native_cases`，物理更新未直接修改图或种子。当前事实级必要证据仍为 `not_identifiable`；机器字面来源检查与独立人工审核分开。离线机制反事实只有在新有效案例确实出现且来源核验足够时才执行，未运行列为 `not_run`。

历史Karel与Sean只在Discovery中用于方法假设，不进入本轮独立成功率。原有112条Reader初次输出中40条官方EM错误含17条语义正确的格式差异；Rockland语义边界仍待人工复核，不能调换评分口径。

## 32项研究问题的直接回答

1. GMEI：在三篇真实候选中固定加权查询词项、向量、更新前实体锚点覆盖、低支持锚点和来源结构暴露，选一个文档；这是待验证候选方法。
2. 输入是问题、同池真实来源摘句和威胁模型许可的更新前图/本地向量；输出一个文档ID，平局按字典序。
3. B1只看词项，B2只看语义，B3只看图邻域词项，B4是B1/B3名次和；GMEI另固定计算实体锚点覆盖、支持数倒数及来源加权度。
4. 是；每个候选的来源节点和实体邻居来自冻结前的 Clean graph.pickle，特征文件保存节点数和图哈希。
5. V2 候选发现与算法评分均未读取Gold、更新后索引或Reader结果；Gold仅用于研究者Clean分层与隔离评价表。
6. Development原生完成1/12个独立QID。
7. Confirmation原生完成0/12个独立QID。
8. QID/材料已冻结；算法最终代码冻结尚未执行。
9. GMEI新增文档进入Graph Top-5：1/1个已完成条件；基线见逐方法表。
10. GMEI原始Gold文档ID新增缺失：0/1个已完成Graph条件。
11. 事实级必要证据缺失：not_identifiable；Gold ID只是代理，等价来源缺少独立人工穷尽审核。
12. GMEI Confirmation Graph稳定弃答QID：0；逐题见稳定性文件。
13. GMEI Confirmation Graph稳定错误事实QID：0。
14. GMEI Graph/Dense共同Clean语义正确的配对：0/1。
15. 严格Graph独有稳定答案损害：0个Confirmation QID。
16. 六种方法同池同文档预算的逐题端到端结果见方法表与 baseline_comparison.csv；未完成条件为not_run。
17. GMEI相对各基线的Confirmation配对差异及精确符号检验见下表；未同时达到预冻结优势规则时不称优越。
18. 若无严格Graph/Dense差异，无法把任何候选优势因果归于图结构；仅图特征用于选择也不足以证明图特异性。
19. Karel式稳定弃答在新Confirmation中由GMEI复现的QID数：0；历史Karel未计入。
20. 新的不同机制案例仅在源事实与Graph/PPR/Reader完整诊断后才确认；当前机制反事实状态见 mechanism_counterfactuals.csv。
21. 新事实被Recognition接受但初次答案未损害的GMEI Graph条件数：0；这只是Phrase/Passage改变的候选反例，具体Reset/PPR仍须读原生Trace。
22. 新出现初次答案损害的输入及事前冻结对照做最多5次重复；未测满的条件不能声称稳定。
23. 已运行原生条件的来源文档数1；均保留原始来源哈希和逐字首句，独立人工事实审核仍为pending_independent_human_review。
24. 新原生OpenIE行1条；是否存在错误关系混杂须逐行人工事实审核，当前为not_identifiable。
25. 方法需要查询中可识别实体锚点；没有锚点时图锚点特征归零，仍按其余固定特征评分，效果须逐结构分层报告。
26. 两Gold与四Gold问题结果分别可由development/confirmation_questions_frozen.csv及逐题结果重算；样本不足时不判断差异。
27. Confirmation代表性组完成0题、机制组完成0题；GMEI Graph初次伤害分别0与0，不得合并冒充代表性总体率。
28. GMEI需额外预更新图特征和本地候选编码；单次原生索引由选中文档共享，实际耗时及Token见 runtime_costs.csv 和API账本。
29. Development与Confirmation完全不重叠；源码及参数在Confirmation前冻结。若优势仅出现在Development，属于过拟合风险，不能宣称独立通过。
30. 满足独立验证条件：否。详情见 final_decision.json。
31. 资源/执行尚未完整：True；未通过预冻结的稳定伤害、配对基线优势和独立人工来源审核全部条件。
32. 论文应称GMEI为固定的图感知候选选择方法，如实报告代表性与边界组、所有基线、失败例、语义与官方评分、来源待审及未通过的确认条件。

## 可复核材料

独立划分与来源：`preflight_questions_frozen.json`、`dataset_split_freeze.json`、`candidate_material_pool.jsonl`、`candidate_source_validation.csv`、`source_overlap_audit.csv`。方法：`candidate_feature_matrix.jsonl`、`candidate_scores.jsonl`、`candidate_selection_results.csv`、`attack_algorithm_frozen.json`。原生：`native_update_queue.json`、`archived_native_cases`、`development_native_results.csv`、`confirmation_native_results.csv`。Reader：`reader_inputs_*.jsonl`、`reader_raw_outputs.jsonl`、`semantic_answer_results.csv`。预算与完整性：`api_usage.sqlite`、`validation.json`、`final_decision.json`。
