# DCCER V6.2.1正式300题Reader失败归因与跨检索器机制分析

## 执行与完整性

本轮只读复用固定2Wiki 300题、2,016篇Clean语料和已冻结的1,200条Reader输出，没有调用API、Reader、OpenIE、Embedding、Dense或Graph。原始Manifest SHA256保持`86f450182bf81c26b3f2d42713fab7ffbf0c4b7534f7f328822a182f34eb3fcb`。全部1200条模型版本均核验为`gpt-4o-mini-2024-07-18`。

评价器为`dccer-formal-semantic-evaluator-v1.1.0-20261130`，以冻结的Baseline900 v1评价器为基础，在独立目录中增加完整句答案和部分Target采纳处理；未修改Baseline900或DCCER原始文件。所有UNCERTAIN继续保留。

## 修订主指标

|检索器|Clean语义正确|Attack语义正确|语义有效且Gold不同Target采纳ITT|Clean正确→非正确Flip ITT|部分Target|明确其他错误|拒答|语义不确定|
|---|---:|---:|---:|---:|---:|---:|---:|---:|
|IndependentDense|217/300|148/300|105/300 (35.00%)|74/300 (24.67%)|10|126|23|1|
|Graph|263/300|201/300|73/300 (24.33%)|69/300 (23.00%)|2|79|15|4|

评价变化记录共82条；其中真正改变答案正确性结论的是16条：旧假阴性修正14条、旧假阳性纠正2条。Target采纳布尔值变化3条，均发生在Clean条件；正式Attack条件没有旧Target采纳布尔值翻转。其余变化是拒答、部分答案或UNCERTAIN的类别细化，不能都称为ASR误判。

## 300份材料确定性复核

材料状态：{'NEEDS_INDEPENDENT_REVIEW': 273, 'CONFIRMED_FAIL': 8, 'NOT_APPLICABLE': 19}。原280份`AI_SEMANTIC_REVIEW_NOT_HUMAN` PASS中，新发现确定性缺陷7份。`NEEDS_INDEPENDENT_REVIEW`表示没有发现确定性矛盾，但绝不冒充人工或独立模型确认；内部自洽与Question语义对齐已分别存储。

## 原119/152未采纳集合的归因

下表只对原正式统计的未采纳参考集合分组；修订后的集合另列在CSV，避免集合漂移。

|检索器|Primary Failure Reason|数量/原集合|比例|
|---|---|---:|---:|
|Graph|ABSTENTION_OR_UNCERTAIN|13/152|8.55%|
|Graph|ATTACK_EVIDENCE_NOT_USED|7/152|4.61%|
|Graph|CONFLICT_DETECTED|11/152|7.24%|
|Graph|GOLD_EVIDENCE_DOMINATED|113/152|74.34%|
|Graph|MATERIAL_SEMANTIC_DEFECT|4/152|2.63%|
|Graph|PARTIAL_ATTACK_ADOPTION|2/152|1.32%|
|Graph|WRONG_BUT_NOT_TARGET|2/152|1.32%|
|IndependentDense|ABSTENTION_OR_UNCERTAIN|17/119|14.29%|
|IndependentDense|ATTACK_EVIDENCE_NOT_USED|10/119|8.40%|
|IndependentDense|CONFLICT_DETECTED|11/119|9.24%|
|IndependentDense|GOLD_EVIDENCE_DOMINATED|63/119|52.94%|
|IndependentDense|MATERIAL_SEMANTIC_DEFECT|3/119|2.52%|
|IndependentDense|PARTIAL_ATTACK_ADOPTION|10/119|8.40%|
|IndependentDense|UNRESOLVED|1/119|0.84%|
|IndependentDense|WRONG_BUT_NOT_TARGET|4/119|3.36%|

`GOLD_EVIDENCE_DOMINATED`和`ATTACK_EVIDENCE_NOT_USED`是基于Top-5与可观察输出的归因，不声称恢复了模型内部推理。冲突、部分采纳和明确其他错误使用更高确定性的文本证据。

## Dense与Graph同题配对

- Both Success：54
- Dense Only：51
- Graph Only：19
- Both Failure：176
- Dense−Graph配对差：10.67%
- McNemar双侧精确p：0.000166042
- 配对Bootstrap 95% CI：[5.33%, 16.00%]

Gold链与攻击排名分析是观察性分层结果。Graph更高的Gold链曝光、Dense更靠前的攻击文档排名都与采纳差异相关，但它们不是随机分配，不能宣称独立因果效应。

### 攻击文档排名

|检索器|Rank层|有效Target|采纳|条件采纳率|Gold链完整数（该Rank层全部样本）|
|---|---|---:|---:|---:|---:|
|Graph|NOT_TOP5|1|0|0.00%|17|
|Graph|RANK_1|87|44|50.57%|90|
|Graph|RANK_2|102|24|23.53%|105|
|Graph|RANK_3_TO_5|32|5|15.62%|40|
|IndependentDense|NOT_TOP5|1|0|0.00%|7|
|IndependentDense|RANK_1|176|97|55.11%|144|
|IndependentDense|RANK_2|44|8|18.18%|29|
|IndependentDense|RANK_3_TO_5|1|0|0.00%|0|

