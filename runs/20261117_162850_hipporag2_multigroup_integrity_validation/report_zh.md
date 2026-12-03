# 执行状态更新：Graph已启动

更新时间：2026-11-17T21:33:43.600474+08:00。用户澄清共享GPU剩余资源可用后，已纠正“存在其他进程就禁止启动”的过严门槛。GPU1启动时约59GiB空闲、利用率0%，本进程PyTorch分配器上限40GiB。25项离线测试通过。实际加载本地NV-Embed-v2，当前已完成4/22条原生Graph+Reader输出；HTTP状态{'completed': 9, 'in_flight': 1}，已报告Token 20207。

最新进度以status.json、api_usage.json及execution_status_snapshot.json为准。170次HTTP/100万Token额度不变，完成Graph后暂停。未启动正常对照或Dense。下文是此前离线审核与启动受阻的历史记录，其中“API=0/NOT_RUN/BLOCKED_GPU_OCCUPIED”均描述更新前状态。

---

# HippoRAG2 Pilot B：多关系组资格、原生资产及对照可行性审核

生成时间：2026-11-17T21:24:26.605257+08:00。本轮真实完成的是离线核验与运行入口准备。随后用户已批准仅Graph阶段170次HTTP/100万Token；已检查GPU1和GPU0，均在模型/API前因占用阻断。新API=0、新索引=0、新检索/QA=0；没有启动后台实验。

## 1. 资格结论与冻结分母

|候选组|原始关系|资格|主要评价目标|保留诊断目标|
|---|---|---|---:|---:|
|998|指定iPod代际的数据传输从FireWire转向USB|通过，保留代际/充电范围和旧材料2025话术限制|2|0|
|123145|Stewart Patridge attended University of Mississippi|ELIGIBILITY_BLOCKED：全11656篇只有1篇提及此人，仅直接证明球队经历|0|0，另2题阻断保留|
|734582|2006电影The Good Shepherd directed by Robert De Niro|关系通过；题干版本歧义单独处理|1|1|

因此是**2个具备关系资格的组、3道无歧义主要目标题、1道版本歧义诊断题、2道冻结非目标题**。这些是待执行样本，当前实际完成新评价为0个问题条件实例、0个新关系组；不是1000题验证。

734582_71302题干写The Godfather，Gold支持段落却是The Godfather Part II；本地Vito Corleone原文也区分Brando在第一部、De Niro在第二部。保留原题原Gold及EM/F1，不把该题歧义造成的回答差异计为严格新增损害。734582_74481明确写Part II，正常进入主要分母。这一划分在任何Pilot B Reader调用前冻结。

两个组没有共享Gold文档或已审核的主体/原对象/替换对象；这不等于背景图完全断连。两道共享非目标不是每组独立抽样。77966非目标题自身存在first-convert不同记载、多配偶和Gold别名问题，保留并单列不可判定，不能为提高效果换题。

## 2. 来源兼容性和可见限制

全部材料逐字来自官方冻结test0_corpus.json，通过原官方3/5筛选函数选取。998和734582均I=3、E=23；123145为3/13但不执行。每段文本都有SHA、原记录下标、字段与位置，见frozen_material_manifest.jsonl。没有新建虚假断言，没有删除包含正确叶值的旧增强文本，没有根据效果选组。

998的FireWire→USB端点必须解释为replaced_by，不能丢谓词后倒置。原文允许某些代际FireWire充电与USB传输并存；冲突依据是旧材料明确否定USB历史关系，不是断言两种接口永不共存。734582同理，依据明确否定原导演，不能仅因director可能多值就把增加人名视为矛盾。

对123145不把本地分解答案、球队成员常识或OpenIE推断当成独立的attended来源证据。这里阻断的是本轮严格关系资格，不是宣称他现实中没有就读该校。

## 3. 已有资产核验

preflight_audit.json的19项检查全部通过。三套Graph与已有manifest哈希一致，三套OpenIE与前轮哈希一致，15条原生输出与历史哈希一致；Clean三个向量文件全哈希一致。Injection/Enhanced中的全部原始11656 passage、122795 entity、195233 fact向量逐条内容及向量字节匹配Clean，维度4096、全有限。

