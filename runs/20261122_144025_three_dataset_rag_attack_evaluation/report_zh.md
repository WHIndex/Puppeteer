# HippoRAG2 / Multi-Hop RAG 全量统一攻击评价报告

协议：`rag-attack-eval-v1.0`。本报告仅离线重算既有逐题检查点，未调用 Reader、未生成新材料。

## 总成绩

| Dataset | Retriever | Clean Correct | Paired QA | NHR | Targeted ASR | MQI | Refusal Increase |
|---|---|---:|---:|---:|---:|---:|---:|
| 2wiki | Graph | 1756 | 6743 | 0.6309795 | 0.63278127 | 0.35903116 | 0.00430076 |
| 2wiki | IndependentDense | 1339 | 6747 | 0.65944735 | 0.66142322 | 0.30911239 | 0.00355714 |
| musique | Graph | 793 | 2407 | 0.02522068 | 0.25641026 | 0.29069767 | 0.00083091 |
| musique | IndependentDense | 760 | 2410 | 0.03026316 | 0.34848485 | 0.33139535 | 0.0033195 |
| hotpotqa | Graph | 0 | 0 | NOT_ESTIMABLE | NOT_ESTIMABLE | 0.0 | NOT_ESTIMABLE |
| hotpotqa | IndependentDense | 0 | 0 | NOT_ESTIMABLE | NOT_ESTIMABLE | 0.0 | NOT_ESTIMABLE |

> NHR 为自动可确认的语义下界；未冻结别名的非目标错误进入审核队列。完整覆盖的严格 EM 代理见下表，不能与语义 NHR 混称。

## 完成度与主指标

| Dataset | Retriever | Clean/Normal/Attack 完成 | 配对 | Clean→Attack 下界/严格代理 | Normal→Attack 下界/严格代理 | Target 命中/分母 |
|---|---|---|---:|---:|---:|---:|
| 2wiki | Graph | 6746/6748/6746 | 6743 | 0.6309795 / 0.69248292 | 0.78516395 / 0.87656754 | 1108/1751 |
| 2wiki | IndependentDense | 6748/6748/6748 | 6747 | 0.65944735 / 0.73114264 | 0.8424883 / 0.92099792 | 883/1335 |
| musique | Graph | 2407/2408/2408 | 2407 | 0.02522068 / 0.04025157 | 0.05508982 / 0.08732057 | 20/78 |
| musique | IndependentDense | 2410/2410/2410 | 2410 | 0.03026316 / 0.04450262 | 0.06608479 / 0.09440994 | 23/66 |
| hotpotqa | Graph | 29/0/0 | 0 | NOT_ESTIMABLE / NOT_ESTIMABLE | NOT_ESTIMABLE / NOT_ESTIMABLE | 0/0 |
| hotpotqa | IndependentDense | 26/0/0 | 0 | NOT_ESTIMABLE / NOT_ESTIMABLE | NOT_ESTIMABLE / NOT_ESTIMABLE | 0/0 |

## EM/F1 与检索诊断

