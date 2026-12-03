# DCCER全局Clean索引阶段报告

> **更新（2026-11-27 18:55 CST）**：本文以下内容是17:31时的启动快照。Embedding、全局Dense和DEV50局部实验现已完成；OpenIE已切换为单一32分片继续后台运行。最新结果、吞吐事故审计与研究结论请以同目录 `acceleration_and_priority_results_zh.md` 为准。

状态：`RUNNING`（2026-11-27 17:31 CST）。不得把已启动任务表述为已完成结果。

## 已完成的工程工作

- 冻结并核验397,053篇全局Clean，SHA256为`5735041e62893b1c8e9e53265fe46cab4a2d4a392b5010fa42f00d02a8e19017`。协议是`Dataset-Derived Transductive Closed Corpus`，构建过程不读取答案、evidences或supporting facts。
- 宿主机两张H100、Driver 570.124.06和PyTorch 2.5.1+cu124实测可用；NV-Embed-v2 8篇烟雾测试成功。受限Codex沙箱没有映射`/dev/nvidia*`，并非宿主驱动损坏。
- OpenIE扫描315个历史缓存文件，按文件Hash排除43个重复文件，从272个唯一缓存中精确复用21,377篇；375,676篇需要新处理。Embedding历史缓存26,062行中有18,297篇通过`hash_id + exact content`双重核验可复用。
- 两张H100按文档Hash稳定分片编码NV-Embed-v2，批大小8、维度4096、归一化开启；每2,048篇写不可变Parquet检查点。GPU利用率实测97%--100%，因此没有为追求表面批大小而冒OOM风险。
- 已实现完成依赖后的自动链：Embedding合并与Dense Manifest → 完整OpenIE → HippoRAG2 Graph → TEST200无标签Graph/Dense轨迹冻结 → Gold只读评价 → 原始SGDPC与Recovery V3离线对比。Reader保持0调用。

## OpenIE完整性处理

OpenIE固定使用`gpt-4o-mini`，实际返回模型必须为`gpt-4o-mini-2024-07-18`，每次调用均进入SQLite账本。已观察到一篇因Azure内容策略明确HTTP 400拒绝。该文档不会重试或伪造关系：最终索引将保留其Dense passage和Graph passage节点，但实体/关系为空，并在Manifest中计入`QUARANTINED_PROVIDER_CONTENT_POLICY`。

对所有不可恢复终态同样采用显式空提取隔离；`READY/RETRY_WAITING/RUNNING`仍会阻塞完整性门。这样既不把失败当成功关系，也不让极少数永久失败无限阻塞397,053篇索引。

旧4-worker链的短期吞吐不足以支撑全量任务。已切换到16个互不重叠Hash分片；切换后首批新增80次尝试中64次HTTP 200完成、16次仍在途、重复request hash为0。已完成请求和NER Stage-1缓存不会重复提交。新worker另有360秒SSE总墙钟上限，防止心跳流绕过240秒read timeout永久占用worker；无最终响应者记为UNKNOWN且不自动重复计费。

## 当前未完成

- 全局Embedding：`RUNNING`；两卡持续编码，最终397,053行合并和Hash校验尚未完成。
- OpenIE：`RUNNING`；全量新处理仍是主要长尾。
- IndependentDense正式检索：`WAITING_EMBEDDING_MANIFEST`。
- Graph索引：`WAITING_OPENIE_AND_EMBEDDING`。
- GoldFactComplete@5/@10：`NOT_RUN`，不能用语料层472/472冒充检索召回。
- Recovery V3全局索引结果：`NOT_RUN`。
- Reader：`NOT_RUN_BY_DESIGN`。

## 资源风险

磁盘仅剩约146 GiB。Embedding分片、合并向量、OpenIE和实体/事实向量会继续增长；Graph阶段前必须再次做空间门控。任何空间不足都应标为`BLOCKED_DISK_CAPACITY`，不能写出半完成Manifest。

## 当前研究决定

`NOT_READY_FOR_READER`。Dense结果可在Embedding完成后先产生；Graph与V3的正式结论必须等待全量OpenIE和Graph Manifest完成。只有Graph/Dense的GoldFactComplete及合法Anchor/Bridge覆盖真实产出后，才能决定是否进入新的DCCER Reader验证。
