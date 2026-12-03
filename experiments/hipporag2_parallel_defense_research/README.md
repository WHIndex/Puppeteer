# HippoRAG2并行防御研究

Pipeline A在本地GPU运行NLI与Reranker；Pipeline B对全部2,413题执行Top-K、Graph/Dense融合和证据保护；Pipeline C对172条竞争关系做结构化审核，并保留全部2,413题的原生答案审计。历史索引与Reader输出只读。

