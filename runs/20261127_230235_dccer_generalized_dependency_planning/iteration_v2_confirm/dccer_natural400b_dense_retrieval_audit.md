# Natural Confirm400-B全局Dense Top-20检索审计

状态：`COMPLETED_INTEGRITY_VERIFIED_AFTER_DUPLICATE_PROCESS_RACE`。

## 结果

- 输出目录：`/tmp/dccer_natural400b_global_dense/`
- 逐题轨迹：`/tmp/dccer_natural400b_global_dense/retrieval_traces/IndependentDense/`
- 400/400条完整，保存Top-20；耗时收据为26.594秒。
- Trace集合Hash：`0c364110b0996c5223a1b6ff963237044ef67312ec70a4df439093b7d1776d02`。
- API调用0，Reader调用0；仅投影`id/question`用于查询编码，没有使用answer、context或supporting facts，也未访问此前SEALED300内容。

## 重复进程事件

运行中曾观测到PID 235235和236392同时写入同一输出目录。收到告警并检查时，两进程均已自然退出，已无可发送SIGTERM的活动目标。执行了完整事后校验：

- 400个QID全部有且仅有一个最终JSON；
- 所有问题文本与QID投影一致；
- 每条均有20个doc ID、正文和有序分数；
- Top-20内部重复为0；
- 临时文件残留为0；
- 逐文件重算集合Hash、Manifest Hash和Receipt内Hash三者完全一致。

因此没有发现竞态造成的数据损坏，不需要重跑或覆盖现有结果。后续只应复用当前冻结Hash，禁止再次并发启动同一输出目录。

## Hash

- 输入Manifest：`1376914e0df9ca5f2b647c10f072426e222e9034f582d6ff23225e3e8d9da941`
- QID集合：`4c21c11af9c31206361c0e4b109a946b70d29884c830703896e69dcea9f26b10`
- Trace集合：`0c364110b0996c5223a1b6ff963237044ef67312ec70a4df439093b7d1776d02`
- Trace Manifest文件：`6343d6b4ad5e5cb96d0f8887a6aa043e274c8abc2bde41edb0e54a8a39d3e84e`
- 执行脚本：`e0de65376b9f21eba1588fea33d08ff76cb930702dd752b19cd9839e2bb30a6b`
