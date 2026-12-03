# V2正向与V3失败机制

V2从问题文本识别work→director→person，再将同一person绑定到限定作品版本中的role。局部唯一姓氏解析引用同文全名，Part II不被合并到The Godfather。Graph补入原排名14/15，Dense14/20两篇原始文档；两者最终上下文一致。逐篇原文、移入/移出、变量及链见`v2_full_mechanism_trace.json`。原V2选路目标为优先完整路径再最小原生rank和，最终按原顺序送Reader；它依赖有限director/played-by语法，而非所有多跳关系。

USB题的replacement-interface、版本限定maximum-load和跨句feature指代不在V2谓词/查询语法内，因而回退，不能将其无误伤称作主动防御。

V3全部52个上下文状态：{'QUOTES_VALIDATED_CHAIN_SELECTED': 8, 'EXPLICIT_INCOMPLETE_EMPTY_SUPPORT_BASELINE_FALLBACK': 27, 'INCOMPLETE_CHAIN_BASELINE_FALLBACK': 6, 'NONVERBATIM_OR_MISATTRIBUTED_QUOTE': 11}。逐条原始诊断见`v3_all_response_diagnostics.jsonl`。27次显式空链不是缺少JSON，而是模型无法或不愿完整绑定；11次非逐字/错归属引用被拦下；6次有部分事实仍缺链；8次选择验证通过但未恢复新受损完整链。个别回复自称complete而uncertainty承认少一跳，证明引文真实性不推出查询关系满足。候选上界缺证据的情况与解析失败分别在V4失败表保留。

V4要求每个事实有真实字符区间、方向模板、typed变量、限定条件和本地别名证据。SUPPORTED只表示原文断言，不代表外部事实真实。无法验证的谓词、同名身份、时间与指代保持UNKNOWN/AMBIGUOUS。V4不会把引文存在或LLM自报完整直接计为完整链。
