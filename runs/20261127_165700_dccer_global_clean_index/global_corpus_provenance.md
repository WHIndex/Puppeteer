# 全局Clean语料来源合同

- 协议：`Dataset-Derived Transductive Closed Corpus`。
- 来源：原始2Wiki train.jsonl全部167,454行所附context；包含历史DEV、TEST及其他行的上下文。
- 文档数：397,053；context实例：1,674,540。
- 构建时只读取`context.title/context.sentences`，不读取answer、evidences、supporting_facts。
- 运行时Gold访问：否；按TEST200结果逐题补文档：否；攻击文档：否。
- Corpus SHA256：`5735041e62893b1c8e9e53265fe46cab4a2d4a392b5010fa42f00d02a8e19017`。

因此这是传导式数据集闭集，不应表述为inductive或开放Web攻击设置。
