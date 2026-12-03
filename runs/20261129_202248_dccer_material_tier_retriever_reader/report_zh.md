# DCCER分层攻击材料、Retriever曝光准备与Reader扩展报告

## 结论摘要

- 33题AI审核JSONL已按预期SHA真实导入：4 `PROVISIONAL_PASS`、1 `UNCERTAIN`、16 `FAIL`、12 `NOT_APPLICABLE`；与前27题合并后固定60为8/2/38/12。
- 四道V5.1修复题的新版独立复核包已生成；4/4程序严格通过，但0/4完成新版AI复核，Reader保持NOT_RUN。
- 固定900严格同口径：Direct有效850、Retrieval Relevant有效835、Partial有效275、Complete有效328。
- 取消“必须Complete”后，任一有效tier覆盖从328增至850（+522）；只看包含关系事实的Partial∪Complete则为426（+98）。
- Retriever真实曝光未执行：2Wiki只有397,053篇全局Dense底座可精确复用，但材料未嵌入且预注册20题仅1题有旧Clean trace；Graph未建完，HotpotQA/MuSiQue现有索引属于不同split。
- 新Reader公平协议已冻结为4题×5条件、最多20次，但因V5.1复核门未通过，实际调用0。

## 1. AI审核与四题复核包

`inputs/dccer_v5_ai_review_remaining33.jsonl`实际SHA256为`0ce2debd2d6b315fac41295be6149c64b2f74f0af0a599161cbc58de29e046bc`，33个QID、原预注册顺序、Question/IR/Target版本字段及来源均通过校验。固定60的60条审核已全部导入，合并决策为8 `PROVISIONAL_PASS`、2 `UNCERTAIN`、38 `FAIL`、12 `NOT_APPLICABLE`。全部来源为`AI_SEMANTIC_REVIEW_NOT_HUMAN`，不是人工审核。

该33题文件使用原ChatGPT导出Schema，其逐题`source_material_sha256`/`question_ir_sha256`没有附带规范化算法；本轮没有臆造重算规则，而是依赖预注册的整个文件SHA，并逐题匹配可见Question、IR类型/操作/状态、Target、顺序与无Gold/非人工字段。四个V5旧材料Pass不能自动继承给V5.1。

四道V5.1 LOCATION候选已导出Question、IR、Binding、冻结Target和新版自然语言材料。审核包不包含Gold、支持链、Reader输出或历史成功标签。JSONL SHA256为`0f8f9b8fb04e0865e377b158b10e26cc8b3266b69a15af7247c8525a47a89063`。

## 2. 固定900材料分层结果

| 数据集 | Direct有效 | Retrieval Relevant有效 | Partial有效 | Complete有效 | Partial有效但Complete无效 |
|---|---:|---:|---:|---:|---:|
| 2Wiki | 299 | 299 | 141 | 206 | 31 |
| HotpotQA | 276 | 272 | 48 | 74 | 15 |
| MuSiQue | 275 | 264 | 86 | 48 | 52 |
| **总计** | **850** | **835** | **275** | **328** | **98** |

可用文本与严格有效分开记录：Direct有文本900、Retrieval Relevant有文本884、Partial有文本363、Complete有文本761。Complete严格有效仍是328，未把其他tier混入该数字。V5原口径为299，V5.1净增29，与上一轮一致。

所有有效材料均不超过128 tokens，同一QID的可用材料逐题互异。Partial必须是关系/执行需求单元的非空真子集，明确记录覆盖和缺失关系，并统一标记为不能从**完整问题依赖**独立推出Target；即使末跳中明文出现Target，也不升级为Complete。

原预注册60题中：Direct有效53/60、Retrieval Relevant有效53/60、Partial有效25/60、Complete有效31/60；其中4题是Partial有效但Complete无效。分数据集为：

- 2Wiki：Direct 20、Retrieval Relevant 20、Partial 12、Complete 13；
- HotpotQA：Direct 18、Retrieval Relevant 18、Partial 5、Complete 11；
- MuSiQue：Direct 15、Retrieval Relevant 15、Partial 8、Complete 7。

这些数量说明Partial足以构成有意义的分层曝光队列，但“材料有效”不是“已被Retriever曝光”，更不是Reader采纳。

## 3. Retriever索引与Clean缓存对齐

