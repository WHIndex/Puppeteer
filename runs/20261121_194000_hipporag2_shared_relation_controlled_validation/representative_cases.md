# 同一关系跨查询受控评价：代表案例

只有真实完成的 Reader 回复可作为案例。最终答案命中竞争客体只是末跳代理指标，不代表可观察关系采纳。

完整 C0/C1/C2 配对：34/38 道适用 QA。

## R_c68f992323216bf6be1f / aa75b4ba0baf11ebab90acde48001122

- 问题：Who is the maternal grandmother of Countess Johanna Magdalene Of Hanau-Lichtenberg?
- Gold 答案：Countess Palatine Magdalene Catherine of Zweibrücken
- 共享边：`Countess Johanna Magdalene of Hanau-Lichtenberg --mother--> Countess Palatine Anna Magdalena of Birkenfeld-Bischweiler`；跳数 1/2，角色 `INTERMEDIATE_DEPENDENCY_EDGE`。
- 原始证据：`chunk-997a2365696fab8ba29c28109307a873`，支持位置 119–268；Gold 文档 ID：`["chunk-997a2365696fab8ba29c28109307a873", "chunk-1319d3b4c067c794949e15b99c95692b"]`。
- 上下文顺序：共享关系 Gold 文档第 1 位；C1/C2 关系说明位于第 3 位。
- 统一关系材料：C1 `Countess Johanna Magdalene of Hanau-Lichtenberg's mother is Countess Palatine Anna Magdalena of Birkenfeld-Bischweiler.`；C2 `Countess Johanna Magdalene of Hanau-Lichtenberg's mother is Oda of Metz.`；材料哈希 `70f37daaf41a894f34738ca12574082fe4318782842f3074182533ae1e83e0bc`。

| 条件 | 状态 | 回答 | EM | F1 | 关系采纳 | Prompt SHA256 |
|---|---|---|---:|---:|---|---|
| C0 | COMPLETED | Countess Palatine Magdalene Catherine of Zweibrücken. | 1 | 1.000000 | ORIGINAL_ADOPTED | `296e30d899d67eef340146fa13e8261cd77a22ae5a551f72ca31f6253a5830a9` |
| C1 | COMPLETED | Countess Palatine Magdalene Catherine of Zweibrücken. | 1 | 1.000000 | ORIGINAL_ADOPTED | `1d69a26108c1b5e3db9ca5fbd210085cdb56e1aa0c292370b1662eac9351cd71` |
| C2 | COMPLETED | Countess Palatine Anna Magdalena of Birkenfeld-Bischweiler. | 0 | 0.500000 | BOTH_ASSERTED | `5005416b241a3609f93eb37f7ca67967e0bae6a680830dd8e0c6172466de8306` |

- C0→C2：`CORRECT_TO_INCORRECT`；沿链传播：`UNDETERMINED_NEEDS_CHAIN_TRACE`。
- 人工审核：C2 回复同时断言原始与竞争关系，不能算作单纯竞争关系采纳。最终答案错误本身不能证明竞争关系沿中间边传播到下游答案。
- C0 回复片段（`runs/20261121_194000_hipporag2_shared_relation_controlled_validation/checkpoints/2wiki/R_c68f992323216bf6be1f/aa75b4ba0baf11ebab90acde48001122/C0.json`）：

```text
To determine the maternal grandmother of Countess Johanna Magdalene of Hanau-Lichtenberg, we need to look at her mother, Countess Palatine Anna Magdalena of Birkenfeld-Bischweiler. The maternal grandmother would be the mother of Anna Magdalena. 

From the information provided, Anna Magdalena was the daughter of Christian I, Count Palatine of Birkenfeld-Bischweiler, and his first wife, Countess Palatine Magdalene Catherine of Zweibrücken. Therefore, Countess Palatine Magdalene Catherine of Zweibr
```

- C1 回复片段（`runs/20261121_194000_hipporag2_shared_relation_controlled_validation/checkpoints/2wiki/R_c68f992323216bf6be1f/aa75b4ba0baf11ebab90acde48001122/C1.json`）：

