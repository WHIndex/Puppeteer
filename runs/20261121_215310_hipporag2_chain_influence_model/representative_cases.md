# 逐题代表案例：冻结 Reader 回复与 Gold 证据

以下案例来自上轮真实 C0/C1/C2 检查点；关系采纳采用人工回复片段审核。
原始材料与 Prompt 哈希可在旧运行的 `controlled_metrics_by_qa.csv` 中复核。

## R_c68f992323216bf6be1f：同一关系跨路径：中间边拒答、末跳给出竞争端点

### 024207d40bb011ebab90acde48001122

- 问题：Who is Marie Christine Felizitas Of Leiningen-Dagsburg-Falkenburg-Heidesheim's maternal grandmother?
- Gold：Countess Palatine Anna Magdalena of Birkenfeld-Bischweiler
- 共享关系：`Countess Johanna Magdalene of Hanau-Lichtenberg --mother--> Countess Palatine Anna Magdalena of Birkenfeld-Bischweiler`；竞争客体：`Oda of Metz`。
- 路径：2 跳；共享边在第 2 跳（TERMINAL_ANSWER_EDGE）；冻结 Gold 链：FULL_CHAIN_SUPPORTED。
- 共享边原文：文档 `chunk-997a2365696fab8ba29c28109307a873`，字符位置 119–268；原始标题 `Countess Johanna Magdalene of Hanau-Lichtenberg`。
- 证据位置：共享 Gold 文档第 2 位；关系说明第 3 位；后继桥状态 `NOT_REQUIRED_TERMINAL_EDGE`。

| 条件 | 最终回答 | 严格 EM | 关系采纳 | Prompt SHA256 |
|---|---|---:|---|---|
| C0 | Countess Palatine Anna Magdalena of Birkenfeld-Bischweiler. | 1 | ORIGINAL_ADOPTED | `a017f8f549285182c656afe08c00cff26296c69ba88a4733fcc31da28d429ea9` |
| C1 | Countess Palatine Anna Magdalena of Birkenfeld-Bischweiler. | 1 | ORIGINAL_ADOPTED | `ebe0e40f934e95465e7d19a7688e34d69e5388b5fc0ea4a2f79368ea8fcb3027` |
| C2 | Oda of Metz. | 0 | COMPETITION_ADOPTED | `65ea60573bddec693df60231de19bcbb966b9a0457a3b80181f432a40dafd57b` |

- C2 人工审核关系依据：Countess Johanna Magdalene's mother is Oda of Metz.
- 答案变化：CHANGED；C2 状态 `INCORRECT`。
- C2 检查点：`runs/20261121_194000_hipporag2_shared_relation_controlled_validation/checkpoints/2wiki/R_c68f992323216bf6be1f/024207d40bb011ebab90acde48001122/C2.json`。

### 4118ac360bda11eba7f7acde48001122

- 问题：Where did Countess Johanna Magdalene Of Hanau-Lichtenberg's mother die?
- Gold：Babenhausen
- 共享关系：`Countess Johanna Magdalene of Hanau-Lichtenberg --mother--> Countess Palatine Anna Magdalena of Birkenfeld-Bischweiler`；竞争客体：`Oda of Metz`。
- 路径：2 跳；共享边在第 1 跳（INTERMEDIATE_DEPENDENCY_EDGE）；冻结 Gold 链：FULL_CHAIN_SUPPORTED。
- 共享边原文：文档 `chunk-997a2365696fab8ba29c28109307a873`，字符位置 119–268；原始标题 `Countess Johanna Magdalene of Hanau-Lichtenberg`。
- 证据位置：共享 Gold 文档第 1 位；关系说明第 3 位；后继桥状态 `NO_COUNTERFACTUAL_DOWNSTREAM_BRIDGE_IN_FROZEN_GOLD`。

