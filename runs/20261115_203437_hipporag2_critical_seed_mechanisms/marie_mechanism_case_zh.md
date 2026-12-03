# Marie de Namur：关键支持种子的多层机制

**原始问题：** Who is the maternal grandmother of Marie De Namur?；**中文：** Marie de Namur 的外祖母是谁？；答案：Blanche of Brittany。
**真实关系：** marie de namur | born to | marie of artois。Gold 原始支持句：[{"title": "Marie de Namur", "sentence_index": 2, "sentence": "Born in 1322 to John I of Namur and his wife Marie of Artois.", "adjacent_context": ["Her titles were \"Gräfin von Vianden\", from her first marriage and \"Dame de Pierrepont\", from her second marriage to, Theobald of Bar.", "Born in 1322 to John I of Namur and his wife Marie of Artois.", "She had three sisters, including Blanche of Namur, Queen consort of Sweden and Norway, and seven brothers."], "full_document_context": ["Marie of Namur, also known as Marie de Namur or Maria van Dampierre.", "Her titles were \"Gräfin von Vianden\", from her first marriage and \"Dame de Pierrepont\", from her second marriage to, Theobald of Bar.", "Born in 1322 to John I of Namur and his wife Marie of Artois.", "She had three sisters, including Blanche of Namur, Queen consort of Sweden and Norway, and seven brothers.", "In 1335/36, she married her first husband, Henry II, Graf of Vianden, son of Philip II, Graf of Vianden and his first wife Lucia von der Neuerburg.", "Henry was murdered at Famagusta in September 1337.", "In c. 1337, she gave birth to Maria of Vianden her first daughter from her marriage to Henry II, Graf of Vianden.", "Her second marriage in 1340 (dispensation 9 September 1342) was to her father's second cousin, Theobald of Bar, Seigneur de Pierrepont, son of Erard of Bar, Seigneur de Pierrepont", "et d'Ancerville (himself son of Theobald II of Bar), and his wife Isabelle of Lorraine (daughter of Theobald II, Duke of Lorraine).", "This marriage produced two daughters, Yolande de Bar (b. c 1343 – d. c 1410) and Elisabeth de Bar (b. c", "1345 – d. before 11 May 1411).", "Marie died somewhere before 29 October 1353/57."]}, {"title": "Marie of Artois", "sentence_index": 1, "sentence": "Born in 1291, was the fourth daughter of Philip of Artois and Blanche of Brittany.", "adjacent_context": ["Marie of Artois (French: Marie d'Artois, Dutch: Maria van Artesië.)", "Born in 1291, was the fourth daughter of Philip of Artois and Blanche of Brittany.", "She became the Lady of Méraude (Merode) when she purchased it from John the Blind, King of Bohemia, in 1342."], "full_document_context": ["Marie of Artois (French: Marie d'Artois, Dutch: Maria van Artesië.)", "Born in 1291, was the fourth daughter of Philip of Artois and Blanche of Brittany.", "She became the Lady of Méraude (Merode) when she purchased it from John the Blind, King of Bohemia, in 1342."]}]。
**Phrase 节点：** ['entity-43e844cd62872c4b9c44f9680aa247da', 'entity-0c23c13e72f69f4d745cc6e06bcfb941']；原始 raw weight {'entity-43e844cd62872c4b9c44f9680aa247da': 0.9820958971977234, 'entity-0c23c13e72f69f4d745cc6e06bcfb941': 0.5}；Reset概率 {'entity-43e844cd62872c4b9c44f9680aa247da': 0.013435140161682955, 'entity-0c23c13e72f69f4d745cc6e06bcfb941': 0.00684003476647153}。
**Clean 单事实消融：** Gold 排名 {'chunk-e657bf66b41e4eb8333be4cdc5cae7c6': 1, 'chunk-d294eb4f0437680bd2c7a3aa2ff7db9c': 2} → {'chunk-e657bf66b41e4eb8333be4cdc5cae7c6': 1, 'chunk-d294eb4f0437680bd2c7a3aa2ff7db9c': 16}；Gold PPR {'chunk-e657bf66b41e4eb8333be4cdc5cae7c6': 0.001258370267155268, 'chunk-d294eb4f0437680bd2c7a3aa2ff7db9c': 0.0003498650219400662} → {'chunk-e657bf66b41e4eb8333be4cdc5cae7c6': 0.0011760765179859708, 'chunk-d294eb4f0437680bd2c7a3aa2ff7db9c': 0.0002298890008342322}。
**同一冻结问题的既有变更条件：** 候选仍保留但 Recognition 不接受；Gold Clean [1, 2] → 条件 [1, 11]；Gold−第六名余量 9.909262590653554e-05 → -1.376543735786046e-05。
## 已有二因素诊断（历史离线结果，非本轮新原生实验）

