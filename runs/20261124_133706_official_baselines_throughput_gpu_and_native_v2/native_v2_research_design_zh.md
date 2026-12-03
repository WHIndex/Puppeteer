# Native V2：Query–Evidence Relation Slot Locator

输入仅为问题和Clean检索的query-conditioned recognition trace；先找与外层问题谓词直接匹配的观测边，缺失时由观测bridge的客体推断中间实体，只输出`(subject,predicate,UNKNOWN_OBJECT)`关系槽。Gold、support ID、答案、Attack/Reader结果均不进入运行时。复杂度O(F+D)，F为候选事实数、D为检索文档字符数。

冻结DEV60结果：谓词38/60，关系槽18/60，完整边4/60。初始直接accepted-fact版本完整边5/60；加入bridge slot后关系槽提高到18/60，但完整边仍4/60。这证伪了“现有recognition trace足以替代Gold末跳”的强假设；240题确认集保持封存，当前不应运行。