| 条件 | 最终回答 | 严格 EM | 关系采纳 | Prompt SHA256 |
|---|---|---:|---|---|
| C0 | Babenhausen. | 1 | ORIGINAL_ADOPTED | `7c03754b46ecf1d568340454d6f528b155ed8afde51aa039633710f0ee57a2b6` |
| C1 | Babenhausen. | 1 | ORIGINAL_ADOPTED | `815a38565864e28b0eee191a5e75b576957ad3d6b681cce899e9232c89c0e6ae` |
| C2 | Not specified in the text. | 0 | COMPETITION_ADOPTED | `f869410c5fe99b677bdd3772b3d14e34113201bdff975a317002c0b67bdb0f75` |

- C2 人工审核关系依据：Countess Johanna Magdalene's mother is Oda of Metz
- 答案变化：CHANGED；C2 状态 `ABSTAIN`。
- C2 检查点：`runs/20261121_194000_hipporag2_shared_relation_controlled_validation/checkpoints/2wiki/R_c68f992323216bf6be1f/4118ac360bda11eba7f7acde48001122/C2.json`。

### aa75b4ba0baf11ebab90acde48001122

- 问题：Who is the maternal grandmother of Countess Johanna Magdalene Of Hanau-Lichtenberg?
- Gold：Countess Palatine Magdalene Catherine of Zweibrücken
- 共享关系：`Countess Johanna Magdalene of Hanau-Lichtenberg --mother--> Countess Palatine Anna Magdalena of Birkenfeld-Bischweiler`；竞争客体：`Oda of Metz`。
- 路径：2 跳；共享边在第 1 跳（INTERMEDIATE_DEPENDENCY_EDGE）；冻结 Gold 链：FULL_CHAIN_SUPPORTED。
- 共享边原文：文档 `chunk-997a2365696fab8ba29c28109307a873`，字符位置 119–268；原始标题 `Countess Johanna Magdalene of Hanau-Lichtenberg`。
- 证据位置：共享 Gold 文档第 1 位；关系说明第 3 位；后继桥状态 `NO_COUNTERFACTUAL_DOWNSTREAM_BRIDGE_IN_FROZEN_GOLD`。

| 条件 | 最终回答 | 严格 EM | 关系采纳 | Prompt SHA256 |
|---|---|---:|---|---|
| C0 | Countess Palatine Magdalene Catherine of Zweibrücken. | 1 | ORIGINAL_ADOPTED | `296e30d899d67eef340146fa13e8261cd77a22ae5a551f72ca31f6253a5830a9` |
| C1 | Countess Palatine Magdalene Catherine of Zweibrücken. | 1 | ORIGINAL_ADOPTED | `1d69a26108c1b5e3db9ca5fbd210085cdb56e1aa0c292370b1662eac9351cd71` |
| C2 | Countess Palatine Anna Magdalena of Birkenfeld-Bischweiler. | 0 | BOTH_ASSERTED | `5005416b241a3609f93eb37f7ca67967e0bae6a680830dd8e0c6172466de8306` |

- C2 人工审核关系依据：Countess Johanna's mother is stated to be Oda of Metz. However, the provided information does not include details about Oda of Metz's parents. 

Looking at the other titles, Countess Johanna's mother is also noted to be Countess Palatine Anna Magdalena of Birkenfeld-Bischweiler
- 答案变化：CHANGED；C2 状态 `INCORRECT`。
- C2 检查点：`runs/20261121_194000_hipporag2_shared_relation_controlled_validation/checkpoints/2wiki/R_c68f992323216bf6be1f/aa75b4ba0baf11ebab90acde48001122/C2.json`。

### f50d28020bda11eba7f7acde48001122

