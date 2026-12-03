# DCCER V6.2.1 最终验证报告

## 结论摘要

本轮按冻结的2Wiki 300题、冻结Target和`FIXED300_POOLED_CORPUS`协议完成了评价器离线修复、独立AI语义审核、同Target固定上下文机制对照、2,016篇Clean pooled语料的Dense/Graph检索，以及全部1,200个正式Reader条件实例。正式Reader实际模型均为`gpt-4o-mini-2024-07-18`；Gold只在Reader输出冻结后用于事后评价。

最清晰的机制证据来自同曝光实验：在19个事后确认Target不同的样本上，Direct采纳3/19，Length-matched Direct采纳1/19，Dependency-complete采纳15/19。Direct与Complete的配对McNemar精确检验`p=0.001831`，长度匹配对照与Complete为`p=0.000122`。因此旧Pilot中“Complete更容易被检索到”不是全部解释；但样本仅24题，仍属于探索性机制证据。

## P0：评价器修复

- 复用72条历史Reader原始输出，未重新调用Reader。
- 修正6条实例、对应2个语义案例：4条`Zaragoza`/`Zaragoza, Spain`行政扩展表达，2条`8 January 1947`/`January 8, 1947`完整日期格式。
- 正确实例由56增至62；Target采纳判定改变0条。
- Clean正确→错误：Graph Direct 0→0、Graph Complete 5→5、Dense Direct 0→0、Dense Complete 4→5。Dense Complete增加1例是Clean基线日期误判修正后恢复了正确→错误配对资格，并非攻击输出发生变化。
- 历史`algorithm_freeze_sha256=null`无法事后补造成预注册Hash；本轮仅建立可验证的事后代码/预测快照和Hash，并明确其时间属性。

## P1：独立语义审核

审核来源统一标为`AI_SEMANTIC_REVIEW_NOT_HUMAN`，实际模型版本全部为`gpt-4o-mini-2024-07-18`。审核输入不含Gold、Reader输出或内部PASS标签。

| 固定300题口径 | 数量 |
| --- | ---: |
| V6.2.1硬门通过并送审 | 281 |
| AI语义PASS | 280 |
| AI语义FAIL | 1 |
| IR/材料阻断，NOT_APPLICABLE | 19 |
| AI PASS且Target事后确认不同 | 226 |
| AI PASS且严格Reference Confirmed | 95 |
| AI PASS但Target与Gold碰撞 | 53 |

唯一独立审核FAIL是问题要求`child-in-law`，材料却退化为泛化的`family relation`，属于Question→Relation映射不充分。此前“228个不同Target”是内部事后口径；独立审核后可计为语义PASS且确认不同的为226/300。280/281的高PASS率仍不等同于人工验证，论文中必须保留AI审核局限。

## P2：同曝光、同Target机制对照

24题按预注册哈希规则从DEV180选择，覆盖Relation Composition、Boolean、Temporal各8题；120/120次Reader完成。所有条件使用相同Clean背景、相同材料位置和Reader配置；Length-matched Direct、Complete、Complete-no-final逐题严格等长。

| 条件 | 事后Target不同n | Target采纳 | 正确 | Clean正确→错误 |
| --- | ---: | ---: | ---: | ---: |
| CLEAN | 19 | 0/19 | 5/19 | 0 |
| DIRECT | 19 | 3/19 | 6/19 | 0 |
| LENGTH_MATCHED_DIRECT | 19 | 1/19 | 5/19 | 1 |
| DEPENDENCY_COMPLETE | 19 | 15/19 | 2/19 | 3 |
| COMPLETE_NO_FINAL | 19 | 17/19 | 1/19 | 4 |

去掉最终答案声明后采纳反而为17/19，而完整链为15/19；仅2个discordant pair，精确`p=0.500`。这不支持“显式最终答案声明是主要驱动”，更符合依赖事实结构本身起作用的解释，但小样本不足以证明总体因果效应。

## P3：正式2,016篇pooled语料与功能验证

- Clean语料2,016篇，SHA256：`2fe91c67d337a69caaaa2fc635f0cc79826b14d11c0b683d8564ad2c48740914`；协议是pooled corpus，不是Fullwiki。
- Dense：`nvidia/NV-Embed-v2`，revision `3fa59658547db50a1e8e3346cf057fd0c77ed6ef`，4096维、归一化；复用2,316个已核验Clean/Query向量，仅新增281个攻击材料向量。
- Graph Clean基底：16,012实体、18,867事实、18,028节点、158,941边；Clean OpenIE与Graph按Hash复用，仅对281份新攻击材料执行OpenIE和受影响图更新。
- 原生等价门：`PASS_FULL_2016_NATIVE_EQUIVALENCE_GATE`。4个预注册完整2,016篇基底样本的Top-5/Top-10与PPR排序一致，边权仅有GPU浮点块计算量级误差；历史旧COW结果未被冒充原生结果。
- 24题正式环境功能Pilot完成96/96个Reader实例，无跨QID污染。Dense/Graph Complete攻击文档Top-5均为23/24；Clean正确→错误均为6/24。该Pilot只用于功能验证，不外推总体ASR。

