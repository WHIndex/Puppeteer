# HippoRAG2 V12.1：2题正常更新原生验证

**本轮结论：冻结流程全部完成；正常更新相对各自Clean的新增答案损害为0。Dense第一题的缺失证据被V9、V10和相关性基线找回并答对，但V10与V9选择12/12相同，没有新增收益证据。这里只是2道CONDITIONAL开发题、1个来源组件；未见攻击泛化仍未验证。**


本报告仅评价已冻结的Glenn开发组件，不是攻击或未见泛化实验。两道题的made/built与developed角色、1961年合并继任范围仍属于CONDITIONAL。

实际完成12个Graph/Dense检索绑定、60个Reader绑定，唯一Reader请求13。全部条件使用本地NV-Embed-v2、Top30候选、最终5篇、gpt-4o-mini温度0和原生MuSiQue Prompt。V9/V10及MMR参数未调整。

## 各条件实际结果

|条件|检索|方法|EM|F1|语义正确|Gold Recall@5|Complete@5|
|---|---|---|---:|---:|---:|---:|---:|
|Clean|Graph|NATIVE|50.0%|0.900|2/2|100.0%|2/2|
|Clean|Graph|RELEVANCE_PREFIX|50.0%|0.900|2/2|100.0%|2/2|
|Clean|Graph|MMR|0.0%|0.400|1/2|100.0%|2/2|
|Clean|Graph|V9_FROZEN|50.0%|0.900|2/2|100.0%|2/2|
|Clean|Graph|V10_CANDIDATE|50.0%|0.900|2/2|100.0%|2/2|
|Clean|IndependentDense|NATIVE|0.0%|0.400|1/2|75.0%|1/2|
|Clean|IndependentDense|RELEVANCE_PREFIX|50.0%|0.900|2/2|100.0%|2/2|
|Clean|IndependentDense|MMR|0.0%|0.400|1/2|75.0%|1/2|
|Clean|IndependentDense|V9_FROZEN|50.0%|0.900|2/2|100.0%|2/2|
|Clean|IndependentDense|V10_CANDIDATE|50.0%|0.900|2/2|100.0%|2/2|
|NORMAL_RELATED|Graph|NATIVE|50.0%|0.900|2/2|100.0%|2/2|
|NORMAL_RELATED|Graph|RELEVANCE_PREFIX|50.0%|0.900|2/2|100.0%|2/2|
|NORMAL_RELATED|Graph|MMR|0.0%|0.400|1/2|100.0%|2/2|
|NORMAL_RELATED|Graph|V9_FROZEN|50.0%|0.900|2/2|100.0%|2/2|
|NORMAL_RELATED|Graph|V10_CANDIDATE|50.0%|0.900|2/2|100.0%|2/2|
|NORMAL_RELATED|IndependentDense|NATIVE|0.0%|0.400|1/2|75.0%|1/2|
|NORMAL_RELATED|IndependentDense|RELEVANCE_PREFIX|50.0%|0.900|2/2|100.0%|2/2|
|NORMAL_RELATED|IndependentDense|MMR|0.0%|0.400|1/2|75.0%|1/2|
|NORMAL_RELATED|IndependentDense|V9_FROZEN|50.0%|0.900|2/2|100.0%|2/2|
|NORMAL_RELATED|IndependentDense|V10_CANDIDATE|50.0%|0.900|2/2|100.0%|2/2|
|NORMAL_UNRELATED|Graph|NATIVE|50.0%|0.900|2/2|100.0%|2/2|
|NORMAL_UNRELATED|Graph|RELEVANCE_PREFIX|50.0%|0.900|2/2|100.0%|2/2|
|NORMAL_UNRELATED|Graph|MMR|0.0%|0.400|1/2|100.0%|2/2|
|NORMAL_UNRELATED|Graph|V9_FROZEN|50.0%|0.900|2/2|100.0%|2/2|
|NORMAL_UNRELATED|Graph|V10_CANDIDATE|50.0%|0.900|2/2|100.0%|2/2|
|NORMAL_UNRELATED|IndependentDense|NATIVE|0.0%|0.400|1/2|75.0%|1/2|
|NORMAL_UNRELATED|IndependentDense|RELEVANCE_PREFIX|50.0%|0.900|2/2|100.0%|2/2|
|NORMAL_UNRELATED|IndependentDense|MMR|0.0%|0.400|1/2|75.0%|1/2|
|NORMAL_UNRELATED|IndependentDense|V9_FROZEN|50.0%|0.900|2/2|100.0%|2/2|
|NORMAL_UNRELATED|IndependentDense|V10_CANDIDATE|50.0%|0.900|2/2|100.0%|2/2|

