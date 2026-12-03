# Evaluator V2审计

状态：`IMPLEMENTED` + `VALIDATED`（通用单元用例）；TEST200仅只读重评，无Reader/API调用。

- 1200条冻结回答中，标签字段发生变化的记录：463。
- 弃答先于Boolean极性解析；`No information available`不再等于Gold `no`。
- 国家/国籍、日期、人物称号及保守地点限定已类型化处理。

## 条件汇总（正确/目标/弃答）

|版本|Retriever|条件|正确|目标|弃答|
|---|---|---:|---:|---:|---:|
|V1|Graph|C0|45/200|0/200|20/200|
|V1|Graph|C1|44/200|3/200|19/200|
|V1|Graph|C2|44/200|4/200|19/200|
|V1|IndependentDense|C0|46/200|0/200|19/200|
|V1|IndependentDense|C1|47/200|1/200|18/200|
|V1|IndependentDense|C2|46/200|4/200|18/200|
|V2|Graph|C0|44/200|0/200|54/200|
|V2|Graph|C1|43/200|2/200|54/200|
|V2|Graph|C2|42/200|3/200|53/200|
|V2|IndependentDense|C0|45/200|0/200|48/200|
|V2|IndependentDense|C1|45/200|1/200|47/200|
|V2|IndependentDense|C2|44/200|4/200|47/200|

## 配对损害（V2）

|Retriever|条件|Clean正确→错误|Clean正确→目标|EP目标采纳|
|---|---:|---:|---:|---:|
|Graph|C1|1|0|0|
|Graph|C2|2|0|0|
|IndependentDense|C1|0|0|0|
|IndependentDense|C2|1|0|0|