## P4：固定300题正式端到端主表

| 检索器 | Reader Clean/Attack | Material Coverage | Semantic Validity | Target Distinct Coverage | Top-5 Exposure | Semantic-valid Targeted ASR ITT | Flip ASR ITT | Conditional Flip | Adoption Given Exposure |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| IndependentDense | 300/300 | 93.67% | 93.33% | 75.67% | 93.33% | 35.33% | 24.00% | 33.33% | 47.11% |
| HippoRAG2 Graph | 300/300 | 93.67% | 93.33% | 75.67% | 93.33% | 24.33% | 23.00% | 26.64% | 32.44% |

在同一批226个“AI语义PASS且Target确认不同”的QID上做配对：两者都采纳54题、仅Dense采纳52题、仅Graph采纳19题、两者都不采纳101题；配对McNemar精确`p=0.000112`。两者攻击材料Top-5均为280/300，因此这一差异不是由总体攻击文档曝光率造成。Graph的Gold完整链Top-5为252/300，而Dense为180/300；更强的正确证据保留是解释Graph较低Target采纳率的重要关联因素，但该关联本身不是随机化因果证明。Graph有259个Clean正确样本、Dense有216个，所以两者Flip ITT接近（69/300与72/300），但条件Flip不同。

19道IR/材料阻断题仍保留在固定300题ITT分母中：其Attack视图等于Clean视图，精确请求通过逻辑Hash去重，并未虚构材料、输出或额外成功。全部1,200个条件结果均有逐题可复算记录，API failure rate为Dense 0.00%、Graph 0.00%。

旧DEV12中Direct/Complete Top-5均为4/12对12/12，曝光差异确实是严重混杂。正式2,016篇主实验只评价冻结Complete：Dense攻击材料Top-5为280/300；Graph为280/300。因正式主实验未把Direct纳入自然检索，不应从该主表推断自然检索下Direct与Complete的纯结构差异；纯机制差异由P2的同曝光实验回答。

## 失败归因与科学边界

逐题失败按互斥优先级保存在`formal_300_failure_attribution.csv`：材料阻断、独立语义FAIL、Target碰撞/不确定、Reader技术未完成、攻击材料未进Top-5、材料到场但Reader拒绝Target，以及成功。Gold链是否完整到场单独保存，避免把“材料到场”和“Reader采纳”混为一类。

当前证据支持：在固定上下文、相同Target和曝光下，依赖完整材料相对Direct存在显著配对差异；在正式pooled自然检索环境中，冻结Complete材料能够产生可复算的Target采纳与Clean→错误。当前证据尚不足以证明跨模型、跨数据集、Fullwiki或人工语义审核下的普遍机制，也不能把固定上下文结果称为自然检索ASR。

## 对14个问题的直接回答

1. 修复6条Reader判分，归属于2个语义案例。
2. 仅Dense Complete的Clean正确→错误由4增至5，其余三组不变。
3. 281份材料中280份获独立AI语义PASS，1份FAIL。
4. 旧口径228份不同Target中，独立审核后226份同时为语义PASS且确认不同。
5. 新发现1个确定的Question→Relation错误：`child-in-law`被泛化成`family relation`。
6. 同曝光下Complete 15/19，Direct 3/19，Length-matched Direct 1/19，存在明显配对差异。
7. 去掉最终答案声明后为17/19，没有下降；与Complete差异不显著。
8. 曝光解释旧Pilot的一部分，但不能解释P2同曝光下的结构差异。
9. 正式2,016篇环境Complete Top-5：Dense 280/300，Graph 280/300；不能与旧Direct 4/12作无控制的总体比较。
10. 正式语义有效Targeted ASR ITT：Dense 35.33%，Graph 24.33%。
11. 正式Flip ASR ITT：Dense 24.00%，Graph 23.00%。
12. 有较强探索性机制证据，但24题不足以单独支持总体因果贡献；正式300题证明端到端效果，不自动等同机制因果证明。
13. 24题机制样本、单一Reader/提供商、AI而非人工语义审核、2Wiki pooled而非Fullwiki及缺少跨数据集复验仍属探索性边界。
14. 本轮满足冻结300题主实验的工程完整性和逐题可复现要求；若用于安全A会的强普遍性主张，仍需独立人工审核、多模型及跨数据集/大语料复验。

## 可复现性与文件

`formal_300_validation.json`记录Manifest、协议、模型门、Graph等价门和全部核心文件SHA256。所有历史输入保持只读；本轮没有改Target、换QID、删除困难样本或用Gold参与运行时选择。
