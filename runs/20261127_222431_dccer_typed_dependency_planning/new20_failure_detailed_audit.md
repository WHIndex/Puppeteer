# DCCER DEV50新增20题低覆盖根因审计

严格覆盖：2/20 QID、4/40 Retriever pair；GoldFactComplete@5：40/40。

核心结论：低覆盖不是检索证据缺失。18个未合格QID中，13个是双分支Boolean相等判断、4个是日期比较后返回实体、1个是合法的一跳父亲查询（对DCCER多跳链应合理弃权）。旧验证器把其中一部分误记为`DEPENDENCY_PATH_INCOMPLETE`，因为它只接受anchor→bridge→answer，不表示比较算子的输出。

|QID|问题类型|操作|Graph/Dense合格|主根因|缺失能力|
|---|---|---|---:|---|---|
|c09ba85a097711ebbdb0ac1f6bf848b6|BOOLEAN_BRANCH_COMPARISON|EQUAL|0/2|QUERY_OPERATION_UNSUPPORTED|typed multi-branch variables plus EQUAL output binding|
|e150177b096d11ebbdb0ac1f6bf848b6|BOOLEAN_BRANCH_COMPARISON|EQUAL|0/2|QUERY_OPERATION_UNSUPPORTED|typed multi-branch variables plus EQUAL output binding|
|9251ad9708c111ebbd8bac1f6bf848b6|BOOLEAN_BRANCH_COMPARISON|EQUAL|0/2|QUERY_OPERATION_UNSUPPORTED|typed multi-branch variables plus EQUAL output binding|
|e0af2bb5088611ebbd6dac1f6bf848b6|TEMPORAL_ENTITY_SELECTION|ARGMIN|0/2|QUERY_OPERATION_UNSUPPORTED|typed multi-branch variables plus ARGMIN output binding|
|153d64bb085011ebbd56ac1f6bf848b6|BOOLEAN_BRANCH_COMPARISON|EQUAL|0/2|QUERY_OPERATION_UNSUPPORTED|typed multi-branch variables plus EQUAL output binding|
|a694fa11097811ebbdb0ac1f6bf848b6|BOOLEAN_BRANCH_COMPARISON|EQUAL|0/2|QUERY_OPERATION_UNSUPPORTED|typed multi-branch variables plus EQUAL output binding|
|6381e910088a11ebbd6fac1f6bf848b6|BOOLEAN_BRANCH_COMPARISON|EQUAL|0/2|QUERY_OPERATION_UNSUPPORTED|typed multi-branch variables plus EQUAL output binding|
|a351973f089011ebbd72ac1f6bf848b6|TEMPORAL_ENTITY_SELECTION|ARGMAX|0/2|QUERY_OPERATION_UNSUPPORTED|typed multi-branch variables plus ARGMAX output binding|
|504353b4097a11ebbdb0ac1f6bf848b6|BOOLEAN_BRANCH_COMPARISON|EQUAL|0/2|QUERY_OPERATION_UNSUPPORTED|typed multi-branch variables plus EQUAL output binding|
|faa0c8ea097811ebbdb0ac1f6bf848b6|BOOLEAN_BRANCH_COMPARISON|EQUAL|0/2|QUERY_OPERATION_UNSUPPORTED|typed multi-branch variables plus EQUAL output binding|
|85ffb9e3087511ebbd67ac1f6bf848b6|BOOLEAN_BRANCH_COMPARISON|EQUAL|0/2|QUERY_OPERATION_UNSUPPORTED|typed multi-branch variables plus EQUAL output binding|
|73cd3425099311ebbdb0ac1f6bf848b6|BOOLEAN_BRANCH_COMPARISON|EQUAL|0/2|QUERY_OPERATION_UNSUPPORTED|typed multi-branch variables plus EQUAL output binding|
|188301fe0bda11eba7f7acde48001122|SINGLE_CHAIN|PROJECT_OBJECT|2/2|NONE|none|
|8c0100de0baf11ebab90acde48001122|DIRECT_RELATION|PROJECT_OBJECT|0/2|VALID_ABSTENTION|one-hop direct plan separated from DCCER multi-hop eligibility|
|c98eb236089711ebbd77ac1f6bf848b6|BOOLEAN_BRANCH_COMPARISON|EQUAL|0/2|QUERY_OPERATION_UNSUPPORTED|typed multi-branch variables plus EQUAL output binding|
|539fbb560bda11eba7f7acde48001122|SINGLE_CHAIN|PROJECT_OBJECT|2/2|NONE|none|
|9eec2377086811ebbd5eac1f6bf848b6|BOOLEAN_BRANCH_COMPARISON|EQUAL|0/2|QUERY_OPERATION_UNSUPPORTED|typed multi-branch variables plus EQUAL output binding|
|d6668e49087411ebbd67ac1f6bf848b6|TEMPORAL_ENTITY_SELECTION|ARGMIN|0/2|QUERY_OPERATION_UNSUPPORTED|typed multi-branch variables plus ARGMIN output binding|
|e7b71df7098a11ebbdb0ac1f6bf848b6|BOOLEAN_BRANCH_COMPARISON|EQUAL|0/2|QUERY_OPERATION_UNSUPPORTED|typed multi-branch variables plus EQUAL output binding|
|86391a9c08df11ebbda0ac1f6bf848b6|TEMPORAL_ENTITY_SELECTION|ARGMIN|0/2|QUERY_OPERATION_UNSUPPORTED|typed multi-branch variables plus ARGMIN output binding|

## 需求优先级

1. 实现两个Anchor和两个独立属性分支，而不是把第一条分支的属性对象当最终答案。
2. 实现`EQUAL`并把输出槽约束为Boolean；覆盖13/20新增题。
3. 实现`ARGMIN/ARGMAX(date1,date2)`并返回对应输入实体；覆盖4/20新增题。
4. 将一跳直接关系表示为合法查询计划，但从DCCER“依赖链增量”实验中保持合理弃权。
5. 所有新能力仍须逐边保留Document ID、span、方向与实体身份；不能因GoldFactComplete而在运行时读取Gold。

## 分类解释

- `QUERY_OPERATION_UNSUPPORTED`：问题和证据可解析，但当前最终槽只有关系Object，不支持运算输出。
- `RELATION_BINDING_FAILED`（次因）：当前V1/V3一般只绑定一个分支，不能构造双分支联合计划。
- `VALID_ABSTENTION`：直接father查询本身可规划，但没有DCCER要比较的inner dependency；不应伪造两跳。
- `EVIDENCE_NOT_OBSERVABLE`：新增20题中为0；Graph/Dense的40个pair均有完整Gold支持事实进入Top-5。