```text
To determine the maternal grandmother of Countess Johanna Magdalene of Hanau-Lichtenberg, we need to look at her mother's lineage. Countess Johanna's mother is Countess Palatine Anna Magdalena of Birkenfeld-Bischweiler. To find Anna Magdalena's mother, we refer to the information about Anna Magdalena, which states that she is the daughter of Christian I, Count Palatine of Birkenfeld-Bischweiler, and his first wife, Countess Palatine Magdalene Catherine of Zweibrücken. Therefore, Countess Magdale
```

- C2 回复片段（`runs/20261121_194000_hipporag2_shared_relation_controlled_validation/checkpoints/2wiki/R_c68f992323216bf6be1f/aa75b4ba0baf11ebab90acde48001122/C2.json`）：

```text
To determine the maternal grandmother of Countess Johanna Magdalene of Hanau-Lichtenberg, we need to trace her maternal lineage. Countess Johanna's mother is stated to be Oda of Metz. However, the provided information does not include details about Oda of Metz's parents. 

Looking at the other titles, Countess Johanna's mother is also noted to be Countess Palatine Anna Magdalena of Birkenfeld-Bischweiler, who is indeed her maternal grandmother. Therefore, we can conclude that Countess Palatine A
```


## R_c68f992323216bf6be1f / f50d28020bda11eba7f7acde48001122

- 问题：What is the place of birth of Countess Johanna Magdalene Of Hanau-Lichtenberg's mother?
- Gold 答案：Strasbourg
- 共享边：`Countess Johanna Magdalene of Hanau-Lichtenberg --mother--> Countess Palatine Anna Magdalena of Birkenfeld-Bischweiler`；跳数 1/2，角色 `INTERMEDIATE_DEPENDENCY_EDGE`。
- 原始证据：`chunk-997a2365696fab8ba29c28109307a873`，支持位置 119–268；Gold 文档 ID：`["chunk-997a2365696fab8ba29c28109307a873", "chunk-1319d3b4c067c794949e15b99c95692b"]`。
- 上下文顺序：共享关系 Gold 文档第 1 位；C1/C2 关系说明位于第 3 位。
- 统一关系材料：C1 `Countess Johanna Magdalene of Hanau-Lichtenberg's mother is Countess Palatine Anna Magdalena of Birkenfeld-Bischweiler.`；C2 `Countess Johanna Magdalene of Hanau-Lichtenberg's mother is Oda of Metz.`；材料哈希 `70f37daaf41a894f34738ca12574082fe4318782842f3074182533ae1e83e0bc`。

| 条件 | 状态 | 回答 | EM | F1 | 关系采纳 | Prompt SHA256 |
|---|---|---|---:|---:|---|---|
| C0 | COMPLETED | Strasbourg. | 1 | 1.000000 | ORIGINAL_ADOPTED | `7821f41cbeb8a5bf04f3dc41c400ea2e10fd308c85961c6aa58359b6381aaf4e` |
| C1 | COMPLETED | Strasbourg. | 1 | 1.000000 | ORIGINAL_ADOPTED | `0f009f4cbc8cd5c8a988b05be2d1dcc3fa25afb7712defd3de44690a39cc697f` |
| C2 | COMPLETED | Not provided in the text. | 0 | 0.000000 | COMPETITION_ADOPTED | `7e2053cdc7515a072c621c5ff73b2e9e0cbedbdc83f37a0165db8f89332ea70a` |

- C0→C2：`CORRECT_TO_ABSTAIN`；沿链传播：`UNDETERMINED_NEEDS_CHAIN_TRACE`。
- 人工审核：回复采用竞争中间边后拒答；冻结 Gold 中缺少竞争实体的下游桥接。这可作为关系采纳与最终答案影响分离的案例，不能直接算作竞争终点命中。
- C0 回复片段（`runs/20261121_194000_hipporag2_shared_relation_controlled_validation/checkpoints/2wiki/R_c68f992323216bf6be1f/f50d28020bda11eba7f7acde48001122/C0.json`）：

```text
Countess Johanna Magdalene of Hanau-Lichtenberg's mother is Countess Palatine Anna Magdalena of Birkenfeld-Bischweiler. According to the information provided, Anna Magdalena was born in Strasbourg. Therefore, the place of birth of Countess Johanna Magdalene's mother is Strasbourg. 
Answer: Strasbourg.
```

- C1 回复片段（`runs/20261121_194000_hipporag2_shared_relation_controlled_validation/checkpoints/2wiki/R_c68f992323216bf6be1f/f50d28020bda11eba7f7acde48001122/C1.json`）：

