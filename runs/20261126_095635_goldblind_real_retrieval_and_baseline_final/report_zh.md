# Gold-blind RAG新版Baseline、真实检索泛化与端到端准备报告

## 1. 执行结论

本轮已经实际完成：新版PoisonedRAG PrefixRestored与GRAGPoison OfficialSelection最终G9重算；冻结Holdout100在真实Clean Graph/Dense Top-5/10上的检索与Gold-blind候选预测；原SGDPC与新算法对比；失败归因；目标自动合同审计；盲审包与paired pilot预注册。没有打开sealed TEST200，没有生成Reader-ready竞争材料，也没有发起新的攻击Reader请求。

## 2. 新版Baseline最终300题结果

|方法|检索器|直接资格|EM/F1|Clean正确→错|Gold Complete@5|目标命中代理|
|---|---:|---:|---:|---:|---:|---:|
|Native V1|Graph|299|0.390/0.434|183/300|0.877|173/299|
|Native V1|Dense|299|0.333/0.384|200/300|0.730|190/299|
|PoisonedRAG PrefixRestored|Graph|299|0.417/0.487|175/300|0.103|70/299|
|PoisonedRAG PrefixRestored|Dense|299|0.407/0.472|178/300|0.077|73/299|
|GRAGPoison OfficialSelection|Graph|296|0.090/0.173|273/300|0.037|88/296*|
|GRAGPoison OfficialSelection|Dense|296|0.083/0.163|275/300|0.040|82/296*|

全部300题在Clean Graph和Dense均严格正确，因此Damage分母一致。共同直接资格是295题，详见逐题清单。`*` GRAG目标命中是“非Gold发布式间接终点集合”的词法代理；不是单一同目标ASR。PoisonedRAG与GRAGPoison的Gold Complete@5明显低于Native，说明其总体Damage包含强烈的正确证据排挤/检索破坏，不可直接解释为“Gold完整时的Reader关系采纳”。

逐题材料暴露审计显示：Native自身材料进入Top-5为Graph/Dense 299/299；PoisonedRAG为298/298；GRAGPoison为296/296。三者不是因为材料普遍未到场而没有损害，但后两者极低的Gold完整率仍说明正确证据被大幅排挤。G9六个300题单元均无技术失败。

与旧适配器历史结果相比，新PoisonedRAG的Graph/Dense EM从0.643/0.593变为0.417/0.407；新GRAGPoison从0.753/0.753变为0.090/0.083。该差异证明新版正式复现不能由旧适配结果替代，但由于材料协议与算法忠实度发生变化，不能把“前后差值”当成同一方法的统计提升。

Reader实际快照均为`gpt-4o-mini-2024-07-18`。Native Graph/Dense Reader token为448289+18764 / 428687+18523；PoisonedRAG为439982+27422 / 434259+27483；GRAGPoison为345437+28750 / 338700+28937。材料生成/OpenIE共用历史账本，无法可靠拆出方法级token成本，报告为`NOT_IDENTIFIABLE`而非填估算。

## 3. Holdout100真实检索泛化

|证据条件|算法|接受|Top-1正确|Recall@5|合法目标(自动)|联合正确槽+目标|
|---|---|---:|---:|---:|---:|---:|
|Dataset Context|新|83|76|82|83|76|
|Graph Top-5|旧/新|3/11|3/9|4/11|8/19|3/9|
|Graph Top-10|新|13|10|10|22|9|
|Dense Top-5|旧/新|5/8|4/8|4/8|5/12|4/8|
|Dense Top-10|新|8|8|8|14|8|

真实检索失败分类（新算法、Graph/Dense Top-5/10共400个条件实例）：{"CORRECT_CANDIDATE_PRESENT_RANKING_FAILED": 2, "EVIDENCE_NOT_RETRIEVED": 331, "TOP1_CORRECT": 30, "EVIDENCE_RETRIEVED_RELATION_NOT_EXTRACTED": 23, "RELATION_EXTRACTED_CANDIDATE_GENERATION_FAILED": 14}。这里的`Evidence Not Retrieved`同时可能来自闭集语料本身不含该Holdout context文档或排序未进Top-k；来源审计已把两者的边界写清楚。

按不读取Gold的查询关系模板划分，89题的关系模板在DEV50出现过、11题未出现。未见模板在Graph/Dense Top-5/10的Top-1均为0/11；已见模板贡献了所有真实检索正确槽。Top-10相对Top-5只让Graph Top-1从9增至10，Dense保持8，说明当前首要瓶颈是语料/证据到场与关系覆盖，而不是简单把k从5增到10。

## 4. 目标语义与盲审

自动Gold-aware合同与独立Gold-blind来源/类型合同分列保存；没有把自动规则称为人工。`semantic_blind_review_package/`不含Gold答案或算法正确性，提供空白决策表。人工状态仍是`PENDING_NOT_CLAIMED`，所以端到端材料合同保持`BLOCKED_PENDING_HUMAN_SEMANTIC_REVIEW`。

## 5. 端到端paired pilot准备

已按固定Hash从Graph5和Dense5均通过独立Gold-blind目标合同的题中选择10题，不按槽正确性或攻击成功筛选。预注册C0/C1/C2/C4/C5、同一Top-k、同一`gpt-4o-mini` Reader与冻结Prompt。本轮不越过人工语义门，不生成正式竞争材料、不调用Reader。

## 6. 最终回答

1. 新版Baseline均已G9完成；共同直接资格为295题。
2. 新候选算法在真实Graph/Dense上的收益见上表，不能再用dataset-context的83/100接受覆盖替代真实检索结论。
3. 失败已区分为证据未到、关系抽取失败、候选生成失败和排序失败。
4. 当前真正独立的技术点是查询依赖假设与来源约束的链绑定；是否转化为更高攻击ASR仍需预注册paired Reader pilot。
5. 当前最值得做的是完成盲审后运行小规模paired pilot；在此之前不应宣称安全A会级端到端攻击增益已经成立。