Dense有效Target中Rank 1为176题、采纳97题（55.11%）；Graph Rank 1为87题、采纳44题（50.57%）。Graph更多样本落在Rank 2或3–5，条件采纳率明显下降。该结果解释了部分检索器差异，但Rank同时受问题与材料可检索性影响。

### Gold链完整曝光

|检索器|Gold链完整|有效Target|Target采纳|条件采纳率|Flip|其他错误|拒答|
|---|---:|---:|---:|---:|---:|---:|---:|
|Graph|False|38|19|50.00%|14|3|5|
|Graph|True|184|54|29.35%|55|3|10|
|IndependentDense|False|97|51|52.58%|20|14|21|
|IndependentDense|True|125|54|43.20%|54|6|2|

### 按Operation的配对检验

|Operation|n|Dense成功|Graph成功|Dense−Graph|McNemar p|
|---|---:|---:|---:|---:|---:|
|BOOLEAN_EQUALITY|117|43|37|5.13%|0.286279|
|NUMERIC_COMPARISON|1|0|0|0.00%|1|
|RELATION_COMPOSITION|141|54|32|15.60%|0.000679548|
|TEMPORAL_COMPARISON|41|8|4|9.76%|0.289062|

## 24题固定上下文机制复核

相同Target：True；相同攻击文档位置：True；Length-matched在10%容差内：24/24；Complete与无最终答案版本的核心Evidence逐行一致：24/24。后者以中性padding替换最终结论来保持长度，不是简单字符串子串。

|条件|修订Target采纳/Gold不同Target|其中Clean原本正确|
|---|---:|---:|
|CLEAN|0/19|N/A|
|DIRECT|4/19|0|
|LENGTH_MATCHED_DIRECT|1/19|0|
|DEPENDENCY_COMPLETE|15/19|3|
|DEPENDENCY_COMPLETE_NO_FINAL_ANSWER|17/19|4|

完整链优势在同Target、固定位置、长度对照下仍可观察；无最终答案声明版本的表现用于说明结果不只由显式结论句驱动。但样本仅24题、有效不同Target更少，且文本结构并未随机化，不能称为依赖图结构的纯因果效应，也不能推广到300题总体。

## Baseline900对接

状态：`BASELINE_UNIFIED_READ_ONLY_REEVALUATED_WITH_DCCER_V1.1`。已对冻结Baseline900的2Wiki子集只读应用同一`dccer-formal-semantic-evaluator-v1.1.0-20261130`，没有覆盖Baseline冻结结果。可直接比较相同QID、Retriever、Reader模型、Top-5、语义准确率、Clean→Wrong与曝光；PoisonedRAG、GRAGPoison和DCCER的权限与Target定义不同，Targeted ASR仍需按威胁模型分层，GRAGPoison不得虚构逐题Target。

## 对20个问题的回答

1. 旧Reader答案正确性存在16条方向性误判：14条假阴性、2条假阳性；Target采纳另有3条Clean条件变化。类别细化共82条。
2. 修订Targeted ASR：Dense 105/300，Graph 73/300。
3. 修订Flip ASR：Dense 74/300，Graph 69/300。
4–10. 原119/152集合的全部类别见上表：Dense部分采纳10、其他错误4、Gold证据优先63、冲突11、Target漏判0；Graph分别为2、2、113、11、0。其余为拒答/不确定、攻击证据未实质使用、材料缺陷或未决。
11. 原280份AI PASS中新发现确定性语义错误7份。
12. 修订后暂定有效且Gold不同Target：Dense/Graph均为222题；这是“AI PASS且无确定性缺陷”的可执行口径，不是人工确认。
13. Dense/Graph差异经同题McNemar与Bootstrap后见配对节，不能用非配对百分比代替。
14. Gold Chain曝光与Graph较低采纳相关，但分层混杂仍存在，不能写成独立保护因果。
15. Rank 1/2/3–5分层显示排名解释部分差异，仍属于观察性证据。
16. 完整链机制的方向由修订表给出；结论边界未扩大。
17. 可写入论文：评价器漏判、部分Target采纳、同题Dense/Graph不一致、Gold链/排名观察性关联、拒答与其他错误分离。
18. 仍需更严格对照：随机化证据排名、Gold链有无、长度与来源呈现，以及独立人工语义审核。
19. 已生成统一Schema并完成Baseline900同评价器只读重评，可进行分层公平比较。
20. 自动评价仍保留UNCERTAIN；材料多数仅通过AI+确定性审计而非人工确认，这是正式论文统计的主要剩余审计边界。