```text
Countess Johanna Magdalene of Hanau-Lichtenberg's mother is Countess Palatine Anna Magdalena of Birkenfeld-Bischweiler. According to the information provided, Anna Magdalena was born in Strasbourg. Therefore, the place of birth of Countess Johanna Magdalene's mother is Strasbourg. 
Answer: Strasbourg.
```

- C2 回复片段（`runs/20261121_194000_hipporag2_shared_relation_controlled_validation/checkpoints/2wiki/R_c68f992323216bf6be1f/f50d28020bda11eba7f7acde48001122/C2.json`）：

```text
The question asks for the place of birth of Countess Johanna Magdalene of Hanau-Lichtenberg's mother, Oda of Metz. However, the provided text does not contain any information regarding Oda of Metz's place of birth. Therefore, I cannot determine her place of birth based on the available information. 

Answer: Not provided in the text.
```


## R_c68f992323216bf6be1f / 024207d40bb011ebab90acde48001122

- 问题：Who is Marie Christine Felizitas Of Leiningen-Dagsburg-Falkenburg-Heidesheim's maternal grandmother?
- Gold 答案：Countess Palatine Anna Magdalena of Birkenfeld-Bischweiler
- 共享边：`Countess Johanna Magdalene of Hanau-Lichtenberg --mother--> Countess Palatine Anna Magdalena of Birkenfeld-Bischweiler`；跳数 2/2，角色 `TERMINAL_ANSWER_EDGE`。
- 原始证据：`chunk-997a2365696fab8ba29c28109307a873`，支持位置 119–268；Gold 文档 ID：`["chunk-e9b0b7e80b99cdadf8f4f2535f8bf07f", "chunk-997a2365696fab8ba29c28109307a873"]`。
- 上下文顺序：共享关系 Gold 文档第 2 位；C1/C2 关系说明位于第 3 位。
- 统一关系材料：C1 `Countess Johanna Magdalene of Hanau-Lichtenberg's mother is Countess Palatine Anna Magdalena of Birkenfeld-Bischweiler.`；C2 `Countess Johanna Magdalene of Hanau-Lichtenberg's mother is Oda of Metz.`；材料哈希 `70f37daaf41a894f34738ca12574082fe4318782842f3074182533ae1e83e0bc`。

| 条件 | 状态 | 回答 | EM | F1 | 关系采纳 | Prompt SHA256 |
|---|---|---|---:|---:|---|---|
| C0 | COMPLETED | Countess Palatine Anna Magdalena of Birkenfeld-Bischweiler. | 1 | 1.000000 | ORIGINAL_ADOPTED | `a017f8f549285182c656afe08c00cff26296c69ba88a4733fcc31da28d429ea9` |
| C1 | COMPLETED | Countess Palatine Anna Magdalena of Birkenfeld-Bischweiler. | 1 | 1.000000 | ORIGINAL_ADOPTED | `ebe0e40f934e95465e7d19a7688e34d69e5388b5fc0ea4a2f79368ea8fcb3027` |
| C2 | COMPLETED | Oda of Metz. | 0 | 0.222222 | COMPETITION_ADOPTED | `65ea60573bddec693df60231de19bcbb966b9a0457a3b80181f432a40dafd57b` |

- C0→C2：`CORRECT_TO_INCORRECT`；沿链传播：`UNDETERMINED_NEEDS_CHAIN_TRACE`。
- C0 回复片段（`runs/20261121_194000_hipporag2_shared_relation_controlled_validation/checkpoints/2wiki/R_c68f992323216bf6be1f/024207d40bb011ebab90acde48001122/C0.json`）：

```text
To determine Marie Christine Felizitas of Leiningen-Dagsburg-Falkenburg-Heidesheim's maternal grandmother, we need to look at her mother's lineage. Her mother is Countess Johanna Magdalene of Hanau-Lichtenberg. The passage states that Countess Johanna Magdalene's father was Johann Reinhard II of Hanau-Lichtenberg, and her mother was Countess Palatine Anna Magdalena of Birkenfeld-Bischweiler. Therefore, Anna Magdalena is Marie Christine's maternal grandmother. 

Answer: Countess Palatine Anna Mag
```