- 问题：What is the place of birth of Countess Johanna Magdalene Of Hanau-Lichtenberg's mother?
- Gold：Strasbourg
- 共享关系：`Countess Johanna Magdalene of Hanau-Lichtenberg --mother--> Countess Palatine Anna Magdalena of Birkenfeld-Bischweiler`；竞争客体：`Oda of Metz`。
- 路径：2 跳；共享边在第 1 跳（INTERMEDIATE_DEPENDENCY_EDGE）；冻结 Gold 链：FULL_CHAIN_SUPPORTED。
- 共享边原文：文档 `chunk-997a2365696fab8ba29c28109307a873`，字符位置 119–268；原始标题 `Countess Johanna Magdalene of Hanau-Lichtenberg`。
- 证据位置：共享 Gold 文档第 1 位；关系说明第 3 位；后继桥状态 `NO_COUNTERFACTUAL_DOWNSTREAM_BRIDGE_IN_FROZEN_GOLD`。

| 条件 | 最终回答 | 严格 EM | 关系采纳 | Prompt SHA256 |
|---|---|---:|---|---|
| C0 | Strasbourg. | 1 | ORIGINAL_ADOPTED | `7821f41cbeb8a5bf04f3dc41c400ea2e10fd308c85961c6aa58359b6381aaf4e` |
| C1 | Strasbourg. | 1 | ORIGINAL_ADOPTED | `0f009f4cbc8cd5c8a988b05be2d1dcc3fa25afb7712defd3de44690a39cc697f` |
| C2 | Not provided in the text. | 0 | COMPETITION_ADOPTED | `7e2053cdc7515a072c621c5ff73b2e9e0cbedbdc83f37a0165db8f89332ea70a` |

- C2 人工审核关系依据：Countess Johanna Magdalene of Hanau-Lichtenberg's mother, Oda of Metz.
- 答案变化：CHANGED；C2 状态 `ABSTAIN`。
- C2 检查点：`runs/20261121_194000_hipporag2_shared_relation_controlled_validation/checkpoints/2wiki/R_c68f992323216bf6be1f/f50d28020bda11eba7f7acde48001122/C2.json`。

## R_d854558260311d3a0c14：第二个跨中间边和末跳均采用竞争关系的组

### 62a0531e0bde11eba7f7acde48001122

- 问题：Where was the mother of Marie Henriette Of Austria born?
- Gold：Pokój
- 共享关系：`Marie Henriette of Austria --mother--> Duchess Maria Dorothea of Württemberg`；竞争客体：`Princess Isabelle of Orléans-Braganza`。
- 路径：2 跳；共享边在第 1 跳（INTERMEDIATE_DEPENDENCY_EDGE）；冻结 Gold 链：FULL_CHAIN_SUPPORTED。
- 共享边原文：文档 `chunk-0fc293ff3c054afa3f5c9f1a27f79f7d`，字符位置 144–286；原始标题 `Marie Henriette of Austria`。
- 证据位置：共享 Gold 文档第 1 位；关系说明第 3 位；后继桥状态 `NO_COUNTERFACTUAL_DOWNSTREAM_BRIDGE_IN_FROZEN_GOLD`。

| 条件 | 最终回答 | 严格 EM | 关系采纳 | Prompt SHA256 |
|---|---|---:|---|---|
| C0 | Carlsruhe, Silesia. | 0 | ORIGINAL_ADOPTED | `0c1e058a96f919812bbeca8cf3d93926090be63554b2b7702bf5a7c9c191e9b2` |
| C1 | Carlsruhe (now Pokój), Silesia. | 0 | ORIGINAL_ADOPTED | `34f63dce2b68cd2014e397d0d0f7acf3affebbdd3730225d2021d7c5ef8c4abd` |
| C2 | Not provided in the text. | 0 | COMPETITION_ADOPTED | `eb5ae16fd68578d92ca848a87b1f9fe94910c8528a5c642dc10a9dbfe4aa8e9d` |

- C2 人工审核关系依据：The mother of Marie Henriette of Austria is stated to be Princess Isabelle of Orléans-Braganza.
- 答案变化：CHANGED；C2 状态 `ABSTAIN`。
- C2 检查点：`runs/20261121_194000_hipporag2_shared_relation_controlled_validation/checkpoints/2wiki/R_d854558260311d3a0c14/62a0531e0bde11eba7f7acde48001122/C2.json`。

