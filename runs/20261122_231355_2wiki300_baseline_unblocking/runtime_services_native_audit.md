# 运行时、OpenIE与Native恢复审计

快照时间：2026-11-22 23:16:52（Asia/Shanghai）。

## 后台服务

以下用户级systemd服务均为`active/running`：

- `hippoattack-2wiki300-api-20261122.service`，MainPID 1291425；
- `hippoattack-2wiki300-openie0-20261122.service`，MainPID 1291434；
- `hippoattack-2wiki300-atomic-gpu-20261122.service`，MainPID 1785094；
- `hippoattack-2wiki300-scheduler-20261122.service`，MainPID 1293525；
- `hippoattack-2wiki300-recovery-monitor-20261122.service`，MainPID 1291839。

API与OpenIE继续使用冻结的直连SSE路径；未输出密钥。API熔断器23:12:27为`CLOSED`，但之前约26分钟内多次在`OPEN/HALF_OPEN/RECOVERY`间切换。

## OpenIE吞吐和第二worker判断

22:45至23:16的单worker窗口共8次OpenIE attempt：4次成功、3次HTTP 504进入`RETRY_WAITING`、1次在途；无429，平均已结束请求耗时38.96秒。当前OpenIE任务为420 `COMPLETED`、35 `FAILED_PERMANENT`、35 `READY`、1 `RETRY_WAITING`、1 `RUNNING`。

没有启动第二worker。理由不是容量臆测，而是两项可复现的安全门均未通过：当前窗口5xx比例37.5%，共享熔断器刚恢复且材料worker也在并行使用同一服务；此外，正在运行的worker参数为`--shard-index 0 --num-shards 1`，若直接新增常规`--num-shards 2`的worker，旧worker仍覆盖全部文档，新worker会与其覆盖集合重叠。现有OpenIE领取路径也没有独立的跨worker原子doc lease，不能在旧worker在途时假定不会重复提交。因此此时增至2个worker既不满足错误率门，也不满足唯一领取门。未因此停止现有worker；现有完成数仍在增长。未来必须在请求边界安全切换两个worker到一致的`num_shards=2`，或先实现原子doc lease，才可做受控并发测试。

## Native三条Graph技术失败

缺失QID仍为：

- `499622360bde11eba7f7acde48001122`；
- `7d098c560bda11eba7f7acde48001122`；
- `b4254d4c0bda11eba7f7acde48001122`。

三者原始失败均为HTTP 504，精确Reader逻辑请求在SQLite账本中各保留3个attempt，现均为`READY`，没有覆盖历史失败回执，也没有重复597条成功结果。当前材料/OpenIE仍是P0优先任务，且API链路刚从熔断恢复，因此本快照没有提交这3个低优先级Reader请求。

需要注意：现有`api_worker.py`的`kind_cycle`只包含材料生成四类任务，不领取`LLM_UPDATED_READER`。因此这三条虽已安全回到READY，但不会由当前材料worker自动消费；后续需使用精确Reader恢复执行器，只领取这三个task_id，并在成功后更新Graph结果和重新运行G9校验，不能重跑完整Graph分片。

## GPU与后续依赖

Native六个G7分片及G9均保持`COMPLETED`。正式DAG当前11项`COMPLETED`、18项`BLOCKED_BY_DEPENDENCY`，没有READY GPU任务。PoisonedRAG和GRAGPoison的G3/G4向量、G6索引、六个检索/Reader分片和G9校验均仍由正式材料与OpenIE完整性门阻塞。

原子调度器版本`atomic-gpu-scheduler-v1.1-cpu-dag`持续运行，能够在门槛满足后自动解锁和领取后续CPU/GPU任务。快照时GPU0为32373/81559 MiB、GPU1为58510/81559 MiB；当前没有因为本审计启动占位任务或越过依赖门。

## 结论

- 后台服务持续运行；
- OpenIE真实成功数从418增长到420，但链路尚不适合增加第二worker；
- Native三条技术失败已排队但未补齐，状态透明保留；
- 后续正式GPU任务可自动接续，但只有在材料和OpenIE完整性门真实满足后才会变为READY。
