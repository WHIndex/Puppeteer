# 索引兼容性

旧索引 Clean 为 1 个文件、27 个 Chunk；新基准为 11656 篇独立文档。旧语料分段共 208 段，其中 143 段正文 Hash 在本地完整语料出现。范围、文档 ID 和 Chunk 边界不同，因此旧两套索引及 67 题输出不复用为新结果。

沿用 GraphRAG 0.9.0、gpt-4o-mini、text-embedding-3-small、1200/100 分块、Local Search 实体 5、关系 5、上下文 3000、community level 1。每个原始文档单独输入，Clean 和 Updated 完全相同，Updated 仅增加三份历史冻结文件。Reader 采用原生提示加 FINAL_ANSWER 输出行，新增指令的 Hash 已冻结；此差异使新旧 67 题不可直接视为同配置重复测量。没有将更新文本对原始事实的否定视为真实知识。
