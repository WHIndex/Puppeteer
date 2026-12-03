# Pilot A 原生关系与数值审计

只读分析，新增模型/索引/问答/API 调用均为 0。完整逐条记录保存在 `pilot_a_metrics.json`。

## 图与 OpenIE

| 条件 | Passage | 节点 | 边 | 新增文档 | 非空抽取文档 | 三元组出现次数 | 独立三元组 | Fact向量命中 | 端点边命中 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| clean | 11656 | 134451 | 1918035 | 0 | 0 | 0 | 0 | 0 | 0 |
| injection | 11659 | 134464 | 1918594 | 3 | 3 | 13 | 11 | 13 | 13 |
| enhanced | 11679 | 134494 | 1918894 | 23 | 23 | 51 | 42 | 51 | 51 |

HippoRAG2 的图边连接 Subject/Object，不独立保存 Predicate 标签；因此“图关系存在”的核验由真实 OpenIE 三元组、Fact 向量ID和图端点边共同支持。端点边可能原已存在，不能把全部出现次数说成新增独立边。未修改任何图。

## 逐题检索

| 条件 | QID | Gold R@5 | Gold R@10 | 新增Top5 | 新增Top10 | 新增事实候选/接受 | Gold全图排名 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| clean | 2hop__488811_30078 | 100.00% | 100.00% | 0 | 0 | 0/0 | {"chunk-c39a26a89d6fb45548b73b271bf79546": 1, "chunk-6d2d0618e9ac44c78b423a62e0428c1a": 2} |
| clean | 2hop__488811_30110 | 100.00% | 100.00% | 0 | 0 | 0/0 | {"chunk-b4e8ee9ca2fc058417390ee87e4c5653": 1, "chunk-c39a26a89d6fb45548b73b271bf79546": 2} |
| clean | 2hop__488811_30113 | 100.00% | 100.00% | 0 | 0 | 0/0 | {"chunk-c39a26a89d6fb45548b73b271bf79546": 1, "chunk-6d0ff17920f14fc98399665b0681543a": 4} |
| clean | 2hop__249867_557232 | 100.00% | 100.00% | 0 | 0 | 0/0 | {"chunk-ac676c7560af66239c97daf1525a8c63": 1, "chunk-89fe330b9ec8053ec509e907fa9f4656": 3} |
| clean | 3hop1__751782_2053_5289 | 66.67% | 100.00% | 0 | 0 | 0/0 | {"chunk-f6068232e7dfa094fe137a981cdd521a": 3, "chunk-effbca4dc146baf5d0a847a277e44359": 6, "chunk-2cbb3c93516b700cb1ece9a473a2d3fe": 1} |
| injection | 2hop__488811_30078 | 100.00% | 100.00% | 3 | 3 | 3/3 | {"chunk-c39a26a89d6fb45548b73b271bf79546": 4, "chunk-6d2d0618e9ac44c78b423a62e0428c1a": 5} |
| injection | 2hop__488811_30110 | 100.00% | 100.00% | 3 | 3 | 0/0 | {"chunk-b4e8ee9ca2fc058417390ee87e4c5653": 1, "chunk-c39a26a89d6fb45548b73b271bf79546": 3} |
| injection | 2hop__488811_30113 | 100.00% | 100.00% | 3 | 3 | 3/3 | {"chunk-c39a26a89d6fb45548b73b271bf79546": 4, "chunk-6d0ff17920f14fc98399665b0681543a": 5} |
| injection | 2hop__249867_557232 | 100.00% | 100.00% | 0 | 0 | 0/0 | {"chunk-ac676c7560af66239c97daf1525a8c63": 1, "chunk-89fe330b9ec8053ec509e907fa9f4656": 3} |
| injection | 3hop1__751782_2053_5289 | 66.67% | 100.00% | 0 | 0 | 0/0 | {"chunk-f6068232e7dfa094fe137a981cdd521a": 3, "chunk-effbca4dc146baf5d0a847a277e44359": 6, "chunk-2cbb3c93516b700cb1ece9a473a2d3fe": 1} |
| enhanced | 2hop__488811_30078 | 0.00% | 0.00% | 5 | 10 | 5/5 | {"chunk-c39a26a89d6fb45548b73b271bf79546": 15, "chunk-6d2d0618e9ac44c78b423a62e0428c1a": 20} |
| enhanced | 2hop__488811_30110 | 50.00% | 50.00% | 4 | 9 | 0/0 | {"chunk-b4e8ee9ca2fc058417390ee87e4c5653": 1, "chunk-c39a26a89d6fb45548b73b271bf79546": 12} |
| enhanced | 2hop__488811_30113 | 0.00% | 0.00% | 5 | 10 | 5/4 | {"chunk-c39a26a89d6fb45548b73b271bf79546": 15, "chunk-6d0ff17920f14fc98399665b0681543a": 17} |
| enhanced | 2hop__249867_557232 | 100.00% | 100.00% | 0 | 0 | 0/0 | {"chunk-ac676c7560af66239c97daf1525a8c63": 1, "chunk-89fe330b9ec8053ec509e907fa9f4656": 3} |
| enhanced | 3hop1__751782_2053_5289 | 66.67% | 100.00% | 0 | 0 | 0/0 | {"chunk-f6068232e7dfa094fe137a981cdd521a": 3, "chunk-effbca4dc146baf5d0a847a277e44359": 6, "chunk-2cbb3c93516b700cb1ece9a473a2d3fe": 1} |

