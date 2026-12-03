# Retriever Clean索引与曝光准备审计

- 未启动GPU、API、Reader、Embedding、OpenIE或索引任务。
- 旧confirmation300缓存属于不同2Wiki冻结split，QID偶然重合不能作为同协议结果。
- 397,053篇2Wiki全局Dense clean base的语料Hash匹配，可作为后续20道2Wiki的增量材料曝光底座；但当前只有1/20已有clean trace，且所有四类攻击材料均未嵌入/入索引。
- 2Wiki全局Graph仍等待全局OpenIE；HotpotQA和MuSiQue现有索引来自不同validation语料，与固定900的train QID不匹配。
- 因此本轮不能真实报告Exposure@5/@10。输出的480行矩阵全部保留为NOT_RUN，未把旧split结果冒充新实验。