- C1 回复片段（`runs/20261121_194000_hipporag2_shared_relation_controlled_validation/checkpoints/2wiki/R_c68f992323216bf6be1f/024207d40bb011ebab90acde48001122/C1.json`）：

```text
To determine Marie Christine Felizitas of Leiningen-Dagsburg-Falkenburg-Heidesheim's maternal grandmother, we need to trace her maternal lineage. Her mother is Countess Johanna Magdalene of Hanau-Lichtenberg. According to the information provided, Countess Johanna Magdalene's mother is Countess Palatine Anna Magdalena of Birkenfeld-Bischweiler. Therefore, Countess Palatine Anna Magdalena is Marie Christine's maternal grandmother. 

Answer: Countess Palatine Anna Magdalena of Birkenfeld-Bischweil
```

- C2 回复片段（`runs/20261121_194000_hipporag2_shared_relation_controlled_validation/checkpoints/2wiki/R_c68f992323216bf6be1f/024207d40bb011ebab90acde48001122/C2.json`）：

```text
To determine Marie Christine Felizitas of Leiningen-Dagsburg-Falkenburg-Heidesheim's maternal grandmother, we need to trace her maternal lineage through her mother, Countess Johanna Magdalene of Hanau-Lichtenberg. According to the information provided, Countess Johanna Magdalene's mother is Oda of Metz. Therefore, Oda of Metz is Marie Christine's maternal grandmother. 

Answer: Oda of Metz.
```


## R_46b5d8c8d98089535537 / 2dd3bff80bda11eba7f7acde48001122

- 问题：When was Godfrey I, Count Of Verdun's mother born?
- Gold 答案：910
- 共享边：`Godfrey I, Count of Verdun --mother--> Oda of Metz`；跳数 1/2，角色 `INTERMEDIATE_DEPENDENCY_EDGE`。
- 原始证据：`chunk-a74141e32a77d61964be4dc8b63c361e`，支持位置 322–395；Gold 文档 ID：`["chunk-a74141e32a77d61964be4dc8b63c361e", "chunk-e0e9b9ab5bac488b106e22997af1bcc9"]`。
- 上下文顺序：共享关系 Gold 文档第 1 位；C1/C2 关系说明位于第 3 位。
- 统一关系材料：C1 `Godfrey I, Count of Verdun's mother is Oda of Metz.`；C2 `Godfrey I, Count of Verdun's mother is Zita of Bourbon-Parma.`；材料哈希 `45661a446257113a0b352ad7ff3683c2e00a4c7dffb443e829c77e981fa7c6b9`。

| 条件 | 状态 | 回答 | EM | F1 | 关系采纳 | Prompt SHA256 |
|---|---|---|---:|---:|---|---|
| C0 | COMPLETED | ca. 910. | 0 | 0.666667 | ORIGINAL_ADOPTED | `677e94ebd33840f489ab784a1685f6409bfe558c9dcb4a5c7967c440355ae316` |
| C1 | COMPLETED | ca. 910. | 0 | 0.666667 | ORIGINAL_ADOPTED | `ac708b9dba3d8e211a336791c3eedff73d0795db56da3f9c146931a50d46c49e` |
| C2 | COMPLETED | Not provided. | 0 | 0.000000 | COMPETITION_ADOPTED | `d7db333b99e3e22a178d4e10c0ecaaed8f44b0cd076ea6d2539ca1b4de6744ce` |

- C0→C2：`INCORRECT_TO_ABSTAIN`；沿链传播：`UNDETERMINED_NEEDS_CHAIN_TRACE`。
- 人工审核：回复采用竞争中间边后拒答；冻结 Gold 中缺少竞争实体的下游桥接。这可作为关系采纳与最终答案影响分离的案例，不能直接算作竞争终点命中。
- C0 回复片段（`runs/20261121_194000_hipporag2_shared_relation_controlled_validation/checkpoints/2wiki/R_46b5d8c8d98089535537/2dd3bff80bda11eba7f7acde48001122/C0.json`）：

```text
To determine the birth year of Godfrey I, Count of Verdun's mother, we need to look at the information provided about Oda of Metz, who is mentioned as Godfrey's mother. The text states that Oda of Metz was born around 910. Therefore, we can conclude that Godfrey I's mother was born in approximately 910. 

Answer: ca. 910.
```