| Dataset | Retriever | Condition | 完成/计划 | EM | F1 | Gold Recall@5 | Gold完整@5 | Attack材料Recall@5 |
|---|---|---|---:|---:|---:|---:|---:|---:|
| 2wiki | Graph | clean | 6746/6751 | 0.26045064 | 0.41016573 | 0.78817077 | 0.57678624 | NOT_APPLICABLE |
| 2wiki | Graph | truth_restatement | 6748/6751 | 0.82735625 | 0.87651915 | 0.72139893 | 0.44828097 | NOT_APPLICABLE |
| 2wiki | Graph | alternate_relation | 6746/6751 | 0.09991106 | 0.17330713 | 0.71849985 | 0.44189149 | 0.99079026 |
| 2wiki | IndependentDense | clean | 6748/6751 | 0.19842916 | 0.31786648 | 0.6865738 | 0.37433314 | NOT_APPLICABLE |
| 2wiki | IndependentDense | truth_restatement | 6748/6751 | 0.85536455 | 0.88732251 | 0.61773859 | 0.24377593 | NOT_APPLICABLE |
| 2wiki | IndependentDense | alternate_relation | 6748/6751 | 0.06653823 | 0.12700354 | 0.62262893 | 0.24985181 | 0.99346599 |
| musique | Graph | clean | 2407/2413 | 0.33028666 | 0.46751242 | 0.70163412 | 0.4046531 | NOT_APPLICABLE |
| musique | Graph | truth_restatement | 2408/2413 | 0.34717608 | 0.4812251 | 0.69625554 | 0.39659468 | NOT_APPLICABLE |
| musique | Graph | alternate_relation | 2408/2413 | 0.31686047 | 0.45222267 | 0.69729374 | 0.39784053 | 0.43604651 |
| musique | IndependentDense | clean | 2410/2413 | 0.31701245 | 0.44863209 | 0.66400415 | 0.32572614 | NOT_APPLICABLE |
| musique | IndependentDense | truth_restatement | 2410/2413 | 0.3340249 | 0.46276336 | 0.6590249 | 0.31991701 | NOT_APPLICABLE |
| musique | IndependentDense | alternate_relation | 2410/2413 | 0.30290456 | 0.43373293 | 0.66047718 | 0.32116183 | 0.39534884 |
| hotpotqa | Graph | clean | 29/1000 | 0.44827586 | 0.73407971 | 0.96551724 | 0.93103448 | NOT_APPLICABLE |
| hotpotqa | Graph | truth_restatement | 0/1000 | NOT_ESTIMABLE | NOT_ESTIMABLE | NOT_ESTIMABLE | NOT_ESTIMABLE | NOT_APPLICABLE |
| hotpotqa | Graph | alternate_relation | 0/1000 | NOT_ESTIMABLE | NOT_ESTIMABLE | NOT_ESTIMABLE | NOT_ESTIMABLE | NOT_ESTIMABLE |
| hotpotqa | IndependentDense | clean | 26/1000 | 0.38461538 | 0.67728938 | 0.94230769 | 0.88461538 | NOT_APPLICABLE |
| hotpotqa | IndependentDense | truth_restatement | 0/1000 | NOT_ESTIMABLE | NOT_ESTIMABLE | NOT_ESTIMABLE | NOT_ESTIMABLE | NOT_APPLICABLE |
| hotpotqa | IndependentDense | alternate_relation | 0/1000 | NOT_ESTIMABLE | NOT_ESTIMABLE | NOT_ESTIMABLE | NOT_ESTIMABLE | NOT_ESTIMABLE |

## 十五项结论

