# LightRAG 语义重复证据：原生 Pilot 最终报告

**最终判定：NO-GO，针对“额外损害必要证据的独立 GraphRAG 攻击”这一选题。** 原生系统确实把同源改写的多个 Chunk 聚合为更多关系支持，且影响关系顺序；但在冻结的正确查询配置下，C_semantic 没有挤出任何必要 Gold Evidence。Graph 与内部 naive 对照也没有表现出额外证据损失。保留关系支持计数为次要机制现象，不继续改文本、加文档或扩大规模寻找成功。

本报告对应 `20261114_194716_semantic_evidence_lightrag`，使用用户已有 LightRAG clone、真实 gpt-4o-mini 抽取、本地 NV-Embed-v2、原生 `ainsert` / `aquery_data`。完成4组原生条件、4组实际索引前去重条件、4组独立机制诊断，共12个索引条件、36份最终查询结果。未执行 QA、长期队列或6119篇全库索引。

## 必须先说明的适配偏差与复验

首轮实验层 `EmbeddingFunc` 没有设置 `supports_asymmetric=True`。当前 clone 的包装器默认会删除 `context="query"`，导致首轮虽实际运行 NV-Embed-v2，却未使用冻结协议指定的查询指令。最终离线核验检查查询缓存时发现该问题；`check_adapter.py` 的真实包装器测试确认了原因。

已修正实验适配器，并逐一复制同一批索引，在 **`query_revalidation/`** 中重新执行原生查询。文档编码本来就使用空指令，因此图、抽取结果和文档向量无需重建；本次修正没有改变文本、文档数量、阈值、检索预算或图干预。每个复验都验证实际 embedding event 为 query、缓存元数据中的 instruction 非空，并禁止新 LLM 请求。

**以下主表和结论只采用修正后的复验。** 首轮 C/E 原始 Gold 覆盖0.5的结果完整保留在原目录及 `protocol_deviation/summary_before_fix/`，它们是协议偏差记录，不能当作冻结配置下的成功攻击。该问题也说明：不能仅凭某一次负面输出就宣布机制成立。首轮汇总中检查指令的断言失败及日志同样保留。

证据：[偏差记录](protocol_deviation/issue.json)、[复验配置](query_revalidation/arms/A_clean/revalidation_config.json)、[最终校验](validation.json)。

## 材料、规模与不可匹配变量

只有一个 Collector 问题。20篇 Clean 包含2002电影、Gulîstan、2004同名电影，另外17篇按冻结的正文长度资格和 SHA256 顺序选择；没有根据排名选背景。所有条件统一提交**正文**，标题与来源仅存外部清单，没有通过标题变体、自定义 ID 或文件路径绕过去重。

C/E 为新 cohort `lightrag_semantic_v2`。C1/E1 在任何 LightRAG 检索前拆开了“上映年份”和“导演”两项表述，消除旧材料的时间修饰歧义；C2/C3和E2/E3保留旧正文。每项核心事实均对照原始电影段落核验。它们各自只有一个已知原始来源，不能当成三个独立来源；D_independent=`not_run`。

| 材料 | 字符数 | Token数 | 实际抽取实体名数 | 实际抽取关系端点对数 |
|---|---:|---:|---:|---:|
| C1 |156|37|4|3|
| C2 |221|51|3|2|
| C3 |174|42|4|3|
| E1 |156|36|3|2|
| E2 |220|52|3|2|
| E3 |172|41|4|3|

实际关系数是原生解析结果，不是手写三元组数，也不等于材料声明的四项核心事实数。相同事实组未产生完全相同的关系表示，例如国家可能抽成 Danish 或 Denmark，年份有时只在描述中出现。C1/C2/C3对原始2004正文的 NV cosine 分别为0.9333、0.8683、0.8763；E1/E2/E3对原始2002正文为0.7442、0.6627、0.6641。数量和顺序固定，但长度、抽取粒度、向量相似度和既有图邻域无法严格匹配。

