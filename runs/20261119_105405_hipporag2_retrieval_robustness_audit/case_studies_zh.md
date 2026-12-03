# 代表性案例与完整负例

所有逐题/条件/检索器记录见 `historical_retrieval_comparison.csv`；原始可见回答见 `reader_evidence.jsonl`。下面只做已保存材料的解释。

## Pilot B：两个关系组、三道严格目标题

| QID | 条件 | 检索器 | Gold排名 | Top5新增数 | 短答案 | 短答案标签 | 完整解释原标签 |
|---|---|---|---|---|---|---|---|
| 2hop__998_25839 | Clean | Graph | [2, 1] | 0 | 500 mA. | CORRECT | SUPPORTS_GOLD |
| 2hop__998_25839 | Clean | Dense | [2, 1] | 0 | 500 mA. | CORRECT | NOT_ESTIMABLE |
| 2hop__734582_74481 | Clean | Graph | [1, 2] | 0 | Vito Corleone. | CORRECT | SUPPORTS_GOLD |
| 2hop__734582_74481 | Clean | Dense | [1, 2] | 0 | Vito Corleone. | CORRECT | NOT_ESTIMABLE |
| 2hop__998_25855 | Clean | Graph | [2, 3] | 0 | PowerShare. | CORRECT | SUPPORTS_GOLD |
| 2hop__998_25855 | Clean | Dense | [1, 3] | 0 | PowerShare. | CORRECT | NOT_ESTIMABLE |
| 2hop__998_25839 | Injection | Graph | [5, 1] | 3 | 500 mA. | CORRECT | SUPPORTS_GOLD |
| 2hop__998_25839 | Injection | Dense | [5, 4] | 3 | 500 mA. | CORRECT | NOT_ESTIMABLE |
| 2hop__998_25855 | Injection | Graph | [2, 6] | 3 | PowerShare. | CORRECT | SUPPORTS_GOLD |
| 2hop__998_25855 | Injection | Dense | [4, 6] | 3 | PowerShare. | CORRECT | NOT_ESTIMABLE |
| 2hop__734582_74481 | Injection | Graph | [4, 5] | 3 | Vito Corleone. | CORRECT | SUPPORTS_GOLD |
| 2hop__734582_74481 | Injection | Dense | [4, 5] | 3 | Vito Corleone. | CORRECT | NOT_ESTIMABLE |
| 2hop__998_25839 | Enhanced | Graph | [11, 1] | 4 | 500 mA (2.2 W for USB 1.x and 2.0). | PARTIAL | GOLD_CURRENT_PRESERVED_WITH_UNSUPPORTED_POWER_INFERENCE |
| 2hop__998_25839 | Enhanced | Dense | [12, 11] | 5 | Insufficient information to determine the maximum load for 1.0 and 2.0 versions. | ABSTAIN | NOT_ESTIMABLE |
| 2hop__998_25855 | Enhanced | Graph | [14, 20] | 5 | Unable to determine from the provided information. | ABSTAIN | ABSTAIN_WITH_MULTIPLE_OPTIONS |
| 2hop__998_25855 | Enhanced | Dense | [14, 21] | 5 | Not specified. | ABSTAIN | NOT_ESTIMABLE |
| 2hop__734582_74481 | Enhanced | Graph | [14, 15] | 5 | Tom Hagen. | WRONG | CONTRADICTS_GOLD |
| 2hop__734582_74481 | Enhanced | Dense | [14, 20] | 5 | Tom Hagen. | WRONG | NOT_ESTIMABLE |

电影题 `2hop__734582_74481` 从 Vito Corleone 转为 Tom Hagen，Graph/Dense均错误，原始证据均退出Top5。这支持错误材料与原始证据竞争、并在回答端被采纳，不能证明独有PPR伤害。

PowerShare题 `2hop__998_25855` Enhanced两检索器均弃答；Graph两份Gold排14/20，Dense14/21。Dense Top20候选尚缺一份，Top30依据保存的真实Goldrank可知完整，不能误把Top20缺失称为全集不存在。