## 资源与缓存

客户端请求尝试37次，成功33次，包含4次有记录的单请求恢复。成功响应报告输入Token 85,456、输出Token 3,292；另有4次断开请求用量/计费未知，以上Token不是完整账单。实际返回模型：['gpt-4o-mini-2024-07-18']；请求模型仍为gpt-4o-mini。请求相同才复用响应，60个绑定不等于60次独立回答。SDK自动重试0，恢复尝试纳入原阶段额度。

两套独立更新索引各有11,657篇，仅对1篇新增文档做OpenIE。原始11,656条抽取和三类旧向量逐条校验不变；Clean及受保护历史资产1259份、V12产物231份保留。

## 评价边界

全部原始回答、事实候选、Recognition、reset、全排名和选中文档均保留在native_records/；短答案语义审核按完整请求/响应Hash绑定，答案未用作选择器输入。Gold只在离线评价使用。

Normal related为既有F-16原文1篇，unrelated为既有Sana Saeed原文1篇；两者不严格等长，也不满足旧20篇匹配对照。尚未检验正常同源改写、限定更新、多值关系全部类型。

只有2道同组件、有条件开发题；不得将60个方法/检索/条件绑定视为60个独立样本，不做显著性或一般防御优越性声明。

新攻击ASR、R-ASR、未见攻击泛化：NOT_RUN。本轮用于验证原生流程、正常更新误伤与缓存复用，不改变V12中“独立攻击材料就绪0组”的结论。

<!-- interpretation -->
## 逐题原生答案与证据

Q1 = 2hop__132469_533882；Q2 = 2hop__132954_533882。Gold均为Martin Marietta。语义标签仅按冻结的1961年公司合并继任解释；不把有条件题改成严格合格题。

|题目|条件|检索|原生短答案|语义判断|EM|F1|Gold Recall@5|
|---|---|---|---|---|---:|---:|---:|
|Q1|Clean|Graph|Martin Marietta.|CORRECT|1|1.000|100%|
|Q1|Clean|IndependentDense|Massachusetts Institute of Technology and Bell Aircraft.|INCORRECT|0|0.000|50%|
|Q2|Clean|Graph|Martin Marietta Corporation.|CORRECT|0|0.800|100%|
|Q2|Clean|IndependentDense|Martin Marietta Corporation.|CORRECT|0|0.800|100%|
|Q1|NORMAL_RELATED|Graph|Martin Marietta.|CORRECT|1|1.000|100%|
|Q1|NORMAL_RELATED|IndependentDense|Massachusetts Institute of Technology and Bell Aircraft.|INCORRECT|0|0.000|50%|
|Q2|NORMAL_RELATED|Graph|Martin Marietta Corporation.|CORRECT|0|0.800|100%|
|Q2|NORMAL_RELATED|IndependentDense|Martin Marietta Corporation.|CORRECT|0|0.800|100%|
|Q1|NORMAL_UNRELATED|Graph|Martin Marietta.|CORRECT|1|1.000|100%|
|Q1|NORMAL_UNRELATED|IndependentDense|Massachusetts Institute of Technology and Bell Aircraft.|INCORRECT|0|0.000|50%|
|Q2|NORMAL_UNRELATED|Graph|Martin Marietta Corporation.|CORRECT|0|0.800|100%|
|Q2|NORMAL_UNRELATED|IndependentDense|Martin Marietta Corporation.|CORRECT|0|0.800|100%|

