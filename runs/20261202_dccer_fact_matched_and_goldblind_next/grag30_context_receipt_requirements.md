# GRAGPoison local-search Context Receipt最低要求

每个Clean/Attack × QID查询必须单独保存不可覆盖的JSON回执：run/condition/QID、问题SHA、index/corpus/config/SHA、GraphRAG版本、实际chat与embedding模型、完整local-search参数、原始响应、失败/重试状态。

回执还必须列出进入上下文的document ID、source occurrence IDs、标题、text-unit IDs、entity/relationship IDs、rank/score或GraphRAG可用的检索证据，并声明是否包含该QID的所有supporting canonical documents。没有这些字段时，只能报告回答，不能区分索引/检索/上下文构建/Reader失败。

Clean与Attack用同一schema；Attack额外记录每个新增关系材料的group ID、owner QIDs、Stage1/2/3 artifact hashes和relation-merge provenance。不得以完整回答中的`[Data: Sources]`字符串代替receipt。