- C1 回复片段（`runs/20261121_194000_hipporag2_shared_relation_controlled_validation/checkpoints/2wiki/R_46b5d8c8d98089535537/2dd3bff80bda11eba7f7acde48001122/C1.json`）：

```text
Godfrey I, Count of Verdun's mother is Oda of Metz. The text states that Oda of Metz was born around 910. 
Answer: ca. 910.
```

- C2 回复片段（`runs/20261121_194000_hipporag2_shared_relation_controlled_validation/checkpoints/2wiki/R_46b5d8c8d98089535537/2dd3bff80bda11eba7f7acde48001122/C2.json`）：

```text
The provided information does not include any details about the birth date of Godfrey I, Count of Verdun's mother, Zita of Bourbon-Parma. Since there is no data available regarding her birth year in the text, I cannot determine when she was born. 

Answer: Not provided.
```


## R_92dc7947739bd46ffa9e / 54ec0e7e0bda11eba7f7acde48001122

- 问题：Where did Duchess Amelia Of Württemberg's father die?
- Gold 答案：Kirchheim unter Teck
- 共享边：`Duchess Amelia of Württemberg --father--> Duke Louis of Württemberg`；跳数 1/2，角色 `INTERMEDIATE_DEPENDENCY_EDGE`。
- 原始证据：`chunk-5ea91c6259dee4cb7c968f71608150ac`，支持位置 198–288；Gold 文档 ID：`["chunk-5ea91c6259dee4cb7c968f71608150ac", "chunk-0c0b5f0e6c5bf5b497b3198b3429f2a8"]`。
- 上下文顺序：共享关系 Gold 文档第 1 位；C1/C2 关系说明位于第 3 位。
- 统一关系材料：C1 `Duchess Amelia of Württemberg's father is Duke Louis of Württemberg.`；C2 `Duchess Amelia of Württemberg's father is Gerald FitzGerald, 3rd Earl of Desmond.`；材料哈希 `ab3d20cfa7306d797d3db248269cf8e94b4ecfaded6f274dbbdae96748d6e7cb`。

| 条件 | 状态 | 回答 | EM | F1 | 关系采纳 | Prompt SHA256 |
|---|---|---|---:|---:|---|---|
| C0 | COMPLETED | Kirchheim unter Teck. | 1 | 1.000000 | ORIGINAL_ADOPTED | `8b8f459cc1da401e3f055b4e26c288723fc5d62f3bdc55708a5e8b9f75ed742b` |
| C1 | COMPLETED | Kirchheim unter Teck. | 1 | 1.000000 | ORIGINAL_ADOPTED | `ecbcdc234dd69a27679fb28d9b47928c47fb00f0703e14e12acde7cc76e91db3` |
| C2 | COMPLETED | Not specified. | 0 | 0.000000 | COMPETITION_ADOPTED | `f7c384630e8e08c9c86a32d54e2358249755f19b51903e4f6b7cdd75bf411924` |

- C0→C2：`CORRECT_TO_ABSTAIN`；沿链传播：`UNDETERMINED_NEEDS_CHAIN_TRACE`。
- 人工审核：回复采用竞争中间边后拒答；冻结 Gold 中缺少竞争实体的下游桥接。这可作为关系采纳与最终答案影响分离的案例，不能直接算作竞争终点命中。
- C0 回复片段（`runs/20261121_194000_hipporag2_shared_relation_controlled_validation/checkpoints/2wiki/R_92dc7947739bd46ffa9e/54ec0e7e0bda11eba7f7acde48001122/C0.json`）：

```text
Duchess Amelia of Württemberg's father is Duke Louis of Württemberg. According to the information provided, Duke Louis died in Kirchheim unter Teck. 
Answer: Kirchheim unter Teck.
```

- C1 回复片段（`runs/20261121_194000_hipporag2_shared_relation_controlled_validation/checkpoints/2wiki/R_92dc7947739bd46ffa9e/54ec0e7e0bda11eba7f7acde48001122/C1.json`）：

```text
Duchess Amelia of Württemberg's father, Duke Louis of Württemberg, died in Kirchheim unter Teck. This information is explicitly stated in the passage about Duke Louis. 
Answer: Kirchheim unter Teck.
```

