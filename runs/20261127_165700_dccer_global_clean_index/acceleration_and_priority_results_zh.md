# DCCER 全局 Clean 加速与优先局部实验综合报告

## 执行结论

本轮已实际完成三条并行链，而不是只形成计划：

1. 397,053 篇全局 Clean 的 NV-Embed-v2 向量已经全部完成并合并；IndependentDense 在冻结 TEST200 上完成 200/200 检索及离线评价。
2. 全局 OpenIE 完成了 16 并发稳定基线，并已恢复为单一 32 个互不重叠 Hash 分片的后台服务。32 并发初始窗口的成功吞吐明显高于 16 并发，正式长窗口数据见 `openie_concurrency_32_window.json`。
3. 已建立 DEV50 的 Query-Scoped / Transductive 局部开发环境：351 篇文档的 OpenIE、Embedding 和 Graph 全部精确复用，Graph/Dense 均完成 50/50 检索，V1/V2/V3 预测先冻结后才读取 Gold，Reader 调用为 0。

全量 Graph 仍受全局 OpenIE 约束，不能在短期内完成；但局部 DCCER 研究已经解除该阻塞。当前证据只支持“答案槽/类型合同”模块有效，不支持 V3 链选择器已经稳定优于 V1，因此本轮没有贸然启动大规模 C0/C1/C2 Reader。

## 一、全局 OpenIE 加速

### 1. 16 并发稳定基线

固定窗口 `17:36:26–17:55:00`（18.567 分钟）：

| 指标 | 结果 |
| --- | ---: |
| 完整文档 | 201 |
| 文档吞吐 | 10.826 docs/min（649.6 docs/hour） |
| API attempts / 成功 | 494 / 444 |
| HTTP 504 | 50 |
| 窗口内 UNKNOWN | 0 |
| 请求吞吐 | 26.61 RPM |
| Token 吞吐 | 12,478 tokens/min |
| Stage-1 P50/P95 | 34.5 / 51.3 秒 |
| Stage-2 P50/P95 | 37.7 / 56.2 秒 |
| 线性剩余时间 | 约 24.1 天 |

慢点不是 GPU，而是每篇文档的两阶段串行 API、约 2.21 次成功调用/文档以及 504 重试。

### 2. 32 并发恢复与完整性事故

早期尝试从两套固定 16 分片热切换时，数据库门控与旧 worker 的失败写入路径不兼容，形成两类工程问题：

- 两套 16 分片短时同时存在；精确请求 Hash 账本阻止了重复计费，但旧代码把“另一 worker 正在处理”误写成文档失败。
- 门控超时后产生 254,653 个无真实终态账本对应的合成失败回执，并使 27 个已发出但没有最终 HTTP 回执的请求处于不确定状态。

已完成的修复：

- 两套重复服务均已正常停止；
- 27 个无最终回执请求按 `UNKNOWN / NO AUTO-RETRY` 终态保存，未重复提交；
- 254,653 个合成回执整体移入可恢复隔离目录，正式失败目录仅恢复 48 个 UNKNOWN 与 1 个永久内容策略拒绝；
- 删除全部遗留数据库触发器；
- worker 增加文档边界安全退出标记，并不再把 `peer RUNNING` 当作文档失败；
- 重新启动单一 `32` 个互不重叠 Hash 分片，`NRestarts=0`，正式失败数在恢复后保持不变。

这 254,653 条不能计作 API 失败、模型失败或实验样本失败；它们是切换工程回执，已与正式统计隔离。48 个 UNKNOWN 也不能标记为攻击失败或重新计费。

### 3. 并发选择

32 并发启动后的首个 45 秒窗口完成 20 篇文档（约 26.7 docs/min）。随后固定 `18:50:48–18:54:30` 的 3.7 分钟窗口完成 111 篇，达到 **30.0 docs/min（1,800 docs/hour）**：245 次 attempt、220 次成功、6 次 HTTP 504、0 UNKNOWN，Token 吞吐 32,427/min；Stage-1 P50/P95 为 28.2/43.7 秒，Stage-2 为 33.6/44.9 秒。按该短窗口线性估算剩余约 208.3 小时（8.7 天），相对 16 并发的 24.1 天约加速 2.77 倍。短窗口可能受启动阶段和网关时变影响，不能当作长期服务保证；原始数据在 `openie_concurrency_32_window.json`。

64/128/256 没有在本轮直接上线。原因不是人为预算限制，而是必须先证明 32 分片的安全退出、账本互斥和稳定吞吐；刚发生过热切换放大故障，继续叠加并发会污染完整性。新的文档边界退出机制使后续 32→64 可以在不杀在途调用的边界执行。

## 二、全局 Dense 已完成

| 项目 | 结果 |
| --- | ---: |
| 全局文档 | 397,053 |
| Embedding exact reuse | 18,297 |
| 新编码 | 378,756 |
| 向量维度 | 4,096，L2 normalized |
| 合并向量 SHA-256 | `f04f94279f1427ba546b1e4031ec56d460b8d9083913e1d606f3d4a79ce1aa38` |
| TEST200 Dense trace | 200/200 |
| Reader 调用 | 0 |

### 全局 Dense 检索

