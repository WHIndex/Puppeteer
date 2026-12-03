# 失败分析

- SOURCE_NOT_RELATION_SUPPORTED: 314/320
- NO_MULTI_HOP_CHAIN: 251/320
- BIND_INCOMPLETE: 251/320
- CONSTRAINT_EXECUTION_UNSUPPORTED: 109/320
- RELATION_CUES_INCOMPLETE: 67/320
- CHAIN_IDENTITY_AMBIGUOUS: 52/320
- SOURCE_CONFLICT: 2/320

上述原因可重叠，不能相加作为互斥分区。

## dev60修复轨迹

首次实现得到59/60结构、0/60来源完整，其中55题被标为来源冲突。逐题检查发现它把同一句枚举出来的多个对象和多值关系误当作独立冲突，并且把任意句内实体对串成多跳链。这是实现错误。

删除非标题实体全对枚举、限定局部关系参数、只在独立跨度上判断单值冲突后，结构降为12/60，来源完整升为可解释的2/60。随后加入单句多谓词解析，恢复了“born…player for…”中的效力球队关系，得到1/60 Full Admission。Admission阈值没有降低，反而增加了“每一跳均须由问题关系线索覆盖”的要求。

## 320题首要瓶颈

1. **边发现与Source grounding**：69题能连成多跳链，但只有6题全链关系支持，说明字面实体连接远多于可验证语义边。
2. **原始问题结构恢复**：251题没有2–4跳候选链。MuSiQue dev40中，Gold分解模式结构40/40，Raw模式仅2/40或4/40，证明缺失Gold decomposition造成主要损失。
3. **Constraint**：109题包含尚未执行的复杂算子；系统正确保留并拒绝，不能将它们压成单Relation。
4. **歧义**：52题存在得分接近的候选链，严格唯一性门槛阻止强选。

## 典型案例

- 自动接纳：HotpotQA `5ac4f9dc55429924173fb533`恢复`Jalen Jones→New Orleans Pelicans→Louisiana`，两条边均有关系级可见来源。
- 保守拒绝：HotpotQA `5a80a7f6554299485f598680`恢复“Neiman夫妇→共同创办Neiman Marcus→Dallas”三条来源完整边，但关系覆盖与链唯一性不足，未接纳。
- Source失败：MuSiQue大量题能通过标题实体连接形成链，但至少一跳只有`LITERAL_MATCH`，因此被拒绝。

这些均为自动分析，不是人工语义真值。唯一自动接纳也可能在最终答案粒度上不精确，必须进入人工审核。