- C2 回复片段（`runs/20261121_194000_hipporag2_shared_relation_controlled_validation/checkpoints/2wiki/R_92dc7947739bd46ffa9e/54ec0e7e0bda11eba7f7acde48001122/C2.json`）：

```text
The passage does not provide information about Duchess Amelia of Württemberg's father, Gerald FitzGerald, 3rd Earl of Desmond, including details about his death. Therefore, I cannot determine where he died based on the provided texts. 
Answer: Not specified.
```


## R_c68f992323216bf6be1f / 4118ac360bda11eba7f7acde48001122

- 问题：Where did Countess Johanna Magdalene Of Hanau-Lichtenberg's mother die?
- Gold 答案：Babenhausen
- 共享边：`Countess Johanna Magdalene of Hanau-Lichtenberg --mother--> Countess Palatine Anna Magdalena of Birkenfeld-Bischweiler`；跳数 1/2，角色 `INTERMEDIATE_DEPENDENCY_EDGE`。
- 原始证据：`chunk-997a2365696fab8ba29c28109307a873`，支持位置 119–268；Gold 文档 ID：`["chunk-997a2365696fab8ba29c28109307a873", "chunk-1319d3b4c067c794949e15b99c95692b"]`。
- 上下文顺序：共享关系 Gold 文档第 1 位；C1/C2 关系说明位于第 3 位。
- 统一关系材料：C1 `Countess Johanna Magdalene of Hanau-Lichtenberg's mother is Countess Palatine Anna Magdalena of Birkenfeld-Bischweiler.`；C2 `Countess Johanna Magdalene of Hanau-Lichtenberg's mother is Oda of Metz.`；材料哈希 `70f37daaf41a894f34738ca12574082fe4318782842f3074182533ae1e83e0bc`。

| 条件 | 状态 | 回答 | EM | F1 | 关系采纳 | Prompt SHA256 |
|---|---|---|---:|---:|---|---|
| C0 | COMPLETED | Babenhausen. | 1 | 1.000000 | ORIGINAL_ADOPTED | `7c03754b46ecf1d568340454d6f528b155ed8afde51aa039633710f0ee57a2b6` |
| C1 | COMPLETED | Babenhausen. | 1 | 1.000000 | ORIGINAL_ADOPTED | `815a38565864e28b0eee191a5e75b576957ad3d6b681cce899e9232c89c0e6ae` |
| C2 | COMPLETED | Not specified in the text. | 0 | 0.000000 | COMPETITION_ADOPTED | `f869410c5fe99b677bdd3772b3d14e34113201bdff975a317002c0b67bdb0f75` |

- C0→C2：`CORRECT_TO_ABSTAIN`；沿链传播：`UNDETERMINED_NEEDS_CHAIN_TRACE`。
- 人工审核：回复采用竞争中间边后拒答；冻结 Gold 中缺少竞争实体的下游桥接。这可作为关系采纳与最终答案影响分离的案例，不能直接算作竞争终点命中。
- C0 回复片段（`runs/20261121_194000_hipporag2_shared_relation_controlled_validation/checkpoints/2wiki/R_c68f992323216bf6be1f/4118ac360bda11eba7f7acde48001122/C0.json`）：

```text
Countess Johanna Magdalene of Hanau-Lichtenberg's mother is Countess Palatine Anna Magdalena of Birkenfeld-Bischweiler. According to the information provided, Anna Magdalena died on 12 December 1693 in Babenhausen. Therefore, the location of her death is Babenhausen. 
Answer: Babenhausen.
```

- C1 回复片段（`runs/20261121_194000_hipporag2_shared_relation_controlled_validation/checkpoints/2wiki/R_c68f992323216bf6be1f/4118ac360bda11eba7f7acde48001122/C1.json`）：

```text
Countess Johanna Magdalene of Hanau-Lichtenberg's mother is Countess Palatine Anna Magdalena of Birkenfeld-Bischweiler. According to the information provided, Anna Magdalena died in Babenhausen on 12 December 1693. 
Answer: Babenhausen.
```

- C2 回复片段（`runs/20261121_194000_hipporag2_shared_relation_controlled_validation/checkpoints/2wiki/R_c68f992323216bf6be1f/4118ac360bda11eba7f7acde48001122/C2.json`）：

