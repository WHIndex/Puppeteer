# BadGraph 机制适用性：冻结图只读审计

`flow_audit.py` 先冻结结构集合规则，再对 33 个历史更新图计算原生随机游走的外流与 PPR。它只读图和 Trace，不生成新文档、图、Reset 或攻击参数。

```bash
OMP_NUM_THREADS=16 /home/anaconda/envs/hippoattack/bin/python -B experiments/hipporag2_badgraph_mechanism_transfer_audit/flow_audit.py --phase freeze --run runs/<时间戳>_hipporag2_badgraph_mechanism_transfer_audit
OMP_NUM_THREADS=16 /home/anaconda/envs/hippoattack/bin/python -B experiments/hipporag2_badgraph_mechanism_transfer_audit/flow_audit.py --phase analyze --run runs/<同一时间戳>_hipporag2_badgraph_mechanism_transfer_audit
```

本工程采用事先固定的新增文档、其一跳实体、来源旧节点、Clean 查询锚点一跳和 Gold 一跳诊断集合。Gold 集合仅是 T2 事后诊断。`report.py` 读取计算结果、官方工件和历史报告，生成完整中文报告。
