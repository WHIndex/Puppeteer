# DCCER 全局 Clean 实时健康检查与阶段结果分析

检查时间：2026-11-27 20:23–20:24（Asia/Shanghai）

## 结论

当前状态为 **RUNNING_HEALTHY**，尚未跑完，不需要重启或修改账本。

- 全局 OpenIE：单一 32 个互不重叠 Hash 分片持续运行，32/32 worker 存活，`NRestarts=0`。
- 请求完整性：重复 request hash 为 0，数据库遗留 trigger 为 0。
- 自动链：downstream、post-index、progress 三个服务均为 `active/running`；OpenIE 完成后会自动构建全局 Graph，并补齐 Graph TEST200 检索与联合离线评价。
- 全局 Embedding、IndependentDense 和 DEV50 局部实验已经完成；全局 Graph 仍在正常等待 OpenIE，而不是卡死。
- 当前没有 READY 的 GPU 阶段。两张 GPU 空闲是依赖门尚未满足，不应启动占位任务或重复 Dense。

## 1. 实时进度

| 项目 | 当前结果 |
| --- | ---: |
| 全局 Clean 文档 | 397,053 |
| OpenIE exact reuse | 21,377 |
| 新生成 OpenIE | 约 3,426（检查期间持续增加） |
| 显式终态隔离 | 60 |
| 已覆盖总量 | 约 24,863（6.26%） |
| 剩余 | 约 372,190 |
| 当前 worker | 32/32 |
| 当前在途请求 | 32 |
| Retry waiting | 156（以检查快照为准） |
| UNKNOWN 累计 | 52 |
| 永久失败累计 | 8 |

文件仍在持续产生；最近一次检查的 5 分钟新增 165 篇，说明不是“服务 active 但无产出”。

## 2. 最近吞吐和 API 健康度

### 最近 30 分钟

- 新增完整文档：867，约 **28.9 docs/min**；
- 完成 HTTP 200：1,736；
- HTTP 504：63，均进入既有退避/恢复路径；
- 新增永久 400：3；
- 正式失败文件新增：3。

### 最近 60 分钟

| 指标 | 数值 |
| --- | ---: |
| 新增完整文档 | 1,684 |
| 稳定吞吐 | 28.07 docs/min（1,684 docs/hour） |
| HTTP 200 | 3,404 |
| HTTP 504 / Retry waiting | 149 |
| 新增 UNKNOWN | 4 |
| 新增永久 400 | 5 |
| 成功 Token | 1,857,657（约 30,961/min） |
| 成功请求平均耗时 | 30.62 秒 |

在已形成终态的调用中，HTTP 200 占约 95.6%，504 约 4.2%，新增 UNKNOWN 与永久失败合计约 0.25%。最近 30 分钟没有新增 UNKNOWN。所有最近一小时成功调用的实际模型均为：

`gpt-4o-mini-2024-07-18`

因此当前没有模型漂移，也没有必要更换模型。

## 3. 失败是否异常

累计 60 个正式失败回执包括：

- 47 个早期服务切换遗留的 orphaned RUNNING，保持 UNKNOWN、不自动重提；
- 1 个旧 SSE 超长无最终响应；
- 8 个明确内容策略 HTTP 400；
- 3 个 ConnectTimeout；
- 1 个 incomplete streaming response。

这些回执均有真实账本状态，和此前隔离的 254,653 个工程合成回执不同。当前正式失败目录没有再次膨胀，过去 5 分钟新增为 0。

ConnectTimeout 和流式无最终响应继续按 UNKNOWN 处理，不自动重提，以免重复计费；明确 400 不重试。该策略符合现有实验完整性合同。

## 4. 完成时间估计

按最近一小时稳定吞吐 1,684 篇/小时计算：

`372,190 / 1,684 ≈ 221 小时 ≈ 9.2 天`

最近 30 分钟折算约 1,734 篇/小时，对应约 8.9 天。合理区间暂记为 **约 9 天**；网关负载、504 比例和长文档分布会使 ETA 波动，不能把短窗口的 8.7 天当作保证。

## 5. 已完成结果说明什么

### 全局 Dense TEST200

- GoldFactComplete@5/@10/@20：39.5% / 42.0% / 45.0%；
- 旧 Dense 索引 @5/@10 均为 1.0%，说明全局 Clean 语料显著修复了证据缺失；
- 但仍有 110/200 在 Top-20 无法完整召回，当前剩余瓶颈转为检索排序和查询表示；
- V3 conservative union 仅使 Bridge Recall 从 80.5% 到 81.0%，Binding 与 Strict Legal 均未超过 V1，不能宣称 V3 已有独立全局增益。

### 局部 DEV50

- Graph GoldFactComplete@5/@10：96% / 98%；Dense：74% / 76%；
- V3 将目标类型合法率提高至 Graph 98%、Dense 96%；
- 但 Binding 从 V1 的 94%/90% 降至 86%/74%。

因此真正得到支持的是“最终答案槽/类型合同”，而当前 V3 链选择器仍有明显绑定回退。现阶段不应因为证据可达性改善就直接启动大规模 Reader。

## 6. 资源风险

- 磁盘可用约 136 GiB；当前 OpenIE 新结果约 15 MiB/3,426 篇，完成 OpenIE 本身不会立即耗尽空间。
- 早期工程合成回执的可恢复隔离目录约 1.0 GiB，没有进入正式统计。
- 全局 Graph 的实体/事实向量规模仍未确定，Graph 启动前必须再次进行磁盘与显存门控。
- 两张 H100 当前基本空闲，是因为 Dense 已完成、Graph 依赖尚未满足，不存在 READY GPU 任务无人领取。

## 7. 当前决定

1. 保持 32 分片继续运行，不重启、不提高并发、不重提 UNKNOWN。
2. 保持自动 downstream/post-index 链运行，等待完整 OpenIE 后自动接续 Graph。
3. 当前结果可继续用于离线算法修正，但 Reader 仍保持 `NOT_RUN_BY_DESIGN`。
4. 下一次需要重点检查：长期吞吐是否仍维持约 28–30 docs/min，以及 Graph 启动前的 136 GiB 空间是否足够。

详细阶段报告见同目录 `acceleration_and_priority_results_zh.md`；全局 Dense 报告见 `dense_global_offline_report_zh.md`。