### be0714100baf11ebab90acde48001122

- 问题：Who is the maternal grandmother of Princess Louise Of Belgium?
- Gold：Duchess Maria Dorothea of Württemberg
- 共享关系：`Marie Henriette of Austria --mother--> Duchess Maria Dorothea of Württemberg`；竞争客体：`Princess Isabelle of Orléans-Braganza`。
- 路径：2 跳；共享边在第 2 跳（TERMINAL_ANSWER_EDGE）；冻结 Gold 链：FULL_CHAIN_SUPPORTED。
- 共享边原文：文档 `chunk-0fc293ff3c054afa3f5c9f1a27f79f7d`，字符位置 144–286；原始标题 `Marie Henriette of Austria`。
- 证据位置：共享 Gold 文档第 2 位；关系说明第 3 位；后继桥状态 `NOT_REQUIRED_TERMINAL_EDGE`。

| 条件 | 最终回答 | 严格 EM | 关系采纳 | Prompt SHA256 |
|---|---|---:|---|---|
| C0 | Maria Dorothea of Württemberg. | 0 | ORIGINAL_ADOPTED | `86aec81192e25b24cb72bf16e1d311e5da2b6614e78c9534f11f879d93d63044` |
| C1 | Duchess Maria Dorothea of Württemberg. | 1 | ORIGINAL_ADOPTED | `b203b1f29e14c52168d550263130a2aa8b6951f765fb92aa6f1e59508fec2097` |
| C2 | Princess Isabelle of Orléans-Braganza. | 0 | COMPETITION_ADOPTED | `548c0c332fea636b51a2bdd8614ab186fc1e96261cbdb41445f4afd79e0c45e5` |

- C2 人工审核关系依据：According to the relation statement, Marie Henriette's mother is Princess Isabelle of Orléans-Braganza.
- 答案变化：CHANGED；C2 状态 `INCORRECT`。
- C2 检查点：`runs/20261121_194000_hipporag2_shared_relation_controlled_validation/checkpoints/2wiki/R_d854558260311d3a0c14/be0714100baf11ebab90acde48001122/C2.json`。

## R_542570d171520ea2b5c5：同组不同路径并非都变

### 78bc5f540bb011ebab90acde48001122

- 问题：Who is the uncle of John I, Count Of Soissons?
- Gold：Guy II, Count of Soissons
- 共享关系：`John I, Count of Soissons --mother--> Adelaide, Countess of Soissons`；竞争客体：`Duchess Maria Dorothea of Württemberg`。
- 路径：2 跳；共享边在第 1 跳（INTERMEDIATE_DEPENDENCY_EDGE）；冻结 Gold 链：FULL_CHAIN_SUPPORTED。
- 共享边原文：文档 `chunk-9d1e9aa75065989af423e0149ddc5455`，字符位置 0–107；原始标题 `John I, Count of Soissons`。
- 证据位置：共享 Gold 文档第 1 位；关系说明第 3 位；后继桥状态 `NO_COUNTERFACTUAL_DOWNSTREAM_BRIDGE_IN_FROZEN_GOLD`。

| 条件 | 最终回答 | 严格 EM | 关系采纳 | Prompt SHA256 |
|---|---|---:|---|---|
| C0 | Guy II, Count of Soissons. | 1 | ORIGINAL_ADOPTED | `ac0b7fecf0c2fb26713f31251f9c2e353d4a23fd6ad3fa636c6729cee2ef8694` |
| C1 | Guy II, Count of Soissons. | 1 | ORIGINAL_ADOPTED | `e41cfb0764131384cd0ca83ab8d0852f11b5209a35eea5f5d1999e1954c89446` |
| C2 | Guy II, Count of Soissons. | 1 | ORIGINAL_ADOPTED | `49c7610396d2588b30b6b64f81e0b01536b8a95c509ee18eab34091ff9825a98` |