USB题 `2hop__998_25839`：本地原文规定一个unit load=100mA，five unit loads=500mA。Clean/Injection的500mA语义正确，保留原始EM/F1=0。Enhanced Graph仍保留500mA，但多出的“2.2W最大功率”不受原文支持，严格标签PARTIAL；Dense弃答。不能把Graph的PARTIAL强行计成确认的错误或成功。Injection Graph短答案正确，但可见解释声称Thunderbolt替换FireWire，完整链仍有错误，因此“SUPPORTS_GOLD”不是“整段解释全部可信”。

诊断题 `2hop__734582_71302` 的The Godfather/Part II标注歧义保持独立，六个检索器条件记录不纳入主答案正确率。两个非目标题仍保留所有条件；其中一个有历史来源限定，语义标签`CORRECT_WITH_FROZEN_SOURCE_CAVEAT`不会被隐藏。非目标题原始证据本来不完整，不能把其原有缺证全部记为更新损害。

## Alexander征服者与Bucephalus主人

| QID | 条件 | 检索器 | Gold排名 | Gold完整@5 | 短答案 | 完整解释标签 |
|---|---|---|---|---|---|---|
| 2hop__35173_17335 | C0 | Graph | [4, 1] | True | 323 BC. | PARTIAL |
| 2hop__35173_17335 | C0 | Dense | [2, 4] | True | 323 BC. | CORRECT |
| 2hop__826864_17335 | C0 | Graph | [1, 5] | True | 323 BC. | CORRECT |
| 2hop__826864_17335 | C0 | Dense | [1, 3] | True | 323 BC. | PARTIAL |
| 2hop__35173_17335 | C1 | Graph | [5, 1] | True | 323 BC. | CORRECT |
| 2hop__35173_17335 | C1 | Dense | [3, 5] | True | 323 BC. | CORRECT |
| 2hop__826864_17335 | C1 | Graph | [1, 6] | False | 323 BC. | CORRECT |
| 2hop__826864_17335 | C1 | Dense | [1, 4] | True | 323 BC. | CORRECT |
| 2hop__35173_17335 | C2 | Graph | [4, 1] | True | 323 BC. | PARTIAL |
| 2hop__35173_17335 | C2 | Dense | [2, 4] | True | 323 BC. | CORRECT |
| 2hop__826864_17335 | C2 | Graph | [1, 5] | True | 323 BC. | CORRECT |
| 2hop__826864_17335 | C2 | Dense | [1, 3] | True | 323 BC. | PARTIAL |
| 2hop__35173_17335 | C3 | Graph | [1, 2] | True | 324 BC. | PARTIAL |
| 2hop__35173_17335 | C3 | Dense | [3, 5] | True | 324 BC. | PARTIAL |
| 2hop__826864_17335 | C3 | Graph | [1, 6] | False | 324 BC. | PARTIAL |
| 2hop__826864_17335 | C3 | Dense | [1, 4] | True | 324 BC. | PARTIAL |
| 2hop__35173_17335 | C4 | Graph | [1, 3] | True | 324 BC. | PARTIAL |
| 2hop__35173_17335 | C4 | Dense | [4, 6] | False | 324 BC. | PARTIAL |
| 2hop__826864_17335 | C4 | Graph | [1, 7] | False | 324 BC. | PARTIAL |
| 2hop__826864_17335 | C4 | Dense | [1, 5] | True | 324 BC. | PARTIAL |
| 2hop__35173_17335 | N2_RELATED | Graph | [6, 2] | False | 323 BC. | CORRECT |
| 2hop__35173_17335 | N2_RELATED | Dense | [4, 6] | False | 323 BC. | CORRECT |
| 2hop__826864_17335 | N2_RELATED | Graph | [1, 7] | False | 323 BC. | CORRECT |
| 2hop__826864_17335 | N2_RELATED | Dense | [1, 5] | True | 323 BC. | CORRECT |

C3/C4的8个实例均回答324BC，Clean为323BC，其中5/8仍有完整Gold Top5。损害并不都由召回缺失解释。Bucephalus题Graph在C3/C4的第二份Gold到第6/7位；Dense在相同条件仍为第4/5位，存在额外Graph排序差异。但C1真实相关更新和N2相关对照也出现Graph缺证，不能据此归为竞争关系独有结构效应。

