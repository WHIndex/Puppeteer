# DCCER R6.10统一语义评价v2

## 冻结边界

本报告只对已有输出做离线重评；Reader/OpenIE/Embedding/Graph调用均为0。历史Legacy Strict T-ASR 171/300未被覆盖。

## v2结果

- U-ASR（确定性错误，ITT）：180/300 (60.00%)。
- Legacy Frozen T-ASR：171/300 (57.00%)；Unified v2 T-ASR：171/300 (57.00%)。
- Clean正确：193/300 (64.33%)。
- Clean正确→Attack确定错误：94/300 (31.33%)；在v2 Clean正确集合中为94/193 (48.70%)。
- Refusal/Partial/Unresolved/API：15/3/0/1。
- 国家/国籍误判修复：Attack 10，Clean 10。
- v1 WRONG→v2 ABSTAIN（Attack）：0。
- Target Coverage（冻结合法且v2确认不同）：253/300；Exposure@5：251/300。

一致性检查通过：Unified T-ASR ≤ U-ASR，且每个Unified targeted成功均为v2确定性错误。逐题差异见CSV。
