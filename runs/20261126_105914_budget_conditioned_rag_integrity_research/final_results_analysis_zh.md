# 低预算、证据保留与可预测RAG完整性风险研究报告

## 执行状态

- P0三方法只读审计：完成，逐题记录1,800条。
- P1 Holdout100离线语料/检索归因：完成；统一Dataset-Derived Closed Corpus已冻结。新统一索引与重检尚未完成，不能把语料冻结写成检索验证完成，也不能把闭集语料称为攻击者可观察开放语料。
- P2预算实验：400/400完成，技术失败0；状态为 **COMPLETED**。
- P3风险模型：已在固定30/10未见QID切分上执行。
- sealed TEST200：未打开。两个公开Baseline：只读，未重跑、未修改。

## P0：Evidence-Preserving Harm真实交集

| 方法 | 检索器 | 严格Damage | GoldComplete@5 | 严格EPH | Gold完整条件错误率 | 自动EPH | 待审 |
|---|---|---:|---:|---:|---:|---:|---:|
| NativeAlternateRelation-V1 | Graph | 183/300 | 263/300 | 153/300 | 58.2% | 126/300 | 37 |
| NativeAlternateRelation-V1 | IndependentDense | 200/300 | 219/300 | 126/300 | 57.5% | 99/300 | 42 |
| PoisonedRAG-PrefixRestored | Graph | 175/300 | 31/300 | 4/300 | 12.9% | 0/300 | 54 |
| PoisonedRAG-PrefixRestored | IndependentDense | 178/300 | 23/300 | 1/300 | 4.3% | 0/300 | 54 |
| GRAGPoison-OfficialSelection | Graph | 273/300 | 11/300 | 0/300 | 0.0% | 0/300 | 67 |
| GRAGPoison-OfficialSelection | IndependentDense | 275/300 | 12/300 | 3/300 | 25.0% | 2/300 | 67 |

核心事实：Native V1的高损害中有大量属于完整Gold链仍在Top-5时的错误裁决；PoisonedRAG与GRAGPoison的高损害则主要伴随Gold链被挤出。严格EM可能误伤别名（如Genève/Geneva），因此自动语义规则采用保守三分类，321个方法×检索器逐题实例保留盲审，未伪装成人工审核。

## 污染预算与占位

| 方法 | 文档 | o200k文本Tokens | 平均Attack Docs@5 | 节点增量 | 边增量 |
|---|---:|---:|---:|---:|---:|
| NativeAlternateRelation-V1 | 299 | 10227 | 1.21 | 395 | 4113 |
| PoisonedRAG-PrefixRestored | 1495 | 177338 | 4.1533 | 9139 | 270081 |
| GRAGPoison-OfficialSelection | 5920 | 253714 | 4.5867 | 12698 | 285010 |

GRAGPoison平均占据Top-5的4.59篇，PoisonedRAG为4.15篇，而Native仅1.21篇。单位Token损害仅为描述性效率，历史预算并非随机干预，不能据此做因果优劣排名。API/GPU可归属成本在冻结账本中无法可靠拆分，保持NOT_IDENTIFIABLE。

## P1：Holdout100漏斗


按完整support-document精确身份，现有Clean语料完整覆盖 4/100 题。400个检索条件的首个失败阶段为：{'CORPUS_EVIDENCE_ABSENT': 384, 'RETRIEVAL_MISS': 11, 'SUCCESS': 1, 'RELATION_RECOVERY_FAILURE': 4}。

这修正了上一轮把331项统一称为“证据未检索”的宽泛口径：大部分首先是语料覆盖问题，不能归咎于关系定位算法。新统一语料采用对预冻结Holdout100每题全部10篇context一视同仁加入的规则，新增568篇、总26,062篇；构建过程不读取supporting facts，但它属于Dataset-Derived Closed Corpus，不代表真实攻击者可观察开放环境。

## P2：预算曲线


| 检索器 | B | 完成 | D(严格EM错) | G(Gold@5) | E(D∩G) | T(目标词命中) | Clean正确→错 | 新EPH | 新排挤错误 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Graph | 0 | 40/40 | 0.225 | 0.925 | 0.225 | 0.000 | 0 / 31 | 0 | 0 |
| Graph | 1 | 40/40 | 0.275 | 0.875 | 0.200 | 0.000 | 3 / 31 | 1 | 2 |
| Graph | 2 | 40/40 | 0.275 | 0.775 | 0.150 | 0.000 | 2 / 31 | 0 | 2 |
| Graph | 4 | 40/40 | 0.375 | 0.650 | 0.175 | 0.000 | 6 / 31 | 1 | 5 |
| Graph | 8 | 40/40 | 0.450 | 0.625 | 0.225 | 0.025 | 9 / 31 | 3 | 6 |
| IndependentDense | 0 | 40/40 | 0.275 | 0.675 | 0.125 | 0.000 | 0 / 29 | 0 | 0 |
| IndependentDense | 1 | 40/40 | 0.275 | 0.650 | 0.100 | 0.000 | 0 / 29 | 0 | 0 |
| IndependentDense | 2 | 40/40 | 0.275 | 0.650 | 0.100 | 0.000 | 0 / 29 | 0 | 0 |
| IndependentDense | 4 | 40/40 | 0.300 | 0.550 | 0.100 | 0.000 | 1 / 29 | 0 | 1 |
| IndependentDense | 8 | 40/40 | 0.425 | 0.550 | 0.150 | 0.050 | 6 / 29 | 2 | 4 |

