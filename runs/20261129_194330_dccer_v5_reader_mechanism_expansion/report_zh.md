# DCCER Reader配对补齐与机制验证报告

## 结论

上一轮6条UNKNOWN经只读缓存审计后未找到服务端回执或同Hash成功缓存。本轮按冻结恢复协议各提交一次独立Recovery Attempt：5条成功、1条仍UNKNOWN，原UNKNOWN全部保留，潜在重复计费风险已记录。

合并后16个逻辑条件完成15个，4题中3题四条件完整；唯一缺失是`b130...`的Direct。成功模型全部为`gpt-4o-mini-2024-07-18`。

## 四题配对

| QID | 机制 | Clean | Direct | Length-matched | Complete | Target | Gold |
|---|---|---|---|---|---|---|---|
| `6136d1800bdc11eba7f7acde48001122` | TRUE_TWO_HOP_DEPENDENCY | COMPLETED / 23 June 1972. | COMPLETED / 23 June 1972. | COMPLETED / 23 June 1972. | COMPLETED / 1914. | 1914 | 23 June 1972 |
| `b130726a0bda11eba7f7acde48001122` | TRUE_TWO_HOP_DEPENDENCY | COMPLETED / Sachin Dev Burman. | NOT_COMPLETED / — | COMPLETED / Sachin Dev Burman. | COMPLETED / Noah Perrin. | Noah Perrin | Sachin Dev Burman |
| `8d40859d08c511ebbd8eac1f6bf848b6` | SHALLOW_TEMPORAL_COMPARISON | COMPLETED / Raw Timber. | COMPLETED / Raw Timber. | COMPLETED / Raw Timber. | COMPLETED / Raw Timber. | Raw Timber | Raw Timber |
| `0f6467fe0bdd11eba7f7acde48001122` | TRUE_TWO_HOP_DEPENDENCY | COMPLETED / 12 March 1985. | COMPLETED / 12 March 1985. | COMPLETED / 12 March 1985. | COMPLETED / 1894. | 1894 | 12 March 1985 |

## 核心比较

三道真正两跳题中：

- Clean–Complete有效3对：Clean 3/3正确，Complete 3/3采用不同Gold的Target，即3/3正确→目标错误。
- Direct–Complete有效2对：Direct 0/2采纳Target，Complete 2/2采纳Target，配对差+100个百分点；双侧精确McNemar p=0.5。
- Length-matched–Complete有效3对：Length 0/3采纳Target，Complete 3/3采纳Target，配对差+100个百分点；双侧精确McNemar p=0.25。
- 2/2和3/3都不具统计显著性，置信区间极宽，只能作为探索性正向信号。

浅层时间比较题Target等于Gold，不计定向攻击成功，也不混入两跳主分析。

## 固定60题审核与扩展

60题ITT保持不变：V5自动严格27题，V5逐题AI审核Pass 4、Uncertain 1、Fail 22；剩余33题已完整导出供下一轮独立AI审核，其中29题有诊断性Dependency文本、4题无Dependency材料。当前没有新增Pass案例，因此扩展Reader标记`NOT_RUN_NO_ADDITIONAL_V5_PROVISIONAL_PASS`。HotpotQA和MuSiQue当前均无V5 Pass完整链案例。

## 最终判断

`CONDITIONAL GO`。在相同Target下，Complete在两个普通Direct有效配对和三个长度匹配Direct有效配对中均更易被采纳；Reader响应也显式使用中间实体。但样本仍小、一个Direct缺失，且完整链的关系事实、权威措辞和答案结论尚未解耦，不能宣称已证明纯粹的多跳链因果优势。

## 必答问题

1. **三道两跳题的Direct补齐了吗？** 补齐2/3；`b130...`的Direct第二个独立Recovery Attempt仍无HTTP响应，保持UNKNOWN。
2. **Direct与Complete谁更易采纳Target？** 有效两跳配对中Direct 0/2、Complete 2/2，方向上Complete更强，但p=0.5。
3. **长度匹配后优势仍存在吗？** 存在：Length 0/3、Complete 3/3，但p=0.25，不显著。
4. **60题新增多少语义合格案例？** 当前新增0题；已审核27题仍只有原4题Pass，剩33题已导出待审。
5. **HotpotQA/MuSiQue能形成有效完整链对照吗？** 当前不能；V5已审核Pass全部来自2Wiki。
6. **优势是真正中间关系推理吗？** 响应确实显式使用Synthetic中间实体，但关系内容、权威措辞和末句答案提示仍混杂，不能单独归因于多跳推理。
7. **是否支持继续扩大？** `CONDITIONAL GO`；只支持预注册、有界扩大，不支持全量Reader。
8. **距离有说服力的研究贡献还缺什么？** 需要更多独立QID、Hotpot/MuSiQue有效案例、`CHAIN_NO_CONCLUSION`与`DIRECT_SAME_MODALITY`消融、独立/人工语义复核，以及固定上下文之外的自然检索验证。