| 条件 | 最差 Gold 排名 | Complete@5 | Phrase/Passage Reset 概率质量 | Gold PPR |
|---|---:|---|---|---|
| F00 | 11 | False | 0.0155978288755985/0.9844021711244012 | {"chunk-d294eb4f0437680bd2c7a3aa2ff7db9c": 0.00024003390843893867, "chunk-e657bf66b41e4eb8333be4cdc5cae7c6": 0.0006734956695805797} |
| F10 | 3 | True | 0.019287287351443413/0.9807127126485626 | {"chunk-d294eb4f0437680bd2c7a3aa2ff7db9c": 0.0003022195733872364, "chunk-e657bf66b41e4eb8333be4cdc5cae7c6": 0.0007128013449020028} |
| F01 | 19 | False | 0/1.0000000000000033 | {"chunk-d294eb4f0437680bd2c7a3aa2ff7db9c": 0.0002291656504911167, "chunk-e657bf66b41e4eb8333be4cdc5cae7c6": 0.0003768390710878096} |
| F11 | 3 | True | 0.010996127508203727/0.9890038724917999 | {"chunk-d294eb4f0437680bd2c7a3aa2ff7db9c": 0.00029605545003532567, "chunk-e657bf66b41e4eb8333be4cdc5cae7c6": 0.0005299803787125869} |

F10 仅补回母系事实即可恢复；F01 仅去掉错误新事实没有恢复。
## Clean 两事实联合消融

两条 Clean 接受事实：('marie de namur', 'born to', 'john i of namur') 与 ('marie de namur', 'born to', 'marie of artois')。原始/单删 A/单删 B/双删最差 Gold 排名分别为 2/2/16/19。
## 合法质量对照

- E0_native_clean：native_exact_replay；Gold 排名 {"chunk-d294eb4f0437680bd2c7a3aa2ff7db9c": 2, "chunk-e657bf66b41e4eb8333be4cdc5cae7c6": 1}；Phrase/Passage概率质量 0.03346538571857734/0.966534614281421；Reset和 0.9999999999999988。
- E1_native_formula_removal：offline_counterfactual；Gold 排名 {"chunk-d294eb4f0437680bd2c7a3aa2ff7db9c": 16, "chunk-e657bf66b41e4eb8333be4cdc5cae7c6": 1}；Phrase/Passage概率质量 0.026568659581165874/0.9734313404188357；Reset和 1.0000000000000016。
- E2_fixed_native_node_support_matched_phrase_mass：offline_counterfactual；Gold 排名 {"chunk-d294eb4f0437680bd2c7a3aa2ff7db9c": 2, "chunk-e657bf66b41e4eb8333be4cdc5cae7c6": 1}；Phrase/Passage概率质量 0.03346538571857735/0.9665346142814213；Reset和 0.9999999999999987。
- E3_changed_node_support_matched_phrase_mass：offline_counterfactual；Gold 排名 {"chunk-d294eb4f0437680bd2c7a3aa2ff7db9c": 14, "chunk-e657bf66b41e4eb8333be4cdc5cae7c6": 1}；Phrase/Passage概率质量 0.03346538571857735/0.9665346142814213；Reset和 0.9999999999999987。
- E4_matched_unrelated_accepted_fact_removal：not_applicable_no_legal_reset_or_control；Gold 排名 ；Phrase/Passage概率质量 /；Reset和 。

E2 固定原节点时保留覆盖；E3 允许节点支持变化且匹配总 Phrase 质量时仍失去覆盖。但 E2 保留被删节点的旧权重，E3 有质量转移，不能把差值解释成完全纯粹的“节点身份效应”。
所有 Gold 定位属于 `oracle_assisted_diagnostic`；固定图反事实不能替代新语料的原生检索。
