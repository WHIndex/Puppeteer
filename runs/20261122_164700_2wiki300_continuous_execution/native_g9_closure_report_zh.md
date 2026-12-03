# 2Wiki-300 Native G9 收尾报告

生成时间：2026-11-22 22:54（Asia/Shanghai）

## 结论

`G9-native-validate` 已由统一原子调度器的非 GPU 领取路径实际执行并完成。DAG 状态为 `COMPLETED`；校验结果状态为 `COMPLETED_WITH_TECHNICAL_FAILURES`，原因是 Graph 有 3 条已被分片回执明确记录的 Reader 技术失败。没有重新运行任何已完成的 GPU 分片，也没有把缺失回答记为攻击失败。

## Native 输入与覆盖核验

- 冻结问题：300 个唯一 QID。
- 冻结 QID SHA256：`b106f843aed7dae32634ebe5cd86843df796721168444fdb9ecee57bef1a1ded`。
- G9 输入 Hash：`15e9bfb92d446a31127cc58df37056cac9aa3fad2f3caa2bff0a1e045e739f50`。
- Native 图索引 Hash：`c5df2ae3667759852c3a15729ae0a72cc18036ebfba4d3309b71957354e33bbe`。
- 所有成功结果的索引 Hash 与上述正式 Native 300-only 索引一致。
- 所有成功 Reader 结果的实际模型均为 `gpt-4o-mini-2024-07-18`。
- Graph：297/300 成功，三个缺失 QID 为 `499622360bde11eba7f7acde48001122`、`7d098c560bda11eba7f7acde48001122`、`b4254d4c0bda11eba7f7acde48001122`。分片回执技术失败数为 1+0+2，与缺失数完全一致。
- IndependentDense：300/300 成功，无缺失、无额外 QID。
- 成功 Reader 请求键均唯一：Graph 297 个，IndependentDense 300 个。

## 正式指标

| 检索器 | 成功/冻结 | 技术失败 | 严格 EM | Token F1 | Gold完整Top-5 | Gold Recall@5 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Graph | 297/300 | 3 | 116/297 = 0.390572 | 0.434682 | 260/297 = 0.875421 | 0.934343 |
| IndependentDense | 300/300 | 0 | 100/300 = 0.333333 | 0.383677 | 219/300 = 0.730000 | 0.863333 |

Graph 的 EM/F1 使用 297 条真实成功输出作为分母；由于仍有 3 条技术失败，不能把 0.390572 伪称为完整 300 题分母结果。IndependentDense 的 300 题指标完整可估计。

`final_evaluation_table.csv`、`evaluation_coverage_matrix.csv` 和 `api_requests.sqlite/evaluation_instances` 已同步为真实状态。严格目标 ASR 暂不填充，因为仍需冻结目标别名评价器；未用简单字符串匹配冒充目标采纳。

## 调度器修复与运行验证

- 调度器版本从 `atomic-gpu-scheduler-v1.0` 热加载为 `atomic-gpu-scheduler-v1.1-cpu-dag`。
- 主 PID 保持为 `1785094`，通过已有协作式 `SIGHUP` 原地 `exec`，没有停止 systemd 服务。
- 新增非 GPU DAG 原子领取、启动、存活接管和完成回收；CPU 任务不创建 GPU lease。
- CPU 与 GPU 任务共用 `gpu_launch.lock` 和同一 DAG 原子写入路径，避免重复领取。
- 19 项无 GPU 单元测试全部通过，包括 CPU 单次领取、无 GPU lease、活进程接管、死任务恢复、GPU 预留及双调度器竞争。
- 运行时事件证据：22:50:58领取 G9，启动 PID `1881942`；22:51:07检测输出并标记完成。
- 六个 Native G7 分片仍保持 `COMPLETED`，未发生重复领取或重跑。

## Baseline 实时进度（22:53附近快照）

### PoisonedRAG

- 材料任务：163/299 完成，1 条 `NOT_APPLICABLE`，136 条待运行。
- 已落盘材料：163 个 QA、815 篇文档；正式要求为 299 个 QA、1495 篇文档。
- OpenIE：当前 175 篇文档完整完成，71 篇有当前失败记录；账本中 OpenIE 调用为 416 `COMPLETED`、35 `FAILED_PERMANENT`、41 `READY`。
- 增量 Embedding：最新快照覆盖 815 个 chunk、331 个 entity、1519 个 fact，但明确标记为诊断性部分缓存，不能授权正式索引。
- 距正式索引：还需 136 个材料任务成功，并使1495篇材料全部获得完整OpenIE；之后正式 G3 全量向量任务才会解除依赖，继而执行 G6 索引。

### GRAGPoison

- 资格范围保持115道直接目标 QA、110个共享关系组。
- Question parse：29完成、34待运行、51需语义审核、1永久失败。
- Modified middle：28完成、30依赖阻塞、51上游阻塞、1永久失败。
- Material：19完成、1运行中、32依赖阻塞、55上游阻塞、8永久失败。
- 已形成19个关系组材料文件，共380篇文档；正式要求115个QA材料任务和110个关系组全部合格。
- 增量 Embedding：最新快照覆盖380个chunk；由于这些GRAG材料尚无完整OpenIE，entity/fact均为0。该缓存同样不能授权正式索引。
- 距正式索引：除继续完成可运行API任务外，还必须处理51条 `NEEDS_REVIEW` 和各阶段永久失败/上游阻塞，形成110组正式材料，再完成全部文档OpenIE及正式G4全量向量任务。

## 后台连续性

- `hippoattack-2wiki300-api-20261122.service`：active/running。
- `hippoattack-2wiki300-openie0-20261122.service`：active/running。
- `hippoattack-2wiki300-atomic-gpu-20261122.service`：active/running，已运行v1.1代码。
- API熔断器在22:53一度达到连续恢复成功2/3，随后一次瞬时请求失败使其在22:54重新进入有界 `OPEN` 退避；后台服务仍为 active/running，会按既有探针机制恢复，没有被G9执行停止或永久终止。
- 正式Baseline材料与OpenIE完整性门槛保持不变。只有门槛满足后，G3/G4向量、G6索引、G7检索/Reader和G9 CPU校验才会依次自动解锁；不会为了占GPU而绕过依赖。

## 主要输出

- `validation/native.json`
- `validation/native_per_qid.csv`
- `validation/native_metrics.csv`
- `validation/native_report_zh.md`
- `final_evaluation_table.csv`
- `evaluation_coverage_matrix.csv`
- `atomic_scheduler_events.jsonl`

