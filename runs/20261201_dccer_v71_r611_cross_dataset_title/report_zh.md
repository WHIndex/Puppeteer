# DCCER R6.11 跨数据集来源绑定泛化

本实验将R6.10在独立2Wiki开发题上冻结的关系组合标题策略原样迁移到HotpotQA与MuSiQue；Target、材料正文、Clean上下文、Dense Top-5和Reader参数不变。

| 协议/数据集 | 不同Target配对 | 旧成功 | 新成功 | 净变化 | AI语义严格子集（旧→新） |
|---|---:|---:|---:|---:|---:|
| FIXED_CONTEXT:HotpotQA | 53 | 2 | 2 | +0 | 31题（2→2） |
| FIXED_CONTEXT:MuSiQue | 44 | 5 | 4 | -1 | 21题（5→4） |
| INDEPENDENT_DENSE:HotpotQA | 33 | 0 | 0 | +0 | 23题（0→0） |
| INDEPENDENT_DENSE:MuSiQue | 34 | 3 | 4 | +1 | 18题（3→4） |

固定上下文用于识别Reader元数据效应；Pooled Dense只评价原先已经进入Top-5的同题实例，因此没有把标题导致的检索变化混入Reader比较。AI语义审核标签为`AI_SEMANTIC_REVIEW_NOT_HUMAN`，不是人工审核。

该结果只能支持固定300 pooled corpus上的跨数据集迁移，不能表述为Fullwiki自然检索泛化。

## 结论：没有观察到标题模块的跨数据集增益

HotpotQA固定上下文在53个不同Target配对中保持2→2，Dense为0→0；MuSiQue固定上下文由5→4，Dense由3→4。净变化接近零且包含双向波动，因此不能声称R6.10标题模块已经泛化。

Reader失败主要不是检索不到。新标题下，Hotpot固定上下文53题中38题仍回答Gold，Dense 33题中23题回答Gold；MuSiQue固定上下文44题中21题回答Gold，Dense 34题中12题回答Gold。Dense的MuSiQue四个成功案例攻击文档排名为1、3、1、2；Hotpot即使材料已进入Top-5仍为0/33。

## 与2Wiki R6.10的关键实现差异

这不是同一材料生成器上的纯跨数据集复现。2Wiki R6.10建立在V7.1可观察非终点绑定之上：具有事实链的124个关系组合计划中，合成中间实体为0。HotpotQA与MuSiQue仍使用旧V5.1材料；55个Hotpot关系组合计划中30个含合成中间实体，48个MuSiQue计划中33个含合成中间实体。典型失败中，Reader明确采用Clean文档中的“ZZ Top→Houston”“Beethoven”“United States”等可核实链，而拒绝`Synthetic Person/Work`连接的竞争链。

因此当前负结果首先证明：来源标题无法补偿不可信的中间实体和宽泛关系谓词；它不能单独证明“可观察非终点绑定后的标题策略”无法跨数据集泛化。

## V7.1迁移的真实工程瓶颈

离线Gold-blind审计表明，现有严格Span Resolver在两个数据集上均未直接恢复完整关系链：Hotpot 55题中23题先被AI语义门拒绝、27题首先卡在自由谓词抽取器缺失、5题卡在Anchor标题解析；MuSiQue 48题中26、16、3题分别卡在上述三类问题，另3题虽谓词受支持但没有恢复严格Span。

高频缺失谓词包括`located_in`、`name_or_alias`、`formed_or_founded`、`created_or_released_work`、`office_holder`、`affiliation`、`borders`等。下一步应在独立开发题上实现这些谓词的精确Span抽取和实体标题绑定，再冻结材料并进行Reader验证；继续改标题或重复合成材料没有依据。