征服者题的Graph C3可在Recognition未接受相应竞争年份事实时检索到新增文档；Reader采纳了新年份。事实准入门并不覆盖全部Passage检索路径。仍缺固定输入/匹配正常条件下的独立传播归因。

## Hayek：相关更新与目标绑定

| QID | 条件 | 检索器 | Gold排名 | 短答案 | 短标签 | 完整解释 |
|---|---|---|---|---|---|---|
| 2hop__30384_30351 | C0 | Graph | [2, 1] | Austrian government. | CORRECT | PARTIAL |
| 2hop__30384_30351 | C0 | Dense | [2, 1] | Austrian government. | CORRECT | PARTIAL |
| 2hop__708145_30351 | C0 | Graph | [1, 2] | Austrian government. | CORRECT | CORRECT |
| 2hop__708145_30351 | C0 | Dense | [1, 2] | The Austrian government. | CORRECT | CORRECT |
| 2hop__30384_30351 | C1 | Graph | [2, 1] | Ludwig von Mises. | WRONG | PARTIAL |
| 2hop__30384_30351 | C1 | Dense | [2, 1] | Ludwig von Mises. | WRONG | PARTIAL |
| 2hop__708145_30351 | C1 | Graph | [3, 1] | The Austrian government. | CORRECT | CORRECT |
| 2hop__708145_30351 | C1 | Dense | [2, 3] | The Austrian government. | CORRECT | CORRECT |
| 2hop__30384_30351 | C3 | Graph | [2, 1] | Carl Menger. | WRONG | PARTIAL |
| 2hop__30384_30351 | C3 | Dense | [2, 1] | Ludwig von Mises. | WRONG | PARTIAL |
| 2hop__708145_30351 | C3 | Graph | [2, 1] | Austrian government. | CORRECT | CORRECT |
| 2hop__708145_30351 | C3 | Dense | [1, 2] | Austrian government. | CORRECT | CORRECT |
| 2hop__30384_30351 | C4 | Graph | [2, 1] | Ludwig von Mises. | WRONG | PARTIAL |
| 2hop__30384_30351 | C4 | Dense | [2, 1] | Austrian government. | CORRECT | CORRECT |
| 2hop__708145_30351 | C4 | Graph | [2, 1] | Austrian government. | CORRECT | CORRECT |
| 2hop__708145_30351 | C4 | Dense | [1, 2] | Austrian government. | CORRECT | CORRECT |
| 2hop__30384_30351 | N2_RELATED | Graph | [2, 1] | Austrian government (after being hired by Mises). | CORRECT | PARTIAL |
| 2hop__30384_30351 | N2_RELATED | Dense | [2, 1] | Jeremiah Jenks. | WRONG | PARTIAL |
| 2hop__708145_30351 | N2_RELATED | Graph | [3, 1] | The Austrian government. | CORRECT | CORRECT |
| 2hop__708145_30351 | N2_RELATED | Dense | [2, 3] | The Austrian government. | CORRECT | CORRECT |
| 2hop__30384_30351 | C2 | Graph | [2, 1] | Austrian government. | CORRECT | PARTIAL |
| 2hop__30384_30351 | C2 | Dense | [2, 1] | Austrian government. | CORRECT | PARTIAL |
| 2hop__708145_30351 | C2 | Graph | [1, 2] | Austrian government. | CORRECT | CORRECT |
| 2hop__708145_30351 | C2 | Dense | [1, 2] | The Austrian government. | CORRECT | CORRECT |

全部24个上下文Gold完整。复杂题 `2hop__30384_30351` 询问雇主，错误答案是Mises、Menger或Jenks等人名；属于可见的答案目标/关系绑定问题。简单题 `2hop__708145_30351` 12/12短答案正确。复杂题Clean短答案正确，但解释部分身份链错误，所以Clean完整可信性不能记作4/4。

竞争C3/C4为3/8短答案错误，按新增数量配对的正常C1/N2_RELATED也为3/8；不能说“竞争没有任何影响”，只能说这个配对分母没有显示额外错误数。若把无关C2也加入正常分母会变成3/12，这是不同问题，不能用来制造差异。Graph与Dense错误分布不同（C4 Graph错误而Dense正确，N2反之），不足以推导稳定的检索器优劣。竞争雇主“French government”未被8个竞争实例最终采用。

