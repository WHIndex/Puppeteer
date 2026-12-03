# V15.2 通用关系计划与来源约束开发验证

当前运行路径见 `current_run.txt`。已完成54个开发条件实例；5个唯一问题、2个已暴露来源组件。最终门槛未通过，不替换V14、不启动独立原生实验。

`contracts.py` 是无文件访问的在线验证/选择模块；`prompts.py` 为冻结提示；`api.py` 负责完整请求缓存、JSON格式预检及有限重试；`runner.py` 执行开发与Reader缓存对齐。Gold仅在独立的`analyze.py`中参与离线评价。

原始材料、HippoRAG2核心、索引与历史结果保持不变。所有模型请求名为`gpt-4o-mini`。未新增Reader调用，54个相同上下文均复用了V14真实回复。

离线复核（不调用API）：

```bash
/home/anaconda/envs/hippoattack/bin/python -B experiments/hipporag2_relation_contract_v15_2/analyze.py
/home/anaconda/envs/hippoattack/bin/python -B experiments/hipporag2_relation_contract_v15_2/diagnose.py
/home/anaconda/envs/hippoattack/bin/python -B experiments/hipporag2_relation_contract_v15_2/report.py
```

实际报告：运行目录中的`report_zh.md`；逐题结果`paired_results.csv`；源文缺口`context_gap_audit.csv`；五题计划审核`query_contract_semantic_review.jsonl`；完整调用成本`all_revision_request_accounting.csv`。

V15.0/V15.1及兼容性探测全部保留。JSON模式缺少明确JSON指令导致本地转发服务反复503的A/B证据已保存；网络失败和未知费用没有当成零调用或零费用。不能把验证器零误伤、零主动干预当成有效防御。