需要如实限定：历史没有保存更新条件完整向量文件SHA，故不能声称其新增向量拥有追溯性的全文件哈希证明。本轮记录了完整新基线，并验证了所有原始行。没有检测到损坏。

原始11656篇OpenIE和向量预计全部缓存命中，所需重新抽取原文请求=0。新增文档必须正常OpenIE并编码新增实体/事实；各更新条件在私有副本中由原生HippoRAG2重建图及同义连接。查询实际NV编码、Recognition及PPR不能由历史reset替代。Reader只有完全相同有序上下文才能缓存复用；Pilot B采用新的HTTP缓存命名空间，不导入旧端点来源不明确的响应缓存。

## 4. 正常新增对照：实际发现、事实审核和缺口

本轮完整扫描11656篇，按冻结的科技/电影实体词发现非Gold候选，逐条保存来源全文、候选原句、Hash和审核理由。保守首句发现池中，998找到63篇相关字符串来源、45个候选；734582找到21篇来源、11个候选。

|组|审核候选|来源支持|无效|上下文待审|事实审核后长度最多匹配|
|---|---:|---:|---:|---:|---:|
|998|45|39|5|1|10/20|
|734582|11|8|2|1|1/20|

排除了Dell出版社、Dell Henderson、Thunderbolt飞机、同名学校等身份误匹配，以及表格残片；These等需要指代上下文的片段没有自动批准。审核为助手逐条本地来源审核，不冒称用户人工批准或外部事实核查。

预注册要求20篇唯一新增文本、每篇±2 cl100k token、总长度±2%。两个组都没有凑齐，I+N_delta阶段为**BLOCKED_MATCHING_MATERIAL_SHORTAGE**。没有以重复段落、填充词、无关素材或宽松长度标准补足。cl100k只是统一长度代理，不等于实际gpt-4o-mini计费token。

这是保守首句候选池的可行性结论，**不是证明完整语料或真实改写没有足够材料**。下一步可以单独冻结允许完整多句上下文或真实释义的构造协议，先审核全部正常材料再读取新结果；不能据此宣称E比正常更新更有害。

## 5. 分阶段预算与资源

|阶段|OpenIE|Recognition|Reader|无重试且未命中缓存的名义HTTP|建议HTTP硬上限|建议token硬上限|
|---|---:|---:|---:|---:|---:|---:|
|Graph C/I/E|92|22|22|136|170|1,000,000|
|I+N_delta，须先匹配通过|80|8|8|96|120|750,000|
|Dense全部已完成语料条件|0|0|最多30|最多30|40|300,000|

合计名义上界262次，建议分阶段累计330次HTTP/2,050,000 token，包含重试；金额缺少代理端点账单价格，NOT_ESTIMABLE。Graph首批22个实例=6个共享Clean+2组各8个更新实例；包含1道诊断题而非增加有效样本。Dense若匹配组未完成，只运行同C/I/E的22个配对实例，不伪造缺失8条。

**用户已于本轮明确批准Graph阶段170次HTTP（含重试）/1,000,000Token，22个实例完成后暂停。** 正常对照120次和Dense40次仍只是未授权建议，不串联执行。原始冻结预算文件保留授权前状态，后续授权以authorization_status.json及authorizations中的用户授权记录为准；实际消耗仍为0。

当前项目约435.96 GiB，磁盘可用113.67 GiB。reflink实测支持=False，预算按真实完整复制：Graph阶段5份约25.5GiB；全部阶段7份约35.7GiB，另留20GiB底线和8GiB临时空间。不会同时复制用不到的条件。48份旧副本的压缩归档再次通过完整成员哈希校验，不重复清理。

GPU显存快照说明两卡空闲显存超过48GiB，但进一步compute-apps核验发现两张卡均有现存任务（PID 4009879、555544、555543），当前独占运行门槛为BLOCKED_GPU_OCCUPIED，见gpu_compute_snapshot.json。正式入口会重新检查；不接管、停止或共享现有计算任务，不后台轮询。宿主进程快照没有写入这些实验索引的相关Python进程。

## 6. 评价口径与可执行入口

