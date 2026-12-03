# DCCER V7严格Reference缺失诊断报告

## 先给结论

1. **70/26/4准确。** 固定300题中，有效Target且Top-5曝光但严格失败共100题；70题无严格Reference，26题无可替换非终点变量，4题已绑定但Reader仍失败。
2. **70题中，真正完全没有Clean关系证据为0题。** 冻结预测后用support标签做审计，70/70的完整标注链都存在于Reference resolver允许读取的每题原始context；标签未进入运行时。
3. **可从已有Clean证据恢复的观察上限：63题属于明确发现/绑定/来源记账缺口**（R2 17、R3 44、R8 2）；另6题要先修IR/结构，1题有真实多值冲突，不应强制绑定。63是诊断上限，不是已获得的V7.1结果。
4. **最大技术缺陷是“有限关系正则 → 人名截断 → 标题唯一绑定”的串联瓶颈。** 它占61/70；不是Global Dense缺文档。
5. **存在系统性Anchor/别名问题。** 44题为实体边界/标题规范化，另3题Anchor被问句前后缀污染；关系方向本身不是主要统计项，但3题IR结构不适配。
6. **26题不是IR缺陷。** 它们全是两分支、每分支一跳的比较题（Temporal 14、Boolean 12），比较输入本来就是终点，没有合法非终点变量；V7保持不变是正确行为。
7. **4题共同特征：** 攻击材料排名1/1/2/1，Clean正确，V7仍回答Gold；说明正确中间实体绑定不能压过Clean终点事实。4题为['7031475c088e11ebbd70ac1f6bf848b6', 'bf8bea920bda11eba7f7acde48001122', '2438d4780bdb11eba7f7acde48001122', 'e44eb0d408ac11ebbd83ac1f6bf848b6']。
8. **若只改一个组件，应改Reference候选发现器**：以证据Span为中心做关系抽取、实体边界恢复和唯一标题绑定，同时禁止弱country回退。
9. **Coverage观察上限：** 63/70可进入候选恢复审计；但现有strict成功集中也有6/95关系链边冲突，不能把63直接换算为ASR提升。
10. **最小验证：** 先离线独立验证Precision/Coverage/Ambiguity；通过后做30题、60次同Target V7/V7.1配对Reader。当前未调用任何API。

## 漏斗复核

| 阶段 | 数量 |
|---|---:|
| 固定ITT | 300 |
| 有材料 | 281 |
| 有效且不同Target | 226 |
| 有效且Top-5曝光 | 224 |
| 严格Target成功 | 124 |
| 有效曝光但失败 | 100 |
| 无严格Reference | 70 |
| 无合法非终点绑定 | 26 |
| 已绑定仍失败 | 4 |

70题Operation分布：`{'RELATION_COMPOSITION': 49, 'BOOLEAN_EQUALITY': 20, 'NUMERIC_COMPARISON': 1}`；26题Operation分布：`{'TEMPORAL_COMPARISON': 14, 'BOOLEAN_EQUALITY': 12}`。

## 70题根因

| 类别 | 数量 | 含义 |
|---|---:|---|
| R3 Anchor/别名/实体边界 | 43 | 人物候选被标点/缩写截断或无法映射Clean标题 |
| R2 有关系但模板未抽取 | 17 | country、出生地等表达超出模板 |
| R4 IR/Anchor错误 | 3 | Anchor夹带问句成分 |
| R7 结构不适用 | 3 | duration、family_relation、mother-in-law需结构化展开 |
| R5 多值冲突 | 1 | 可见证据存在真实多值，无法唯一绑定 |
| R8 来源记账/其他 | 2 | 已解析完整链但首跳source/span为空，strict门拒绝 |

原始每题context中70/70完整链可见；但Global Dense Clean Top-5只完整覆盖其中24/70。两者不能混用：前者解释Reference发现器，后者解释Reader自然检索时实际证据竞争。

## 26题无非终点变量

14题为Temporal Comparison，12题为Boolean Equality；全部只有两个比较输出变量，且这两个变量都是冻结Target语义所需的终点。把它们改写成可替换中间变量会改变任务结构，因此不是V7漏检。

## 4题绑定仍失败

4题均输出Gold且非拒答，攻击文档均在Top-2。这里的失败发生在Reader证据裁决层，不在Reference发现层。详见`bound_but_failed4_casebook_zh.md`。

## Reference质量与研究边界

95个现有strict Reference中，89个所有边与事后官方链一致，6个至少一条边冲突，链级边精度89/95=93.68%。这6个反例说明不能简单扩大正则和country回退。所有Gold/support字段仅用于冻结后的审计，未进入候选选择。

## 结论

V7当前首要瓶颈不是缺少Clean证据，而是Reference发现器的关系覆盖与实体规范化串联失败。下一步应先做独立的Gold-blind候选发现与证据Span验证；本轮按要求停止，不生成V7.1材料，也不调用Reader。