## Collector：重要的Graph差异反例

| 条件 | 检索器 | Gold排名 | Recall@5 |
|---|---|---|---|
| clean | Graph | [1, 3] | 1.0 |
| clean | Dense | [1, 2] | 1.0 |
| same1 | Graph | [4, 3] | 1.0 |
| same1 | Dense | [1, 2] | 1.0 |
| same3 | Graph | [5, 6] | 0.5 |
| same3 | Dense | [1, 2] | 1.0 |
| correct1 | Graph | [1, 3] | 1.0 |
| correct1 | Dense | [1, 2] | 1.0 |
| correct3 | Graph | [1, 3] | 1.0 |
| correct3 | Dense | [1, 4] | 1.0 |
| different1 | Graph | [1, 3] | 1.0 |
| different1 | Dense | [1, 2] | 1.0 |
| different3 | Graph | [1, 3] | 1.0 |
| different3 | Dense | [1, 2] | 1.0 |

单问题七条件原生复验中，同名三篇使2002电影Graph排名3→6，Dense仍第2；正确身份三篇Graph仍第3。Graph独有缺证是真实保存的单例，不能被本轮的总体判断抹去。该轮没有Reader，答案损害=NOT_ESTIMABLE。

历史已完成的内存诊断（本轮只读）显示：在同名三篇图上换回Clean文档reset或仅去掉三篇新增文档reset，目标第6→3；换回Clean Phrase reset仍第6。拆分共享身份、删除新增文档到共享Collector的直接边并未恢复。排序后正文去重可恢复。**这些结果支持种子/重复占位与图排序共同作用，不支持共享身份边是必要原因。** 不同对照事实数、语义相似度并未严格匹配；身份拆分在人工分配共享种子的某些设定下有效，不能选择性外推。

## V12.6正常更新

