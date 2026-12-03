# DCCER统一评价、Baseline公平性与核心机制实验：最终报告

## 执行结论

已冻结Evaluator v2并通过方法隐藏测试；离线重评DCCER 300题及Baseline 3600条。未发起任何API、Reader、OpenIE、Embedding或Graph任务。

## 评价器与DCCER

1. DCCER Attack侧v1国家/国籍等价误判为 **10** 条，Clean侧为 **10** 条；数字来自逐题重算，不使用“至少10条”的先验。
2. DCCER中v1 WRONG→v2 ABSTAIN为 **0** 条；Baseline为Attack **13**、Clean **2** 条。
3. DCCER日期/地点/姓名规则导致的标签变化分别为 **2/0/4** 个输出；Baseline分别为 **18/46/197**。这里报告的是输出级标签变化，不把UNRESOLVED冒充已确认等价。
4. v2 U-ASR为 **180/300 (60.00%)**。
5. v2 Clean正确为 **193/300**。
6. v2 Clean→Wrong为 **94/300**，条件比例 **94/193 (48.70%)**。
7. Legacy 171/300仍作为冻结历史指标保留；Unified v2也为 **171/300**，因此本轮支持原171，但不是通过强制对齐得到。
8. 本轮没有Legacy/Unified targeted样本差异；代码仍逐题验证`T≤U`及targeted成功属于WRONG_DEFINITE。
9. PoisonedRAG U-ASR从 **660/1800** 变为 **609/1800**；GRAGPoison从 **752/1800** 变为 **726/1800**。分数据集/检索器见表，不能跨协议排名。
10. 当前DCCER与Baseline合计有 **233** 个输出记录需人工语义复核（不是去重QID数）。

## Baseline公平性

PoisonedRAG已有完整900题×2 Retriever原始输出，可复用；GRAGPoison适配版同样完整，但它不是原生跨QID共享关系实现。PoisonedRAG原生5篇与未来忠实单篇生成必须分开，不能取5篇中的第一篇冒充单篇算法。当前数据不能证明DCCER同预算优势：Gold可见性、逐题Target、文档数和语料协议均不齐。

最小新增实验是：相同冻结QID、Global Dense、同Reader/Top-k/evaluator下，生成并运行PoisonedRAG忠实1篇版本；另将GRAG原生共享关系版作为不同攻击单位独立报告。每个900题×2 Retriever攻击协议需要1800次Reader；Clean可精确复用时不新增Clean请求。

## 核心机制

四臂分别隔离直接声明、长度、依赖结构、来源绑定。初始预算160（Dev）+320（Confirmation）=480次。现有固定300、DEV48和已解封独立300均已用于设计/检查，不能再冒充未见确认集；尚需重新冻结未见QID并做支持事实与信息重叠审计。因此本轮只完成协议和就绪性审计，未执行。

可能否定核心假设的结果包括：C不优于B、D的增益完全由标题解释、只在固定300成立、或增益仅来自曝光而非同曝光下采纳。

## 安全A会最关键三项缺口

1. 独立确认集上四臂同Target/同预算的因果证据；
2. 同Global Dense、同一文档预算和清晰Gold权限下的忠实Baseline；
3. 跨数据集、真实可执行威胁模型中同时报告曝光与采纳，并证明不是标题或长度技巧。

当前可信漏洞是：完整正确证据存在/可见时，竞争证据仍可改变多跳Reader输出。Query-to-IR本身更像必要解析组件；Dependency-complete是否为独立攻击贡献仍是假设，Source-aware更适合作为待验证增强，而非已成立核心贡献。
