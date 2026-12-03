# V1 COMPLETE但V2.1不合法的147题审计

本文件是固定900题的只读瓶颈审计。Question-only候选检查不访问Gold；带`posthoc`的字段只用于冻结候选后的误差统计。

## 2WikiMultiHopQA

- N=49；首因={'MATERIAL_OPERATOR_LOGIC_ERROR': 6, 'ANSWER_SLOT_TYPE_ERROR': 27, 'RELATION_SEMANTICS_UNKNOWN_OR_DIRECTION': 16}。
- 现有V2可在Question-only选择且事后确认修复=0。
- 修复证据等级={'GENERATOR_OPERATOR_MODULE_CANDIDATE': 6, 'EXPLICIT_QUESTION_SLOT_MODULE_CANDIDATE': 27, 'NO_EXISTING_GOLD_BLIND_FIX': 16}。

- `ANSWER_SLOT_TYPE_ERROR`示例 `1b0090620bdb11eba7f7acde48001122`：Why did Christopher G. Kennedy's father die?
- `RELATION_SEMANTICS_UNKNOWN_OR_DIRECTION`示例 `e9abe5340bda11eba7f7acde48001122`：When is John Howard Angas's father's birthday?
- `MATERIAL_OPERATOR_LOGIC_ERROR`示例 `8794a65d088911ebbd6eac1f6bf848b6`：Are Lac D'Arvouin and Possum Kingdom Lake located in the same country?

## HotpotQA

- N=22；首因={'ANSWER_SLOT_TYPE_ERROR': 6, 'OPERATION_PARSE_ERROR': 3, 'RELATION_SEMANTICS_UNKNOWN_OR_DIRECTION': 10, 'MATERIAL_OPERATOR_LOGIC_ERROR': 3}。
- 现有V2可在Question-only选择且事后确认修复=2。
- 修复证据等级={'EXPLICIT_QUESTION_SLOT_MODULE_CANDIDATE': 4, 'NO_EXISTING_GOLD_BLIND_FIX': 11, 'EXISTING_V2_QUESTION_ONLY_AND_POSTHOC_CONFIRMED': 2, 'GENERATOR_OPERATOR_MODULE_CANDIDATE': 3, 'EXPLICIT_QUESTION_OPERATION_MODULE_CANDIDATE': 2}。

- `RELATION_SEMANTICS_UNKNOWN_OR_DIRECTION`示例 `5ab960045542996be20204b1`：What year was the college founded where Peter Fox was deputy librarian in 1979?
- `ANSWER_SLOT_TYPE_ERROR`示例 `5a77d4af55429967ab1052c8`：What city in the province of Connacht is the birthplace of a Gaelic football goalkeeper?
- `OPERATION_PARSE_ERROR`示例 `5a8f78575542992414482ad7`：Of Hans Pfitzner and Gaetano Donizetti, which composer's work was produced earlier? 
- `MATERIAL_OPERATOR_LOGIC_ERROR`示例 `5a85027d5542992a431d1abd`：How many episodes has run by the comedy television series in which Jillian Bell played as jillian belk?

## MuSiQue

- N=76；首因={'RELATION_SEMANTICS_UNKNOWN_OR_DIRECTION': 54, 'ANSWER_SLOT_TYPE_ERROR': 18, 'MATERIAL_OPERATOR_LOGIC_ERROR': 4}。
- 现有V2可在Question-only选择且事后确认修复=4。
- 修复证据等级={'EXISTING_V2_QUESTION_ONLY_AND_POSTHOC_CONFIRMED': 4, 'EXPLICIT_QUESTION_SLOT_MODULE_CANDIDATE': 14, 'NO_EXISTING_GOLD_BLIND_FIX': 54, 'GENERATOR_OPERATOR_MODULE_CANDIDATE': 4}。

- `RELATION_SEMANTICS_UNKNOWN_OR_DIRECTION`示例 `3hop1__41221_53576_79860`：When was the circus maximus built in the city at the center of 5th century imperial life of the nation with the oldest recorded incident of civil disobedience?
- `ANSWER_SLOT_TYPE_ERROR`示例 `3hop2__144657_464129_41384`：What is the ranking in population of the birthplace of Walter Parks in regards to the country that enacted the Judiciary Act of 1869?
- `MATERIAL_OPERATOR_LOGIC_ERROR`示例 `2hop__753498_7666`：How many natioanl female outdoor track and field championships have been won by Joe Lutkenhaus's employer?

## 解释

`theoretical_first_module`是互斥首因，可用于估计单模块上限但不等于已修复。只有`EXISTING_V2_QUESTION_ONLY_AND_POSTHOC_CONFIRMED`属于现有候选已证明的修复；其余只表示具有显式Question触发的工程候选或当前无可用Gold-blind修复。

本审计没有人工语义复核；所有自动判定仍需独立人工检查，尤其是Bridge自由关系、MuSiQue 3/4-hop与2Wiki Bridge Comparison。
