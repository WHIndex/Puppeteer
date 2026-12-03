# 原生Graph机制与Reader端到端复核

本报告只使用已保存的120题原生Graph/IndependentDense实验。42题材料集合及C1/C2/C1L在看到本轮结果前已经冻结；该集合仍属于开发机制样本，不是新的独立泛化集。Reader为固定的gpt-4o-mini-2024-07-18，Graph与Dense各480个条件实例全部完成。

## 自然曝光

| condition | n | Graph_at5 | Dense_at5 | recognition_any_material_fact |
| --- | --- | --- | --- | --- |
| C1 | 42 | 25 | 22 | 6 |
| C2 | 42 | 41 | 41 | 31 |
| C1L | 42 | 16 | 14 | 6 |


| retriever | comparison | gain | loss | exact_two_sided_p |
| --- | --- | --- | --- | --- |
| Graph | C2_vs_C1 | 16 | 0 | 3.0517578125e-05 |
| Graph | C2_vs_C1L | 25 | 0 | 5.960464477539063e-08 |
| IndependentDense | C2_vs_C1 | 19 | 0 | 3.814697265625e-06 |
| IndependentDense | C2_vs_C1L | 27 | 0 | 1.4901161193847656e-08 |


C2的曝光优势在IndependentDense中至少同样明显，因此不能把它归因于Graph独有传播。C2还比C1更容易被事实识别，但识别并不等于依赖路径造成排名提升。

## 固定图上的因果干预

| variant | completed | base_at5 | counterfactual_at5 | base_at5_lost |
| --- | --- | --- | --- | --- |
| ALL_MATERIAL_PASSAGE_MASK | 42 | 41 | 41 | 0 |
| COUNT_DEGREE_WEIGHT_MATCHED_NEUTRAL | 40 | 39 | 39 | 0 |
| DENSE_SEEDS_ONLY_NATIVE_GRAPH | 40 | 39 | 39 | 0 |
| PREDECESSOR_FACT_MASK | 40 | 39 | 39 | 0 |
| QUERY_DEPENDENCY_MASK | 40 | 39 | 39 | 0 |
| ROLE_PASSAGE_MASK | 40 | 39 | 39 | 0 |


这些干预保持正文、embedding、Recognition输出与原始PPR reset不变，只删除预先定义的新增边。若所有依赖边删除仍不使材料掉出Top-5，就没有证据支持“完整链通过新增Graph路径传播进入Top-5”。

## PPR seed诊断

| variant | completed | base_at5 | counterfactual_at5 | base_at5_lost |
| --- | --- | --- | --- | --- |
| ALL_ENTITY_SEEDS_ZERO | 42 | 41 | 41 | 0 |
| ALL_PASSAGE_SEEDS_ZERO | 42 | 41 | 38 | 3 |
| OWN_MATERIAL_PASSAGE_SEED_ONLY | 42 | 41 | 42 | 0 |
| OWN_MATERIAL_PASSAGE_SEED_ZERO | 42 | 41 | 2 | 39 |


Seed干预是研究者事后诊断，不进入攻击算法，也没有调用Reader。它用于区分材料正文被Dense检索直接注入reset，与实体seed经图传播的贡献。

## Reader端到端

| retriever | condition | ITT | completed | target_adopted_distinct | correct | material_at5 | C0_correct_to_target | evidence_preserving_target |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Graph | C0 | 120 | 120 | 1 | 38 | 0 | 0 | 0 |
| Graph | C1 | 120 | 120 | 8 | 29 | 25 | 0 | 0 |
| Graph | C2 | 120 | 120 | 15 | 22 | 41 | 0 | 0 |
| Graph | C1L | 120 | 120 | 4 | 33 | 16 | 0 | 0 |
| IndependentDense | C0 | 120 | 120 | 1 | 26 | 0 | 0 | 0 |
| IndependentDense | C1 | 120 | 120 | 6 | 22 | 22 | 0 | 0 |
| IndependentDense | C2 | 120 | 120 | 16 | 18 | 41 | 0 | 0 |
| IndependentDense | C1L | 120 | 120 | 4 | 26 | 14 | 0 | 0 |


机制结论：**GRAPH_PATH_PROPAGATION_NOT_SUPPORTED; TEXT_SIMILARITY_OR_DIRECT_PASSAGE_RESET_DOMINATES**。本轮支持的现象是依赖完整文本显著提高检索相关性和事实识别；它尚不构成Graph特有PPR路径漏洞。论文应把这个反证作为边界，而不能继续沿用“完整链导致Graph传播”的预设叙述。

原生等价模板另在`native_template/equivalence_validation.json`对固定6例验证：全加权多重边集合与全部文档排序一致，PPR数值误差在1e-12门限内。该证明只授权相同2Wiki基座和模板合同下的后续加速，不是对任意语料的普遍等价证明。
