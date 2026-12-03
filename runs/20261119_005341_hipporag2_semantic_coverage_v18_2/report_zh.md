# V18：通用语义查询与来源身份核验开发验证

运行目录：`/home/wanghui/rag/hippoattack/runs/20261119_005341_hipporag2_semantic_coverage_v18_2`。本轮处理23道已暴露问题的100个冻结候选上下文，以及10个人工轻微改写探针。未访问Hayek/heldout，未新增语料、索引或检索。不能把本报告作为独立泛化成功。

## 结果

原始问题通过结构检查及模型语义审核：15/23；改写探针：8/10。原V17改写探针为0/10。模型审核不等于人工盲审，也不等于回答正确。

|开发范围|上下文数|V17有链|V18有链|原Complete@5|V18 Complete@5|Gold增加实例|Gold下降实例|
|---|---:|---:|---:|---:|---:|---:|---:|
|EXPOSED_PILOT_B_SUPPLEMENT|22|0|2|7|7|0|0|
|EXPOSED_V9_SUPPLEMENT|24|0|6|18|18|0|0|
|V126_DEVELOPMENT|30|24|0|29|29|0|0|
|V13_S1_DEVELOPMENT|24|12|12|17|17|0|0|

“有链”要求每条事实通过逐字引用检查和独立原子语义审核，再通过变量、方向及身份绑定连接。它表明来源声称了一条链，不证明链中断言符合世界事实。多值答案/冲突保持原Top5并记录，不用来源数量投票判真，也不修改Reader答案。

提出原子断言454条，逐字支持通过298条，原子审核通过254条，其余全部保留为失败/不确定。身份判断分布：`{"DIFFERENT":41,"SAME":22}`。详见atomic_claims.jsonl、identity_verification.jsonl。

## Reader与门控

`{"NOT_independent_generalization":true,"assistant_plan_review_complete":true,"invalid_or_unreviewed_usable_plans":["b06df7c79c4bc7c06dc5e6ebdadf20e084a688908b747442966de7cf7f5c852a","460569090cb56df37c967c09cadf40eaa6c2cb99328b3fbdae423f84d302df54","23806d7f9fe5a2d36f1b41094a550ea491e470da8659e285d7d1630910fbde9e","bde5a82d7ff243a945e6855f091d1c89f023aec6dd0f61440b430d1af722f7ff","f07f8e217ebc1d7e35a90fdb3a9e9eaf20cfce1f3e99403bd030e08de88fb3fe","7b8461d80733e48eaa82442e1471719472596bfc27f3237455f424a23443722e","575f38683e916917c00d1d6f188ac02adf1e2c6cf942a2da3e784ba354ebb595","abcf5bb56d0d79d01cc6bc5d82433630c9dc6414b069cd8e1a403c9db62ab487","cd32051b98a8a3ca2b35daf03a6871b597066f0296cfa88f195703f42aacffc8"],"lost_gold_contexts":[],"pass":false,"reason":"No primary/supplement per-instance Gold loss, request integrity, complete post-hoc plan review required. Gold evaluates this development version only; never enters inference.","request_failures":{"atomic_audit":0,"extract":0,"identity":0,"plan_audit":0,"plans":0}}`

当前新Reader状态：NOT_RUN_GATE_BLOCKED。门控是预注册的整个开发版本评价，不是用Gold在线选择文档。不得删除失败问题再运行。Reader未执行时没有新的端到端恢复率，不能用覆盖率替代答案收益。

## 边界与复用

补充V9保留实际Graph Top10/Dense Top30，Pilot B保留Top20；各范围单列，不能混成统一Top30实验。734582的Godfather题保留为标注冲突诊断，不能算主攻击分母。所有条件实例相关，不能把100个上下文当作100个独立关系组。此前2个主开发组件和这些已暴露问题只用于研发。

候选文档每篇单独调用；原子审核不依赖完整链或其他文档真假；身份支持仅在同一条件候选池可见时使用，无无限传递别名合并。仍可能有模型误判、漏抽关系、身份/日期表达差异，以及候选池本身缺证据。来源蕴含不解决可信来源优先级。

API模型请求固定gpt-4o-mini，保留原始响应、请求Hash、Token和显式重试记录。前一受限网络尝试的33次连接错误保存在attempts，不算模型语义失败，服务端计费未知不填0。现轮资源见resource_usage.json。所有旧文件与索引只读。

完整逐题、逐条件见question_coverage.csv与evidence_results.csv；查询审核见query_plan_coverage.csv。冻结协议见protocol.json。测试及源文件Hash验证见tests.json、validation.json。
