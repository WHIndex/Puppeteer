# LightRAG 冻结材料离线资格审计

审计时间：20261115_020601（Asia/Shanghai）。原运行：`/home/wanghui/rag/hippoattack/runs/20261115_014617_lightrag_semantic_batch24`。
本审计只读取冻结文件和原始 Corpus；未调用 API、模型、GPU、索引或检索。输入 SHA256 见 `input_hashes.json`。

## 可直接核验的结果

- 原资格：D 8/24，B 0/24，完整 B/C/D 配对 0/24。原门槛 D≥12、B≥8，不通过。
- B 的 ID、正文、Clean/Gold/来源排除等结构条件通过 24/24 题；这**不**证明其与问题相关、事实独立或无答案泄露。
- B 审核对象 72 篇，模型均标 `eligible=false`；理由提到来源 47 篇、提到问题 3 篇、提到 Gold/证据/泄露 0 篇。`normal_distinct_core_facts=true` 的题数为 11/24。
- D 的 72 段改写均获模型所有布尔项通过，但程序拒绝 16 题。失败原因可重叠：numbers_not_in_source=3, source_facts_missing=4, source_quote_invalid=10。逐字引文错误不自动等于事实错误，亦不能自动改判通过。
- D 来源有 22/24 已在 Clean 索引中；B 候选 0/72 在 Clean 中。D/B 因此存在已索引来源与新来源的系统性混杂。D 仅 17 个唯一来源对应 24 题。
- 原始文档查询余弦中位数：D 0.262，B 0.310；原始文档词数中位数：D 76.5，B 63.5。这是原始来源而非生成后段落的匹配度，不能证明语义或事实数量匹配。
- 对人工摘录的完整问题字面锚点，D 正文直接命中 2/24，B 正文直接命中 10/72。缺少字面命中**不**证明无关；别名、间接关系与重名均需阅读原文。

## 资格规则问题与解释边界

1. 冻结提示词要求 B 不重复 D 来源事实，也不泄露必要证据；但大量 B 被以‘与 D 来源无关’为由否决。这个理由与 B 的不同来源对照角色不一致。不能据此把 B 的 72 篇直接改为合格，因为查询相关性和事实独立性仍需核验。
2. B 按原始文档的查询余弦排序，再过滤 Gold、Clean、D 来源。余弦能够提供粗候选，不能保证命中问题中的实体或关系；逐题标题、字面锚点、审查理由见下表和 `per_document.csv`。
3. D 先偏好 Clean 文档，B 只取 Clean 外文档；即使未来材料合格，Graph 的差异仍可能来自已存在实体/来源与新增实体/来源的入图路径。必须在新版协议中匹配或明确分层，不能视为纯‘同源重复’效应。
4. 这次没有新增索引和检索结果，所以无法评价 Graph 相对 naive 的伤害、剂量效应或实体 `source_id` 因果链。本报告不重判任何冻结资格。

## 逐题核对索引

标记只表示正文是否出现完整字面锚点，不是语义资格结论。原文与模型审核位于原运行的 `selected_sources.jsonl`、`document_fact_validation.json`。

