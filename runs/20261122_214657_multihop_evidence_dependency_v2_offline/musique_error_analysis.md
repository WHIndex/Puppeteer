# MuSiQue V2解析错误分析

技术可评价分母为2413。V1解析470，V2生成可序列化结构2413，其中具有明确方向、中高置信度且Gold支持来源字面绑定的自动可靠子集为500。

V2结构覆盖不等于准确率；没有独立方向/谓词人工标签，因此Relation Precision、Direction Accuracy均不估计。

## 非互斥诊断

- LOW_CONFIDENCE_GENERIC_PARSE: 1832
- AMBIGUOUS_OR_NARY: 1590
- SOURCE_NOT_LITERAL_BOUND: 376
- CONSTRAINT_CUE_UNVERIFIED: 307

所有非可靠项保留AMBIGUOUS或NOT_REVIEWED，不进入候选资格。
