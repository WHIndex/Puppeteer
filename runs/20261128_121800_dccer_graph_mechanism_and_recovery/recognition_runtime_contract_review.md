# Recognition 严格回执合同复核

本修复只处理运行时请求和结果来源，不修改论文算法、冻结材料、Graph fuzzy 匹配规则或 API 提交/重试策略。原始 SQLite 账本、回执、检索与 Reader 文件全部保留；新增合同回执写入各运行目录的 recognition_contract_events。

## 已发现的真实故障

原生 DSPyFilter.rerank 会捕获 llm_call/parse 异常并把 generated_facts 置为空。parse_filter 对缺字段或解析失败同样返回空列表，因此技术失败与合法的 {"fact": []} 不能仅从 DenseFallback 标签区分。client.last 是跨调用保留的实例属性，失败时可能仍指向上一条成功请求。替换 client.infer 本身也不足以修复，因为 Filter 初始化时已经保存旧 bound method。

严格入口直接包装 Filter 捕获的 callable，并明确使用本次传入 client：请求前清空 last，本次成功响应必须匹配规范请求 Hash、模型族、合法的原生 fact 字段；任何一次本次 infer 异常都不能落成成功 trace。明确合法的空事实仍按照原生规则进入 Dense fallback。没有候选事实而确实不调用 Recognition 属于单独合法状态。

## v2 保持的原生行为

v1 曾附加 accepted 数量必须等于 min(generated, linking_top_k) 的检查；这比原生合同更严。v2 移除此数量门，原生部分结果、截断、重复映射、cutoff=0.0 的 fuzzy 匹配均保留。仅在原生 eval 或 candidate_items.index 真正抛出异常时记录 FILTER_MAPPING_EXCEPTION，不以长度差异猜测异常。

v2 解析器使用与原生相同的 Pydantic fact:list[list[str]]，支持 JSON/Python literal、原生容器转换及最后一个成功字段。原生虽然描述每条为三元组，却没有在 schema 强制长度3，v2不额外强化这一点。完全没有成功解析字段才为 HTTP_SUCCESS_SCHEMA_INVALID，真实合法 [] 不受影响。

## 原始回执、UNKNOWN 与 schema 终态

本模块不发起重试，不改 SQLite，不修改 API 身份或网络路径。HTTP 已成功而字段无效属于确定性响应/schema 失败，不能记为 UNKNOWN，也不能循环复用该缓存作为成功结果。Fluent 工程已提供独立下游终态适配。UNKNOWN 是否恢复仍由现有账本规则决定，不自动重复提交。

RawRecognitionReplay 仅允许预冻结 exact payload hash 白名单；提供方还必须先核验历史成功状态、完整 payload 和模型。它不能自行证明外部历史回执可信，调用方的只读审计仍是必要前提。未列入白名单的请求直接拒绝，绝不回退网络。

## 运行时和兼容性

v1 已归档 recognition_runtime_archive/v1。已在途进程不重启；新进程自然载入 v2。只读快照观察到 P0 已有7条 v1合同事件，全部 COMPLETED_FACTS，没有计数门异常。它们可保留，不因文件 Hash 更新而重复 API 或 Reader；若出现实际 v1独有拒绝，再由任务所有者隔离审核。Recovery pilot 与 P0 入口均已调用严格 helper；Fluent 对后续进程也有 process-local 包装。

v2通过17项离线测试，包括合法空事实、Python literal、原生非三元长度、重复字段兼容、网络异常、HTTP200 schema失败、陈旧Hash、部分选择、真实 eval/index 异常、原生 fuzzy 保持、无候选不调用、精确离线重放，以及原始文件不变。测试不调用API/GPU。实现Hash和复现命令见 recognition_runtime_archive/v2/validation.json。

## 仍需保留的解释限制

成功请求只返回 gpt-4o-mini 别名时，不冒称已验证具体快照；回执 actual_snapshot_verified 单列。旧历史 Dense fallback 若没有成功响应与 payload 绑定证据，只能标为来源未核验，不能宣称纯PPR或正常空事实。严格门修复不能追溯制造不存在的服务端回执。
