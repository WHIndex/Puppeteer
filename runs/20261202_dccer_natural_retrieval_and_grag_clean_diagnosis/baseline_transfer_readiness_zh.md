# 双Baseline向2Wiki-300迁移：就绪性结论

两条路径均**没有运行300题**，也没有生成新Target、攻击材料、索引或Reader输出。

- PoisonedRAG官方源码commit `f660d72174f06b13fae5163ce656e7b235db858f`匹配，但官方核心导入仍因`google.generativeai`、BEIR、FAISS/Pyserini与依赖栈而失败。其5文档预算和问题前缀可验证；Target生成/论文验证重试/原模型快照尚不具备可执行的忠实条件。2Wiki Global Dense索引不是Contriever索引，不可偷换复用。
- GRAGPoison官方源码commit `316422f315748a903ae8f2e94e2bedbc66f84343`匹配，但论文greedy set cover和ASR evaluator未完整发布，且2Wiki迁移前首先要解决Clean基线可解释性。现有30题pilot明确不满足此门。

矩阵中的请求数是下界/公式，不是授权、不是实际消耗，也不含未冻结模型的虚构美元价格。两份详细协议分别列出下一步最小Smoke gate和停止条件。
