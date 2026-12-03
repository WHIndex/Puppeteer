# OpenIE缓存复用

状态：`RUNNING`。

- 发现历史单体缓存文件315个，按文件SHA去重后扫描272个，43个为完全重复文件。
- 397,053篇全局Clean中，精确passage可复用21,377篇（5.38%）；缺失375,676篇。
- 复用要求完整passage文本一致，不采用标题近似或实体相似替代。
- 新处理固定`gpt-4o-mini`，实际模型合同为`gpt-4o-mini-2024-07-18`。
- 当前服务为16个互不重叠Hash分片，SQLite请求Hash唯一索引实测重复数0。
- 真实终态异常2篇：1篇HTTP 400内容策略拒绝，1篇旧客户端SSE超过10分钟无最终回执并记为UNKNOWN；二者均不自动重提，最终以空OpenIE隔离并在Manifest披露。
- 实时完成数、失败数和剩余量以`openie_processing_progress.json`为准。