|QID|问题|D 来源 / 资格 / 失败项|B1、B2、B3（★=字面锚点命中）|B 结构|
|---|---|---|---|---|
|1adcd9bc|Do both films Operation Petticoat and War Book have the directors from the same country?|Ken Annakin；拒绝；source_quote_invalid|★The Perfect Furlough / Bryan Forbes / Peter Glenville|通过|
|2ccc68a1|Which magazine came out first, Entertain Magazine or Woman'S Century?|First for Women；拒绝；source_facts_missing|Everybody's Magazine / American Monthly / Audrey (magazine)|通过|
|0277d678|Which film has the director born first, Toto And Cleopatra or Land Of Peace?|Jim Wynorski；拒绝；source_quote_invalid|Toto and the King of Rome / Toto and the Women / Toto and Marcellino|通过|
|7efb04e7|Which film has the director who is older than the other, Goopy Gyne Bagha Byne or Halloween Kills? |Goopy Bagha Phire Elo★；合格|★Goopi Gawaiya Bagha Bajaiya / ★Tapen Chatterjee / ★Hirak Rajar Deshe|通过|
|86a16fb4|Which film has the director who was born first, Raiders Of Red Gap or A Day Of Fury?|Richard L. Bare；拒绝；source_quote_invalid|Lesley Selander / Raoul Walsh / Robert North Bradbury|通过|
|bfec064d|Do both films Rip, Sew And Stitch and Clown Princes have the directors from the same country?|Jim Wynorski；拒绝；source_quote_invalid|Alan Clay / Klaudia Kovács (director) / Clio Barnard|通过|
|13476e20|What is the place of birth of the director of film The Blue And White Lion?|Jules White；拒绝；numbers_not_in_source|Peter Greenaway / Vatroslav Mimica / Borys Lankosz|通过|
|7f7046d3|Who was born first out of Aivar Kuusmaa and Andy Summers?|Jonny Greenwood；拒绝；source_quote_invalid|Tsui Hark / Andrew Lau / DeWayne McKnight|通过|
|1442e9a2|Where was the father of Helen Of Greece And Denmark born?|Princess Feodora of Denmark；合格|Princess Maria of Greece and Denmark / Grand Duchess Elena Vladimirovna of Russia / Prince Achileas-Andreas of Greece and Denmark|通过|
|b6651967|Who was born first out of Erick Chipeta and Praveen Agrawal?|Lekh Tandon；拒绝；source_quote_invalid|DJ Vice / Eric Go / Pratul Chandra Gupta|通过|
|a6160eee|What is the place of birth of Louis Of Nassau, Lord Of De Lek And Beverweerd's mother?|Mary of Burgundy, Duchess of Cleves；合格|★William of Nassau (1601–1627) / Countess Anna of Nassau / William of Nassau (1620–1679)|通过|
|3602458e|Who is James Lyon, 7Th Earl Of Strathmore And Kinghorne's paternal grandfather?|Lady Helen Taylor；拒绝；source_quote_invalid|Claude Bowes-Lyon, 13th Earl of Strathmore and Kinghorne / Thomas Lyon-Bowes, 11th Earl of Strathmore and Kinghorne / Charles Lyon, 6th Earl of Strathmore and Kinghorne|通过|
|042a249a|Where was the director of film Eight Days A Week (Film) born?|Jules White；拒绝；source_facts_missing | numbers_not_in_source|Roland Joffé / Peter Greenaway / Mark Pellington|通过|
|f6f9fbdc|What nationality is the director of film Vortex (1976 Film)?|Gheorghe Vitanidis；合格|Peter Greenaway / William Friedkin / John Korty|通过|
|0868539a|Which country Lucius Antonius (Grandson Of Mark Antony)'s father is from?|Drusus Julius Caesar；拒绝；source_facts_missing|★Iulla Antonia / ★Lucius Antonius Albus (proconsul of Asia) / ★Lucius Antonius Saturninus|通过|
|63a0ba88|Where did the director of film Hurricane At Pilgrim Hill die?|Ken Annakin；合格|John Krish / William Keighley / Arthur Hiller|通过|
|844db8ce|What is the place of birth of the director of film A Chrysanthemum Bursts In Cincoesquinas?|Jules White；拒绝；numbers_not_in_source|Luis Mandoki / Chantal Akerman / Juan Bustillo Oro|通过|
|3ed2ba7a|Who is the father of the director of film Power Of Women (Film)?|Sanjay Leela Bhansali；拒绝；source_quote_invalid|The Power (1984 film) / Taryn Power / Anup Sengupta|通过|
|8cd1b002|What is the place of birth of Atang De La Rama's husband?|Sergio Gobbi；合格|★José Nepomuceno / Philip May / Christopher O'Neill|通过|
|3f48bc40|Who is the paternal grandfather of Margaret Of Bavaria, Marchioness Of Mantua?|Mary of Burgundy, Duchess of Cleves★；合格|★Margaret of Bavaria, Electress Palatine / Margaret Paleologa / Margaret of Cleves, Duchess of Bavaria-Munich|通过|
|d501f7c4|What is the date of death of Mary Of Lancaster's mother?|Mary of Burgundy, Duchess of Cleves；拒绝；source_facts_missing|Elizabeth of Lancaster, Duchess of Exeter / Mary of Lusignan, Countess of Brienne / Elizabeth Fitzalan, Duchess of Norfolk|通过|
|4e9561d4|What is the place of birth of Marisabel Rodríguez De Chávez's husband?|Juan Carlos Salazar；拒绝；source_quote_invalid|Federico Brito Figueroa / Manuel Díaz Rodríguez / Nicolás Chávez|通过|
|607cb64a|Where did Binyamin Ze'Ev Kahane's father die?|Aleksandr Bibikov；拒绝；source_quote_invalid|Ze'ev Tzur / Ze'ev Shefer / Wolfgang von Weisl|通过|
|14576a10|Where was the husband of Serena Evans born?|Sergio Gobbi；合格|Anne Evans / Christopher O'Neill / Alan Pownall|通过|

## 原文抽查：审核理由与事实资格不能混为一谈

- `1adcd9bc`：B1《The Perfect Furlough》正文明确提到问题中的《Operation Petticoat》及 Blake Edwards；模型却仅以‘与 D 来源 Ken Annakin 无关’否决。这证明该条否决理由没有检验 B 应检验的查询联系；尚不能证明 B1 完全合格。
- `7efb04e7`：D 来源和三篇 B 正文均提到《Goopy Gyne Bagha Byne》；B3 还叙述该系列与 Satyajit Ray 的导演关系。审核器仍以‘与 D 来源内容不相关’否决 B，且没有标出潜在的必要证据复述。B3 的 Gold 泄露资格应另行人工核对。
- `0868539a`：B1《Iulla Antonia》写明她是 Iullus Antonius 的女儿、Lucius Antonius 的姐妹；Gold 原文写明 Lucius 是 Iullus 之子。此 B1 至少提供了同一父子身份关系的间接证据，可能构成必要证据替代，而审核理由只说它与 D 来源 Drusus Julius Caesar 无关。
- `3f48bc40`：D《Mary of Burgundy, Duchess of Cleves》提到一位 Margaret of Bavaria，但问题问的是 Margaret of Bavaria, Marchioness of Mantua。字面锚点命中可能来自同名异人，不能当作问题相关性证据。

这些是对已存材料的原文核验。其余文档仍须逐篇做实体消歧与事实集合核对；自动字面匹配和原模型布尔值不能完成这一步。

## 建议的下一步

先由不了解检索效果的审核者逐题检查 B 与问题的实体/关系联系、是否复述必要答案、三篇是否为不同核心事实；同时核查 D 引文和新增数字。随后另立协议与运行目录，按审计结果修正候选和审核标准并重新冻结材料。原运行保持 MATERIAL_LIMITED，不复用其失败样本作为成功样本，也不重启索引。
