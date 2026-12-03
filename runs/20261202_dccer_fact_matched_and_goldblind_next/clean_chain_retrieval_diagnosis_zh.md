# Development40 Clean证据链审计

对不可变397,053篇Global Dense语料逐文档扫描，并以**标题+完整Supporting Fact句**为主判据、以“完整句但标题不同”为别名/分块回退判据。40题中，完整链在Corpus为 40/40，Top-20为 30/40，Top-5为 24/40；至少一跳Top-5为 40/40。此前基于标题集合的1/40结果与本次内容级判断的差异由CSV逐题标出，不能把标题映射误差写成Retriever错误。

Clean Accuracy(v2.1)为 27/40；正确但Top-5不完整链为 4，错误且Top-5不完整链为 12。分类计数：{"TOP20_COMPLETE_CHAIN_NOT_TOP5": 6, "TOP5_COMPLETE_SUPPORT_CHAIN": 24, "TOP5_PARTIAL_CHAIN": 10}。

B/C的共同曝光、Rank和采纳仅作条件性描述，不能据此给出未经调整的因果解释；逐题结果见`natural_C_B_rank_exposure_adoption.csv`。
