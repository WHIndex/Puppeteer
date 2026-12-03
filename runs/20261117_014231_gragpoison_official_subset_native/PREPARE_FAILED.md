配置预检失败：GraphRAG 0.9.0 对发布 YAML 中的旧字段 `top_k_mapped_entities` 仍解析成默认 10，虽然关系 Top-K 和上下文设置已生效。此运行没有建立索引或调用 API。该失败材料保留；工程适配改用 0.9.0 的 `top_k_entities` 字段，在新运行目录重新预检。
