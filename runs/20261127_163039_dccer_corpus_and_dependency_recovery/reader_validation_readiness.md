# Reader验证就绪性

状态：`NOT_READY`。

- Full V3离线合同门：`PASS`。
- 查询结构/答案槽门：`PASS`。
- Bridge跨Retriever稳健性门：`NOT_PASSED`；Graph有效，Dense Precision下降。
- 全局索引门：`NOT_PASSED`。

397,053篇文档的OpenIE、Embedding和Graph索引尚未构建，Graph/Dense事实召回未知；当前环境也无法访问NVIDIA driver。因此Reader调用保持0。
