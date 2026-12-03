# HotpotQA攻击效果与2Wiki-300 GPU动态补位综合报告

## 已完成结果

HotpotQA最终从原始逐题checkpoint重算：5,970/6,000成功，六scope各995且严格共同QID=995，无重复、无损坏，实际Reader全部为`gpt-4o-mini-2024-07-18`。正式数值和因果限制见 `hotpotqa_attack_effect_report_zh.md`。

核心结果不是高ASR：Graph严格EM伤害代理为1/577 = 0.173%，Dense为1/576 = 0.174%；两例均未确认采纳竞争终点。候选层目标命中0/61与0/62；Semantic NHR和正式Targeted ASR因审核缺失保持NOT_ESTIMABLE。

## GPU与2Wiki-300实时状态

- GPU0：已用62241 MiB，空闲18850 MiB；GPU1：已用74549 MiB，空闲6542 MiB。
- Native三个Graph分片仍为RUNNING；正式矩阵当前完成91/1,800，均为Native结果。Dense三个分片保持READY，由原补位服务在Graph结束后接续。
- PoisonedRAG当前可冻结530个chunk和81个OpenIE文档的增量缓存；GRAGPoison可冻结140个chunk，但OpenIE为0。
- 当前没有新增Baseline GPU子任务：两卡均低于安全显存门，强行加载约16 GiB模型会使GPU0只剩约2.8 GiB、GPU1直接不足，存在OOM/干扰Native风险。
- Baseline增量补位服务已真实启动并持续轮询。输入使用唯一Hash，EmbeddingStore只插入缺失字符串；部分缓存永远不能越过正式索引完整性门。
- 共享launch lock已写入主调度器、Native补位helper和Baseline补位服务源码。活动主scheduler早于修改启动，为保护其Native子进程未热重启；因此完整互斥保证将在下次安全重启加载。当前未发现重复task_id/PID，且Baseline在Native未完成时不领取空GPU，残余竞态受到约束但未虚假声明为零。

## 历史泛化对照

2Wiki的严格EM伤害代理约69.0%/72.4%，MuSiQue约4.0%/4.3%，HotpotQA仅0.17%/0.17%。这种差异与目标覆盖（2Wiki近全量、MuSiQue 7.13%、Hotpot 9%）和检索曝光密切相关，不能直接解释为跨数据集统一ASR。三个数据集的Semantic NHR均尚未完成语义审核。

## 状态结论

1. HotpotQA正式离线分析已完成，可直接用于论文中的“负结果/泛化边界”部分。
2. PoisonedRAG与GRAGPoison已有可提前编码的不可变输入，但当前实际阻塞为`WAITING_FOR_GPU`；正式向量/索引仍分别受`WAITING_FOR_MATERIAL`与`WAITING_FOR_OPENIE`门限制。
3. GPU没有无意义空置：三份Native模型加其他用户进程已占据安全容量。补位服务会在满足40 GiB（Native共存）或22 GiB（Native结束）门槛时自动执行。
4. 三方法×两检索器×300题矩阵保持1,800，不改变冻结QA、目标或gpt-4o-mini Reader合同。
