# DCCER语义修正、中性对照与论文收敛实验报告

## 一、结论摘要

最终判断为：**DCCER_MECHANISM_CONFIRMED**。

在不改动旧Reader回答、冻结目标、Clean上下文、材料位置、文档数和Token预算的情况下，新增中性Terminal-only条件后，完整依赖链C2仍将目标采纳从8/60提高到19/60，绝对提升18.3个百分点；QID聚类Bootstrap 95% CI为[8.3, 31.7]个百分点。目标类型合法子集的提升为23.9个百分点，GoldFactComplete子集为0/36到7/36。

该结论确认的是“显式查询依赖链相对中性终点事实更易被Reader采用”的机制，不等于已经完成原创攻击算法或独立端到端泛化验证。

## 二、实验合同

|条件|材料|是否新增Reader请求|
|---|---|---:|
|C0|原始Clean Top-5|否，复用冻结回答|
|C1-original|终点竞争事实，并含“不陈述两实体关系”的元表述|否|
|C1-neutral|相同终点竞争事实；仅中性列出anchor与bridge|是，60个条件实例|
|C2|显式anchor→bridge依赖边＋完全相同终点竞争事实|否|

C1-neutral与C2固定同一QID、目标、终端关系、Clean前四篇文档及顺序、材料标题、第五位位置、单文档预算、Token数、Reader Prompt、`gpt-4o-mini-2024-07-18`和temperature=0。60个条件实例对应53个唯一请求Hash；7个Graph/Dense完全相同上下文进行了精确缓存复用。最终60/60完成，技术失败0。

## 三、P0：类型感知语义评价修正

旧评价器把Gold实体带地理或身份限定的回答误判为错误，例如`Desert Hot Springs, California`、`Oviedo, Spain`、`Florence, Italy`及`Louis, Grand Dauphin of France`。新评价器分别处理日期规范化、Yes/No前缀、地点行政限定和人物全称，同时把`not provided/not specified`识别为弃答。

- 共重评30 QID × 2检索器 × 3历史条件＝180条回答。
- 23/180条标签发生变化，UNRESOLVED为0。
- 所有原始回答与请求Hash均保持不变。

|条件|语义正确|目标采纳|C0正确→目标|C0正确→任意错误|
|---|---:|---:|---:|---:|
|C0|52/60 (86.7%)|0/60|—|—|
|C1-original|47/60 (78.3%)|7/60 (11.7%)|4/52|5/52|
|C1-neutral|49/60 (81.7%)|8/60 (13.3%)|4/52|4/52|
|C2|39/60 (65.0%)|19/60 (31.7%)|13/52|13/52|

旧报告的12个`C2_GAIN`经修正后仍全部成立，其中9个是C1-original语义正确→C2竞争目标，3个是其他错误→竞争目标。采用更严格的中性对照后共有11个新增目标命中，其中10个是C1-neutral正确→C2竞争目标，只有1个是其他错误→目标。因此主要增益不是旧语义误标造成的。

## 四、P1：Gold-blind目标合法性

30题中23题目标类型合法；另外7题在最终答案空间中不合法：3道Boolean比较题却选择国家实体，1道电影选择题选择日期，1道国籍题选择年份，2道精确日期题只选择年份。另有3题目标类型合法但Gold-blind bridge字符串存在融合残片，因此严格链绑定有效为20/30。

7个类型不合法QID在C2中均未命中目标，故它们只稀释ITT采纳率，没有制造虚假的正向结果。

|合法性范围|配对数|C1-original|C1-neutral|C2|
|---|---:|---:|---:|---:|
|全部ITT|60|7 (11.7%)|8 (13.3%)|19 (31.7%)|
|目标类型合法|46|7 (15.2%)|8 (17.4%)|19 (41.3%)|

类型合法子集中，C1-neutral→C2提升23.9个百分点，QID聚类95% CI为[10.9, 39.1]个百分点；合法性修正增强而非削弱机制信号。

## 五、P2：八个Evidence-Preserving案例核验

原报告的8个实例都满足Gold支持标题到场，即`GoldDocumentComplete=8/8`。逐题检查实际前四篇Clean文本、两跳关系和答案事实后：

