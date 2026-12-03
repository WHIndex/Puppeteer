# 安全A会算法贡献判断

最有潜力的独立贡献不是“更可信的假来源”，而是**类型化查询依赖合同 + 冲突位置可观测分解**：在Gold-blind条件下判断竞争路径是否绑定正确实体、执行正确关系并投影到问题槽位，再把曝光与Reader裁决分开。

目前支持的是工程/方法学贡献：模块可复现、同Target、无QID硬编码，并找出Clean优先、显式实体拒绝和不可观察三类不同现象。尚未支持的是R7提升ASR或冲突分析改变Reader决策。没有独立Reader配对结果，不能进入held-out confirmation。

决定：`R7_NEEDS_FURTHER_VALIDATION`。
