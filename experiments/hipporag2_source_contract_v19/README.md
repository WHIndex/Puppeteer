# V19 来源约束核验

本阶段已完成：33项程序测试通过，两组受控校准通过，但自然来源审核发现模态丢失，**不应作为证据硬过滤器部署**。历史454条候选断言仅23条获匹配凭据；这些不是全部真实事实的召回率。最终状态看运行目录的`final_status.json`，原首版`state.json`保留失败历史。

与历史HippoRAG核心、索引和实验材料隔离。源文本先分成保留原始偏移的编号句子；模型只提议事件，程序核对主体、客体、局部关系、方向与类型。来源陈述通过约束不等于世界事实为真。

`contracts.py`与首版结果冻结保留。`contracts_v19_1.py`是独立修订，实现辅助词规范化、源句语态推导及额外时间/方向保护。模型请求Prompt不变。

- 单测：`bash experiments/hipporag2_source_contract_v19/run.sh test`
- 冻结首版：`bash experiments/hipporag2_source_contract_v19/run.sh execute`
- 冻结修订验证：`bash experiments/hipporag2_source_contract_v19/run.sh verify-revision`
- 结果汇总：`bash experiments/hipporag2_source_contract_v19/run.sh analyze`
- 已完成的23条获认可断言复核记录重建（离线）：`/home/anaconda/envs/hippoattack/bin/python -B experiments/hipporag2_source_contract_v19/review_certified.py`

逐条复核是助手对原文的审核，不是人工盲审；不修改已冻结的推断代码。新发现的“it is possible that”错误保留在`revision_v19_1/modality_failure_case.json`。报告见`reports/20261119_v19_source_contract_zh.md`。

当前目录见current_run.txt。请求/回复Hash与原始回复存于各阶段api.sqlite；日志使用年月日时分秒前缀。精确缓存可以复用；未知服务端执行状态不会自动重试。每条请求显式429/5xx最多重试一次，固定4并发。

脚本不运行Reader，不创建原生索引，不重新编码语料，不访问独立heldout评价。校准标签只供离线评价，不进入模型请求。编译器未覆盖的事实仍保留为未证实，不修改Corpus或历史索引。
