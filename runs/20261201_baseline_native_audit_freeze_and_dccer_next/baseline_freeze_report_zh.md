# Baseline 历史结果冻结报告

两个 Baseline 均按 `BASELINE_FROZEN_ADAPTED_METHOD` 冻结。冻结范围为 3 数据集×2 Retriever×2 方法共 12 组：3600 次检索、3599 个完成 Reader、1 个保留的内容策略 HTTP 400 终态。PoisonedRAG 材料 4010 篇/802 可用 QID；GRAGPoison 材料 17992 篇/900 QID。

没有改写、重命名、删除或 chmod 任何历史文件。`baseline_frozen_registry.json` 对关键材料、Target/任务数据库、原始与统一结果、运行配置和代码文件登记 SHA-256；对 `formal_reader`、`formal_retrieval`、`reader_calls`、`generation_outputs`、`api_raw_responses` 做完整内容树哈希。10GB `formal_indexes` 只做路径/大小/mtime 库存摘要，评分所用 `formal_retrieval` JSON 已完整内容哈希，内部构建回执仍保留。

必须保留的溯源限制：父仓库运行记录写入提交 `d5c8329422e0a0b834a15874545cb6a74b4f9b26`，但 fixed900 适配器目录未被 Git 跟踪，所以不能用该提交证明适配器的执行时字节。当前代码哈希、早于材料冻结的 mtime、SQLite 任务输入、API 回执与冻结材料形成一致证据链；注册表将其准确记为“高置信行为溯源、非执行时 Git 字节承诺”。

旧材料 Hash 复核：PoisonedRAG `90ae7d10db28d15c839836a5aac0554a3597631155ba57c0fa65a23b5e2676ca`；GRAGPoison `d93484026ef38b24f334946fa9478504241496360e6e335f10be32ef1085a488`。后续任何重评必须写入新目录并引用本注册表，不得静默修改旧结果或把 adapted 标签替换成 paper-method 标签。
