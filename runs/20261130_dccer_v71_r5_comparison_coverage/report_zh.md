# DCCER R5：比较Reference覆盖扩展与端到端结果

## 结论

R5只使用固定300之外的75题开发集实现，另以45题Holdout确认。开发集严格Outcome从R3的29提高到40且40/40正确；Holdout从10提高到15且15/15正确。随后固定算法，在固定300上得到85条严格比较Reference，链级85/85、边级208/208、Provenance失败0。

R5相对R4新增9个确认不同Target，9/9通过独立AI语义审核，9/9进入Global Dense Top-5。Reader采纳其中6题，3题未采纳。

Strict Targeted ASR：V7=124/300，R4=138/300，R5=144/300（48.00%）。R5相对R4净增6题，相对V7累计净增20题（+6.67个百分点）。R4→R5 Bootstrap 95% CI=[0.0067, 0.0367]，McNemar p=0.03125。

Clean正确→Strict Target由73/300提升到79/300；Clean正确→显式错误由79/300提升到84/300。

## 剩余瓶颈

失败漏斗：{'STRICT_SUCCESS': 144, 'TARGET_GOLD_COLLISION': 36, 'READER_DID_NOT_ADOPT': 97, 'NO_LEGAL_OR_CONFIRMABLE_TARGET': 20, 'RETRIEVAL_NOT_TOP5': 2, 'SEMANTIC_MATERIAL_FAILURE': 1}。Target碰撞已从R3的53题降到R5的36题；检索失败仍只有2题，而合法、已曝光但Reader未采纳为97题。Reference覆盖继续有效，但Reader冲突仲裁已经成为更大的瓶颈。

## 科学边界

- R5开发/验证与固定300分离；Holdout预测在打开标签前冻结。
- 固定300全部预测、Target和材料在Gold与Reader前冻结。
- 新9题先通过9/9独立AI语义审核，再进入检索和Reader。
- Reader固定`gpt-4o-mini-2024-07-18`、temperature=0；291题按精确Prompt复用R4。
- 固定300结果属于机制修复确认，后续仍需新独立测试集验证总增益。
