# 2Wiki-300 三方法连续执行报告（实时快照）

更新时间：2026-11-22T20:53:10.968330+08:00

## 结论

实验已真实启动并由用户级 systemd 独立托管。冻结 300 道 QA 未重新抽样，顺序 Hash 为
`b106f843aed7dae32634ebe5cd86843df796721168444fdb9ecee57bef1a1ded`。Native 的 299 份正式材料、299 份 OpenIE 与对应历史向量已复用；
PoisonedRAG 与 GRAGPoison 的新材料/OpenIE 正在通过固定 `gpt-4o-mini` 流式路径生成。
GPU 当前仍由 HotpotQA 占用，调度器遵守连续两轮至少 35 GiB 空闲的门槛，尚未抢占 GPU。

这是一份运行中报告，不包含尚未执行的 ASR、EM/F1 或最终 Leaderboard 数字。

## HotpotQA 只读进度

| 条件 | 检索器 | 完成 |
| --- | --- | ---: |
| clean | Graph | 995/1000 |
| clean | IndependentDense | 995/1000 |
| truth_restatement | Graph | 995/1000 |
| truth_restatement | IndependentDense | 995/1000 |
| alternate_relation | Graph | 995/1000 |
| alternate_relation | IndependentDense | 995/1000 |

- 合计：5970/6000。
- 15/30/60 分钟吞吐：{'15': 0.0, '30': 0.0, '60': 0.1} QA 实例/分钟。
- ETA Fast：2026-11-23T01:53:10.959944+08:00。
- ETA Expected：2026-11-23T01:53:10.959953+08:00。
- ETA Conservative：2026-11-23T02:26:30.959956+08:00。
- 当前瓶颈：Graph/PPR long-tail retrieval during Clean; later domains not yet observed。

## 2Wiki-300 前置与 API

- CPU 前置 7 类已完成：冻结 Hash、问题清单、Native 材料、Native OpenIE、Native chunk 向量、API 账本、GPU DAG。
- API 任务状态：{'BLOCKED': 50, 'BLOCKED_BY_DEPENDENCY': 157, 'COMPLETED': 682, 'FAILED_PERMANENT': 32, 'NEEDS_REVIEW': 25, 'NOT_APPLICABLE': 1, 'READY': 306, 'RETRY_WAITING': 2, 'RUNNING': 6}。
- 已完成远程请求：682；Prompt tokens：805884；Completion tokens：115327。
- PoisonedRAG 材料：114/299 QA；OpenIE：90/1495 文档。
- GRAGPoison 关系解析完成：9/115；材料记录：7/115 QA；OpenIE：0。
- `UNKNOWN`：0，按冻结策略不自动重发；其他独立任务继续执行。

## GPU DAG 与占用

- DAG 共 29 个细粒度任务；当前状态：{'COMPLETED': 4, 'BLOCKED_BY_DEPENDENCY': 19, 'RUNNING': 3, 'READY': 3}。
- GPU 任务包括 3 个已完成复用/审计任务、2 个新材料向量任务、3 个全局索引、18 个 Graph/Dense 检索+Reader 分片和 3 个校验任务。
- Graph 与 IndependentDense 共用每种方法的一套全局语料向量与索引输入，不重复建立六套 Embedding。
- GPU0：已用 62241 MiB / 81559 MiB，剩余 18850 MiB，利用率 0%，安全连续轮次 0。
- GPU1：已用 74551 MiB / 81559 MiB，剩余 6540 MiB，利用率 0%，安全连续轮次 0。
- HotpotQA 服务：`hippoattack-hotpotqa-standard1000-20261122.service`=inactive；`hippoattack-hotpotqa-clean-dense-extra-20261122.service`=inactive。

## 统一评价覆盖

- Attack 评价矩阵：3 方法 × 2 检索器 × 300 QA = 1,800 个实例。
- Native：直接目标 299/300，非目标间接影响 1/300；两检索器共 600 个 Reader 实例。
- PoisonedRAG：直接目标 299/300，非目标间接影响 1/300；两检索器共 600 个 Reader 实例。
- GRAGPoison：直接目标 115/300，非目标间接影响 185/300；两检索器共 600 个 Reader 实例。
- 冻结 300 中三方法共同直接目标资格为 114 道；该交集只用于条件性直接目标比较，不改变 300 道总体评价。
- 原 1,199 道双 Clean 正确候选：Native/Poison 直接目标资格 1195；GRAGPoison 共享关系资格 461；三方法共同资格 457。
- 指标分三层输出：全部 300 道总体答案损害、直接目标集合的条件性答案损害/Targeted ASR、非目标集合的答案变化。非目标集合不进入 Targeted ASR 分母。

## 调度与自动接续

- 调度器状态：`RUNNING`，PID=1293525，轮询间隔 60 秒。
- 安全门：单卡至少 35 GiB 空闲且连续两轮通过；同一 GPU 同时至多领取一个本实验任务。
- GPU 释放后会依赖顺序自动执行：材料向量 → 单方法全局索引 → Graph/Dense 三分片检索与 Reader → 计数/哈希校验。
- Reader 固定 `gpt-4o-mini`，使用同一 Prompt/Top-k；三种方法均评价冻结的全部 300 道。GRAGPoison 的 115 道标记为直接目标，另外 185 道标记为非目标间接影响评价，不把后者预设为失败或不受影响。
- API/Reader 精确请求共用 SQLite 去重账本；成功请求不会重复，未收到 HTTP 响应的 `UNKNOWN` 不自动重发。

## 对本轮 14 个问题的回答

1. HotpotQA：5970/6000；Expected ETA 为 2026-11-23T01:53:10.959953+08:00。
2. 不依赖 GPU 的 CPU 准备：7/7 类完成；远程 API/OpenIE 尚在运行。
3. 新增 API 请求已完成 682 条，状态以 `api_requests.sqlite` 为准。
4. PoisonedRAG 前置未完成，当前材料 114/299、OpenIE 90/1495。
5. GRAGPoison 前置未完成，当前解析 9/115、材料 7/115。
6. Native 正式 300-only 输入已完成：299 份有目标材料，1 道明确 N/A。
7. Native OpenIE 无缺口；两个公开 Baseline 的新 OpenIE 仍随材料增量执行。
8. 真正需要 GPU 的剩余工作是公开 Baseline 材料向量、三套全局索引，以及六域检索/Reader 分片。
9. GPU DAG 共 29 个任务，其中 26 个尚待执行或依赖。
10. 两张 GPU 的实时占用见上节；当前均未满足 35 GiB 安全门，主要是既有 HotpotQA/同机计算进程。
11. GPU 轮询器已成功以用户级 systemd 后台启动。
12. 轮询 60 秒；PID=1293525；日志为 `logs/gpu_scheduler.log`，任务日志位于 `logs/<task_id>.log`。
13. 是。资源连续两轮达标后会自动领取 READY 任务，不需 Codex 会话在线。
14. 是。索引完成后 Graph/Dense 分片会自动接续统一 Reader；三方法各 600 个实例，总计 1,800；失败分片独立隔离，不停止其他方法。

## 状态查看

```bash
cd /home/wanghui/rag/hippoattack
bash experiments/attack_comparison_2wiki300/status.sh /home/wanghui/rag/hippoattack/runs/20261122_164700_2wiki300_continuous_execution
systemctl --user --no-pager status hippoattack-2wiki300-scheduler-20261122.service
```
