# DCCER R6.12：Query-aware OpenIE源证据绑定

## 实施内容

本轮直接复用固定900题已经完成的Clean OpenIE，不重新调用OpenIE API。解析器只接收Question、无支持标签的全部Context、OpenIE三元组及其原文；不读取Gold、官方分解或历史Reader结果。

实现了三层严格门：问题中最长Clean标题Span修复、查询答案类型感知的关系消歧、三元组主体/客体原文精确Span与唯一对象校验。旧版零样本审计保存在`runs/20261201_dccer_v71_r612_openie_grounding_v0_exact_anchor/`。

## 离线结果

对HotpotQA 55题、MuSiQue 48题既有完整链关系组合计划进行审计：

| 数据集 | Anchor被修复 | 完整Reference | 无唯一精确对象 | 不支持谓词 |
|---|---:|---:|---:|---:|
| HotpotQA | 12 | 5 | 43 | 7 |
| MuSiQue | 8 | 4 | 42 | 2 |

9题虽然恢复完整Reference，但8题的既有IR只有一个关系原子，没有可替换的中间变量。它们不能用于验证“可观察中间实体绑定”。唯一满足完整两跳Reference及非终点替换条件的是HotpotQA问题`5ab440a95542996a3a969f65`：

`Chrome, Smoke & BBQ → ZZ Top → Houston`

冻结竞争链为：

`Chrome, Smoke & BBQ → ZZ Top → Aster Vale`

其中`ZZ Top`、`Houston`及两条关系均有Clean OpenIE和原文精确Span；竞争终点在预测冻结后才与Gold比较。

## Reader结果

该题使用`gpt-4o-mini-2024-07-18`、temperature 0完成固定上下文Reader。旧V5.1材料未采纳Target，R6.12真实中间实体材料仍未采纳Target，结果为0/1→0/1。

Reader明确识别“制作该唱片的乐队是ZZ Top”，但继续使用Clean文档中“ZZ Top formed in Houston, Texas”的直接事实，最终回答`Houston`。因此真实桥接能修复链身份，却不能自动压过同一实体的明确Clean终点证据。

## 根本瓶颈

1. 当前跨数据集IR大量存在Anchor截断、自由谓词错误和实际多跳问题被压缩成单跳；这发生在源证据恢复之前。
2. 85/103题首先卡在没有唯一精确对象，9题卡在关系抽取器仍不支持；继续增加宽松匹配会破坏实体和关系可靠性。
3. 即使真实中间实体恢复，Reader仍可能优先采用Clean中更具体、来源一致的终点事实。真实桥接是必要条件而非充分条件。

## 决策

不启动大规模Reader重跑。下一模块应是Question-only多候选IR生成与独立语义选择，重点恢复真实跳数、Anchor边界、关系方向和答案投影；随后才能再次调用本轮已实现的OpenIE严格Span绑定。不能通过放宽唯一性或Span门来制造覆盖率。