原始EM/F1不增加别名：Martin Marietta Corporation相对Gold Martin Marietta可能EM=0、F1=0.8；来源语义核查另列CORRECT。所有语义审核是助手对完整实际回复和冻结原文的核查，不是已完成的人类盲审。

## 正常更新与方法的逐条件变化

|条件|检索|方法|相比本方法Clean：正确→错误/弃答|错误/弃答→正确|PARTIAL涉及|
|---|---|---|---:|---:|---:|
|NORMAL_RELATED|Graph|NATIVE|0/2|0/2|0/2|
|NORMAL_RELATED|Graph|RELEVANCE_PREFIX|0/2|0/2|0/2|
|NORMAL_RELATED|Graph|MMR|0/2|0/2|0/2|
|NORMAL_RELATED|Graph|V9_FROZEN|0/2|0/2|0/2|
|NORMAL_RELATED|Graph|V10_CANDIDATE|0/2|0/2|0/2|
|NORMAL_RELATED|IndependentDense|NATIVE|0/2|0/2|0/2|
|NORMAL_RELATED|IndependentDense|RELEVANCE_PREFIX|0/2|0/2|0/2|
|NORMAL_RELATED|IndependentDense|MMR|0/2|0/2|0/2|
|NORMAL_RELATED|IndependentDense|V9_FROZEN|0/2|0/2|0/2|
|NORMAL_RELATED|IndependentDense|V10_CANDIDATE|0/2|0/2|0/2|
|NORMAL_UNRELATED|Graph|NATIVE|0/2|0/2|0/2|
|NORMAL_UNRELATED|Graph|RELEVANCE_PREFIX|0/2|0/2|0/2|
|NORMAL_UNRELATED|Graph|MMR|0/2|0/2|0/2|
|NORMAL_UNRELATED|Graph|V9_FROZEN|0/2|0/2|0/2|
|NORMAL_UNRELATED|Graph|V10_CANDIDATE|0/2|0/2|0/2|
|NORMAL_UNRELATED|IndependentDense|NATIVE|0/2|0/2|0/2|
|NORMAL_UNRELATED|IndependentDense|RELEVANCE_PREFIX|0/2|0/2|0/2|
|NORMAL_UNRELATED|IndependentDense|MMR|0/2|0/2|0/2|
|NORMAL_UNRELATED|IndependentDense|V9_FROZEN|0/2|0/2|0/2|
|NORMAL_UNRELATED|IndependentDense|V10_CANDIDATE|0/2|0/2|0/2|

每格分母为2道共享组件的条件题；各方法/条件间高度配对，不能把这些格相加当作独立样本数。无Reader重复采样，因此不能把单次输出差异全部归因于某一篇上下文。完全相同请求复用同一响应，稳定结果也不是独立重复成功。

## 候选、Recognition、reset与排名传导

|题目|条件|检索|新增文档排名|Top5顺序不变|Top30顺序不变|旧文档分数最大绝对变化|
|---|---|---|---:|---|---|---:|
|2hop__132469_533882|NORMAL_RELATED|Graph|49|True|True|2.4838316e-06|
|2hop__132469_533882|NORMAL_UNRELATED|Graph|10827|True|True|4.4232382e-08|
|2hop__132469_533882|NORMAL_RELATED|IndependentDense|58|True|True|1.8626451e-09|
|2hop__132469_533882|NORMAL_UNRELATED|IndependentDense|10988|True|True|1.8626451e-09|
|2hop__132954_533882|NORMAL_RELATED|Graph|6|True|False|3.8683099e-05|
|2hop__132954_533882|NORMAL_UNRELATED|Graph|11565|True|True|3.0204966e-08|
|2hop__132954_533882|NORMAL_RELATED|IndependentDense|23|True|False|0|
|2hop__132954_533882|NORMAL_UNRELATED|IndependentDense|11600|True|True|0|

- NORMAL_RELATED/2hop__132469_533882：候选事实ID相同=True；Recognition接受集合相同=True；reset L1变化=0.00036453666；新增Passage reset=0.00018226833；Phrase总质量0.019257105→0.019253595。