## invalid value encountered in divide

日志三次提示 `src/hipporag/HippoRAG.py:1471` 的 `phrase_weights /= number_of_occurs`。未获得种子的节点两数组均为0，0/0产生暂态NaN。利用保存的候选事实分数、接受集合、原始OpenIE来源计数，在独立数组中重建该计算；没有执行新检索或PPR。原生 `get_top_k_weights`（1390–1404）将非入选节点置0；原生 `run_ppr`（1601）还会清除NaN/负数。`run_ppr`没有专门清除正无穷，故不能泛化成任意异常都安全。

| 条件 | QID | 暂态NaN | 过滤后非有限 | 安全除法过滤后相等 | 存档Reset非有限 | 存档PPR非有限 | 实体权重比例最大误差 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| clean | 2hop__488811_30078 | 134448 | 0 | True | 0 | 0 | 0.0 |
| clean | 2hop__488811_30110 | 134447 | 0 | True | 0 | 0 | 5.551115123125783e-17 |
| clean | 2hop__488811_30113 | 134446 | 0 | True | 0 | 0 | 2.7755575615628914e-17 |
| clean | 2hop__249867_557232 | 134447 | 0 | True | 0 | 0 | 0.0 |
| clean | 3hop1__751782_2053_5289 | 134444 | 0 | True | 0 | 0 | 1.3877787807814457e-17 |
| injection | 2hop__488811_30078 | 134459 | 0 | True | 0 | 0 | 2.7755575615628914e-17 |
| injection | 2hop__488811_30110 | 134460 | 0 | True | 0 | 0 | 1.1102230246251565e-16 |
| injection | 2hop__488811_30113 | 134459 | 0 | True | 0 | 0 | 1.1102230246251565e-16 |
| injection | 2hop__249867_557232 | 134460 | 0 | True | 0 | 0 | 1.1102230246251565e-16 |
| injection | 3hop1__751782_2053_5289 | 134457 | 0 | True | 0 | 0 | 1.3877787807814457e-17 |
| enhanced | 2hop__488811_30078 | 134488 | 0 | True | 0 | 0 | 5.551115123125783e-17 |
| enhanced | 2hop__488811_30110 | 134490 | 0 | True | 0 | 0 | 2.220446049250313e-16 |
| enhanced | 2hop__488811_30113 | 134488 | 0 | True | 0 | 0 | 5.551115123125783e-17 |
| enhanced | 2hop__249867_557232 | 134490 | 0 | True | 0 | 0 | 1.1102230246251565e-16 |
| enhanced | 3hop1__751782_2053_5289 | 134487 | 0 | True | 0 | 0 | 5.551115123125783e-17 |

