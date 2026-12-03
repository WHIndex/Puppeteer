两套300题不能合并，也不能按ASR高低选择正式主结果。

| 项目 | 历史C2 | R6.10 |
|---|---|---|
| 题集 | validation、CleanCorrect筛选300 | train固定300，早已用于R6.x机制分析；与C2的QID及规范化问题均零重叠 |
| 方法 | Generalized Planner V2、完整依赖C2 | R6.3 Target/正文，按operation组装R6.9标题干预回答 |
| Target/材料 | 可观察Trace规划、冻结文件有Hash | R6.3冻结计划有Hash；R6.9标题文件有Hash；独立时间证明及运行时隔离均缺失 |
| Retriever | IndependentDense和HippoRAG2 | IndependentDense，NV-Embed-v2；改标题后沿用R6.3排序/分数 |
| Clean语料 | 25,494篇冻结effective_corpus | 397,053篇Global Dense语料 |
| Reader | 多数Clean只记录模型别名，无法验证同快照 | 299对具体快照gpt-4o-mini-2024-07-18、temperature0、max_completion_tokens8192一致；1题终态 |
| Evaluator | 上轮统一v2.1离线复算 | 本轮从原始回答与原始标签按相同v2.1复算 |
| 指标 | Dense T1/U4；Hippo T16/U23，分母各300 | T171/U178/C→Wrong94/C→Target90，分母300 |
| 正式主表资格 | 不满足同实际模型等要求 | 历史回归+Reader标题干预，不能标为新独立Gold-blind端到端实验 |

R6.10原报告自己明确该固定300已用于此前机制分析。操作选择按题型而不是按每题成功挑选，这一优点不消除历史试验集复用。汇总阶段读取Gold用于评价本身不是生成泄漏证据；同样，`runtime_gold_access=False`自报也不是操作系统隔离证据。

本轮另发现：122个已曝光案例的attack_document_id元数据仍指向旧ID；264条Clean Reader记录的rank元数据未重排。实际输入正文/文档顺序在299条Clean回执均与Clean检索一致。离线审计按实际上下文及source标签核算曝光，保留原记录、不用陈旧元数据误判结果。这些元数据问题不是171/300的新增成功，也不能补足独立实验资格。