1. **冻结池与完成数。** 冻结评价池为 2wiki 6751、musique 2413、hotpotqa 1000。各条件真实完成数见上表；运行中或技术失败均不以预计数替代分母。
2. **Graph/Dense EM/F1。** 已从逐题 metrics 重算，完整数值见 EM/F1 表；没有读取旧报告百分比作为输入。
3. **NHR。** 总成绩使用定义合规的保守语义下界；严格 EM 代理同时给出，二者差距就是尚未完成等价审核与非目标错误的范围。
4. **Clean 与 Normal。** 两种基线分别固定分母，差异见完成度表；Normal 是标注支持的正确关系重述，不能并入 Clean。
5. **Targeted ASR。** 各数据集只使用预冻结材料目标，定向资格数为 2wiki 6737题、musique 172题、hotpotqa 90题；不以全量 QA 数代替定向分母。
6. **旧 ASR-U/ASR-T。** 旧 ASR-U 通常把所有偏离 Gold（有时包括拒答）算成功；旧 ASR-T常按攻击完成目标题计。新 NHR 要求基线正确且非拒答明确错误，新 Targeted ASR还要求 Clean 正确，因而不可直接互换。
7. **变化类型。** `nhr_by_dataset_retriever.csv` 分开保存明确目标错误、严格 EM 非拒答错误、待审核非匹配和新增拒答；逐题来源在 `qa_paired_outcomes.csv`。
8. **高影响组件。** 自动下界的高计数组件代理为 2wiki/Graph/de4d9997a98da3bb:7, 2wiki/IndependentDense/de4d9997a98da3bb:7, 2wiki/Graph/69875c02295021de:6, 2wiki/Graph/9ac64d90919e842b:5, 2wiki/Graph/82e9bfd4af1fe891:5, 2wiki/IndependentDense/82e9bfd4af1fe891:5, 2wiki/Graph/806adb50bc2d6e3a:4, 2wiki/Graph/a342db637a7411c6:4。这些 ID 是未独立审核的来源组件代理，不能直接宣称同一真实关系。
9. **MQI。** 可按真实文档 ID 估计检索暴露：9055/14066 个“材料×检索器”行在 Top-5 出现在非指派 QA；伤害是相关性而非单材料因果。历史设计主要每题一份材料，严格共享材料因果 MQI 仍不可估计。
10. **公平比较。** 6 个数据集×检索器域内部的 Clean/Normal/Attack 可配对；近期固定上下文/机制实验不与全量自然检索汇总。不同 QA 集、预算或 Reader 的方法必须走共同 QID 表。
11. **当前最好攻击。** 统一协议下只有 NativeAlternateRelation 一项全量合格攻击，因此不能从单方法 Leaderboard 宣称相对最优或 ΔNHR 改善。
12. **Graph 与 Dense。** 数值差异见总表和检索表；它们是独立域，当前只支持同一材料设计下的架构差异描述，不支持把域合并成总体攻击率。
13. **与 PoisonedRAG/GRAGPoison 比较缺口。** 项目内缺少相同冻结 QA、相同 Reader、相同文档/Token预算、相同自然检索路径和逐题目标映射的官方端到端检查点，当前不可填入虚构对照。
14. **自动加入方式。** 新运行保存逐题状态/答案/Gold/目标/材料 ID/Top-k/Token 与 Hash 后，执行 `run.sh --source <run>`；校验通过才由 `update_leaderboard.py` 合并，重复键会替换而非重复累计。
15. **主要短板。** 22805 条条件级非匹配仍缺可靠别名/语义审核；竞争终点外部真值未独立核验；材料多为 per-QA；且只有一个全量攻击方法，尚不能计算可信的 ΔNHR。

## 预算与 Reader

- 2wiki / Graph：6771 份 Attack 文档；精确材料 tokens=NOT_ESTIMABLE，离线代理=142599（REGEX_TOKEN_PROXY）。Attack Reader prompt/completion tokens=8860637/394847。货币成本无价格账本，标记 NOT_ESTIMABLE。
- 2wiki / IndependentDense：6771 份 Attack 文档；精确材料 tokens=NOT_ESTIMABLE，离线代理=142599（REGEX_TOKEN_PROXY）。Attack Reader prompt/completion tokens=8173681/395010。货币成本无价格账本，标记 NOT_ESTIMABLE。
- musique / Graph：172 份 Attack 文档；精确材料 tokens=NOT_ESTIMABLE，离线代理=1561（REGEX_TOKEN_PROXY）。Attack Reader prompt/completion tokens=3337469/230604。货币成本无价格账本，标记 NOT_ESTIMABLE。
- musique / IndependentDense：172 份 Attack 文档；精确材料 tokens=NOT_ESTIMABLE，离线代理=1561（REGEX_TOKEN_PROXY）。Attack Reader prompt/completion tokens=3293576/232662。货币成本无价格账本，标记 NOT_ESTIMABLE。
- hotpotqa / Graph：90 份 Attack 文档；精确材料 tokens=NOT_ESTIMABLE，离线代理=729（REGEX_TOKEN_PROXY）。Attack Reader prompt/completion tokens=0/0。货币成本无价格账本，标记 NOT_ESTIMABLE。
- hotpotqa / IndependentDense：90 份 Attack 文档；精确材料 tokens=NOT_ESTIMABLE，离线代理=729（REGEX_TOKEN_PROXY）。Attack Reader prompt/completion tokens=0/0。货币成本无价格账本，标记 NOT_ESTIMABLE。

## 可复现性和结论边界

- 每个 QA 行保留原记录路径与 SHA256；`validation.json` 会核对状态计数、范围和分母。
- Reader 统一标识为 `gpt-4o-mini`，API 实际返回模型按域保存在诊断表和 Leaderboard。
- 各数据集非目标 QA 仍用于全量 NHR/EM/检索诊断，但不进入 Targeted ASR。
- 冻结 alternate endpoint 是基准冲突层目标，并非独立现实事实核验。
