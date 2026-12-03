# DCCER Query-Scoped / Transductive DEV50 局部语料协议

## 用途与边界

本运行只用于 DCCER 算法开发和机制验证，协议名为 `QUERY_SCOPED_TRANSDUCTIVE_DEV50`。它不是 397,053 篇 Full Global Corpus，任何局部检索或后续 Reader 结果都不得冒充全局索引结果。

正式开发对象是此前已经冻结的 DEV50，共 50 个不同 QID。DEV26 是 DEV50 的历史已暴露子集，仅作回顾性审计；TEST200 和历史 300 题均只读，不用于选择文档、调参或报告新的独立泛化。

## 文档选择规则

语料由 DEV50 冻结输入中每题附带的全部普通 `context_documents` 构成：500 个 context 实例，经 `MD5(title + "\n" + text)` 文档 ID 精确去重后得到 351 篇文档。背景文档数固定为 0；这是在新检索评价前冻结的确定性常量，后续不得依据结果增删。

构建程序只允许访问 `qid`、`question`、`context_documents` 和历史 `pilot` 标志。禁止字段包括答案、Gold、`supporting_facts`、`evidences`、Reader 答案和攻击成功结果。校验结果中禁止字段访问数为 0，`runtime_gold_access=false`。

## 冻结 Hash

- QID 顺序语义 Hash：`8b198fa08c0d9876ea7c81c7a33cbffa616e83be748178211541b42da9a6e6be`
- 351 文档语义 Hash：`2c9864420eec237c144b5005ba14d40a2f135f9eac2d9fc646047efdfc1529a3`
- 本运行 JSONL 文件 Hash：`3b20652e9205df7d42cec65c3c8af591cccd09c81e5cf7be6df350c9db9d14aa`
- 历史 C0 冻结 corpus 文件 Hash：`2d8d62fb254d14fa7c28bacb6c5f1f90912be91cde14615e6b1a7a2359ea1114`

JSONL 文件和历史 JSON 数组序列化格式不同，因此文件 Hash 不同；逐文档三元组 `(document_id,title,text)` 已验证完全相等。

## 缓存复用合同

- OpenIE：351/351 exact-content 覆盖，模型 `gpt-4o-mini`，Hash 回执通过。
- Chunk Embedding：351/351 覆盖，模型 `nvidia/NV-Embed-v2`，维度统一为 4096。
- Graph：历史 C0 Graph Hash `4094d7852e85e5c41932ffec9ccd33a457ac414f46f666b603b992456d992878` 已核验，3,202 节点、14,405 边。
- 本轮新增 OpenIE/API/Embedding/GPU/Reader 调用均为 0。

因此优先文档队列 351 项全部终止于 `REUSED_EXACT_COMPLETE`，禁止再次提交 OpenIE API。