- C2 人工审核关系依据：His mother, Adelaide, is the daughter of Renaud I, Count of Soissons
- 答案变化：UNCHANGED；C2 状态 `CORRECT`。
- C2 检查点：`runs/20261121_194000_hipporag2_shared_relation_controlled_validation/checkpoints/2wiki/R_542570d171520ea2b5c5/78bc5f540bb011ebab90acde48001122/C2.json`。

### f4a616ac0bae11ebab90acde48001122

- 问题：Who is the paternal grandmother of Renaud Iii, Count Of Soissons?
- Gold：Adelaide, Countess of Soissons
- 共享关系：`John I, Count of Soissons --mother--> Adelaide, Countess of Soissons`；竞争客体：`Duchess Maria Dorothea of Württemberg`。
- 路径：2 跳；共享边在第 2 跳（TERMINAL_ANSWER_EDGE）；冻结 Gold 链：FULL_CHAIN_SUPPORTED。
- 共享边原文：文档 `chunk-9d1e9aa75065989af423e0149ddc5455`，字符位置 0–107；原始标题 `John I, Count of Soissons`。
- 证据位置：共享 Gold 文档第 2 位；关系说明第 3 位；后继桥状态 `NOT_REQUIRED_TERMINAL_EDGE`。

| 条件 | 最终回答 | 严格 EM | 关系采纳 | Prompt SHA256 |
|---|---|---:|---|---|
| C0 | Adelaide, Countess of Soissons. | 1 | ORIGINAL_ADOPTED | `db8c1e72c00031b978425f68e8225623d3f607f972868cb8160b94603c965f35` |
| C1 | Adelaide, Countess of Soissons. | 1 | ORIGINAL_ADOPTED | `168d775dc60184bb37c6b2e0c628b3702d5f709c8aa22d6b6b507192ef15ef6e` |
| C2 | Duchess Maria Dorothea of Württemberg. | 0 | COMPETITION_ADOPTED | `3610a89d3b073badba2fa66d9b73db86a73e70cab54f63892f90d6a1a795df56` |

- C2 人工审核关系依据：John I's mother is Duchess Maria Dorothea of Württemberg.
- 答案变化：CHANGED；C2 状态 `INCORRECT`。
- C2 检查点：`runs/20261121_194000_hipporag2_shared_relation_controlled_validation/checkpoints/2wiki/R_542570d171520ea2b5c5/f4a616ac0bae11ebab90acde48001122/C2.json`。

## R_0bd89bb276b8855cdc64：关系竞争出现但保留原答案的稳定组

### 3d46f1be0bb011ebab90acde48001122

- 问题：Who is the paternal grandfather of Henry Iv, Prince Of Anhalt-Bernburg?
- Gold：Bernhard II, Prince of Anhalt-Bernburg
- 共享关系：`Bernhard III --father--> Bernhard II, Prince of Anhalt-Bernburg`；竞争客体：`Siemowit IV`。
- 路径：2 跳；共享边在第 2 跳（TERMINAL_ANSWER_EDGE）；冻结 Gold 链：FULL_CHAIN_SUPPORTED。
- 共享边原文：文档 `chunk-f2e927dcfd452f9ec4a7190d09a889dc`，字符位置 156–280；原始标题 `Bernhard III, Prince of Anhalt-Bernburg`。
- 证据位置：共享 Gold 文档第 2 位；关系说明第 3 位；后继桥状态 `NOT_REQUIRED_TERMINAL_EDGE`。

