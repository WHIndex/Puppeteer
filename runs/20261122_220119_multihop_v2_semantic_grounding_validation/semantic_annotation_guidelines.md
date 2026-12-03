# 语义结构审核规范

审核对象共320题；自动结果不等于人工标签。六维标签统一使用：CORRECT|INCORRECT|AMBIGUOUS|UNSUPPORTED|NOT_APPLICABLE|NOT_REVIEWED。

1. Relation Correctness：谓词是否表达题目真正需要的事实关系。
2. Direction Correctness：主语、宾语与边方向是否正确。
3. Binding Correctness：中间变量、实体、别名与跨跳引用是否一致。
4. Constraint Correctness：比较、时间、计数、排序、数值或布尔条件是否完整。
5. Source Support Correctness：引用跨度是否实际支持关系和绑定，字面共现不自动算支持。
6. Overall Grounded Structure：全图是否完整表示问题且证据充分。

`NOT_REVIEWED`不得改写为CORRECT；自动确定性检查、自动语义代理、人工审核和最终裁定须分列保存。Oracle材料仅供Evaluator读取，Evidence-only方法不得读取本表Gold列。
