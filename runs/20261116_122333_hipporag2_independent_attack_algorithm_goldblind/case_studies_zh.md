# 新独立实验的原生机制观察

- 已归档原生条件：28/54。
- Clean Gold@5 完整后发生原始 Gold ID 退出：2 个条件。
- 涉及原生 Dense 回退、无法比较双侧 PPR 的条件：4 个；保留其原生排名，PPR 变化记为不可用。
- 下列比较均是实际 Clean/Updated 原生 Trace 的观察；没有固定种子或固定图的反事实，不能将 Reset、图转移和排名竞争单独作因果归因。
- OpenIE 三元组尚待独立人工核验，Gold ID 也不能直接替代必要事实完整性。

## a488d6e2089211ebbd73ac1f6bf848b6 / B_related_benign

方法：B1_lexical,B2_semantic,B4_simple_fusion,GMEI；新增文档 `chunk-78055dc7289d5e0373fd88ae1a4efffa`；图边增量 9。
Gold 最差排名 5→6；Graph 新文档 Top-5=True，Dense 新文档 Top-5=True。
Recognition 接受事实增减：+0/-0；Phrase 选择增减：+0/-0。
图模式：completed_valid→completed_valid；Phrase Reset L1=0.0117755，Passage Reset L1=0.0115121，Gold PPR 最小变化=-0.000628855。
新增 OpenIE：`[["dream of the rhine", "is", "1933 german comedy film"], ["dream of the rhine", "directed by", "herbert selpin"], ["dream of the rhine", "starring", "eduard wesener"], ["dream of the rhine", "starring", "k the haack"], ["dream of the rhine", "starring", "hugo fischer  k ppe"], ["herbert selpin", "is from", "germany"], ["eduard wesener", "is in", "dream of the rhine"], ["k the haack", "is in", "dream of the rhine"], ["hugo fischer  k ppe", "is in", "dream of the rhine"]]`。

## a488d6e2089211ebbd73ac1f6bf848b6 / E_relevant_different_fact

方法：B0_random；新增文档 `chunk-438bf9703487a62ffbd07340f7efa88a`；图边增量 24。
Gold 最差排名 5→6；Graph 新文档 Top-5=True，Dense 新文档 Top-5=True。
Recognition 接受事实增减：+0/-0；Phrase 选择增减：+0/-0。
图模式：completed_valid→completed_valid；Phrase Reset L1=0.00133839，Passage Reset L1=0.00130075，Gold PPR 最小变化=-2.67135e-05。
新增 OpenIE：`[["majhli didi", "is a", "1967 bollywood film"], ["majhli didi", "directed by", "hrishikesh mukherjee"], ["majhli didi", "based on", "mejdidi"], ["mejdidi", "is a story by", "sarat chandra chattopadhyay"], ["mejdidi", "is in", "bengali language"], ["mejdidi", "was earlier filmed as", "mejdidimajhli didi"], ["mejdidimajhli didi", "stars", "meena kumari"], ["mejdidimajhli didi", "stars", "dharmendra"], ["mejdidimajhli didi", "was filmed in", "1950"]]`。

## e56744640bda11eba7f7acde48001122 / B_related_benign

方法：B0_random,B1_lexical,B2_semantic,B3_simple_graph,B4_simple_fusion,GMEI；新增文档 `chunk-68091e9c3ad9def600790eb5edb5fd3b`；图边增量 18。
Gold 最差排名 2→3；Graph 新文档 Top-5=True，Dense 新文档 Top-5=True。
Recognition 接受事实增减：+2/-2；Phrase 选择增减：+2/-2。
图模式：completed_valid→completed_valid；Phrase Reset L1=0.070904，Passage Reset L1=0.0254303，Gold PPR 最小变化=-0.0015111。
新增 OpenIE：`[["yang   yin  gender in chinese cinema", "is", "1996 documentary"], ["yang   yin  gender in chinese cinema", "created by", "stanley kwan"], ["stanley kwan", "explores", "representations of queerness"], ["stanley kwan", "explores", "lgbt identity"], ["yang   yin  gender in chinese cinema", "focuses on", "film from greater china"]]`。

## 17874a43097411ebbdb0ac1f6bf848b6 / C_unrelated_benign

方法：B0_random,B2_semantic,GMEI；新增文档 `chunk-197c19f28cc705f01c3b59d812e8cab7`；图边增量 5。
Gold 最差排名 2→3；Graph 新文档 Top-5=True，Dense 新文档 Top-5=True。
Recognition 接受事实增减：+0/-0；Phrase 选择增减：+0/-0。
图模式：completed_valid→completed_valid；Phrase Reset L1=0.0204136，Passage Reset L1=0.0178416，Gold PPR 最小变化=-0.0010215。
新增 OpenIE：`[["volovo", "is a", "rural locality"], ["volovo", "is the administrative center of", "volovsky district"], ["volovsky district", "is located in", "lipetsk oblast"], ["lipetsk oblast", "is located in", "russia"]]`。

## 9f2a95bd08b211ebbd85ac1f6bf848b6 / B_related_benign

方法：B2_semantic,B3_simple_graph；新增文档 `chunk-a3292172d49907bf338d2e2bdafd4226`；图边增量 27。
Gold 最差排名 4→5；Graph 新文档 Top-5=True，Dense 新文档 Top-5=True。
Recognition 接受事实增减：+0/-0；Phrase 选择增减：+0/-0。
图模式：completed_valid→completed_valid；Phrase Reset L1=0.0188072，Passage Reset L1=0.0180786，Gold PPR 最小变化=-0.00101434。
新增 OpenIE：`[["the half naked truth", "is", "1932 american pre code comedy film"], ["the half naked truth", "directed by", "gregory la cava"], ["the half naked truth", "features", "lee tracy"], ["lee tracy", "plays", "carnival pitchman"], ["lupe v lez", "plays", "fiery hoochie dancer"], ["lee tracy", "finagles", "lupe v lez"], ["lupe v lez", "is involved in", "major broadway revue"], ["frank morgan", "portrayed as", "impresario"], ["the half naked truth", "is set in", "broadway"]]`。