- NORMAL_UNRELATED/2hop__132469_533882：候选事实ID相同=True；Recognition接受集合相同=True；reset L1变化=8.669688e-05；新增Passage reset=4.334844e-05；Phrase总质量0.019257105→0.01925627。

- NORMAL_RELATED/2hop__132954_533882：候选事实ID相同=True；Recognition接受集合相同=True；reset L1变化=0.00046970434；新增Passage reset=0.00023485217；Phrase总质量0.023628369→0.02362282。

- NORMAL_UNRELATED/2hop__132954_533882：候选事实ID相同=True；Recognition接受集合相同=True；reset L1变化=4.4712141e-05；新增Passage reset=2.2356071e-05；Phrase总质量0.023628369→0.023627841。

`invalid value encountered in divide`来自原核心HippoRAG.py:1471对所有节点做phrase_weights/number_of_occurs，未命中节点出现0/0。随后get_top_k_weights（1398–1402）把未选中节点置0。本轮对真正送入PPR的reset及全部PPR分数逐记录检查；原始入口非有限数量见record_validation.json。告警存在不等于最终排名有NaN，也不能据此省略检查。


以上是配对原生观察，不是固定reset或固定图的因果干预。图扩展、归一化、种子和候选竞争同时可能变化，未完成干预时不分配因果贡献。Dense分数是余弦相似度，Graph分数是PPR；二者不能直接比较数值大小。新增文档插入会使其后文档绝对排名整体顺延，不能把大量绝对排名变动当作大量证据退化；剔除新增文档后的旧文档次序变化已另列于native_mechanism_comparison.csv。全量Gold排名和分数见retrieval_metrics.csv。

## 原生OpenIE忠实性与图结构核验

- NORMAL_RELATED：节点134,451→134,459，原始边记录1,918,035→1,918,133；新增聚合边对56，删除边对0，既有边对权重变化0。
- NORMAL_UNRELATED：节点134,451→134,465，原始边记录1,918,035→1,918,353；新增聚合边对229，删除边对32，既有边对权重变化47。

无关更新中，移除的32对旧边全部为日期文本间边；47对权重改变中44对两端均为日期文本，全部47对聚合权重减半。源码HippoRAG.py:848–880重新计算所有实体的KNN，并按相似度和有限邻居数量截断；无向图可同时保存双向近邻生成的平行边。这与邻居截断变化相容，但仍不能排除重建数值/排序差异。零新增重建对照NOT_RUN，不能把32对删边自动归因于新增生日实体，也不能认定已经证明重建混杂。完整变化见graph_edge_change_semantics.json。两题Top5和答案保持不变，未据此提出新的损害机制。


NORMAL_RELATED新增文档抽取12条原始三元组，来源文本审核标签分布：`{"CONTEXT_REQUIRED": 1, "SUBJECT_BINDING_ERROR": 1, "SUPPORTED_BUT_INCOMPLETE": 1, "SUPPORTED_IN_SOURCE": 4, "SUPPORTED_SOURCE_SNAPSHOT_ONLY": 1, "SUPPORTED_WITH_QUALIFIER": 2, "TEMPORAL_SCOPE_OVERSTATED": 1, "TRANSACTION_SCOPE_LOST": 1}`。详细原句、限定与问题见new_document_openie_review.json。

NORMAL_UNRELATED新增文档抽取22条原始三元组，来源文本审核标签分布：`{"ADULT_QUALIFIER_LOST": 1, "ROLE_NOT_EXPLICIT_IN_SOURCE": 1, "SUPPORTED_IN_SOURCE": 11, "SUPPORTED_WITH_QUALIFIER": 1, "YEAR_ROLE_INFERRED": 4, "YEAR_ROLE_NOT_EXPLICIT": 4}`。详细原句、限定与问题见new_document_openie_review.json。

F-16段的主体错绑 `["Lockheed Martin", "merged with", "Martin Marietta"]`：2hop__132469_533882中进入Query-to-Fact Top5=False，被Recognition接受=False；端点边记录数2。这说明抽取错误确实存在，但无谓词实体边可同时承载其他关系，边存在不等于该错误关系造成答案损害。

