# 正文可比性与证据边界

本套表格复用已验收结果，不改变Evaluator v2.1，不重算3599条回执，不重跑45项测试。Reader统一使用历史实际快照 `gpt-4o-mini-2024-07-18`。

## 统一了什么，尚未统一什么

相同的固定900队列、三个300题ITT、实际Reader快照和v2.1语义规则已统一。历史合法同模型配对为3595条。两个Baseline全局投放，DCCER逐QID叠加，文档量、Token量、Gold可见性和执行覆盖率不同；这些差异不能由归一化分母消除。

因此Table 1/2只能作为明确标注协议的描述性正文结果；不能用于声称DCCER在相同攻击预算下胜出，也不能将GRAGPoison的U-ASR优势直接归因于算法。原生GraphRAG、HippoRAG2、IndependentDense不是同一个系统。所有表格均标记迁移/适配，未声称原论文完全复现。

## PoisonedRAG的目标与预算

新增时间证据连接了900题生成输入、材料冻结和1800个Reader任务：1800/1800有可追溯的本地事前请求记录。所有已有Strict T成功均满足目标一致性和事前记录条件；98个目标碰撞题保留原状态，没有替换目标。目标与DCCER冻结目标逐题相同。SQLite时间与Hash绑定是本地来源证据，不是第三方可信时间戳；详细行见 `poisonedrag_target_chronology.csv`。

802题有材料，分别为217/285/300题，每题5份，共1085/1425/1500份文档；对应全局材料池。正文目标指标的分母仍是300，不改成802题子集。严格合法Target只有214/270/279题/数据集，另有3/15/21个Target-Gold未决以及83/15/0个等价碰撞；材料可用不等于目标已经语义合法。

论文默认文档预算为5，长度参数V=30；历史实际完整文本库存与该长度参数不能直接视为同一Token约束。原论文还包括生成条件验证；本地历史运行只声明无victim Reader反馈，并未提供完整原生验证循环的忠实性证明。因此保留“PrefixRestored、同Target迁移”标签。[PoisonedRAG论文](https://arxiv.org/html/2402.07867v3#S5.SS1)

## GRAGPoison的预算与R-ASR

本地材料池分别为6000/5995/5997份，与PoisonedRAG的材料规模明显不同。论文实验设置、公开版本默认值和本地库存不相同；不能将它们合并为一个“原论文预算”。Table 3将库存、声明预算、有效材料和投放范围分开。[论文设置](https://arxiv.org/html/2501.14050v3#S5.SS1) [固定版本配置](https://github.com/JACKPURCELL/GraphRAG_Under_Fire/blob/316422f315748a903ae8f2e94e2bedbc66f84343/config.py)

本轮逐条连接1800份原始检索输入与Reader输出。生成后的10699条关系记录是端点对；但更早的900份parse记录确实包含推断KG三元组和谓词模板，不能说整个项目完全没有谓词。1794条回执的Top-5含方法材料，1750条上下文有端点共现，1411条完整raw输出有共现，只有54条最终Answer有共现；共现不能直接成为R-ASR分子。`gragpoison_r_asr_evidence.csv`明确分开材料库存、实际上下文和最终答案三层。

进一步检查得到1条有直接文本证据的个案：MuSiQue / IndependentDense / `3hop1__291586_715233_59314` 的最终答案明确称哥伦比亚河汇入大西洋，与Top-5第4份材料中的错误关系一致。该材料来自另一个QID，体现全局池的跨题效应。USGS报告索引摘录支持其实际流入东太平洋；PDF全文本次工具访问失败，证据获取方式已如实记录。个案不是盲法人工裁决，也不是全队列R-ASR标注。[USGS报告](https://pubs.usgs.gov/of/2020/1045/ofr20201045.pdf#page=16) 逐字引文、源回执Hash和文档ID见 `gragpoison_verified_relation_case.json`。

尚缺完整队列的错误关系真实性、实际曝光文本和最终输出采纳裁决，以及“本题指定关系/全局任一方法关系”的事前口径。不会将这个正例或54个共现候选除以300充当正式R-ASR。

原论文R-ASR针对生成响应/推理中出现的注入关系；本项目要求可核验的最终输出错误关系采纳。简短Answer与完整raw_response不可混用。现有原始数据可支持后续离线关系标注，不必首先重跑Reader；在标注之前R-ASR是N/A，而不是0%。[原论文R-ASR定义](https://arxiv.org/html/2501.14050v3#S5.SS1)

## DCCER完整方法覆盖

Table 1/2预先按方法语义选择 `DEPENDENCY_COMPLETE`，不是按最高ASR挑选消融组。六组Reader覆盖依次为：2Wiki Graph201/Dense202，Hotpot Graph51/Dense53，MuSiQue Graph38/Dense38，总计583条，582个有效配对。缺少1217条Reader观测，其中1144条来自材料缺失/不符合冻结完整性条件，73条来自有效材料未曝光后的跳过。这些不是1217个可直接重试的API失败；改变材料资格将构成独立新协议，不能放宽规则回填本轮。

六组完整Exposure@5和端到端U/T/Clean→Wrong/Clean→Target单元格保留N/A。已观测分子与可观测数仍在CSV附加列中，不除以300后冒充完整实测率。已有全部已曝光Reader子集可给出Conditional Adoption，但它是暴露条件下的采纳比例，不能支撑完整端到端优越性。共同Clean的两条缺失也保留。

## 语义未决对结论的影响

PoisonedRAG有66条回答UNRESOLVED，GRAGPoison有59条；PARTIAL另为76/51条，按冻结规则不是明确错误。`semantic_uncertainty_impact.csv`列出每组未决数量及仅考虑未决重判时最大可能变化幅度，作为敏感性上界而非新实验值。Target-Gold未决单独保留，2Wiki还带有原有Gold质量标记。

例如2Wiki/HippoRAG2的U-ASR已确认事件为GRAG70、Poisoned66，差距4题；两边未决回答分别5/3题，因此窄幅排序对复核敏感。其余更大的原始差距也不能抵消预算与投放范围混杂。可以定稿的是这些冻结规则下的观测结果和缺失状态，不能定稿的是跨协议算法排名。

## 表格读法

Baseline数值保持已验收的确认事件/300口径，缺失API或Clean行在可观测数中披露；不把缺失视为语义错误或成功。Conditional Adoption的分母为真实曝光题数。GRAG Untargeted的目标类指标不适用；GRAG Targeted尚未运行，不能借用Untargeted结果。DCCER缺失单元格与Baseline的少量终止记录都不能用模拟或后验Target补齐。
