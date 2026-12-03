# DCCER全局Clean索引实时只读快照

时间：2026-11-27 22:22（Asia/Shanghai）。结论：`HEALTHY_OPENIE_RUNNING_GRAPH_WAITING`。

## 当前阶段

- 397,053篇Clean语料已全部完成NV-Embed-v2 Embedding；复用18,297篇，新编码378,756篇，Dense全局索引已完成。
- IndependentDense已对冻结TEST200完成检索，GoldFactComplete@5/@10为39.5%/42.0%，Reader调用为0。
- Graph索引尚未启动，真实依赖是全量OpenIE未完成；不是GPU调度器遗漏READY任务。
- 四个后台服务均为active：32-worker OpenIE、downstream、postindex和progress。OpenIE服务0次重启；downstream历史重启1次后当前稳定。

## OpenIE实时进度与吞吐

- 精确缓存复用21,377篇；新生成约7,512篇；84篇非阻塞隔离；合计完成28,973/397,053，剩余368,080。
- 最近10/30/60分钟生成384/1,131/2,203篇，即38.4/37.7/36.7篇/分钟。
- 最近60分钟API：HTTP 200为4,442次，504为51次，400为5次，无HTTP UNKNOWN为15次；实际模型始终为`gpt-4o-mini-2024-07-18`。
- 按稳定60分钟窗口估算仍需约167小时，即约7天。短时吞吐更高，但不足以据此承诺更短ETA。
- 当前32个互斥Hash分片持续产出，未观察到重复request hash；268个504任务处于退避恢复，67个UNKNOWN和17个确定失败已作为非阻塞隔离状态保留。

## GPU与缓存

- 当前DCCER没有GPU进程：Embedding和Dense已完成，Graph还没有满足OpenIE依赖，因此没有READY GPU任务被闲置。
- GPU0约78.9 GiB空闲但有其他用户VLLM进程；GPU1约32.5 GiB空闲、利用率87%，同样由其他用户使用。不得抢占。
- OpenIE精确缓存复用率5.38%，Embedding精确复用率4.61%。缓存均按文档内容/Hash严格核验。

## 磁盘风险

- `/home`仅剩约135 GiB，`df`已四舍五入显示100%；当前run约15 GiB。
- 继续生成OpenIE本身预计只增加低个位数GiB，但后续Graph、事实/实体Embedding及临时合并空间不可忽略。Graph启动前必须重新执行磁盘空间门控，当前状态应标记为`HIGH_FOR_FUTURE_GRAPH_BUILD_WORKSPACE`。
- 现有约1 GiB synthetic quarantine为历史隔离资产；本次未删除或修改任何文件。

## 判断

当前服务在正常持续推进，不需要重启或调整并发。主要限制是API OpenIE总工作量而非GPU。Dense结果已可复用；Graph和Graph检索必须等待OpenIE完成。最现实风险是未来Graph构建时磁盘工作空间不足，以及届时共享GPU未必立即可用。
