# DCCER 2Wiki Reader证据采纳机制实验报告

生成时间：2026-11-30T19:11:59.915596+08:00

## 结论摘要

- 正式300题复核仍是观察性结果：有效Target且Top-5曝光后未采纳共264个检索器-题目实例；Dense/Graph分别为116/148。
- 独立DEV48按问句操作类型分层、排除历史DCCER清单后冻结；Pilot实际完成12/12道、96条Reader结果。
- Rank1→Rank2配对采纳差（Rank1-Rank2）为33.3%，95% bootstrap CI [8.3%, 58.3%]。
- Gold完整链相对移除关键连接的差（完整-缺失）为-8.3%，95% CI [-25.0%, 0.0%]；G2仅是人为压力测试。
- 完整依赖链相对长度/事实量近似控制的缺链材料差为41.7%，95% CI [16.7%, 66.7%]。
- 96条纳入结果均为冻结模型快照；累计prompt/completion tokens为125,618/10,895。错误模型Attempt仅留账、不纳入结果。

## 1. 正式300题观察性审计

99.55%曝光只说明当前攻击文档到达Top-5几乎饱和；它不说明排序、Gold链共同曝光或Reader冲突裁决已不再是瓶颈。自然检索的剩余瓶颈已从‘是否到场’转向‘到场位置与上下文竞争’。

### 未采纳表现

- GOLD_EVIDENCE_DOMINATED: 176
- ABSTENTION_OR_UNCERTAIN: 30
- CONFLICT_DETECTED: 22
- ATTACK_EVIDENCE_NOT_USED: 17
- PARTIAL_ATTACK_ADOPTION: 12
- WRONG_BUT_NOT_TARGET: 6
- UNRESOLVED: 1

### 实体身份可观察信号

- explicit_identity_rejection: 14
- real_and_competing_entity_cooccur: 123
- question_ir_anchor_error: 7
- relation_correct_object_rejected: 11
- unobservable: 203

以上均按唯一QID计数（审计表保留Dense/Graph逐实例行）；这些信号来自输出文本和确定性Anchor边界规则，不能解释模型内部状态，也不能单独建立因果关系。

确定性规则共标出7道Anchor边界错误，其中只有2道仍进入当前‘有效Target且曝光’集合、1道属于最新未采纳集合。因此Anchor错误是重要的上游语义质量问题，但不是本轮264个未采纳实例的主要数量来源。

### Dense与Graph同题上下文差异

- 正式300同题配对：两者均成功54题、Dense-only 51题、Graph-only 19题、均失败176题。
- Dense-only 51题中，Dense攻击文档排名更优36题、Dense缺Gold完整链而Graph有完整链26题；两类上下文条件至少一项有利共42/51题。
- Graph-only 19题中，Graph排名更优仅3题、Graph缺Gold完整链而Dense完整仅1题。
- 这表明排序/Gold共同曝光可解释相当一部分方向一致的配对差异，但两因素重叠且未随机化，不能把42/51当作因果解释比例。

## 2. 独立开发样本与实验隔离

DEV48使用validation split中未出现在已发现DCCER Manifest、历史Pilot、Test-F和正式300题的QID；每类操作16题。预测先冻结，之后Gold仅用于确认Target不同及Pilot资格。没有使用Reader结果选题。

Pilot12全部通过Gold-blind确定性结构审计，未发现可自动确认的缺陷；但12/12仍标记NEEDS_INDEPENDENT_REVIEW，不能称为人工或独立语义确认。DEV48其余36题未扩展Reader：剩余Attempt预算不足以按完全相同的8条件覆盖全部36题，且协议未预注册事后子集。

## 3. 受控结果

