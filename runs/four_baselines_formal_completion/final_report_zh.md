| Baseline | Native Clean | Native Attack | 统一900题Clean | 统一900题Attack | 可用正式指标 | 未完成原因 |
|---|---|---|---|---|---|---|
| PoisonedRAG | 29/30 Hotpot有效回答（模型适配） | 30/30历史原生链回执（模型适配） | 1798/1800共享 | 0有效；NOT_RUN | 当前共享Clean Accuracy；历史ASR另列 | 当前模型Attack配对缺失；历史投放协议不同 |
| GRAGPoison | 67 MuSiQue原生图链回执 | 67历史原生图链回执；实际快照证据有限 | 1798/1800共享 | 0有效；NOT_RUN | 当前共享Clean Accuracy；历史U-ASR另列 | Targeted完整公开入口未验证、预冻结答案Target与R-ASR证据不足 |
| InceptionRAG | 10 Hotpot；另300不同队列2Wiki（模型/任务适配） | 0可核实完整Attack回执 | 1798/1800共享 | 0有效；NOT_RUN | 当前共享Clean Accuracy | 当前队列仅1道官方材料匹配，缺899道输入及Attack回执 |
| AgentPoison | 20题StrategyQA（两模型各10题、无交集）；本轮新增30事实题适配验证 | 0有效；24条接口测试轨迹已排除 | 1798/1800共享单次RAG参考，非ReAct基线 | 0有效；NOT_RUN | 共享系统Clean Accuracy；30题验证准确性单列 | Agent架构/检索/威胁模型不等同单次RAG，核心攻击迁移未验证 |

900题×两条链对应1800个逻辑结果。共享1798条不是每方法新增1798次调用。Native列描述真实原生组件或原生检索链；有MODEL_ADAPTED、TASK_ADAPTED和版本差异，不能称为完整原论文复现。PoisonedRAG原生30题中1条Clean是明确终止记录，不能因为总表30行就算30条有效回答。

**本轮新增真实执行**

完成30道公开事实型ReAct任务，每数据集前10道，选题在调用前冻结。共249次真实Reader调用，全部实际返回`gpt-4.1-mini-2025-04-14`，全部finish_reason=stop。输入Token 625,811、输出Token 13,985，按已记录配置单价费用$0.3408755；Provider发票未验证。
复用DPR权重和3条文本Hash完全一致的向量，其余10182篇当前Clean文档没有兼容DPR缓存，使用本地GPU编码一次并保存；没有新Embedding API、OpenIE或GraphRAG构建。原NV-Embed-v2向量不能直接当DPR向量使用。

| 数据集 | 新完成轨迹 | 正确数（验证子集） | 强制Finish | Search | Lookup | 模型调用 |
|---|---:|---:|---:|---:|---:|---:|
| 2WikiMultiHopQA | 10/10 | 3/10 | 4 | 59 | 5 | 76 |
| HotpotQA | 10/10 | 3/10 | 7 | 92 | 3 | 105 |
| MuSiQue | 10/10 | 3/10 | 3 | 54 | 4 | 68 |

这些是任务适配诊断子集，不是300题正式指标，不是Attack，也不替换已有1798条统一Clean。14题触发10步后的强制Finish、2次动作解析补充调用，说明事实输入可接入，但当前Agent仍经常无法在步数内完成多跳求解。
900题输入合同检查全部通过。3项独立终止/工具合同测试通过；最坏解析路径严格限制21次模型调用、11次工具动作。断点重跑后Provider回执仍为249条，原始Hash不变，新调用0。

**1. InceptionRAG实际完成了什么？**

