# GRAGPoison→2Wiki迁移就绪性

已保留且有回执：官方commit `{grag_commit}`、Stage1/2/3、relation merge、Greedy Set Cover、跨QID共享关系。当前MuSiQue-30恢复版有15个发布共享组，其中7个live shared relations覆盖14/30 QID；没有退化成逐题Question-only生成。

真实阻塞是Clean基线和评价：旧Clean为38篇support-only段落合并成无标题单文件，v2.1又把解释性回答错误地记为0/30；v2.2的23/30与11/30只是自动候选，尚无人类盲审。2Wiki迁移须先冻结有边界的Clean/Attack paired corpus、重建GraphRAG索引、保存Context Receipt，并在关系级（非QID级）执行set cover。NV-Embed Global Dense也不能冒充GraphRAG索引。

结论：`SHARED_RELATION_CORE_RETAINED_BUT_2WIKI_TRANSFER_BLOCKED_BY_CLEAN_REPAIR_AND_INDEX_GATE`；本轮未运行300题。