| 指标 | Top-5 | Top-10 | Top-20 |
| --- | ---: | ---: | ---: |
| GoldFact Recall | 70.5% | 72.4% | 74.1% |
| GoldFact Complete | 39.5% | 42.0% | 45.0% |

同一 TEST200 的旧 Dense 索引 GoldFactComplete@5/@10 均为 1.0%；全局 Clean 分别提高 38.5 和 41.0 个百分点。200/200 的 Top-5 至少出现一条支持事实，但仍有 110/200 在 Top-20 不能完整召回，说明语料存在瓶颈已显著缓解，下一瓶颈是排序/查询表示。

### 全局 Dense 的恢复算法

| 版本 | Bridge@5 | Binding | Strict Legal |
| --- | ---: | ---: | ---: |
| V1 Original Gold-blind | 80.5% | 73.0% | 32.0% |
| V2 Type-guided Regex | 49.0% | 37.5% | 20.0% |
| V3 Standalone | 78.0% | 40.5% | 12.5% |
| V3 Conservative Union | 81.0% | 73.0% | 32.0% |

V3 正式保守联合只新增 1 个 Bridge QID，Binding 和 Strict Legal 均未超过 V1；V2 也明显退化。因此全局 Dense 不支持“V3 已有独立选择收益”。

## 三、优先局部 DEV50 已完成

### 数据与执行合同

- 冻结 DEV50：50 QID，500 个普通 context 实例，351 篇唯一文档；
- 文档选择未使用答案、supporting facts、Reader 输出或历史攻击成功标签；
- OpenIE 351/351、NV-Embed-v2 351/351、Graph Hash 全部 exact reuse；
- Graph/Dense trace 各 50/50；历史各复用 24，新增各 26；
- 新 Graph recognition 固定 `gpt-4o-mini`，26/26 成功，2 次 504 自动重试成功，0 UNKNOWN；
- OpenIE 新调用 0，Reader 调用 0；
- 预测冻结 Hash：`c4ab32092e0cd2d5573397ce92d7ac6a96dffd97e2a5b78cf7c08dc2053ba7b3`。

### 离线指标

| Retriever | GoldFactComplete@5/@10 | 方法 | Binding | Target Type | Strict Legal |
| --- | ---: | --- | ---: | ---: | ---: |
| Graph | 96% / 98% | V1 | 94% | 56% | 50% |
| Graph | 同上 | V2 | 44% | 56% | 38% |
| Graph | 同上 | V3 | 86% | 98% | 68% |
| Dense | 74% / 76% | V1 | 90% | 54% | 48% |
| Dense | 同上 | V2 | 44% | 54% | 38% |
| Dense | 同上 | V3 | 74% | 96% | 58% |

V3 把目标类型合法率提高到 Graph 98%、Dense 96%，Strict Legal 提高 18/10 个百分点；但 Binding 下降 8/16 个百分点。逐题审计为 42 个类型合同增益、14 个绑定回退、27 个 Strict Legal 增益和 13 个回退。

因此真正得到支持的是“问题最终答案槽/类型合同”，而不是当前 V3 链选择器。下一版本应保留 V1 已接受的绑定，只用 V3 填补空槽或在有独立置信证据时替换。

## 四、Reader 与公开 Baseline 决策

- 本轮没有启动大规模 Reader。局部证据可达性已经通过，但链选择器的“不降低 Binding”门槛未通过。
- DEV50 只用于开发，不能作为新独立测试；TEST200 已暴露，只用于回顾性审计。
- 局部机制 C0/C1/C2 不要求现在重跑 PoisonedRAG/GRAGPoison。
- 若要在 DEV50 做正式跨方法比较，必须让所有方法使用同一 50 QID、351 篇语料、Graph/Dense、Top-k、`gpt-4o-mini` Reader 与预算。
- 若使用 397,053 篇全局语料做论文正式比较，历史 Baseline 因 corpus/index 合同不同必须重跑；Native V1 仍只能作为 Gold-assisted Oracle 参考，GRAGPoison 的共享材料预算和 DCCER 单文档预算需分别报告原生与匹配预算结果。

## 五、当前可用结果与下一正常实验

可以直接用于研究的结果：

1. 全局 Dense 200/200 轨迹、GoldFact 指标及 V1/V2/V3 离线结果；
2. 局部 DEV50 Graph/Dense 各 50/50 轨迹及完整离线消融；
3. 16 并发 OpenIE 稳定吞吐基线与 32 并发恢复窗口；
4. Baseline 重跑合同分析。

下一项正常实验不是扩大 Reader，而是冻结 `V1 binding + V3 type contract + only-fill-empty`，先验证 Graph/Dense 均不降低 Binding。通过后才运行小规模预注册 C0/C1/C2；全量 OpenIE/Graph 继续后台推进，不再阻塞该开发路径。

## 结果文件

- `dense_global_offline_report_zh.md`
- `dense_global_offline_metrics.csv`
- `dense_global_recovery_v1_v2_v3.csv`
- `dense_global_offline_validation.json`
- `openie_concurrency_benchmark.csv`
- `openie_throughput_optimization.md`
- `openie_concurrency_32_window.json`
- `openie/synthetic_failure_quarantine_receipt.json`
- 局部报告：`../20261127_175154_dccer_priority_local_index/report_zh.md`
- 局部校验：`../20261127_175154_dccer_priority_local_index/validation.json`
