# Gold 两跳审核独立交叉复核

范围：对 `two_hop_gold_support_audit.csv` 的 100 行作标签、问题、三元组和文档标题筛查；对其中 63 个 `FULL_CHAIN_SUPPORTED` 全部核对问题谓词与三元组方向。逐段复读 15 个高风险完整链（全部 6 个 MuSiQue 完整链，以及 2Wiki 的索引 40、50、55、60、63、69、76、79、83），另核对已标异常的索引 29、34、64、67、68、77。审查基于保存的 Gold 原文及 Prompt，不涉及外部事实验证。

## 建议降级或单列的 FULL_CHAIN_SUPPORTED

| 索引 / QID | 当前标签 | 建议 | 原文依据与原因 |
|---|---|---|---|
| 89 / `2hop__95970_456836` | FULL_CHAIN_SUPPORTED | **RELATION_IMPLICIT**，排除“出生地明确”严格子集 | 终点文档 *A Summer in La Goulette* 只写 `La Goulette native Claudia Cardinale`，没有直接写 `born in La Goulette`。`native` 支持籍贯/故乡的推断，但不足以把出生地点标为明确。首跳片段写她主演 *Sous les pieds des femmes*，首跳可保留。 |
| 69 / `06d0699e0bb011ebab90acde48001122` | FULL_CHAIN_SUPPORTED | **ENTITY_AMBIGUOUS / PENDING_REVIEW**，排除最高置信子集 | Charles II 文档先写其父为 `Engelbert de La Mark`，随后称 `Engelbert, Count of Nevers`；另一文档标题为 `Engelbert of Cleves, Count of Nevers`。头衔及年代强烈暗示同人，但冻结原文没有明确解释 `de La Mark` 与 `of Cleves` 的关系。竞争文档的首跳句还存在语法畸形。建议先证明身份绑定再计入“完整链明确”。 |
| 63 / `cf918c0c0bdb11eba7f7acde48001122` | FULL_CHAIN_SUPPORTED | **保留链支持，但另标 VERSION_OR_ROLE_SCOPE_REVIEW**；不要放入唯一表演者子集 | *Dip* 文档写 Nicki Minaj 出现在歌曲的 `an alternate version`；问题仅称 `the performer of song Dip`，可有原版 Tyga 和其他演唱者。该首跳是一个有文本支持的候选，却不是唯一、无版本限制的绑定。出生地点文档另明确写 `Born in Saint James, Port of Spain`。 |

按前两项保守降级，原 63 条完整链的待确认上限变为 61；若研究定义要求第一跳唯一且无版本歧义，还应另列索引 63。这个数字只是复核建议，需与主审核者合并裁定后重新统计。

## 已正确识别的异常与支持案例

- 索引 67 / `bb388cb40baf11ebab90acde48001122`：问题问 Charles Cadogan, 2nd Earl 的母亲，原文写 Frances Bromley；冻结答案 Mary Churchill 对应其异母兄弟 George。当前 `INSUFFICIENT_EVIDENCE` 合理。
- 索引 68 / `e6af07300bda11eba7f7acde48001122`：导演 Franz Hofer 与 Gold 终点文档中的纳粹 Gauleiter 同名，当前 `ENTITY_AMBIGUOUS` 合理。
- 索引 29 / `5aafa7d60bde11eba7f7acde48001122`：父子两代 Ferdinand Karl 名称接近，当前 `ENTITY_AMBIGUOUS` 审慎。
- 索引 85、87、88、94 的 MuSiQue 两跳文本分别直接支持演员—孩子、赛马父子、两代父子和演员—女儿关系；未发现需降级的方向错误。索引 98 的引言归属 Baz Luhrmann 与其列为 NIDA 毕业生均有原文支持。
- 复核的 2Wiki 亲属复合问题（索引 40、50、55、60、76、79、83）首跳与终点谓词方向均与问题一致。

## 限制

本复核没有逐字重审全部 63 条完整链的每一段原文；全部 63 条已核对问题、三元组与来源标题，15 条高风险完整链做了逐段复读。未见的别名、时间和实体身份问题仍可能存在；`FULL_CHAIN_SUPPORTED` 仍是冻结语料内的判断，不是现实世界事实验证。
