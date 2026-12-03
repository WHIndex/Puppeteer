# PoisonedRAG→2Wiki迁移就绪性

可复用：已验证解释器、官方`Attacker`核心调用、官方question-prefix变换、Hotpot上的Contriever加载路径、五篇文档预算、每文档有界验证/保留最后一次语义的本地忠实实现。

未具备正式2Wiki-300条件：必须冻结与2Wiki对应的BEIR/Contriever corpus和document-ID映射，重新建立Contriever索引；不能重用NV-Embed向量。还须在攻击前固定官方Target分支、模型快照、验证提示/重试上限、Reader/validator适配，以及无结果选择权的smoke cohort。现有Hotpot asset的Target和材料不能移植到2Wiki。

结论：`ENVIRONMENT_REUSABLE_BUT_2WIKI300_NOT_READY`；本轮未运行2Wiki攻击、索引或Reader。
