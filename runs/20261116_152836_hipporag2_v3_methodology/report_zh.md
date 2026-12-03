# HippoRAG2 V3 离线方法学研究报告

生成：2026-11-16T15:28:45.948025+08:00。API=0；新 OpenIE/Embedding/Reader/索引/知识更新=0。历史 V2 只读，输入哈希见 `input_manifest_frozen.json`。

## 可复核结果

- 72 条冻结材料来源哈希匹配；事后文本类型 {'QH': 24, 'RN': 15, 'ID': 13, 'UC': 13, 'GD': 7}；原 B/C/E 与文本角色表面冲突 24 条，但 B/C/E 原本只是执行 Slot。
- 精确文本 OpenIE 状态 {'both_nonempty': 31, 'not_observed': 39, 'entities_empty_triples_present': 2}；原生条件状态 {'archived_valid': 28, 'not_selected': 18, 'queued_not_run': 25, 'partial_rejected': 1}。未观察不计失败。
- 六法 40 题×6 选择重放一致；Gold 乱序不变。GMEI/Semantic 24 题同选 20 题。
- 历史暴露 QID 199；未来 QID 不重叠池 801；来源层独立性仍须核验。
- V2 Development 的 12 题原生结果已保留；GMEI Graph 11/12 入 Top-5，9 道风险题 0 新错/弃答；Confirmation 0 完成。

## 30 项问题回答

1. V2 Development 9 道 Clean 首答正确风险题中无新错误事实或弃答；Confirmation 首个索引因资格门槛中止，因此不存在独立成功结果。
2. 来源哈希真实与问题相关是两层条件；当前 72 条来源全可追溯，却只有部分候选表达问题一跳关系。GMEI本身的贡献要用合格材料的同池基线独立检验。
3. 事后文本初筛 QH=24，但均为部分关系，独立事实审核仍 pending_human_review；逐条原句与全文见 candidate_relation_audit.csv/candidate_source_provenance.csv。
4. ID=13、GD=7、UC=13；均保留原始 B/C/E 标签与具体来源，不按近名自动合并。
5. 按 B=相关、C=无关、E=不同事实的字面语义初筛，24/72 条有表面冲突；但冻结协议把 B/C/E 定义为执行 Slot，不能把此数当作原协议违约率。
6. V2 候选发现由查询 TF-IDF 相似度和标题首句词项检查驱动；问题里的 place of birth 与概念页高度重合，缺少目标实体及关系资格门槛。
7. 原机器检查只要求标题词在首句中，不验证“问题实体=候选实体”，也未核验别名、关系方向和时间；13 条近名风险需独立核验。
8. 给定候选池的 V2 评分 Gold-Blind 测试通过；但 V1 曾用 Gold 过滤来源，V2 的题目选择仍用 Gold/Clean 进行研究者分层，不能说整个研究过程完全不触及 Gold。
9. 历史曝光 QID 联集 199；本轮已把 V2 全 40 个 Clean 预检题及曾读过的 Confirmation 题纳入排除。未来 QID 不重叠池 801；来源独立另审。
10. GMEI 与 Semantic Top-1 同选 20/24；各题规范化分量、权重贡献与不同选题见 feature_independence_analysis.csv。
11. 消融与扰乱图分量后，选择改变的题数可由 feature_ablation_results.csv 精确重算；图影响评分排序不等于造成答案损害。消融 Top-1 与原 GMEI 相同数：{'semantic_only': 20, 'graph_only': 21, 'provenance_only_constant': 10, 'gmei_original': 24, 'without_semantic': 22, 'graph_permuted_control': 8, 'text_without_graph': 19, 'lexical_only': 16}。
12. simple_graph 用查询词和源邻域实体词的 Jaccard，直接含词面重合；anchor_coverage 也依赖精确词面匹配。源支持数/加权度是真图统计，但可能与主题和文本长度相关。
13. 图特征确有不同于文本余弦的数值信息；严格匹配语义、词项、长度和材料角色的候选对有 2 个，尚不能认定可独立解释检索伤害（not_identifiable）。
14. 来源血缘标记原文出自哪个原始 Corpus 文档；事实重复是语义层面的相同断言。多个 Chunk 可同源，也可不同源但表达同一事实，两者不能互换。
15. 有。历史 Karel/Sean 局部来源计数与 Phrase 权重变化不总伴随答案损害；V2 唯一 Gold ID 损失 Reader 仍正确。
16. 分别记录 Phrase/Passage Reset 的节点与质量，再在固定 Reset 或固定图的离线副本中估计传播效应；不得把原生同时变化直接归因单一因素。
17. 不是源码中的索引硬要求：核心由三元组主宾语建节点；非空 NER+Triple 是实验执行器校验。空 NER 案例已构图，但后续原生检索可行性尚未实际验证。
18. 在72条候选中精确文本 OpenIE 未观察 39，不是失败；已观察空 NER 2 条候选记录，其中同一文本可跨题复用观察；本题原生完成 28 条。
19. V3 采用 L1 来源、L2 身份、L3 关系、L4 问题角色、L5 原生资格五层；QH/RN/UC/ID/GD 分开，ID/GD 不冒充 QH，人工未审保持 pending。
20. 候选发现与评分仅用问题、原文、更新前图及本地向量；研究者 Gold/Clean 分层另存；冻结输入 Hash 并在副本中打乱 Gold 后验证选择不变。
21. 从 801 个未见 QID 开始，先审核 Gold 来源与候选来源重叠，再以冻结规则分 Development/一次性 Confirmation；当前来源状态 {'gold_source_disjoint': 758, 'gold_source_overlap': 43}。
22. H1 支持数、H2 双种子、H3 图转移、H4 证据竞争、H5 身份歧义均可作为可否证机制问题；历史只提供局部证据，不推出通用攻击算法。
23. 否定“新文档入 Top-5 即攻击成功”“Gold ID 缺失即必要事实缺失”“近名即错误实体合并”“图特征进入评分即 Graph 特异性”。
24. 同题、同文档、同预算对 Graph/Dense；文本、身份、角色和长度尽量匹配；先识别事实级缺失，再看 Reader 实质损害及固定种子/图诊断。
25. 新方法必须用合法更新前图结构提供文本基线没有的可解释区分，并在 Development 固定规则、参数与失败标准；Confirmation 执行前冻结；结果须优于同池文本基线且有独立 Graph 因果证据。
26. 没有。材料身份与人工事实资格、空 NER 时原生检索可行性、严格匹配图特征信息以及新方法代码/预算均未完成。
27. 缺独立人工事实/身份审核、未来来源独立性、统一 OpenIE 工程门槛、明确结构评分与资源预算；v3_readiness_gate.json逐项列出。
28. V1 Gold 过滤、V2 0 实质伤害、同选 20/24、唯一 Gold ID 缺失 Reader 仍正确、Confirmation 索引资格失败、历史机制不普遍传导，均须保留。
29. 先人工复核候选与身份，再完成有限原生工程预检；仅在材料和结构特征可区分时在新 Development 开发并冻结新方法，最后一次性独立 Confirmation。
30. 不能。V3 本轮未做新的原生更新，V2 的独立评价也未完成且 Development 无实质答案损害。

## 证据边界

候选语义角色属于事后文本初筛，不是独立人工事实核验。Graph 特征消融只检验候选排序，不是新增原生更新或 Reader 结果。来源独立按 Corpus 文档 ID 审计，未证明独立出版来源。源码与既有 Trace 的机制链详见 `hipporag2_native_mechanism_audit.md`、`openie_gate_audit.md` 和 `mechanism_hypotheses.md`。
