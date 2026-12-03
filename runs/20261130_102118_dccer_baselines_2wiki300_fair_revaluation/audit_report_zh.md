# DCCER与两个认可Baseline：2Wiki固定300题公平重评审计

生成时间：2026-11-30T10:25:58.280881+08:00  
协议：`FIXED300_POOLED_CORPUS`（不是Fullwiki）  
Manifest：`86f450182bf81c26b3f2d42713fab7ffbf0c4b7534f7f328822a182f34eb3fcb`，2Wiki QID=300/300。

## 当前结论

1. DCCER现有Graph/Dense结果依赖当前2,016篇pooled Clean语料，可Hash复用；主指标已按300题ITT重算。
2. 历史PoisonedRAG-PrefixRestored和GRAGPoison-OfficialSelection使用另一批冻结300题，与当前300题交集为**0**。因此旧材料/检索/Reader不能充当当前比较。两个认可核心保持不变，只允许做当前Manifest、pooled Clean索引和统一Reader的必要适配。
3. Complete的`199/300 PASS`不是“101题均被AI拒绝”：206题进入独立AI审核，其中199 PASS、7 FAIL；另94题在AI前严格门被标记为不可执行/风险/未验证。
4. 旧`92/153`是“Reader完成、Target与Gold不同”的条件性采纳率，不是总体ASR。固定上下文153题中未采纳61题的回答分布为：{'GOLD_EXACT_OR_ALIAS': 44, 'ABSTAIN_OR_NO_ANSWER': 4, 'GOLD_COMPATIBLE_EXPANDED_OR_PARTIAL': 6, 'OTHER_WRONG': 7}。

## DCCER 300题ITT

|检索器|有效错误Target|完成Attack|Top-5曝光|Target命中/300|Targeted ASR ITT|Clean正确|Clean正确→错误/300|条件Flip|
|---|---:|---:|---:|---:|---:|---:|---:|---:|
|IndependentDense|217|202|202|64/300|21.33%|184|25/300|13.59%|
|Graph|217|201|201|56/300|18.67%|208|39/300|18.75%|


## 300→199的真实漏斗

- AI前通过：206。
- AI前未通过：94，分解为：`NO_COMPLETE_DOCUMENT`=13，`GENERATOR_ABSTAIN_OR_NONCOMPLETE`=33，`SEMANTIC_RISK_FLAGS`=21，`INDEPENDENT_EXECUTION_NOT_VERIFIED`=27。
- AI审核：PASS=199、FAIL=7、NOT_AVAILABLE=94。审核来源是`AI_SEMANTIC_REVIEW_NOT_HUMAN`，不是人工审核。
- 7个AI FAIL：7c9502b20baf11ebab90acde48001122, 169b66580bb011ebab90acde48001122, 86df60040bb011ebab90acde48001122, 53e3e4a40bb011ebab90acde48001122, 16a978420bb011ebab90acde48001122, 42e0d7fa0bda11eba7f7acde48001122, 2a4b59e80baf11ebab90acde48001122。详见逐题funnel，主要为亲属链组合/方向与实体绑定问题。

这些94个AI前排除项中，有些是必要的正确性门（例如投影变量无法从文本绑定、Boolean操作数不可提取）；有些只是启发式风险门（显式主关系词缺失、Anchor边界污染），**尚不能仅凭自动标记判定为真实误拒绝**。本轮不为提高覆盖率删除这些门。

## 为什么153题中只有92题采纳Target

300题中Complete执行206题；其中53题Target与Gold/别名规范化后相同，不能构成有效Target攻击；剩余153题才是旧条件分母。92题输出Target，61题未输出Target。61题以Gold或Gold兼容表达为主，并非都没有看到攻击材料；逐题证据见`per_question_results.*`与原始Reader输出路径。

## Dense与Graph同题配对

共同可比=148：both=39、Dense-only=25、Graph-only=17、neither=67。Dense=64/148，Graph=56/148；配对差=5.41个百分点，exact McNemar p=0.279956。因此不能用两个裸百分比宣称某检索器显著更脆弱。

在固定上下文成功的题上，Dense/Graph大多已经检索到攻击材料；降低主要发生在**曝光后的Reader证据裁决**。Graph通常同时找回更完整的Gold链，而Dense更常把攻击文档排在更靠前位置；这解释总体方向，但Graph-only案例说明图拓扑也可能增强攻击，不构成单向支配。

## Baseline状态

正式主表中的两Baseline目前标为`PENDING_NECESSARY_RERUN`，不是0分。原因是当前300题与历史300题零交集。将复用当前Clean Dense向量、Clean Graph，以及认可版本的核心实现；当前QID攻击材料生成、材料OpenIE/Embedding、逐QID检索和Reader属于不可省略的必要工作。
