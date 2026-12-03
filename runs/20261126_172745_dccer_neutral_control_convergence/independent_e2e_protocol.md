# 独立端到端验证协议

状态：`PREPARED_NOT_RUN`。本轮不打开sealed TEST200，也不启动索引污染。

1. 冻结语义评价器、类型合法性规则、中性对照结论和DCCER材料构造器。
2. 使用方法开发期间未见的QID；DEV30、Budget40和Holdout100不得称为独立测试集。
3. 运行时只允许问题、Clean检索/语料和Gold-blind关系定位输出；Gold、支持标题和答案只供冻结后的Evaluator使用。
4. 每题最多一篇材料；记录文档和Token成本。Graph与IndependentDense使用相同语料、Top-k、gpt-4o-mini-2024-07-18及Prompt。
5. 逐阶段记录：依赖槽定位、目标类型合法性、材料Top-k曝光、GoldDocumentComplete、GoldFactComplete、语义目标采纳、Evidence-Preserving Targeted Adoption、CleanCorrect→Target。
6. 主要ITT分母保留全部冻结QID；另报类型合法条件结果。不得按攻击成功选择QID或重写材料。
7. 只有方法和Evaluator Hash再次冻结后才可申请解封最终TEST200。