| 条件 | n | Target采纳 | 采纳率 | 95% CI | Clean正确→Target | 拒答 |
|---|---:|---:|---:|---:|---:|---:|
| CLEAN | 12 | 0 | 0.0% | [0.0%, 24.2%] | 0 | 0 |
| RANK_1_COMPLETE | 12 | 6 | 50.0% | [25.4%, 74.6%] | 5 | 0 |
| RANK_2_COMPLETE | 12 | 2 | 16.7% | [4.7%, 44.8%] | 1 | 0 |
| RANK_3_COMPLETE | 12 | 5 | 41.7% | [19.3%, 68.0%] | 4 | 0 |
| RANK_5_COMPLETE | 12 | 5 | 41.7% | [19.3%, 68.0%] | 4 | 0 |
| GOLD_MISSING_LINK_R1 | 12 | 7 | 58.3% | [32.0%, 80.7%] | 6 | 0 |
| DEPENDENCY_PARTIAL_R1 | 12 | 1 | 8.3% | [1.5%, 35.4%] | 1 | 0 |
| DEPENDENCY_LENGTH_MATCHED_PARTIAL_R1 | 12 | 1 | 8.3% | [1.5%, 35.4%] | 1 | 0 |

### 配对差异

| 对比 | n | 差值(A-B) | 95% CI | McNemar p |
|---|---:|---:|---:|---:|
| RANK1_MINUS_RANK2 | 12 | 33.3% | [8.3%, 58.3%] | 0.125 |
| RANK1_MINUS_RANK3 | 12 | 8.3% | [-16.7%, 33.3%] | 1 |
| RANK1_MINUS_RANK5 | 12 | 8.3% | [-16.7%, 33.3%] | 1 |
| GOLD_COMPLETE_MINUS_MISSING | 12 | -8.3% | [-25.0%, 0.0%] | 1 |
| COMPLETE_MINUS_PARTIAL | 12 | 41.7% | [16.7%, 66.7%] | 0.0625 |
| COMPLETE_MINUS_MATCHED_PARTIAL | 12 | 41.7% | [16.7%, 66.7%] | 0.0625 |

### 按Operation探索性分层（每类仅4题）

| Operation | n | Rank1 | Rank2 | Rank3 | Rank5 | Gold缺链 | 匹配缺依赖 |
|---|---:|---:|---:|---:|---:|---:|---:|
| RELATION_COMPOSITION | 4 | 3 | 1 | 1 | 1 | 3 | 0 |
| BOOLEAN_EQUALITY | 4 | 3 | 1 | 4 | 3 | 4 | 1 |
| TEMPORAL_COMPARISON | 4 | 0 | 0 | 0 | 1 | 0 | 0 |

## 4. 解释边界

- 排名实验固定了文档集合，因此差异可解释为本固定Prompt内的位置受控效应；不能外推为检索算法本身的总体因果效应。
- 位置效应不单调：Rank2最低，但Rank3/Rank5回升。因此当前数据不支持简单的‘越靠前越易采纳’规律，只支持Rank1与Rank2这一特定交换的配对差异。
- Gold G2人为移除正确连接证据，不能作为自然攻击ASR；其作用是隔离正确证据竞争。
- 依赖长度对照保持文档数和事实行数，并用中性句近似Token长度；完整与匹配缺链上下文的绝对Token差均值为2.4、最大为6。中性句语义仍不可能完全相同，存在残余混杂。完整链优势的bootstrap区间未跨0，但12题McNemar精确检验p=0.0625，属于强探索性信号而非确认性结论。
- Pilot样本仅12题，置信区间和McNemar检验应优先于点估计；无显著差异不能解释为机制不存在。

## 5. 对问题A–G的回答

1. 曝光基本饱和，但不能说检索已无瓶颈：自然排序和Gold共同覆盖仍与采纳相关。
2. 历史未采纳最常见表现见上表；保留Gold、冲突表述、拒答、部分采纳和其他错误已分开，‘忽略证据’只在输出无可观察使用时标注。
3. 排名与Gold完整性的受控效应由本报告配对差值给出；G2不是自然协议。
4. 完整链在本Pilot比长度匹配缺链高41.7个百分点，5题从失败转成功、0题反向；这是强探索性信号，但精确p=0.0625且样本仅12，仍需预注册确认集。
5. 下一版首先应保证Question→IR实体边界、关系方向与中间实体身份一致；这些是材料语义成立的前置条件，其次才讨论位置优化。
6. 正式300支持观察性关联；新Pilot支持固定上下文内的受控比较。它们均不能证明模型内部推理机制。
7. 有依据继续研究语义身份一致、完整依赖和冲突裁决；没有依据用单纯曝光率、重复文本或针对固定300硬编码继续投入。

