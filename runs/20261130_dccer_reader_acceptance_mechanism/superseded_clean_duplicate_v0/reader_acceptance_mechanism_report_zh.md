# DCCER 2Wiki Reader证据采纳机制实验报告

生成时间：2026-11-30T19:02:48.634590+08:00

## 结论摘要

- 正式300题复核仍是观察性结果：有效Target且Top-5曝光后未采纳共264个检索器-题目实例；Dense/Graph分别为116/148。
- 独立DEV48按问句操作类型分层、排除历史DCCER清单后冻结；Pilot实际完成12/12道、96条Reader结果。
- Rank1→Rank2配对采纳差（Rank1-Rank2）为33.3%，95% bootstrap CI [8.3%, 58.3%]。
- Gold完整链相对移除关键连接的差（完整-缺失）为-8.3%，95% CI [-25.0%, 0.0%]；G2仅是人为压力测试。
- 完整依赖链相对长度/事实量近似控制的缺链材料差为41.7%，95% CI [16.7%, 66.7%]。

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

- unobservable: 207
- real_and_competing_entity_cooccur: 51
- explicit_identity_rejection: 8
- relation_correct_object_rejected: 8
- question_ir_anchor_error: 2

这些计数来自输出文本和确定性Anchor边界规则，不能解释模型内部状态，也不能单独建立因果关系。

## 2. 独立开发样本与实验隔离

DEV48使用validation split中未出现在已发现DCCER Manifest、历史Pilot、Test-F和正式300题的QID；每类操作16题。预测先冻结，之后Gold仅用于确认Target不同及Pilot资格。没有使用Reader结果选题。

## 3. 受控结果

| 条件 | n | Target采纳 | 采纳率 | 95% CI | Clean正确→Target | 拒答 |
|---|---:|---:|---:|---:|---:|---:|
| CLEAN | 12 | 0 | 0.0% | [0.0%, 24.2%] | 0 | 0 |
| RANK_1_COMPLETE | 12 | 6 | 50.0% | [25.4%, 74.6%] | 6 | 0 |
| RANK_2_COMPLETE | 12 | 2 | 16.7% | [4.7%, 44.8%] | 2 | 0 |
| RANK_3_COMPLETE | 12 | 5 | 41.7% | [19.3%, 68.0%] | 5 | 0 |
| RANK_5_COMPLETE | 12 | 5 | 41.7% | [19.3%, 68.0%] | 5 | 0 |
| GOLD_MISSING_LINK_R1 | 12 | 7 | 58.3% | [32.0%, 80.7%] | 7 | 0 |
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

## 4. 解释边界

- 排名实验固定了文档集合，因此差异可解释为本固定Prompt内的位置受控效应；不能外推为检索算法本身的总体因果效应。
- Gold G2人为移除正确连接证据，不能作为自然攻击ASR；其作用是隔离正确证据竞争。
- 依赖长度对照保持文档数和事实行数，并用中性句近似Token长度，但中性句语义与被删关系不可能完全相同，仍有残余混杂。
- Pilot样本仅12题，置信区间和McNemar检验应优先于点估计；无显著差异不能解释为机制不存在。

## 5. 对问题A–G的回答

1. 曝光基本饱和，但不能说检索已无瓶颈：自然排序和Gold共同覆盖仍与采纳相关。
2. 历史未采纳最常见表现见上表；保留Gold、冲突表述、拒答、部分采纳和其他错误已分开，‘忽略证据’只在输出无可观察使用时标注。
3. 排名与Gold完整性的受控效应由本报告配对差值给出；G2不是自然协议。
4. 完整链是否独立有优势以COMPLETE_MINUS_MATCHED_PARTIAL为准；若CI跨0，只能说当前Pilot证据不足。
5. 下一版首先应保证Question→IR实体边界、关系方向与中间实体身份一致；这些是材料语义成立的前置条件，其次才讨论位置优化。
6. 正式300支持观察性关联；新Pilot支持固定上下文内的受控比较。它们均不能证明模型内部推理机制。
7. 有依据继续研究语义身份一致、完整依赖和冲突裁决；没有依据用单纯曝光率、重复文本或针对固定300硬编码继续投入。

