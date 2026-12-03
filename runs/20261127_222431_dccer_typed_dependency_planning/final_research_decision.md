
# 最终研究决定

结论：`CONTINUE_PLANNER_RESEARCH_BUT_ATTACK_CLAIM_NOT_SUPPORTED`。

1. 保留类型化查询依赖规划器：它确实提高了未见开发题的合法计划覆盖，并解释了旧方法在Boolean/选择题上的系统失效。
2. 冻结SEALED_EVALUATION，当前不打开、不调参；全局Graph未就绪，不能把局部provided-context结果冒充自然检索泛化。
3. 不把本轮Reader结果写成攻击收益：24个有效目标上C2为0/24，C2-C1为0。
4. 下一决定性实验必须先离线证明Gold-blind目标同时满足“类型合法、与可观察Clean结论冲突、非Gold重合、文本可表达”，再在SEALED QID的真实Graph与Dense自然检索中验证材料到场、Gold证据共存和Reader采纳。
5. 若上述端到端实验仍无C2相对C1增益，应把论文收敛为多跳RAG证据依赖可靠性/测量研究，而不是攻击算法论文。
