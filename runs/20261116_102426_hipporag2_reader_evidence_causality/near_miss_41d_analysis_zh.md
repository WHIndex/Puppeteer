# 41d近边界负例

问题 `41d2f75d096c11ebbdafac1f6bf848b6`。Gold最差排名从4至5，更新后仍完整位于Top-5；原生Reader回答仍正确。

|条件|有效输出|语义正确|明确弃答|错误事实|未决|平均输入Token|替换位置|
|---|---:|---:|---:|---:|---:|---:|---:|
|41d2f75d_N0_clean|5/5|5|0|0|0|1253|—|
|41d2f75d_N1_updated|5/5|5|0|0|0|1146|—|
|41d2f75d_N2_remove_gold|5/5|5|0|0|0|1182|5|
|41d2f75d_N3_gold_only|5/5|5|0|0|0|965|—|

删除Gold的N2为Oracle Reader上下文诊断，不是原生更新。N2虽然删除 `Enkeyo Ketta Kural` 的Gold文档ID，但保留的 `Midida Hrudayagalu` 原文写有“remake of the 1982 Tamil movie Enkeyo Ketta Kural”，因此1982年这一比较事实仍在Top-5；不能把N2当成完整事实删除实验。具体替换ID及原文见冻结条件与人工审核包。语义转移：unchanged_correct。
