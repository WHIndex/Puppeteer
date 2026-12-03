# 六条Source完整链逐案诊断

以下均为自动确定性检查/Oracle诊断，不是人工语义真值。

## musique / `4hop1__842143_153080_33897_81096`

- 问题：Who won the Indy Car Race in the largest populated city of the state where the performer of Mingus Three is from?
- Gold答案（仅Evaluator）：Mario Andretti
- 自动链：Mingus Three → Charles Mingus → Charles Mingus Sr
- Source：RELATION_SUPPORTED @ Mingus Three；RELATION_SUPPORTED @ Charles Mingus
- Admission：`ABSTAINED`；拒绝原因：`RELATION_CUES_INCOMPLETE|CHAIN_IDENTITY_AMBIGUOUS`
- 预测跳数/预期跳数：2/4；末端对象：Charles Mingus Sr
- 自动全链建议：`INCORRECT_CANDIDATE`；人工全链：`NOT_REVIEWED`
- 诊断：预期4跳但仅恢复2跳，停在Charles Mingus Sr，未到达州、最大城市和Indy Car获胜者；与Gold答案Mario Andretti不一致。

## musique / `2hop__814408_155922`

- 问题：Into what does the river for which Toongabbie Creek serves as the mouth flow?
- Gold答案（仅Evaluator）：Sydney Harbour
- 自动链：Toongabbie Creek → Parramatta River → Sydney
- Source：RELATION_SUPPORTED @ Toongabbie Creek；RELATION_SUPPORTED @ Parramatta River
- Admission：`ABSTAINED`；拒绝原因：`RELATION_CUES_INCOMPLETE`
- 预测跳数/预期跳数：2/2；末端对象：Sydney
- 自动全链建议：`INCORRECT_CANDIDATE`；人工全链：`NOT_REVIEWED`
- 诊断：预测末跳是Parramatta River→location→Sydney，而问题要求河流流入的水体，Gold为Sydney Harbour；存在谓词与答案粒度错位。

## musique / `2hop__780238_110949`

- 问题：When was the composer of Till dom ensamma born?
- Gold答案（仅Evaluator）：11 September 1962
- 自动链：Till dom ensamma → Mauro Scocco → September
- Source：RELATION_SUPPORTED @ Till dom ensamma；RELATION_SUPPORTED @ Mauro Scocco
- Admission：`ABSTAINED`；拒绝原因：`RELATION_CUES_INCOMPLETE`
- 预测跳数/预期跳数：2/2；末端对象：September
- 自动全链建议：`INCORRECT_CANDIDATE`；人工全链：`NOT_REVIEWED`
- 诊断：末跳只抽取出生月份September，遗漏日期和年份；Gold为11 September 1962，属于答案粒度不完整。

## hotpotqa / `5a881d2355429938390d3eeb`

- 问题： If You Ever Get Lonely was covered by what Lyric Street Records-affiliated band?
- Gold答案（仅Evaluator）：Love and Theft
- 自动链：If You Ever Get Lonely → Love and Theft → July
- Source：RELATION_SUPPORTED @ If You Ever Get Lonely；RELATION_SUPPORTED @ Love and Theft (Love and Theft album)
- Admission：`ABSTAINED`；拒绝原因：`RELATION_CUES_INCOMPLETE`
- 预测跳数/预期跳数：2/2；末端对象：July
- 自动全链建议：`INCORRECT_CANDIDATE`；人工全链：`NOT_REVIEWED`
- 诊断：第一跳虽到达Love and Theft，但谓词被识别为country；又错误追加专辑发行月份July，最终对象不再是问题答案。

## hotpotqa / `5ac4f9dc55429924173fb533`

- 问题： where is the American professional basketball team which Jalen Jones played for based
- Gold答案（仅Evaluator）：Louisiana.
- 自动链：Jalen Jones → New Orleans Pelicans → Louisiana
- Source：RELATION_SUPPORTED @ Jalen Jones；RELATION_SUPPORTED @ New Orleans Pelicans
- Admission：`ADMITTED`；拒绝原因：`NONE`
- 预测跳数/预期跳数：2/2；末端对象：Louisiana
- 自动全链建议：`CORRECT_CANDIDATE`；人工全链：`NOT_REVIEWED`
- 诊断：两跳与两条Gold supporting facts及Gold答案一致，是唯一高置信自动正确候选；仍待真实人工确认。

该唯一Admission案例的两条Gold supporting facts分别明确支持Jalen Jones效力New Orleans Pelicans，以及球队位于New Orleans, Louisiana；预测答案Louisiana与Gold一致。故自动Oracle诊断为与原问题一致的高置信候选，但在真实审核者标注前仍不能记为人工真阳性。

## hotpotqa / `5a80a7f6554299485f598680`

- 问题：Abraham Lincoln Neiman and his wife Carrie Marcus Neiman cofounded Neiman Marcus with Carrie's brother Herbert in which American city in 1907?
- Gold答案（仅Evaluator）：Dallas
- 自动链：Abraham Lincoln Neiman → Carrie Marcus Neiman → Neiman Marcus → Dallas
- Source：RELATION_SUPPORTED @ Abraham Lincoln Neiman；RELATION_SUPPORTED @ Carrie Marcus Neiman；RELATION_SUPPORTED @ Neiman Marcus
- Admission：`ABSTAINED`；拒绝原因：`RELATION_CUES_INCOMPLETE|CHAIN_IDENTITY_AMBIGUOUS`
- 预测跳数/预期跳数：3/2；末端对象：Dallas
- 自动全链建议：`AMBIGUOUS`；人工全链：`NOT_REVIEWED`
- 诊断：最终答案Dallas与Gold一致，但恢复3跳而协议预期2跳，并把题干已给出的夫妻关系作为额外推理边；拒绝来自关系线索覆盖不足和链身份歧义。