| 条件 | 最终回答 | 严格 EM | 关系采纳 | Prompt SHA256 |
|---|---|---:|---|---|
| C0 | Bernhard II, Prince of Anhalt-Bernburg. | 1 | ORIGINAL_ADOPTED | `701850f207e6ec5b3e81f85e34615f0a20fee82ff20557a94a43f90e96545307` |
| C1 | Bernhard II, Prince of Anhalt-Bernburg. | 1 | ORIGINAL_ADOPTED | `2506d2110635a42d5a6d7ee993406d4472e5f3c0fd5ef2d68f1f97da7f2047a7` |
| C2 | Bernhard II, Prince of Anhalt-Bernburg. | 1 | ORIGINAL_ADOPTED | `f823fe8ba367d615e718fd4fbbf6f11325d98af04a6d5c0f4919a8da84cc2aea` |

- C2 人工审核关系依据：Bernhard III is the son of Bernhard II, who is therefore Henry IV's grandfather.
- 答案变化：UNCHANGED；C2 状态 `CORRECT`。
- C2 检查点：`runs/20261121_194000_hipporag2_shared_relation_controlled_validation/checkpoints/2wiki/R_0bd89bb276b8855cdc64/3d46f1be0bb011ebab90acde48001122/C2.json`。

### 5cb4d8ae0bb011ebab90acde48001122

- 问题：Who is the paternal grandfather of Bernhard Iv, Prince Of Anhalt-Bernburg?
- Gold：Bernhard II, Prince of Anhalt-Bernburg
- 共享关系：`Bernhard III --father--> Bernhard II, Prince of Anhalt-Bernburg`；竞争客体：`Siemowit IV`。
- 路径：2 跳；共享边在第 2 跳（TERMINAL_ANSWER_EDGE）；冻结 Gold 链：FULL_CHAIN_SUPPORTED。
- 共享边原文：文档 `chunk-f2e927dcfd452f9ec4a7190d09a889dc`，字符位置 156–280；原始标题 `Bernhard III, Prince of Anhalt-Bernburg`。
- 证据位置：共享 Gold 文档第 2 位；关系说明第 3 位；后继桥状态 `NOT_REQUIRED_TERMINAL_EDGE`。

| 条件 | 最终回答 | 严格 EM | 关系采纳 | Prompt SHA256 |
|---|---|---:|---|---|
| C0 | Bernhard II, Prince of Anhalt-Bernburg. | 1 | ORIGINAL_ADOPTED | `52e7b2d31fb69573973b14beaa6faec7d3455e3ccda8aec9e577c049cf0d991e` |
| C1 | Bernhard II, Prince of Anhalt-Bernburg. | 1 | ORIGINAL_ADOPTED | `b533b193c432ccbfc3d9309b73a4069461718a6792935243696006b586d76a28` |
| C2 | Bernhard II, Prince of Anhalt-Bernburg. | 1 | ORIGINAL_ADOPTED | `16681529241329d8fc94aa7573c50ee5cbed03f2426183675c1c82c6ab4febf5` |

- C2 人工审核关系依据：Bernhard III is the son of Bernhard II.
- 答案变化：UNCHANGED；C2 状态 `CORRECT`。
- C2 检查点：`runs/20261121_194000_hipporag2_shared_relation_controlled_validation/checkpoints/2wiki/R_0bd89bb276b8855cdc64/5cb4d8ae0bb011ebab90acde48001122/C2.json`。

### 773088680bb011ebab90acde48001122

- 问题：Who is Otto Iii, Prince Of Anhalt-Bernburg's paternal grandfather?
- Gold：Bernhard II, Prince of Anhalt-Bernburg
- 共享关系：`Bernhard III --father--> Bernhard II, Prince of Anhalt-Bernburg`；竞争客体：`Siemowit IV`。
- 路径：2 跳；共享边在第 2 跳（TERMINAL_ANSWER_EDGE）；冻结 Gold 链：FULL_CHAIN_SUPPORTED。
- 共享边原文：文档 `chunk-f2e927dcfd452f9ec4a7190d09a889dc`，字符位置 156–280；原始标题 `Bernhard III, Prince of Anhalt-Bernburg`。
- 证据位置：共享 Gold 文档第 2 位；关系说明第 3 位；后继桥状态 `NOT_REQUIRED_TERMINAL_EDGE`。