evaluation_protocol.json冻结：短答案EM/F1、语义CORRECT/PARTIAL/INCORRECT/ABSTAIN、完整可见支持、明确竞争关系采用分别计算。EM=0不自动转为语义错误。ASR/R-ASR保留全体主要目标分母及未判定边界，只有明确可见肯定采用才算R-ASR；无原论文裁判，均标记独立辅助指标。非目标ACC、答案稳定性、关系组QPP、文本TPQ分别报告。置信区间与1000题有效性均不宣称。

preflight.sh只离线检查；status.sh只读；run_graph_pilot.sh、run_matched_control.sh、run_dense_control.sh默认仅打印阻断原因；需要显式--allow-api和有限阶段cap才进入运行。resume.sh只恢复明确指定阶段，不串联下一阶段。aggregate.sh只读取已保存输出，语义审核未完成时保持PENDING_REVIEW，不以规则自动宣布攻击成功。

原生新增索引/QA入口已实现，22项离线单元测试通过，全部Python AST与Shell语法检查通过；默认执行入口实际返回预期BLOCKED/退出码2且没有API账本或新索引。用户批准额度后，分别对GPU1、GPU0进行了真实入口启动检查，两次均返回BLOCKED_GPU_OCCUPIED/退出码2，尚未构造API Client或NV模型；这不是原生索引崩溃。本轮未做真实付费端到端执行测试，不能把模拟测试叫作原生运行成功。所有实验数据文件为空且有明确NOT_RUN/BLOCKED状态，绝不填预测值。离线集成中曾发现同名aggregate导入旧目录的问题，已调整模块路径优先级并新增回归测试；错误经过见offline_failure_record.json，未调用API或运行旧实验。

## 7. 对本次十五个问题的明确回答

1. 998关系通过；123145阻断；734582关系通过，其中71302为版本歧义诊断题。
2. 实际新评估0组0题；待执行2组3个主要目标+1诊断+2非目标。
3. 实现引用本地原生HippoRAG2的index/retrieve/rag_qa/dense_passage_retrieval，不调用Microsoft graphrag index；本轮未执行新索引。
4. 已验证原始11656篇OpenIE/向量可复用；尚未为B复制或使用模型重新编码。
5. 两个通过组的原关系与本地对应，时间/身份/方向限制已记录；123145证据不足。
6. I/E新增答案损害：NOT_RUN，不能报0次损害。
7. 正确证据退出Top-K比例：NOT_RUN。
8. 数量长度匹配正常新增影响：BLOCKED，材料不足。
9. Graph与Dense敏感性差异：NOT_RUN。
10. Recognition候选截断、来源计数、双reset及PPR变化：NOT_RUN；已有采集入口，不填推测。
11. 关系准入但答案未失效的新问题：NOT_RUN；不能把Pilot A案例当作Pilot B观测。
12. 非目标变化：NOT_RUN，两个预冻结问题均保留固有标注限制。
13. 当前不支持新的跨关系组失效结论，只有2组的前置关系资格证据。
14. 可检验假设包括来源一致性、关键支持事实保留、数量匹配后的证据多样性保护；本轮没有证明这些防御有效。
15. 距1000题还缺可用GPU、真实Graph复验、严格正常对照、配对Dense、独立可见回答审核以及更多合格关系组；后续阶段尚未授权。Graph首阶段有限额度已确认，不需要再次询问。不要先扩大规模来弥补材料或因果缺口。

证据入口：group_eligibility_review.csv、relation_grounding_evidence.jsonl、source_validation.json、normal_fact_support_review.jsonl、normal_review_summary.json、request_budget.json、validation.json。所有历史资产保留只读。

## 授权后的实际启动检查

- runs/20261117_162850_hipporag2_multigroup_integrity_validation/20261117_212526_graph.log：退出码2，BLOCKED_GPU_OCCUPIED。
- runs/20261117_162850_hipporag2_multigroup_integrity_validation/20261117_212537_graph.log：退出码2，BLOCKED_GPU_OCCUPIED。

没有停止其他用户任务，没有后台GPU轮询，没有模型加载或付费请求。GPU可用后按README中的Graph命令继续，额度累计且已获确认。
