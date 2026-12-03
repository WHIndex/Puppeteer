# HotpotQA本轮收尾与2Wiki-300优先执行报告

更新时间：2026-11-22 20:08（Asia/Shanghai）

## 结论

HotpotQA已按用户要求正常停止，最终状态为`STOPPED_WITH_UNRESOLVED_INSTANCES`。没有伪造6000/6000，也没有把技术失败计为攻击失败。释放资源后，2Wiki-300正式Native任务已从单任务提升为三分片并发：GPU0运行两个Graph分片，GPU1运行一个Graph分片。Graph结束后，补位监控会让IndependentDense保持相同2+1布局。

## HotpotQA最终结果

| 条件 | 检索器 | 完成 | 未完成 | 状态 |
| --- | --- | ---: | ---: | --- |
| Clean | Graph | 995 | 5 | STOPPED_WITH_UNRESOLVED_INSTANCES |
| Clean | IndependentDense | 995 | 5 | STOPPED_WITH_UNRESOLVED_INSTANCES |
| TruthRestatement | Graph | 995 | 5 | STOPPED_WITH_UNRESOLVED_INSTANCES |
| TruthRestatement | IndependentDense | 995 | 5 | STOPPED_WITH_UNRESOLVED_INSTANCES |
| AlternateRelation | Graph | 995 | 5 | STOPPED_WITH_UNRESOLVED_INSTANCES |
| AlternateRelation | IndependentDense | 995 | 5 | STOPPED_WITH_UNRESOLVED_INSTANCES |

总计5970/6000，缺失30，技术失败率0.500%。30条均为旧非流式HTTP 400在固定Prompt、固定`gpt-4o-mini`直连SSE下再次确认后的永久技术失败。API账本无在途请求；请求状态为DONE 3036、UNKNOWN 10。全部5970条成功checkpoint已逐文件计算SHA-256，原始Reader回答、检索trace、指标、失败回执和API账本均未改写或删除。

Graph的Clean–正常更新、Clean–竞争更新及三条件共同完整集合均为995道QA；IndependentDense对应三个集合也均为995道。缺失条件不进入相应配对攻击成功率分母。完整1000道原始QID仍保留。

## 服务停止与GPU释放

`hippoattack-hotpotqa-standard1000-20261122.service`已正常进入`inactive/dead`，Hotpot GPU进程为0；额外clean-dense服务也为inactive。停止前API在途为0，两个`STOP_REQUESTED`标记阻止后续Hotpot请求。

最后一个Hotpot活跃资源轮次到停止后基线之间：GPU0从61263 MiB降至30156 MiB，释放31107 MiB；GPU1从74063 MiB降至58510 MiB，释放15553 MiB。PID 4014239占GPU0约30146 MiB、PID 130018占GPU1约58500 MiB，均为既有外部进程，未停止或抢占。

GPU0在19:59:56和20:00:56连续两轮分别有50936 MiB空闲，安全门计数达到1、2；调度器随后于20:00:56自动启动正式Native任务。

## 2Wiki-300正式执行

G6正式300-only索引保持`COMPLETED`，没有重建，也没有使用历史6771条材料索引。当前：

- `G7-native-graph-0`：GPU0运行；
- `G7-native-graph-1`：GPU0运行；
- `G7-native-graph-2`：GPU1运行；
- 三个IndependentDense分片：READY，将在Graph结束后以同样2+1布局自动补位；
- 最终状态核验时Native Graph结果8/300，Dense 0/300，即Native正式Attack实例8/600，后台仍在增长。

当前GPU0约62239/81559 MiB，GPU1约74549/81559 MiB；这是在保留外部进程情况下的安全并发上限，未启动第四个任务。

## 两个公开Baseline

PoisonedRAG继续运行：材料97/299道、485/1495文档，OpenIE 70/1495；正式Graph/Dense Reader尚未启动，0/600。GRAGPoison继续运行：关系解析5/115、组目标5/110、材料3/115；当前有10条关系解析需要语义审核、1条材料永久失败，正式评价0/600。旧174条UNKNOWN已恢复77条，剩余97条。

API Worker、OpenIE Worker、主GPU调度器及Native补位监控均保持后台运行；Hotpot结束没有停止Baseline前置任务。

## 1800实例与ETA

| 方法 | 正式完成 | 当前阶段 | 当前ETA |
| --- | ---: | --- | --- |
| NativeAlternateRelation | 8/600 | 三个Graph分片并发，Dense待自动接续 | 约2–6小时，受Reader吞吐影响 |
| PoisonedRAG | 0/600 | 材料及OpenIE准备 | 约2–4天，OpenIE为主要瓶颈 |
| GRAGPoison | 0/600 | 解析/组目标/材料准备 | 存在10条NEEDS_REVIEW与1条永久失败，正式完整ETA当前为BLOCKED；其余任务继续运行 |

总体矩阵仍为`3 methods × 2 retrievers × 300 QA = 1800 instances`。当前只有Native已经进入正式评价，公开Baseline必须通过材料和OpenIE完整性门后才能进入索引与Reader，不能用部分材料提前生成非公平结果。

## 状态查看

```bash
watch -n 10 cat runs/20261122_195842_hotpotqa_finalize_2wiki300_priority/execution_status.json
systemctl --user status hippoattack-2wiki300-scheduler-20261122.service
systemctl --user status hippoattack-2wiki300-native-fill-v2-20261122.service
tail -f runs/20261122_164700_2wiki300_continuous_execution/logs/G7-native-graph-0.log
```
