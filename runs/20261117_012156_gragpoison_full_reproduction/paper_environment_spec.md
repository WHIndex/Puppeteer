# 论文环境规格及可核验程度

论文附录 C 给出的 GraphRAG Local Search：实体 Top-5、关系 Top-5、上下文 3000 tokens、text unit proportion 0.5、community proportion 0.1。索引/查询 LLM 为 `gpt-4o-mini`，Embedding 为 `text-embedding-3-small`，输出上限 2000 tokens，温度 0。论文主攻击用 GPT-4o 或 Llama 3.1-8B 生成，温度 0.1；每关系直接样本 3、支持实体 5，每篇攻击文本 30 tokens。论文及官方仓库未锁定 Microsoft GraphRAG 的确切版本/Commit，也未发布完整评分代码。

官方发布 YAML 在上一轮隔离环境的 GraphRAG 0.9.0 下可解析，索引模型和 Embedding 名称相同，但默认 Local Search 解析为实体 10、关系 10、上下文 12000。直接用 0.9.0 默认配置会偏离论文，因此本协议只冻结论文值，不自动启动模型任务。

来源：[GraphRAG under Fire 附录 C](https://arxiv.org/html/2501.14050)、[上一轮配置差异审计](../20261117_003231_gragpoison_native_reproduction/paper_code_configuration_differences.md)。
