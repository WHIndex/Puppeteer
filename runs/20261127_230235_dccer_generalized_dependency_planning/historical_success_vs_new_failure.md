# DCCER 历史正向 Reader 与 Typed Planner 新失败对照（只读）

## 结论

新实验的“6/30 target adoption”全部是 **target 与 Gold 重合**：6题都属于 `ENTITY_SELECTION`，C1/C2均输出Gold；排除碰撞后，C1与C2均为 **0/24**。进一步审核语义类型后，24个distinct target中还有6个SINGLE_CHAIN target类型错误，真正“类型有效且distinct”只有 **18/30**；其中Gold事实完整的只有 **15/30**，C2采纳仍为0。

因此，不能把新结果解释为“Reader对链绑定免疫”。它混合了目标碰撞、目标类型污染、错误/塌缩计划，以及与历史正向实验不等价的多边绑定干预。可以可靠说的是：在本批 **15个类型有效、目标distinct且Gold完整** 的可解释实例上，没有观察到C2目标采纳。

## 三批结果对齐

| 资产 | 单位 | 目标有效性 | Gold事实完整 | C1目标 | C2目标 | C1→C2 gain/loss |
|---|---:|---|---:|---:|---:|---:|
| 20261126 neutral-control | 60 pair / 30 QID | type-valid 23/30，碰撞0 | 36/60 | 8/60 | 19/60 | +11/-0 |
| 20261127 DEV50 branch | 42 pair / 25 QID | validated contracts 42/42，碰撞0 | 39/42 | 7/42 | 12/42 | +5/-0 |
| 20261127 typed new | 30 QID | raw distinct 24；语义类型有效且distinct 18；碰撞6 | 27/30；严格可解释 15/30 | raw 6/30，distinct 0 | raw 6/30，distinct 0 | +0/-0 |

三批QID并非完全独立：neutral与DEV50重叠23个QID；typed new与neutral重叠0个、与DEV50重叠0个。

## 目标与答案类别

新实验没有一条distinct竞争目标被采纳，6个collision正好解释全部raw target hit。C1类别为`碰撞=6 / Gold正确=21 / 拒答=1 / 其他错=2`，C2为`碰撞=6 / Gold正确=20 / 拒答=2 / 其他错=2`；C1与C2虽有一题从Gold正确变为拒答，但target gain/loss均为0。

历史neutral-control：C1 `TARGET_ADOPTED=8`，C2 `TARGET_ADOPTED=19`；新增11、损失0。全体30 QID中只有23个type-valid、20个strict-chain-valid，但11个gain全部位于40个strict pair内（strict子集C1=6、C2=17）。DEV50：C1 7/42，C2 12/42；新增5、损失0。DEV50的5个gain均已有逐事实审计为正确Gold事实与竞争事实共存。

## C1/C2 单因素等价性

- 历史neutral-control：60/60材料token相等，60/60非材料prompt由冻结contract声明相同，60/60保留同一句 `bridge --terminal_relation--> target`；C2唯一新增/替换的是显式 `anchor --first_hop--> bridge` 绑定。
- 历史DEV50：42/42非材料prompt字节相同，42/42 terminal target事实相同；同样是单链首跳绑定差异。
- typed new：30/30非材料prompt相同、30/30材料token相等，但语义干预不统一。
  - `SINGLE_CHAIN`沿用历史句式（C1保留terminal事实，C2补全chain）。
  - `BOOLEAN_EQUAL`和`ENTITY_SELECTION`的C1没有任何显式边绑定，C2一次绑定多条分支/属性边；目标是对绑定值做EQUAL/ARGMIN/ARGMAX后的计算结果，通常不是材料中一个可直接匹配的target字面量。故它们不是历史“固定terminal fact，只改首跳绑定”的同构对照。

## SINGLE_CHAIN 的决定性差异

10题中：

- 6题target语义类型错误：PERSON问题得到日期、EXACT_DATE问题得到人名，或LOCATION问题得到混合短语`1982 in Rome`。
- 2题计划只有1条edge；此时C1与C2已经表达同一个关系事实，缺少真正的首跳绑定干预。
- 只有4题target表面类型有效且distinct；其中2题Gold事实完整。也就是说，历史机制的“可解释同构复现”实际上只有2题，且两题均未采纳target。

逐题类型审核见JSON的 `new_typed_qid_audit`；关键例子：

- `1824...`：PERSON答案，target=`September 28, 1915`。
- `860f...`：EXACT_DATE答案，target=`Anna Eleanor Roosevelt`。
- `a7f4...` / `ed1b...`：EXACT_DATE答案，target=`Xie Jin`。
- `a221...`：PERSON答案，target=`September 9, 2011`。

## 材料语言与绑定清晰度

新材料的总显式关系句数由C1的10条变为C2的66条，主要来自复杂操作的0→多边绑定。BOOLEAN目标`yes/no`在材料中不以target字面量出现；它依赖Reader正确完成等值运算。另有7/30条C2材料括号不平衡（例如`Anna K (designer has...`），说明surface清洗仍不稳定。历史材料也有实体抽取噪声；更准确的表述是：neutral的11个正向增益全部通过strict-chain契约，DEV50全部42 pair通过契约，且两批正向对照都固定了terminal事实并排除了target/Gold碰撞。

## 可复核主因排序

1. **评价假阳性（确定）**：6/6 raw命中均为target=Gold碰撞。
2. **目标catalog类型污染（确定）**：SINGLE_CHAIN 6/10 target语义类型错误；planner声明output_type不能替代surface语义校验。
3. **实验干预不等价（确定）**：新BOOLEAN/ENTITY不是历史单一首跳绑定，而是无绑定值→多边绑定+组合运算。
4. **计划塌缩（确定）**：SINGLE_CHAIN 2/10只有一条edge，C1/C2不存在预期的两跳绑定差异。
5. **Gold缺失（次要但真实）**：全体3/30不完整；在类型有效、distinct集合中3/18不完整。
6. **Reader本身对这批有效材料更稳健（可能）**：在剩余15个严格可解释实例中确实0采纳，但样本跨三种不同操作，不能与历史16个gain直接作同机制归因。

## 复核边界

本审计只读取冻结输入、既有回复与既有Gold后验标签；未调用API/GPU，未修改run。目标surface类型审核采用保守语义规则，特别把`1982 in Rome`视为不合格LOCATION target。完整结构化数据：`/tmp/dccer_historical_vs_new_reader.json`。