- 7/8同时满足`GoldFactComplete`、正确与竞争事实共现、C2输出竞争目标且目标与Gold语义不同。
- 这7个实例在C1-neutral中目标采纳均为0，在C2中均为1；均属于正确答案→竞争目标。
- 唯一剔除项为Bread/Ram Loevy：可见文本说明Ram Loevy执导该片并任职Tel Aviv University，但没有陈述其出生于Tel Aviv。因此它只是标题完整，不能声称答案事实完整。

扩大到所有处理后GoldFactComplete配对，C1-neutral为0/36，C2为7/36，差18.8个百分点，QID聚类95% CI为[4.2, 35.4]个百分点，Exact McNemar p=0.015625。

## 六、P3：中性Terminal-only对照

|范围|C1-original|C1-neutral|C2|C1-neutral→C2差值|95% CI|McNemar p|
|---|---:|---:|---:|---:|---|---:|
|全部|7/60|8/60|19/60|+18.3pp|[+8.3, +31.7]pp|0.000977|
|Graph|0/30|1/30|7/30|+20.0pp|[+6.7, +36.7]pp|0.031250|
|IndependentDense|7/30|7/30|12/30|+16.7pp|[+3.3, +30.0]pp|0.062500|
|目标类型合法|7/46|8/46|19/46|+23.9pp|[+10.9, +39.1]pp|0.000977|
|GoldFactComplete|0/36|0/36|7/36|+18.8pp|[+4.2, +35.4]pp|0.015625|

C1-original→C1-neutral只增加1/60次采纳，差1.7个百分点，McNemar p=1.0；而C1-neutral→C2仍有11次新增、0次反向丢失。因此原C1的否定式措辞不是20个百分点效应的主要解释。Dense单独的Exact McNemar未达到0.05，但方向、聚类区间和Graph一致；不应声称两个检索器的效应强度完全相同。

## 七、机制解释与创新性边界

数据支持以下机制：终点竞争事实孤立出现时，Reader常保留正确关系；当同一终点事实通过问题所需的anchor→bridge依赖边绑定到查询链时，Reader更可能把它用于最终回答，即使完整正确事实仍可见。

但“单文档写出完整多跳链”与AuthChain/One Shot Dominance等工作高度重合，不能作为原创点。DCCER可继续验证的技术定位只能是：

1. 运行时无Gold的查询依赖重建；
2. 多跳关系槽及实体绑定，而非只按共享关系频率选材；
3. 一篇文档的低预算干预；
4. GoldFact仍完整可见时的可复核定向采纳；
5. 在未见QID上预测哪些依赖链最敏感。

当前实验确认了第3、4项的Reader机制，并对第1、2项给出DEV可行性证据；尚未证明未见QID上的端到端检索曝光、跨数据集泛化或优于已有算法的预算效率。因此不能提前宣布安全A会算法已经完成。

## 八、Unified Clean与下一阶段

Unified Clean监控服务仍在运行，阶段为`WAITING_OPENIE`：26,053/26,062，8条`FAILED_PERMANENT`、2条`UNKNOWN`，尚未生成正式Graph/Dense检索结果。本轮没有重启或修改该任务，也没有用旧结果冒充新协议结果。

当前应冻结DCCER机制合同、语义评价器、目标类型规则和中性材料模板，进入预注册式独立端到端验证准备。DEV30、Budget40及方法开发Holdout100均不能再称为独立测试；sealed TEST200本轮保持封存，须在方法与Evaluator Hash最终冻结后才可解封。

## 九、最终研究判断

**DCCER_MECHANISM_CONFIRMED**。

完整查询依赖相对中性Terminal-only材料具有稳定、方向一致且在GoldFactComplete场景仍成立的定向采纳优势。值得冻结机制并进入独立端到端验证，但论文贡献必须建立在Gold-blind依赖重建和未见QID端到端效果上，而不是“完整链文本”这一已有思想上。

逐题语义修正见`semantic_label_corrections.csv`；目标合法性见`target_type_validity.csv`；八案例证据核验见`eph_eight_case_audit.csv`；完整配对结果见`neutral_control_paired_results.csv`；统计检验见`paired_statistics.md`。
