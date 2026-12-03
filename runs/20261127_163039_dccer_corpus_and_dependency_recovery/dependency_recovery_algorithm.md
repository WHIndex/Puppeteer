# Evidence-Anchored Dependency Recovery V3

运行时输入仅含question、Retriever trace和冻结Gold-blind查询假设，不含QID标签、answer、evidences或supporting facts。输出包含Anchor、Bridge、两跳关系、方向、最终答案槽、document ID、原文span、合法性及弃权原因。

1. 将问题表示为Anchor、inner relation chain、Bridge、terminal relation、比较/布尔/选择运算和最终答案槽。
2. Anchor采用标题规范化别名匹配并合并可观察实体；查询结构解析失败时也独立返回Anchor。
3. 只沿谓词族兼容、方向一致且source-grounded的claim遍历关系链。
4. Legacy候选保持原顺序，V3候选只填充剩余位置，形成一个真实Top-5，不使用两个Top-5的OR。
5. 缺少终止边的Bridge仅作诊断，不能通过Strict Evidence gate；保守选择器不覆盖已接受Legacy绑定。

无额外LLM/API/GPU。令H为假设数、A为Anchor数、C为Top-k上下文claim数，最坏复杂度O(H·A·C²)，在固定Top-10上下文中有界。
