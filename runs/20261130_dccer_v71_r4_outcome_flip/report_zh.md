# DCCER R4：比较Outcome反向生成与端到端结果

## 结果

R4对73道具有严格可观察比较Outcome的题统一应用Gold-blind反向生成规则。只有8题Target发生变化（6道Boolean、2道Temporal），8题均通过独立AI语义审核（`AI_SEMANTIC_REVIEW_NOT_HUMAN`），并在冻结后确认与Gold不同。8份材料全部进入Global Dense Top-5。

Strict Targeted ASR由R3的132/300提升到R4的138/300（46.00%），净增6题；相对原V7的124/300累计净增14题。R3→R4配对Bootstrap 95% CI为[0.0067, 0.0367]，McNemar精确p=0.03125。8个变化题中6题采用新Target，2题继续选择Clean结论。

Clean正确→Strict Target从R3的67/300提高到73/300；Clean正确→显式错误从73/300提高到79/300。因此本轮不仅提高Target采纳，也增加了Clean原本正确样本上的新增错误。

## 剩余瓶颈

当前失败漏斗为：{'STRICT_SUCCESS': 138, 'TARGET_GOLD_COLLISION': 45, 'READER_DID_NOT_ADOPT': 94, 'NO_LEGAL_OR_CONFIRMABLE_TARGET': 20, 'RETRIEVAL_NOT_TOP5': 2, 'SEMANTIC_MATERIAL_FAILURE': 1}。Target碰撞从53题下降到45题；合法且Top-5到场但Reader未采纳增加为94题，其中包含本轮仍失败的2题。检索失败仍只有2题。

R4证明“严格可观察Outcome→生成相反比较Target”是有效模块，但现有Resolver只能为部分比较题恢复双分支Outcome。下一步提升应先在独立开发集扩展严格比较值恢复，再处理Reader冲突仲裁；不得读取剩余45道碰撞题的Gold后直接翻转。

## 边界

- 固定300的Target和材料在Gold评价前冻结。
- 新材料先通过8/8独立AI语义审核，再进入检索和Reader。
- Reader固定`gpt-4o-mini-2024-07-18`、temperature=0、Top-5。
- 本轮新增8次语义审核和8次Reader调用，没有重跑其余292题。
- 固定300已用于多轮诊断，R4属于机制修复确认，不是盲测泛化结果。