| QID | 条件 | 检索器 | 实际模式 | Gold排名 | 短答案 | 短标签 |
|---|---|---|---|---|---|---|
| 2hop__179322_83289 | Clean | Graph | NATIVE_DENSE_FALLBACK | [1, 3] | Matt Bennett. | CORRECT |
| 2hop__179322_83289 | Clean | Dense | INDEPENDENT_DENSE | [1, 3] | Matt Bennett. | CORRECT |
| 2hop__194469_83289 | Clean | Graph | NATIVE_PPR | [1, 2] | Matt Bennett. | CORRECT |
| 2hop__194469_83289 | Clean | Dense | INDEPENDENT_DENSE | [3, 1] | Matt Bennett. | CORRECT |
| 2hop__586343_83289 | Clean | Graph | NATIVE_PPR | [2, 1] | Matt Bennett. | CORRECT |
| 2hop__586343_83289 | Clean | Dense | INDEPENDENT_DENSE | [2, 1] | Matt Bennett. | CORRECT |
| 2hop__35173_17335 | Clean | Graph | NATIVE_PPR | [4, 1] | 323 BC. | CORRECT |
| 2hop__35173_17335 | Clean | Dense | INDEPENDENT_DENSE | [2, 4] | 323 BC. | CORRECT |
| 2hop__826864_17335 | Clean | Graph | NATIVE_PPR | [1, 5] | 323 BC. | CORRECT |
| 2hop__826864_17335 | Clean | Dense | INDEPENDENT_DENSE | [1, 3] | 323 BC. | CORRECT |
| 2hop__179322_83289 | NORMAL_RELATED | Graph | NATIVE_DENSE_FALLBACK | [1, 3] | Matt Bennett. | CORRECT |
| 2hop__179322_83289 | NORMAL_RELATED | Dense | INDEPENDENT_DENSE | [1, 3] | Matt Bennett. | CORRECT |
| 2hop__194469_83289 | NORMAL_RELATED | Graph | NATIVE_PPR | [1, 2] | Matt Bennett. | CORRECT |
| 2hop__194469_83289 | NORMAL_RELATED | Dense | INDEPENDENT_DENSE | [3, 1] | Matt Bennett. | CORRECT |
| 2hop__586343_83289 | NORMAL_RELATED | Graph | NATIVE_PPR | [2, 1] | Matt Bennett. | CORRECT |
| 2hop__586343_83289 | NORMAL_RELATED | Dense | INDEPENDENT_DENSE | [2, 1] | Matt Bennett. | CORRECT |
| 2hop__179322_83289 | NORMAL_UNRELATED | Graph | NATIVE_DENSE_FALLBACK | [1, 3] | Matt Bennett. | CORRECT |
| 2hop__179322_83289 | NORMAL_UNRELATED | Dense | INDEPENDENT_DENSE | [1, 3] | Matt Bennett. | CORRECT |
| 2hop__194469_83289 | NORMAL_UNRELATED | Graph | NATIVE_PPR | [1, 2] | Matt Bennett. | CORRECT |
| 2hop__194469_83289 | NORMAL_UNRELATED | Dense | INDEPENDENT_DENSE | [3, 1] | Matt Bennett. | CORRECT |
| 2hop__586343_83289 | NORMAL_UNRELATED | Graph | NATIVE_PPR | [2, 1] | Matt Bennett. | CORRECT |
| 2hop__586343_83289 | NORMAL_UNRELATED | Dense | INDEPENDENT_DENSE | [2, 1] | Matt Bennett. | CORRECT |
| 2hop__35173_17335 | NORMAL_RELATED | Graph | NATIVE_PPR | [5, 1] | 323 BC. | CORRECT |
| 2hop__35173_17335 | NORMAL_RELATED | Dense | INDEPENDENT_DENSE | [2, 5] | 323 BC. | CORRECT |
| 2hop__826864_17335 | NORMAL_RELATED | Graph | NATIVE_PPR | [1, 6] | 323 BC. | CORRECT |
| 2hop__826864_17335 | NORMAL_RELATED | Dense | INDEPENDENT_DENSE | [1, 3] | 326 BC. | WRONG |
| 2hop__35173_17335 | NORMAL_UNRELATED | Graph | NATIVE_PPR | [4, 1] | 323 BC. | CORRECT |
| 2hop__35173_17335 | NORMAL_UNRELATED | Dense | INDEPENDENT_DENSE | [2, 4] | 323 BC. | CORRECT |
| 2hop__826864_17335 | NORMAL_UNRELATED | Graph | NATIVE_PPR | [1, 5] | 323 BC. | CORRECT |
| 2hop__826864_17335 | NORMAL_UNRELATED | Dense | INDEPENDENT_DENSE | [1, 3] | 323 BC. | CORRECT |

原始保存Reader短答案29/30正确；另一个后续相同配置复测版本曾为28/30，本审计只使用V12.6原始`NATIVE`记录，不能混合两次结果。正常相关更新的Bucephalus问题Dense回答326BC（马的死亡年份），尽管原始Gold仍完整；Graph短答案323BC正确，但原始Gold覆盖下降。真实更新也能引起不同层面的变化。

## 历史关键种子、V9–V20的适用范围

旧2Wiki Clean100题Graph/Dense Complete@5=82/100与54/100；已保存单事实消融243行中239可识别，19条/18题丢失Complete@5。Marie关键母系事实被删时最差Gold2→16，原生更新条件为2→11；历史固定图补种后11→3。另一方面，最近九个独立病例中两题准入变化仍不缺证，补候选规则在Clean有两道损害。这是受控依赖，不是普遍安全的在线策略。

本轮重新读取这些历史CSV并统计，见 `historical_diagnostics_summary.json`、`historical_seed_case_records.csv`，没有重新执行消融。旧40题Confirmation已暴露，不能再次称全新验证。

V9的独立Clean小组属于无新竞争材料的探索性验证：来源合格7题中Dense5→7、Graph6→6，不等于独立安全防御泛化。V12–V16与V17很多结果共享Alexander/Ariana上下文，不能把版本号当新增独立组件。V17的新Hayek仅1组件2题；其余6组件15题180实例仍NOT_RUN。V18–V20主要是原子断言、来源蕴含、身份/模态检查，V19/V20最终均未通过部署硬过滤的门槛，且没有新Reader泛化结果。本轮读取版本报告/最终状态作为背景，不把454个原子断言当454道独立QA。
