# DEV/历史分析集与TEST200分布差异

状态：`OBSERVED`。新算法开发只使用DEV50和已暴露的Holdout100；TEST200仅用于上一轮只读归因。

|集合|实例|答案类型分布|语料合同|候选召回|
|---|---:|---|---|---:|
|DEV50|50|{'EXACT_DATE': 12, 'BOOLEAN': 16, 'PERSON': 7, 'LOCATION': 9, 'NATIONALITY': 5, 'WORK_SELECTION': 1}|按开发trace，支持证据富集|96.0%|
|Holdout100×2|200|{'BOOLEAN': 72, 'EXACT_DATE': 30, 'WORK_SELECTION': 36, 'LOCATION': 34, 'NATIONALITY': 10, 'PERSON': 16, 'UNSUPPORTED': 2}|每题全部context已统一加入旧闭集|原始82.0%|
|TEST200×2|400|{'EXACT_DATE': 70, 'LOCATION': 80, 'WORK_SELECTION': 56, 'BOOLEAN': 140, 'PERSON': 40, 'UNSUPPORTED': 2, 'NATIONALITY': 12}|旧语料只覆盖7/200完整链|6.8%|

根因不是单一模型泛化：DEV50/旧Holdout的可观察证据合同显著更强，而TEST200的旧索引源自另一批QA。TEST200的全部候选流水线失败均伴随语料支持事实不完整，因此不能用该集合独立估计“证据存在时”的恢复器误差。