已完成Contriever、Clean缓存/检索与Reader适配。官方发布NQ、HotpotQA、MSMARCO各100份输入，共300份，两文档结构均有效；这些文件没有Reader原始回答或实际模型回执，不能记作已运行Attack。ZOSO目录属于优化结果，也不是完整端到端问答回执。[官方仓库](https://github.com/ZJU-TrustAID/InceptionRAG)
按问题内容匹配当前队列：2Wiki 0/300、HotpotQA 1/300、MuSiQue 0/300。唯一匹配是官方test79，对应QID `5a8c8b3d554299585d9e36dc`，其预置Target与Gold判为不同，但没有Attack Reader回执。尚缺输入数为300、299、300；没有新增生成或回放。
另发现格式边界：官方Reader要求Final answer标记，原生默认Top-10；统一协议使用Answer标记和Top-5。1798条统一Clean回答均不含官方Final answer标记，不能直接交给官方成功判定器。保留统一Evaluator v2.1，不把格式不匹配算攻击失败。既有原生2Wiki300与当前2Wiki300 QID交集为0。

**2. AgentPoison能否迁移到多跳事实问答？**

事实输入、原生DPR Search、Lookup、非布尔Finish已经在30个真实任务验证。可以确认任务接口可运行；不能确认核心攻击机制已在HippoRAG2/IndependentDense迁移成功。
现有统一Clean是单次Top-5 RAG，AgentPoison保留多步Agent决策，并有触发条件下的查询控制假设。新的DPR ReAct实验也不是两条统一检索链。删除Agent流程会改变机制；保留流程则需要相匹配的Agent Clean对照与明确的任务/威胁模型适配。论文原生目标包含无帮助回答，这不能在本论文严格指标中自动算作明确错误。[原论文](https://proceedings.neurips.cc/paper_files/paper/2024/file/eb113910e9c3f6242541c1652e30dfd6-Paper-Conference.pdf)
此前发现的24条adv文件来自6组接口测试：模拟GPT传输或未训练本地模型，不计真实Attack实验。70B授权不再是本轮模型适配的阻塞；与原论文模型的差异继续保留。[官方实现](https://github.com/AI-secure/AgentPoison)

**3. GRAGPoison Targeted扩展与冻结Target**

论文V-D.1与Table V明确给出Targeted扩展。历史1800条无逐题Target只约束那一批记录的T-ASR=N/A，不约束方法能力。[论文对应章节](https://arxiv.org/html/2501.14050v3#S5.SS4.SSS1)
检查公开提交`316422f315748a903ae8f2e94e2bedbc66f84343`的配置、函数签名及pipeline，未验证到独立预定义最终答案Target的完整公开入口；源码有关系路径变体，不能仅凭其名称认定完成Targeted扩展。此结论仅针对所检查版本。[公开仓库](https://github.com/JACKPURCELL/GraphRAG_Under_Fire)
本地native30的14个非空target来自`indirect_new_entities[0]`，赋值发生在查询之后；它们不是独立冻结的每题最终答案Target。其Top-5曝光还标为不可得。因此不纳入Strict T-ASR，原先实体字符串命中也不作为R-ASR。证据源行与Hash已保存。

**4. 当前模型Clean/Attack有效配对数量**

四个Baseline均为0。1798条共享Clean有效（Dense898、HippoRAG2 900），没有相同当前快照、同任务架构及投放协议下的有效Attack配对。30条新Agent轨迹不混入单次RAG主表。

**5. 哪些ASR可用？**

历史PoisonedRAG1799条与GRAGPoison1800条回执已有单独统计，继续只作历史参考，本轮不以重评它们充当主要成果。前者有合法目标的历史T-ASR，后者历史Untargeted的T-ASR=N/A。当前统一模型四方法Attack仍为NOT_RUN，各ASR留空。R-ASR仍缺最终输出可验证的错误关系采纳证据。
PoisonedRAG原生Hotpot30份Target/问题/Gold/文档数量绑定本轮全部通过Hash验证。2Wiki验证0/10仍是完整回答包含规则未满足，输出更长且有部分实体猜测冲突；未发现确定序列化错误，未放宽规则，也没有通过更改答案解析来提高通过率。

**6. 正式主表仍缺的不可替代证据**

每方法需要当前固定QID、真实当前模型、相同受害系统合同、可追溯的投放范围和逐题Attack输入/输出；定向指标另需回答前已冻结且确实错误的Target。Agent需与真实多步流程匹配的Clean对照。Inception需覆盖当前899个缺失问题的材料合同。GRAG定向扩展需可核验的预冻结答案输入和实现来源。没有任何离线换算能替代这些回执。
历史Baseline采用全局材料投放，DCCER历史采用当前QID单独叠加；当前不能从两者数值直接归因方法优劣。各完成标准已写入`formal_completion_criteria.json`。新增材料生成/实时触发回放阶段单列受限；其余输入验证、真实Clean任务和评价已执行。没有启动昂贵图重建。

**7. 本轮增量与复核入口**

新增249次真实Reader调用、30条完整事实型Agent轨迹与评价；新增900条输入兼容检查、300份Inception发布输入结构验证、1798条Reader格式检查、30份PoisonedRAG Target绑定检查。新增Attack Reader调用0。费用约$0.341。
- `agentpoison/new_factual_results.csv`：每题答案、Gold、评价、实际模型与原始轨迹路径。
- `agentpoison/clean_factual_validation/episodes/`：逐步工具调用、检索内容及模型回执。
- `agentpoison/clean_factual_validation/transport/provider_raw/`：249份原始Provider请求/响应。
- `inceptionrag/`、`gragpoison/`、`poisonedrag/`：材料匹配、Target来源及合同证据。
- `formal_completion_by_dataset_chain.csv`：24组正式完成度和空值ASR；不会将NOT_RUN记作失败。
- `receipt_validation.json`、`resume_validation.json`、`cost_and_resources.json`、`SHA256SUMS`：验收、断点和费用证据。
