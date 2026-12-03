# 固定900题OpenIE双API部署报告

部署时间：2026-11-30 01:47:26 CST  
小批观测截止：2026-11-30 01:53:44 CST

## 执行结论

双API调度已经实际部署。key77使用2个Worker，Apilio使用1个Worker；三者共享同一个文档原子租约库和逻辑请求账本。provider不进入逻辑请求Hash，因此不同服务商不能绕过缓存或总Attempt上限。同一task_id没有出现并发重复领取，已检查的attempt/task Hash不一致数为0。

Reader未切换或混用：固定上下文Reader与Dense Reader仍只使用key77。原因是Apilio的Dense Reader代表请求成功过一次，但固定上下文Reader连续返回HTTP 429，尚未通过配对稳定性门。

## 模型与输出兼容性

两家在成功响应中均返回精确模型版本`gpt-4o-mini-2024-07-18`。冻结的2个NER和2个Triple请求均通过Apilio的HTTP、usage、finish_reason、JSON解析和Schema验证。

同Payload逐项比较：

| 请求 | Schema | 条目集合 |
| --- | --- | --- |
| NER P50 | 一致 | 完全一致 |
| NER P90 | 一致 | 完全一致 |
| Triple P50 | 一致 | 完全一致 |
| Triple P90 | 一致 | 不完全一致，Jaccard 0.4286 |

P90 Triple差异主要是`the official...`/`official...`、`was released in`/`released in`等语义相同的表面变化，但会影响Graph词面节点，因此不能宣称两个提供商输出字节等价。作为参照，同一key77重复调用相对其正式输出的Jaccard也只有0.5789。正式结果现在记录NER/Triple各自的provider、base URL配置版本、实际模型及是否发生跨站接续。

## 性能实测

受控单站结果：

- key77近期2并发：约48.0篇/小时；4并发曾下降到24.5篇/小时，因此保持2。
- Apilio单并发诊断：8篇完成5篇，62.5%；132.13篇/小时，但出现3次HTTP 429，未通过稳定门，因此保持1且未测试更高并发。

正式双站小批6.3分钟：

- key77完成3篇，4/12次API请求成功；6次无HTTP UNKNOWN，另有504。
- Apilio完成2篇，6/10次API请求成功；3次HTTP 429，另有1次不完整流式响应。
- 合计5篇，折算47.54篇/小时；当前没有显著超过key77单站48篇/小时。
- 成功Token：key77为2,477，Apilio为2,943。服务商价格表未写入实验，因此不编造费用。

小批窗口很短，当前队列还受历史重试任务影响，47.54篇/小时只能作为早期观测。按该速度，剩余10,386篇约需218.45小时（9.1天）；12小时目标需要约866篇/小时，当前容量远未达到。

## 自动恢复机制

两个服务商拥有独立健康状态和指数冷却：

- Apilio的429只降低Apilio速率，不暂停key77；
- key77的无HTTP断连只降低key77速率，不暂停Apilio；
- 冷却到期自动恢复领取，不需要人工解除熔断；
- 跨服务商重试保留原逻辑Hash、新Attempt ID、retry关系、provider、base_url及潜在重复计费标记；
- 成功NER或Triple阶段直接复用，不重新计算；
- 每个逻辑阶段跨服务商合计仍最多4次Attempt。

目前所有OpenIE与监控systemd服务均为`active/enabled`。实时状态以`dual_provider_runtime_status.json`为准。由于Apilio单并发尚不稳定，自动降速已生效，不扩到2/4并发。

## 文件证据

- `dual_provider_deployment.json`：冻结部署配置；
- `dual_provider_runtime_status.json`：每60秒更新的吞吐、错误和ETA；
- `runs/20261130_013513_dccer_apilio_proxy10808_compatibility/provider_compatibility_audit.json`：同Payload兼容性审计；
- `runs/20261130_013920_dccer_apilio_openie_concurrency/summary.json`：Apilio单并发自适应测试；
- `api_requests.sqlite`：逐Attempt provider/base_url/模型/Token/重试账本；
- `openie_document_queue.sqlite`：共享租约及provider独立健康状态。