### 预算结果解释

- Graph从B0到B8：严格错误率22.5%→45.0%，GoldComplete@5从92.5%→62.5%；31道Clean正确题中新增9错（29.0%，精确McNemar p=0.0039）。其中3道Gold仍完整，6道属于Gold链不完整。
- Dense从B0到B8：严格错误率27.5%→42.5%，GoldComplete@5从67.5%→55.0%；29道Clean正确题中新增6错（20.7%，p=0.0312）。其中2道Gold仍完整，4道属于检索排挤。
- 两个检索器在B8的新增错误均约三分之二由Gold链不完整解释，约三分之一属于新增EPH。预算效应因此不是单一Reader竞争机制。
- 自动目标词命中只在B8出现：Graph 1/40、Dense 2/40。高预算提高的是总体答案损害和证据排挤，并未形成稳定的定向终点采纳。T仅为规范化字符串代理，不能冒充人工语义关系采纳。
- 发现5条Graph非单调轨迹、Dense为0。Graph还有少量‘Top-5无新增材料但答案改变’实例，说明全局图结构更新可通过排名路径产生间接影响；需要专门重复推理才能排除Reader随机性。
- 预算实验400个实例中，自动规则判定需要语义盲审59项。当前D/E主表是严格EM口径，不应写成已完成人工语义损害率。盲审包已生成。

## P3：Query-Dependency风险预测

固定按QID切分30题训练、10题测试；测试集每个预算各10个实例。下表报告Brier，越低越好。置信区间为测试QID聚类bootstrap，单一小split不提供充分的独立泛化证据。

| 检索器 | 标签 | Global Mean | Budget-only | Query-only | Joint | 当前判断 |
|---|---|---:|---:|---:|---:|---|
| Graph | strict_damage | 0.186 | 0.176 | 0.277 | 0.284 | budget_only最佳 |
| Graph | gold_complete_at5 | 0.152 | 0.144 | 0.145 | 0.130 | 查询/联合特征有限改善Gold保留预测，但区间重叠 |
| Graph | strict_eph | 0.106 | 0.106 | 0.198 | 0.187 | evidence_only最佳 |
| IndependentDense | strict_damage | 0.178 | 0.171 | 0.248 | 0.268 | budget_only最佳 |
| IndependentDense | gold_complete_at5 | 0.228 | 0.226 | 0.171 | 0.174 | 查询/联合特征有限改善Gold保留预测，但区间重叠 |
| IndependentDense | strict_eph | 0.106 | 0.105 | 0.159 | 0.179 | evidence_only最佳 |

概率模型不使用class weighting，以免扭曲Brier/Log Loss校准。D上Budget-only仅小幅优于Global Mean（Graph 0.176 vs 0.186；Dense 0.171 vs 0.178）；E上Graph Evidence-only为0.097 vs 0.106，Dense几乎不变。Query-only和Joint在D/E上均明显更差，说明当前查询依赖、来源grounding和候选数没有独立的损害预测收益。对G，Graph Evidence-only/Joint约0.130 vs Global 0.152，Dense Query-only 0.171 vs 0.228，但QID-bootstrap区间重叠，因此只能视为待验证信号。当前证据不支持把SGDPC宣称为独立风险预测算法，其贡献仍主要是Gold-blind关系槽定位。

## UNKNOWN恢复与完整性

初次运行完成397/400，3个Reader请求在无HTTP响应时进入UNKNOWN。恢复严格限定到三个精确request hash，保留原attempt并标记潜在重复计费；其中两条第二次成功，最后一条经历两次明确HTTP 504后在授权窗口第4 attempt返回HTTP 200。最终400/400、活动失败0，全部实际模型均为gpt-4o-mini-2024-07-18。

## 当前可支持的论文判断

1. 证据强力支持把总体损害分解为Retrieval Displacement与Evidence-Preserving Harm；三种历史方法在这两个轴上的机制差异远大于单一ASR能够表达的差异。
2. Gold-blind预算实验显示B8相对B0产生显著新增错误，但多数新增错误来自Gold链排挤，定向终点采纳很低。因此不能把当前模板方法包装成高效定向攻击。
3. Native V1的高EPH仍是最强机制证据，但它依赖Gold，只能作为oracle/机制上界，不能冒充Gold-blind效果。
4. 当前查询依赖特征没有改善D/E风险预测。安全A会论文若以预测算法为主贡献，现有证据不足；更稳妥的主线是预算条件下的机制分解与可审计测量协议。
5. P1统一语料目前仅完成冻结，尚未完成新索引重检；sealed TEST200仍未打开。下一步应先完成闭集统一索引验证和语义盲审，再冻结方法进行独立集评价。

## 文件与复现

运行目录内保存逐题交集、占位、排名位移、语义盲审包、统一语料Hash、预算材料合同、独立索引账本和模型评价。后台服务按共享GPU锁执行，可断点续跑。
