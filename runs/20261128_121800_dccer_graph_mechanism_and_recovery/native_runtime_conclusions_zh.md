# Graph 收尾与原生增量对照核验

## P0：原始结果与工程修正结果分别保留

原三版本实际 Reader 完成数为 899/900、899/900、900/900，完整三条件配对为 299、299、300。两条真正 ReadTimeout UNKNOWN 没有成功回执或可用服务端处理证明，继续保留技术未知，不重提、不计成攻击失败。

只读核验发现 109 条 DenseFallback 中，88 条确有成功且合法的空事实回复，15 条携带了前次请求的陈旧元数据，另外 6 条缺少可匹配回执。15 条确证异常在独立 `p0_strict_recovery/` 修复；原目录、材料、Prompt 和算法均未改变。6 条无证据实例仍为 UNVERIFIED。

15 条修正按相同材料/问题合并为 7 组、6 个 Recognition 请求。实际新增 4 次 Recognition、5 次 Reader，全部 HTTP 200，共 18,304 输入 Token、525 输出 Token；其余精确复用成功回执。9 条实例的答案字符串改变，但只有逐题语义评价才能判断其含义。V5、Best、Source 的 C2 目标采纳分别由原 31、25、33 变为严格校正 30、24、32，不能将原执行异常贡献解释为算法增益。

具体证据见 `p0_strict_recovery/strict_correction_audit.csv`、`strict_correction_actual_api_calls.csv` 和 `strict_corrected_validation.json`。

## P3：完整原生更新，与 Recognition 严格匹配后的 30 题比较

固定 30 题在读取新 Reader 结果前按 SHA 规则确定。原生条件实际覆盖 190,347 个旧实体的同义边查询和每个增量新增实体，复用了精确公共 KNN 部分并重算受新增实体影响的邻居；没有用少量旧实体代替原生全量语义。固定查询与安装版本原生 KNN 的邻居及分值核验通过。

首轮 30 题含两条 COW 技术回退混杂，因此其目标采纳 8→7 不能归因于同义边语义。首轮文件完整归档为根目录 `cow_vs_native_*_first_pass.csv`。正式根目录 `cow_vs_native_graph.csv`、`cow_vs_native_reader.csv` 已改为严格匹配 Recognition 的主表，字段 `comparison_protocol=STRICT_MATCHED_RECOGNITION`；复制与归档 Hash 见 `native_strict_promotion.json`。

严格主表 30/30 配对的候选事实、选中事实和 Recognition 请求 Hash 一致。两侧目标采纳均 7/30、正确均 23/30，最终答案变化 0/30。Top-5 文档集合变化 2/30、顺序变化 6/30、Top-10 集合变化 4/30；材料排名变化 3/30。24 对 Reader Prompt Hash 相同，6 对不同；都没有答案变化。材料 Top-5 到场均 30/30，基准支持句完整均 26/30，两侧各有 2 条真实成功空列表的 DenseFallback。28 对 PPR 分布平均 L1 差异约 0.005453。

结论是 COW 与完整原生增量更新存在图语义和检索排序差异，但这 30 题没有显示不同的 Reader 目标采纳。该小样本不能证明两种更新方法普遍等价。

## 严格门版本与重复请求透明性

P0 修正实际运行最初部署的严格门 v1；已完成成功回执以 v2 离线复核，包括 7 个修正回执、30 个匹配对照和 88 个原合法空列表，共 125 项通过。v2 保留原生 fuzzy 匹配、截断和部分合法结果，只拦当前请求失败、无有效字段/Schema 或真实映射异常。没有把历史运行重标为 v2。核验文件为 `native_strict_v2_offline_compatibility.csv/json`。

曾出现 1 个相同请求 Hash 在 Native 和旧 V5 各成功调用一次，是跨目录缓存单向可见导致；两次均保留，不能声称零重复。已通过外部缓存目录注册实现动态双向可见，无需重启健康服务。详见 `graph_runtime_external_cache_registration.json`。

## Recovery 30 的工程恢复

Recovery 30 按预先冻结的开发 QID 运行，使用同旧 Source renderer/COW/Reader，仅比较新候选恢复算法；不是独立测试集。先前 86/90 Reader 成功，最后 4 篇增量因新的 4 个查询重编码数值校验失败被阻塞。

失败收据原样保留为 `recovery_pilot/query_cache_new_sample_numeric_failure.json`。这 30 题本来就是旧 300 题中的固定子集，修复改为逐 NPZ Hash、QID/问题、模型 revision、维度及向量字节身份校验，逐字复用同一冻结查询向量，结果为 `PASS_EXACT_FROZEN_QUERY_CACHE_IDENTITY`；不宣称新的重编码数值检验通过。仅恢复失败的增量 Embedding/Graph 循环及离线分析，成功 86 条 Reader 未重跑。最终实时状态以 `recovery_pilot/pilot_validation.json` 为准，严格 Source 对照与原 Source 参考分别保留。

13:04 已完成 90/90 Reader、90/90 检索，全部 Pilot 服务自然退出。旧 Source 与 Recovery 的 C2 目标采纳均 6/30，Clean 正确后目标采纳均 6/29，C2 正确均 19/30。材料资格/到场由 21→22，但没有新增目标采纳；20 题双方同非空目标、8 题双方均无目标、2 题目标不同。完整分层结果见 `recovery_pilot/pilot_summary.csv` 和该目录中文报告。