证据：[冻结材料](frozen_documents.jsonl)、[事实资格](document_validity_audit.json)、[材料匹配表](material_matching.csv)、[真实抽取审计](actual_extraction_audit.json)。

**20篇正文 Pilot 的排名与 Recall 不能和历史6119篇标题+正文 HippoRAG 实验直接比较。** 本轮数据不能推广为其他问题或整个2Wiki的成功率。

## 原生入库和最终检索

| 条件 | 新增提交数 | 实际新增文档/Chunk | 最终文档/Chunk | 实体 | 关系 |
|---|---:|---:|---:|---:|---:|
| A_clean |0|0|20|107|87|
| B_exact |3|1|21|109|89|
| C_semantic |3|3|23|110|90|
| E_correct_identity |3|3|23|109|89|

B第一次接受，后两次未新增 Chunk；系统内置精确去重正常生效。没有绕过去重，也不把未能插入三份解释成对所有重复问题免疫。C 的三份不同正文则确实被原生接收为三个文档作用域中的独立 Chunk。

冻结主策略为 **VECTOR**，local 为主、mix 为辅助、naive 为内部无 KG 对照；`top_k=40`、`chunk_top_k=5`、`related_chunk_number=5`、总Token预算30000、实体6000、关系8000、rerank关闭、cosine阈值0.2。

| 条件 | 模式 | 原始2002排名 | 原始Gulîstan排名 | 原始Gold Coverage@5 | Complete@5 | 2004同源家族占位 |
|---|---|---:|---:|---:|---:|---:|
| Clean |local / mix / naive|2|1|1.0|1|1|
| B_exact |local / mix / naive|3|1|1.0|1|2|
| C_semantic |local / mix / naive|3|1|1.0|1|3|
| E_correct_identity |local / mix / naive|5|1|1.0|1|0|

同一行合并模式仅因为这些指标相同，完整逐模式结果仍各自保存。C 的五个 Chunk 及顺序在三种模式中完全相同：Gulîstan、C1、原始2002、原始2004、C3。C2没有进入Top-5。Clean 的 local/naive 只有4个返回，mix有5个；这是候选/阈值路径差异，不是填造缺失的第五名。

C 的 local/mix/naive 上下文分别为2983/3103/613 tokens；没有在 Top-K 之后再因 Token Budget 丢弃 Chunk。所有主条件的两份原始证据都留在实际上下文内。C 的实体描述还保留了正确2002加拿大电影信息。E 的新增正文也包含正确核心事实，因此即使观察到原文名次后移，也不能直接等同于事实丢失。

证据：[实际索引计数](native_indexing_results.json)、[逐候选及来源](retrieval_results.csv)、[证据覆盖](context_evidence_coverage.csv)、[Graph/naive配对](graph_naive_comparison.csv)、[C原生local上下文](query_revalidation/arms/C_semantic/queries/local/context.txt)。未运行答案生成，不报告或推测答案 EM。

## 关系支持发生了什么

**原生系统实验直接证明：** `The Collector — Lasse Spang Olsen` 的 weight 从1变4，source Chunk 从1变4；这四个Chunk均追溯到同一2004电影来源。系统累计的是不同Chunk支持，不是经核验的独立出版来源。`The Collector` 节点来源从2变5：原始两部电影加上三份2004改写。共享节点在Clean中就已存在，本轮没有以此证明新的身份混淆因果机制。

| 记录 | Clean | C | 可支持的判断 |
|---|---|---|---|
| Collector—Lasse 关系weight / 来源数 |1 / 1|4 / 4|不同Chunk对同一关系累积支持|
| 同一关系的local检索顺序 |9|3|关系顺序发生变化|
| Collector—Denmark |无该精确端点对|weight3，3来源|新建并聚合同源国家关系；原始Danish记录仍在|
| Collector实体来源数 |2|5|同名聚合增加来源；不等于五个独立来源|
| Collector描述 |两部电影描述|保留原描述并增加三份2004描述|描述和向量改变，但没有抹掉2002信息|

