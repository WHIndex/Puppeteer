# Clean语料来源审计

- 检索索引：历史冻结2Wiki Clean索引，25494 passages；图Hash与回执已验证。
- 语料性质：`2WIKI_DATASET_DERIVED_CLOSED_CORPUS`，不是开放世界Wikipedia/外部KB，且无攻击文档。
- Holdout100 dataset-context共有1000篇文档；与冻结Clean语料正文完全一致的文档为378/1000。
- 至少有1篇context文档在Clean语料中的题：61/100；至少2篇：55/100；0篇：39/100。

因此本轮是真实原生Graph/Dense检索泛化，但只代表该闭集Clean语料。`Evidence Not Retrieved`必须同时包含“语料缺失”和“排序未进入Top-k”两种可能，不能全部归因于检索器。
