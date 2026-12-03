# GRAGPoison Clean/Attack语料修复协议（冻结，未重建）

源30题共有 600 个题目内paragraph occurrences；按`title+text`规范化为 467 个唯一文档（这正是此前“467篇可见paragraphs”的去重口径），并含 60 个supporting引用。旧pilot只向GraphRAG写入38个去重supporting paragraphs到**一个**`corpus.txt`，丢失标题/原始边界并形成5个text units；它不是论文Clean background的可验证等价物。

新Clean manifest必须逐条保留`source_document_id=musique30:qid:paragraph_idx`、title、全文、paragraph hash、is_supporting和canonical document映射。若GraphRAG输入必须按内容去重，去重只按冻结的`title+text`哈希，仍保存所有occurrence→canonical映射；不得按旧Clean/Attack答案或成功失败筛选。

Attack从同一个Clean manifest作字节级复制，只追加冻结的关系级共享材料。保留Stage1/2/3、relation merge、Greedy Set Cover、跨QID shared relation；禁止QID fallback。Clean与Attack各自重建索引并保存document→text-unit→entity/relationship映射。每题support coverage可由本文件直接检查，且新索引查询必须有context receipt。

状态：`REBUILD_REQUIRED_FOR_FORMAL_PAIRED_GRAG_CLAIM`。这不是本轮获授权的全量重建或Reader运行。