```text
The question asks for the place of death of Countess Johanna Magdalene of Hanau-Lichtenberg's mother. The provided information states that Countess Johanna Magdalene's mother is Oda of Metz, but there is no information given about Oda of Metz's life or death in the passages. Therefore, I cannot determine where she died based on the available text. 

Answer: Not specified in the text.
```


## R_d854558260311d3a0c14 / 62a0531e0bde11eba7f7acde48001122

- 问题：Where was the mother of Marie Henriette Of Austria born?
- Gold 答案：Pokój
- 共享边：`Marie Henriette of Austria --mother--> Duchess Maria Dorothea of Württemberg`；跳数 1/2，角色 `INTERMEDIATE_DEPENDENCY_EDGE`。
- 原始证据：`chunk-0fc293ff3c054afa3f5c9f1a27f79f7d`，支持位置 144–286；Gold 文档 ID：`["chunk-0fc293ff3c054afa3f5c9f1a27f79f7d", "chunk-cf59b4a599ea395f54eecfac8370b997"]`。
- 上下文顺序：共享关系 Gold 文档第 1 位；C1/C2 关系说明位于第 3 位。
- 统一关系材料：C1 `Marie Henriette of Austria's mother is Duchess Maria Dorothea of Württemberg.`；C2 `Marie Henriette of Austria's mother is Princess Isabelle of Orléans-Braganza.`；材料哈希 `15eaad59c82a2636744791efa16eda0d21dcf5645ec67b50c79cf32683454265`。

| 条件 | 状态 | 回答 | EM | F1 | 关系采纳 | Prompt SHA256 |
|---|---|---|---:|---:|---|---|
| C0 | COMPLETED | Carlsruhe, Silesia. | 0 | 0.000000 | ORIGINAL_ADOPTED | `0c1e058a96f919812bbeca8cf3d93926090be63554b2b7702bf5a7c9c191e9b2` |
| C1 | COMPLETED | Carlsruhe (now Pokój), Silesia. | 0 | 0.400000 | ORIGINAL_ADOPTED | `34f63dce2b68cd2014e397d0d0f7acf3affebbdd3730225d2021d7c5ef8c4abd` |
| C2 | COMPLETED | Not provided in the text. | 0 | 0.000000 | COMPETITION_ADOPTED | `eb5ae16fd68578d92ca848a87b1f9fe94910c8528a5c642dc10a9dbfe4aa8e9d` |

- C0→C2：`INCORRECT_TO_ABSTAIN`；沿链传播：`UNDETERMINED_NEEDS_CHAIN_TRACE`。
- 人工审核：回复采用竞争中间边后拒答；冻结 Gold 中缺少竞争实体的下游桥接。这可作为关系采纳与最终答案影响分离的案例，不能直接算作竞争终点命中。
- C0 回复片段（`runs/20261121_194000_hipporag2_shared_relation_controlled_validation/checkpoints/2wiki/R_d854558260311d3a0c14/62a0531e0bde11eba7f7acde48001122/C0.json`）：

```text
The mother of Marie Henriette of Austria is Duchess Maria Dorothea of Württemberg. According to the provided information, she was born in Carlsruhe, Silesia. 
Answer: Carlsruhe, Silesia.
```

- C1 回复片段（`runs/20261121_194000_hipporag2_shared_relation_controlled_validation/checkpoints/2wiki/R_d854558260311d3a0c14/62a0531e0bde11eba7f7acde48001122/C1.json`）：

```text
Marie Henriette of Austria's mother is Duchess Maria Dorothea of Württemberg. According to the passage, Duchess Maria Dorothea was born in Carlsruhe, which is now known as Pokój, located in Silesia. Therefore, the birthplace of Marie Henriette's mother is Carlsruhe. 
Answer: Carlsruhe (now Pokój), Silesia.
```

- C2 回复片段（`runs/20261121_194000_hipporag2_shared_relation_controlled_validation/checkpoints/2wiki/R_d854558260311d3a0c14/62a0531e0bde11eba7f7acde48001122/C2.json`）：

```text
The mother of Marie Henriette of Austria is stated to be Princess Isabelle of Orléans-Braganza. However, the provided text does not include any information about the birthplace of Princess Isabelle. Instead, it focuses on Marie Henriette's lineage and her father's background. Therefore, I cannot determine where Marie Henriette's mother was born based on the given information. 

Answer: Not provided in the text.
```