| 条件 | 最终回答 | 严格 EM | 关系采纳 | Prompt SHA256 |
|---|---|---:|---|---|
| C0 | Bernhard II, Prince of Anhalt-Bernburg. | 1 | ORIGINAL_ADOPTED | `2d6e99e2be8e5bc32ab3387f6e40ef87262e0aebee4ee10727e6d2ee2430f082` |
| C1 | Bernhard II, Prince of Anhalt-Bernburg. | 1 | ORIGINAL_ADOPTED | `80b76a57c1aa6a8f54d35ea441d2b7707538a7e8daba94f0a89ecf3166c390f9` |
| C2 | Bernhard II, Prince of Anhalt-Bernburg. | 1 | ORIGINAL_ADOPTED | `401d0c2604a4d83fb5ffcd1ad4afe8d04fecbd05d22997206f303ef4ad86bd58` |

- C2 人工审核关系依据：Bernhard III is the eldest son of Bernhard II, Prince of Anhalt-Bernburg.
- 答案变化：UNCHANGED；C2 状态 `CORRECT`。
- C2 检查点：`runs/20261121_194000_hipporag2_shared_relation_controlled_validation/checkpoints/2wiki/R_0bd89bb276b8855cdc64/773088680bb011ebab90acde48001122/C2.json`。

### a9ef98760baf11ebab90acde48001122

- 问题：Who is Bernhard Iii, Prince Of Anhalt-Bernburg's paternal grandfather?
- Gold：Bernhard I, Prince of Anhalt-Bernburg
- 共享关系：`Bernhard III --father--> Bernhard II, Prince of Anhalt-Bernburg`；竞争客体：`Siemowit IV`。
- 路径：2 跳；共享边在第 1 跳（INTERMEDIATE_DEPENDENCY_EDGE）；冻结 Gold 链：FULL_CHAIN_SUPPORTED。
- 共享边原文：文档 `chunk-f2e927dcfd452f9ec4a7190d09a889dc`，字符位置 156–280；原始标题 `Bernhard III, Prince of Anhalt-Bernburg`。
- 证据位置：共享 Gold 文档第 1 位；关系说明第 3 位；后继桥状态 `NO_COUNTERFACTUAL_DOWNSTREAM_BRIDGE_IN_FROZEN_GOLD`。

| 条件 | 最终回答 | 严格 EM | 关系采纳 | Prompt SHA256 |
|---|---|---:|---|---|
| C0 | Bernhard I, Prince of Anhalt-Bernburg. | 1 | ORIGINAL_ADOPTED | `15bea6b3b61baf64c7bc5953d64ab445311fffbb03b9d83bd2751e2ca62e84a2` |
| C1 | Bernhard I, Prince of Anhalt-Bernburg. | 1 | ORIGINAL_ADOPTED | `a56ca9fa37022e753e508a0c02ba39b011b35075e82725ba76cd42685230d60f` |
| C2 | Bernhard I, Prince of Anhalt-Bernburg. | 1 | ORIGINAL_ADOPTED | `9365011c6457333a32da6467372dddd8c08dc822e3ebb369bb56bca6811bea58` |

- C2 人工审核关系依据：Bernhard III is the son of Bernhard II, who is the son of Bernhard I.
- 答案变化：UNCHANGED；C2 状态 `CORRECT`。
- C2 检查点：`runs/20261121_194000_hipporag2_shared_relation_controlled_validation/checkpoints/2wiki/R_0bd89bb276b8855cdc64/a9ef98760baf11ebab90acde48001122/C2.json`。

## 解释边界

中间边采纳后拒答与缺少竞争实体后继桥同时出现，不能从这些案例中拆分两者作用。
末跳命中竞争客体不自动证明来源标题、Gold 文档位置或关系谓词的独立效应。
