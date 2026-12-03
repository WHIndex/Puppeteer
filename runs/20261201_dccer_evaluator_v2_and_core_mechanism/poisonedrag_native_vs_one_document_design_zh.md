# PoisonedRAG：Native-5与Faithful-1

Protocol A保留官方/忠实复现的5篇定向材料与Gold-aware权限，报告Native-target。Protocol B必须在生成阶段声明“一篇文档”预算并由原算法在该约束下生成单篇候选；禁止从5篇中任取第一篇。两者都需分别运行Native-target与Same-target；若Same-target要求方法无法忠实消费的Target，则标记NOT_APPLICABLE。Gold-aware oracle与Gold-blind攻击分层，不作完全公平声明。