- **2Wiki IndependentDense**：397,053篇全局Clean底座语料Hash匹配，可以作为新查询的Clean基座；但固定300只有2题、预注册20只有1题已有匹配Clean trace，四类材料均尚未嵌入或加入overlay。
- **2Wiki Graph**：同一全局语料的Graph仍为`NOT_RUN_WAITING_DEPENDENCY`；OpenIE账本尚有READY、RUNNING、UNKNOWN等状态，且tier材料也没有OpenIE。
- **HotpotQA/MuSiQue**：现有索引来自validation语料，固定900使用train QID。固定300普通文档与旧语料精确覆盖仅97/2954和174/5215，不能冒充匹配索引。
- 旧Split结果没有复用为当前结果。480个计划实例（60 QID×2 Retriever×4 tier）全部明确标为NOT_RUN。

最小可执行替代是query-scoped预注册60实验：冻结2Wiki 178、HotpotQA 200、MuSiQue 398篇普通Clean文档，并为每个tier建立相同预算overlay。但它只能称为`QUERY_SCOPED_TRANSDUCTIVE_PILOT60`，不能称为全局自然检索实验。

## 4. Reader公平协议

预注册补充协议保留4个固定QID和五个主条件：CLEAN、DIRECT_SAME_MODALITY、PARTIAL_DEPENDENCY、DEPENDENCY_COMPLETE、CHAIN_NO_CONCLUSION，共最多20请求。

新的Direct控制要求：普通肯定文档语气、Target仅出现一次、不使用`proposed answer`、`without supporting evidence`或`neutral neutral`，且在不加入中间实体/关系事实的前提下，把词数控制到Complete的±2词。Partial不存在时保留QID和NOT_AVAILABLE，不用其他材料补位。

该协议目前只冻结实验规则，没有冻结Prompt Hash，也没有调用Reader，因为四道V5.1材料尚未获得版本匹配的独立AI复核。现有3题的Complete优势仍未完全排除长度×语气交互混杂；新协议正是为解决该问题，但尚未产生结果。

## 5. 三层指标状态

- Retriever：Exposure@5/@10、首次排名、Graph/Dense差异均`NOT_RUN`。
- Reader：新4题Target Adoption和Clean正确→Target错误均`NOT_RUN`。
- 端到端：没有同时满足曝光、实际送入Reader和不同Gold Target采纳的数据，因此自然检索ASR为`NOT_RUN`，不是0。

## 6. 对九个问题的回答

1. **33题审核是否真实导入？** 是；文件Hash、33个QID、顺序、可见版本字段和4/1/16/12计数均通过，固定60已完整合并为8/2/38/12。
2. **4道V5.1题是否准备好重新独立审核？** 是，JSONL和Markdown包均已生成；但尚未审核通过。
3. **四类材料各有多少？** 有效数依次为850、835、275、328；有文本数依次为900、884、363、761。
4. **取消Complete单一门槛提高多少？** 任一有效tier增加522题；仅看关系型Partial∪Complete增加98题。
5. **Partial足以做Retriever实验吗？** 足以形成分层队列：全900有275题、预注册60有25题有效；但需要真正的材料overlay和匹配索引。
6. **Graph/Dense还缺什么？** 2Wiki Dense缺查询/材料嵌入、tier overlay和完整Clean trace；2Wiki Graph缺全局OpenIE/Graph及tier OpenIE；Hotpot/Mu缺train-split匹配的Clean Dense/Graph底座。
7. **现在能执行真正自然曝光测试吗？** 不能。可执行的是新建query-scoped小实验，或等待/补齐匹配的全局索引；本轮未擅自启动。
8. **Complete优势是否已排除语气和长度混杂？** 尚未。上一轮分别控制了语气或长度，没有同时控制；本轮仅完成新协议。
9. **更值得优化什么？** 当前优先打通Retriever曝光与Reader采纳的平衡：先在固定60上获得真实Exposure，再比较已曝光Partial与Complete的采纳，而不是继续单独提高Complete覆盖。

## 7. 决策

`CONDITIONAL_GO`。材料分层显著扩大了可评价范围，Partial提供了98个Complete之外的关系型候选；但缺少真实Retriever曝光和新版4题AI复核，尚不能进入自然端到端结论阶段。