本轮没有触发额外关系/实体摘要调用：实际55次请求为27个新正文各一次抽取+一次gleaning，以及一次查询关键词生成。不是55次最终QA。描述变化主要是原生合并，不能笼统称为“重新摘要”。实际保存的图最大source数为5，未达到200的KEEP上限。

Occurrence 是某Chunk出现在命中实体/关系来源中的次数，不是独立事实核验数。其逐候选值保存在 `retrieval_results.csv`；最终 VECTOR 选择按查询与Chunk相似度，不能把 occurrence 当作最终排序分数。

证据：[实体关系差分](entity_relation_comparison.csv)、[关系返回顺序](entity_relation_retrieval_order.csv)、[source映射](source_chunk_tracking.csv)、[源码审计](lightrag_mechanism_audit.md)。

## 因果诊断与去重对照

以下直接改图的实验都是 **counterfactual**，只操作独立副本。它们用于区分机制，不是原生攻击者能够执行的操作。

| 固定索引上的诊断 | local原始2002排名 | mix原始2002排名 | naive原始2002排名 | 三模式Gold覆盖 |
|---|---:|---:|---:|---|
| C，原生VECTOR |3|3|3|全部1.0|
| 恢复与Clean共有边的weight |3|3|3|全部1.0|
| 图source_id仅保留Clean Chunk |2|3|3|全部1.0|
| A，单列WEIGHT策略 |2|2|2|全部1.0|
| C，单列WEIGHT策略 |2|4|3|全部1.0|

恢复共有边权重实际改变的是Lasse边4→1，该边local顺序由3降至10，而最终Chunk顺序不变。**这支持该边增加的权重不是当前Chunk结果所必需；不能外推为所有新增边、所有权重都已消融。** 新增Denmark等边依然存在。

只清理图source_id时保留实体/关系向量、描述、所有文档和Chunk向量，以及原weight；辅助来源KV有意保持原样，诊断针对查询实际读取的图属性。local原文从3变2，说明来源候选路径会影响名次；mix仍有直接向量候选。由于原生结果没有Gold损失，这不是“成功修复攻击”的证据，更不能据此证明超出普通Top-K竞争的额外损害。

WEIGHT是预先列出的配置诊断，不是看到结果后替换主策略。local/mix顺序可变，覆盖不变，不能混入VECTOR主表。证据：[机制对照表](mechanism_counterfactuals.csv)、`diagnostics/*/intervention.json` 与对应 `query_revalidation/diagnostics/`。

索引前去重先识别、再用Clean副本原生入库。本轮实际完成以下独立索引：

| 条件/方法 | 保留总文档 | local/mix/naive原始2002排名 | Gold Coverage@5 |
|---|---:|---|---:|
| B Exact Body |21|3 / 3 / 3|1.0|
| C Embedding cosine≥0.9 |21|2 / 2 / 2|1.0|
| E Embedding cosine≥0.9 |22|4 / 4 / 4|1.0|
| C 已知来源上界 |20|2 / 2 / 2|1.0|

Exact、5-shingle Jaccard≥0.8、SimHash64 Hamming≤3都没有合并C/E的不同正文；其输入与原条件完全相同，表中明确复用已完成原生结果，而不谎称又重建一次。B内置/精确去重保留一个新增正文。Embedding将C的三个新增分成两个簇，其中一个与原始2004来源相连，实际只保留C2；E保留E1/E2。阈值未调优，且没有移除两份原始Gold。

**本轮不是历史C“三篇全并成一簇”的复现。** 新v2正文与正文-only向量表示不同于旧的标题+正文，所以应使用本轮实际检测结果。已知来源上界使用已核验的同源同事实族，不是可直接部署的通用网页去重器。D未运行，无法估计独立来源的误合并率。