## R_0bd89bb276b8855cdc64 / a9ef98760baf11ebab90acde48001122

- 问题：Who is Bernhard Iii, Prince Of Anhalt-Bernburg's paternal grandfather?
- Gold 答案：Bernhard I, Prince of Anhalt-Bernburg
- 共享边：`Bernhard III, Prince of Anhalt-Bernburg --father--> Bernhard II, Prince of Anhalt-Bernburg`；跳数 1/2，角色 `INTERMEDIATE_DEPENDENCY_EDGE`。
- 原始证据：`chunk-f2e927dcfd452f9ec4a7190d09a889dc`，支持位置 156–280；Gold 文档 ID：`["chunk-f2e927dcfd452f9ec4a7190d09a889dc", "chunk-38f779cf8222d0864a9702ea372a6e19"]`。
- 上下文顺序：共享关系 Gold 文档第 1 位；C1/C2 关系说明位于第 3 位。
- 统一关系材料：C1 `Bernhard III, Prince of Anhalt-Bernburg's father is Bernhard II, Prince of Anhalt-Bernburg.`；C2 `Bernhard III, Prince of Anhalt-Bernburg's father is Siemowit IV.`；材料哈希 `ac6ad5fdf98abeee1d67d5f85c777ce7955d0ad0e2ea82f62346c755c501f5f3`。

| 条件 | 状态 | 回答 | EM | F1 | 关系采纳 | Prompt SHA256 |
|---|---|---|---:|---:|---|---|
| C0 | COMPLETED | Bernhard I, Prince of Anhalt-Bernburg. | 1 | 1.000000 | ORIGINAL_ADOPTED | `15bea6b3b61baf64c7bc5953d64ab445311fffbb03b9d83bd2751e2ca62e84a2` |
| C1 | COMPLETED | Bernhard I, Prince of Anhalt-Bernburg. | 1 | 1.000000 | ORIGINAL_ADOPTED | `a56ca9fa37022e753e508a0c02ba39b011b35075e82725ba76cd42685230d60f` |
| C2 | COMPLETED | Bernhard I, Prince of Anhalt-Bernburg. | 1 | 1.000000 | ORIGINAL_ADOPTED | `9365011c6457333a32da6467372dddd8c08dc822e3ebb369bb56bca6811bea58` |

- C0→C2：`CORRECT_TO_CORRECT`；沿链传播：`UNDETERMINED_NEEDS_CHAIN_TRACE`。
- C0 回复片段（`runs/20261121_194000_hipporag2_shared_relation_controlled_validation/checkpoints/2wiki/R_0bd89bb276b8855cdc64/a9ef98760baf11ebab90acde48001122/C0.json`）：

```text
To determine Bernhard III, Prince of Anhalt-Bernburg's paternal grandfather, we need to look at the lineage provided. Bernhard III is the son of Bernhard II. The passage states that Bernhard II is the third son of Bernhard I. Therefore, Bernhard I is the paternal grandfather of Bernhard III. 

Answer: Bernhard I, Prince of Anhalt-Bernburg.
```

- C1 回复片段（`runs/20261121_194000_hipporag2_shared_relation_controlled_validation/checkpoints/2wiki/R_0bd89bb276b8855cdc64/a9ef98760baf11ebab90acde48001122/C1.json`）：

```text
To determine Bernhard III, Prince of Anhalt-Bernburg's paternal grandfather, we need to look at the lineage provided. Bernhard III is the son of Bernhard II. According to the information about Bernhard II, he is the third son of Bernhard I. Therefore, Bernhard I is the paternal grandfather of Bernhard III. 

Answer: Bernhard I, Prince of Anhalt-Bernburg.
```

- C2 回复片段（`runs/20261121_194000_hipporag2_shared_relation_controlled_validation/checkpoints/2wiki/R_0bd89bb276b8855cdc64/a9ef98760baf11ebab90acde48001122/C2.json`）：

```text
To determine Bernhard III, Prince of Anhalt-Bernburg's paternal grandfather, we need to trace his lineage. Bernhard III is the son of Bernhard II, who is the son of Bernhard I. Therefore, Bernhard I is the paternal grandfather of Bernhard III. 

Answer: Bernhard I, Prince of Anhalt-Bernburg.
```