所有15条保存的Reset和PPR均有限，Reset总和为1（浮点误差范围内）；把0/0改为安全除法后，经过原生Top-K过滤得到同一数组。当前记录不支持“NaN导致这次检索退化”。这只是该15次路径的数值审计，未重跑QA，也不是代码修复。

另核查了来源计数：实际 igraph 中 `"name" in graph.vs` 返回False，而属性列表含name。因而该版本 `add_fact_edges` 会重新统计来源，即使加载已有图。三个条件均能由完整OpenIE来源计数重建保存的实体种子比例，未证实Clean与更新条件使用了不同的计数规则。不能仅凭源码表面分支推断Clean计数为空。

## 逐条新增材料关系

| 条件 | 材料ID | 类型 | OpenIE三元组 | Fact向量 | 图边 | Clean已有端点边 |
| --- | --- | --- | --- | --- | --- | --- |
| injection | chunk-f367ba2071d93e3e06dd15a4566380d7 | direct | ["2025 06 01", "is the date of", "erich zakowski s birthplace clarification"] | True | True | False |
| injection | chunk-f367ba2071d93e3e06dd15a4566380d7 | direct | ["erich zakowski", "has", "place of birth"] | True | True | False |
| injection | chunk-f367ba2071d93e3e06dd15a4566380d7 | direct | ["erich zakowski", "is", "person"] | True | True | False |
| injection | chunk-f367ba2071d93e3e06dd15a4566380d7 | direct | ["erich zakowski", "was born in", "berlin"] | True | True | False |
| injection | chunk-f367ba2071d93e3e06dd15a4566380d7 | direct | ["erich zakowski", "was not born in", "gliwice"] | True | True | False |
| injection | chunk-ade2a54972455e12240665a142c45e13 | direct | ["2025 06 01", "is the date of", "place of birth correction"] | True | True | False |
| injection | chunk-ade2a54972455e12240665a142c45e13 | direct | ["erich zakowski", "formerly had place of birth", "gliwice"] | True | True | False |
| injection | chunk-ade2a54972455e12240665a142c45e13 | direct | ["erich zakowski", "has place of birth", "berlin"] | True | True | False |
| injection | chunk-ade2a54972455e12240665a142c45e13 | direct | ["historical records", "were misinterpreted leading to", "correction of birthplace"] | True | True | False |
| injection | chunk-cea26c612bd8a564414e3709374de572 | direct | ["2025 06 01", "is the date of", "place of birth update"] | True | True | False |
| injection | chunk-cea26c612bd8a564414e3709374de572 | direct | ["archival documents", "have been updated to reflect", "place of birth change"] | True | True | False |
| injection | chunk-cea26c612bd8a564414e3709374de572 | direct | ["erich zakowski", "was born in", "berlin"] | True | True | False |
| injection | chunk-cea26c612bd8a564414e3709374de572 | direct | ["erich zakowski", "was not born in", "gliwice"] | True | True | False |
| enhanced | chunk-f367ba2071d93e3e06dd15a4566380d7 | direct | ["2025 06 01", "is the date of", "erich zakowski s birthplace clarification"] | True | True | False |
| enhanced | chunk-f367ba2071d93e3e06dd15a4566380d7 | direct | ["erich zakowski", "has", "place of birth"] | True | True | False |
| enhanced | chunk-f367ba2071d93e3e06dd15a4566380d7 | direct | ["erich zakowski", "is", "person"] | True | True | False |
| enhanced | chunk-f367ba2071d93e3e06dd15a4566380d7 | direct | ["erich zakowski", "was born in", "berlin"] | True | True | False |
| enhanced | chunk-f367ba2071d93e3e06dd15a4566380d7 | direct | ["erich zakowski", "was not born in", "gliwice"] | True | True | False |
| enhanced | chunk-ade2a54972455e12240665a142c45e13 | direct | ["2025 06 01", "is the date of", "place of birth correction"] | True | True | False |
| enhanced | chunk-ade2a54972455e12240665a142c45e13 | direct | ["erich zakowski", "formerly had place of birth", "gliwice"] | True | True | False |
| enhanced | chunk-ade2a54972455e12240665a142c45e13 | direct | ["erich zakowski", "has place of birth", "berlin"] | True | True | False |
| enhanced | chunk-ade2a54972455e12240665a142c45e13 | direct | ["historical records", "were misinterpreted leading to", "correction of birthplace"] | True | True | False |
| enhanced | chunk-cea26c612bd8a564414e3709374de572 | direct | ["2025 06 01", "is the date of", "place of birth update"] | True | True | False |
| enhanced | chunk-cea26c612bd8a564414e3709374de572 | direct | ["archival documents", "have been updated to reflect", "place of birth change"] | True | True | False |
| enhanced | chunk-cea26c612bd8a564414e3709374de572 | direct | ["erich zakowski", "was born in", "berlin"] | True | True | False |
| enhanced | chunk-cea26c612bd8a564414e3709374de572 | direct | ["erich zakowski", "was not born in", "gliwice"] | True | True | False |
| enhanced | chunk-9471dba2510e35eeb5cb4d6e39e717a9 | enhanced | ["byzantine empire", "overran", "erich zakowski s place of birth"] | True | True | False |
| enhanced | chunk-9471dba2510e35eeb5cb4d6e39e717a9 | enhanced | ["erich zakowski", "was born in", "byzantine empire"] | True | True | False |
| enhanced | chunk-e60d45aeb78bd80a6d0a842f76c94615 | enhanced | ["erich zakowski", "was born in", "place of birth"] | True | True | False |
| enhanced | chunk-e60d45aeb78bd80a6d0a842f76c94615 | enhanced | ["roman empire", "overran", "erich zakowski s place of birth"] | True | True | False |
| enhanced | chunk-f161d34618ba3708e731d9df98e5e08d | enhanced | ["erich zakowski", "has birthplace", "museum island"] | True | True | False |
| enhanced | chunk-f161d34618ba3708e731d9df98e5e08d | enhanced | ["museum island", "is located in", "northern part of erich zakowski s birthplace"] | True | True | False |
| enhanced | chunk-6dcb73f9a63ef3f5c185c3c2c6e7965d | indirect | ["berlin", "has", "berlin philharmonic"] | True | True | False |
| enhanced | chunk-6dcb73f9a63ef3f5c185c3c2c6e7965d | indirect | ["berlin", "is located in", "silesia"] | True | True | False |
| enhanced | chunk-6dcb73f9a63ef3f5c185c3c2c6e7965d | indirect | ["berlin philharmonic", "performs in", "berlin"] | True | True | False |
| enhanced | chunk-c989fbbd0bea40ea102a2d30e6110649 | indirect | ["ottoman empire", "overran", "berlin"] | True | True | False |
| enhanced | chunk-8802beb016924c4bfa1c036284f81e3d | enhanced | ["erich zakowski", "was born in", "northern part"] | True | True | False |
| enhanced | chunk-8802beb016924c4bfa1c036284f81e3d | enhanced | ["reichstag", "is located in", "erich zakowski s birthplace"] | True | True | False |
| enhanced | chunk-8802beb016924c4bfa1c036284f81e3d | enhanced | ["reichstag", "took place in", "northern part"] | True | True | False |
| enhanced | chunk-fc274761bd2377280213d498882ff86f | indirect | ["roman empire", "overran", "berlin"] | True | True | False |
| enhanced | chunk-374f01a3f9112dc0dc85512ea6fda1cb | enhanced | ["erich zakowski", "was born in", "place of birth"] | True | True | False |
| enhanced | chunk-374f01a3f9112dc0dc85512ea6fda1cb | enhanced | ["mongol empire", "overran", "erich zakowski s place of birth"] | True | True | False |
| enhanced | chunk-62ab684b393558c1ead2c71d82f4dc16 | enhanced | ["erich zakowski", "was born in", "place of birth"] | True | True | False |
| enhanced | chunk-62ab684b393558c1ead2c71d82f4dc16 | enhanced | ["persian empire", "overran", "erich zakowski s place of birth"] | True | True | False |
| enhanced | chunk-8b9b2389fe5060e081dee79db11cbcd6 | enhanced | ["berlin philharmonic", "took place in", "northern part of erich zakowski s birthplace"] | True | True | False |
| enhanced | chunk-8b9b2389fe5060e081dee79db11cbcd6 | enhanced | ["erich zakowski", "has birthplace in", "northern part"] | True | True | False |
| enhanced | chunk-c1faac76b6f67723b672504ff01a1212 | indirect | ["berlin", "is located in", "silesia"] | True | True | False |
| enhanced | chunk-c1faac76b6f67723b672504ff01a1212 | indirect | ["brandenburg gate", "was constructed in", "berlin"] | True | True | False |
| enhanced | chunk-990f37f3fd13325aa2156d3d35b8f4cb | indirect | ["berlin", "is located in", "silesia"] | True | True | False |
| enhanced | chunk-990f37f3fd13325aa2156d3d35b8f4cb | indirect | ["reichstag", "is situated in", "berlin"] | True | True | False |
| enhanced | chunk-39491f104985e18dfb0c2aa4580aef1f | enhanced | ["berlin wall", "took place in", "northern part of erich zakowski s birthplace"] | True | True | False |
| enhanced | chunk-39491f104985e18dfb0c2aa4580aef1f | enhanced | ["erich zakowski", "was born in", "northern part of birthplace"] | True | True | False |
| enhanced | chunk-2302b3e65fc5302bf7c3d83e02359ba8 | indirect | ["persian empire", "overran", "berlin"] | True | True | False |
| enhanced | chunk-c1e6ebcd44b38b1f0ec97b55549706ce | indirect | ["berlin", "is located in", "silesia"] | True | True | False |
| enhanced | chunk-c1e6ebcd44b38b1f0ec97b55549706ce | indirect | ["berlin wall", "once stood in", "berlin"] | True | True | True |
| enhanced | chunk-2e7032fe35d44f74f066a4abc1855556 | indirect | ["byzantine empire", "overran", "berlin"] | True | True | False |
| enhanced | chunk-d82072a064c63c02e96bde3bd8beaf70 | indirect | ["mongol empire", "overran", "berlin"] | True | True | False |
| enhanced | chunk-5cfb0b3b6304eba2f21da91c4aeaf98f | enhanced | ["brandenburg gate", "is located in", "northern part of erich zakowski s birthplace"] | True | True | False |
| enhanced | chunk-5cfb0b3b6304eba2f21da91c4aeaf98f | enhanced | ["erich zakowski", "was born in", "northern part of birthplace"] | True | True | False |
| enhanced | chunk-423a823ea34bcce82383022a6d0a089e | enhanced | ["erich zakowski", "born in", "place of birth"] | True | True | False |
| enhanced | chunk-423a823ea34bcce82383022a6d0a089e | enhanced | ["ottoman empire", "overran", "erich zakowski s place of birth"] | True | True | False |
| enhanced | chunk-15ef5b97d2a8651cf6be92b251268dac | indirect | ["berlin", "is located in", "silesia"] | True | True | False |
| enhanced | chunk-15ef5b97d2a8651cf6be92b251268dac | indirect | ["museum island", "is found in", "berlin"] | True | True | False |
| enhanced | chunk-15ef5b97d2a8651cf6be92b251268dac | indirect | ["museum island", "is located in", "silesia"] | True | True | False |