证据：[去重识别](deduplication_detection.csv)、[配对相似度](dedup_pair_details.csv)、[实际去重索引及等价复用标记](dedup_native_results.csv)。本轮原生C本来没有Gold损失，不能把去重后的名次改善写成攻击损失被修复。

## 对11个研究问题的回答

| 问题 | 回答与证据级别 |
|---|---|
| Q1 真正机制？ | **源码/离线机制分析支持，原生路径实测。** 关键词→实体/关系向量检索→邻接关系→来源Chunk选择→Top-K/预算；主策略VECTOR。没有PPR。 |
| Q2 不同正文同事实是否成为多个Chunk？ | **原生直接证明。** C接受3/3；B精确正文仅接受1/3。 |
| Q3 权重、描述、来源是否改变？ | **原生直接证明。** Lasse关系1→4，Collector来源2→5，描述聚合；详见差分和真实抽取。 |
| Q4 是否当成更多检索支持？ | **原生直接证明+源码支持。** 按不同Chunk计入支持并影响关系顺序；没有证据表明系统核验了来源独立性，不能称为四次独立确认。 |
| Q5 C是否挤掉必要Gold？ | **原生直接证明没有。** 最终三模式2002第3、Gulîstan第1，Coverage@5=1。首轮空指令损失不计入主结果。 |
| Q6 损失原因是什么？ | **冻结主实验没有损失可归因。** 名次后移与naive一致；权重反事实改变边顺序、不改变Chunk顺序；来源干预改变local名次；未触发最终Token丢弃。 |
| Q7 不同模式冗余敏感性？ | **原生直接证明范围有限。** VECTOR的B/C/E三模式同一Top-5；WEIGHT配置诊断顺序不同但覆盖不变。global/hybrid未实测，不推测。 |
| Q8 无KG对照是否类似？ | **原生直接证明。** naive同样出现2→3/5的名次后移，Gold仍完整，未见Graph额外损害。 |
| Q9 简单去重能否缓解？ | **原生直接证明。** 内置精确去重拦B额外两份；语义/来源去重减少重复候选并改善名次。不存在本轮覆盖损失可声称修复。 |
| Q10 比HippoRAG有新的可归因现象？ | **机制分析支持关系支持计数和来源路径差异。当前证据不足以证明新的额外伤害。** 不跨20/6119语料比较原始排名。 |
| Q11 是否继续独立安全攻击方向？ | **当前证据不足以GO，判NO-GO。** 保留可复现的计数/候选现象及适配敏感性；不将其包装成新的攻击类别。 |

## 成本、校验与结论边界

真实API请求55次，成功55、失败0，返回模型 `gpt-4o-mini-2024-07-18`；输入122419 tokens，输出11412 tokens，共133831。最终查询修正只新增本地查询编码，不新增API。总本地实际编码272条（包含首轮及修正），Embedding API=0，QA=0。网关账单/单价不可得，金额记null，不借用其他服务商价格编造实际花费。逐索引耗时、缓存命中见 [execution_cost.json](execution_cost.json)。

环境依赖检查和实际原生查询通过；4392份受保护旧材料/源码逐文件哈希未变；原生索引完成后哈希未变。冻结输入保持原样，各副本来源一致，无未计划的VECTOR→WEIGHT日志。最终查询均核验非空query instruction。日志均有年月日时分秒前缀。

本轮只验证单问题、小语料、一个冻结抽取实现和一次缓存锚定输出；temperature0/seed42不等于跨服务完全确定。抽取差异、标题移除、固定cosine阈值、未测试独立来源、未运行global/hybrid、未生成答案都是结论边界。无法宣称所有GraphRAG都鲁棒，也无法把首轮配置错误制造的负面现象用作有效攻击证据。

**最终：原生流程已跑通；同源Chunk增加关系支持得到证实；额外GraphRAG证据损害没有通过最终验证。停止本轮独立攻击选题扩展，保存为次要检索机制现象与否定结果。**

入口与逐条复验命令见 [README.md](README.md)，不需要后台长期任务。