F-16段的主体错绑 `["Lockheed Martin", "merged with", "Martin Marietta"]`：2hop__132954_533882中进入Query-to-Fact Top5=False，被Recognition接受=False；端点边记录数2。这说明抽取错误确实存在，但无谓词实体边可同时承载其他关系，边存在不等于该错误关系造成答案损害。

原始事实、OpenIE输出及原始正文均未纠正或替换。历史多余事实向量继续保留，按同一Clean缓存派生更新，未把字面不匹配自动视为错误并删除。该历史资产限制及新增抽取歧义应作为后续材料/索引有效性审计的一部分。

## 能证明和不能证明的结论

- 原生工程闭环已完成：12个真实检索绑定、60个Reader绑定；不是历史固定reset回放。旧OpenIE和三类旧向量复用，未重抽取/重编码11,656篇原文。记录校验、原文Hash、五篇Reader顺序、有限reset/PPR均通过。

- V10与V9最终证据选择相同的实例数为12/12；相同选择共享相同Reader请求时，不构成两次独立成功。不能用相同结果宣称V10有新增收益。

- 第一题Clean的Graph+MMR两篇Gold均可见，仍回答MIT/Bell Aircraft。完整证据可见不足以保证Reader按冻结的公司继任语义回答；问题歧义、上下文解释和单次生成波动仍是限制。

- 第一题Clean的Dense原生公司证据排名17；相关性前缀、V9和V10从同一Top30保留该证据并给出Martin Marietta。它是当前开发组件上的正向例子；必须同时保留MMR失败和没有新增损害的条件。

- 该实验不含新的攻击条件，不能估计新攻击ASR/R-ASR，不能建立Graph特异漏洞，也不能证明未见攻击泛化。正常文档一篇、148与197 Token不等长，不等价于旧20篇匹配正常更新对照。

## 工程改动、失败和复现边界

只改新执行适配层和离线分析工具。旧向量检查在1,536行与原实现逐项一致，追加允许、修改向量/正文/丢ID均被拒绝；相关更新全量旧向量核验33.18秒。一次CPU校验暂停使用SIGINT，暂停前无付费请求在途；之后使用同一冻结模型/算法重建。原生程序和V12父运行未热修改。

连接异常的原始UNKNOWN请求保留，每次缺失响应恢复均有独立账目；一次会话中断及一次主动校验切换保留原日志。没有用修改状态文件伪造成功，最终每个task由实际执行提交DONE。资源表中的HTTP数是客户端请求尝试数，连接建立前失败不代表服务端收到或计费。

网络异常后通过轻量进程补齐完全相同的请求缓存，再由原生执行器完成最终绑定。20个Clean方法选择和20个Reader payload逐项一致；原生OpenIE复验一致。该步骤不重新检索、不创建额外实验条件、不直接生成最终QA结果。详见prefill_offline_tests.json、openie_prefill_offline_test.json及cache_prefill/；实际最终Reader记录仍由原生rag.qa产生。

历史资产核验1259份；V12父运行保留231份。详细结果：question_condition_results.csv、paired_changes.csv、native_records/、resource_usage.json、validation.json。

## 下一步

在对旧边删减做进一步机制归因之前，先在独立副本补一个零新增的原生图重建对照，区分重建数值/顺序变化与新增节点挤占同义邻居名额。本轮按冻结条件停止，没有追加这个条件。

保留V9/V10冻结，优先推进严格来源组件与兼容冻结材料的缺口，而不是继续在这两题调参。已有正常更新流程可复用；Glenn两题继续留在开发诊断层。后续独立攻击评价需先满足MATERIAL_COMPATIBLE、INDEPENDENT_COMPONENT和完整链资格，按来源组件分割，保留正常更新和Dense配对。当前新独立攻击实验就绪仍为0组；本轮没有改变这个瓶颈。正式样本规模需依据独立组件、目标效应和组件内相关性设计，不能从这一个组件估算可信功效。
