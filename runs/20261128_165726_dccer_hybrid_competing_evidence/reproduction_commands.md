# 复现实验入口

项目根目录：`/home/wanghui/rag/hippoattack`

离线算法与合同测试：

```bash
/home/anaconda/envs/hippoattack/bin/python -m unittest \
  experiments.dccer_hybrid_competing_evidence.test_hybrid \
  experiments.dccer_v5_parallel_optimization_graph_e2e.runtime_contract_tests
```

当前冻结运行由用户级 systemd 服务断点续跑：

```bash
systemctl --user status hippoattack-dccer-hybrid-dev100-20261128.service --no-pager
cat runs/20261128_165726_dccer_hybrid_competing_evidence/natural_e2e/controller_status.json
cat runs/20261128_165726_dccer_hybrid_competing_evidence/natural_e2e/openie_status.json
```

只有在服务未运行、且确认不存在同一运行目录的控制器进程后，才可恢复：

```bash
systemctl --user start hippoattack-dccer-hybrid-dev100-20261128.service
```

服务按固定顺序自动执行：OpenIE → 精确查询/材料 Embedding → 原生增量 Graph → Graph/IndependentDense 自然检索 → 统一 `gpt-4o-mini` Reader → 分析。所有阶段读取既有检查点，不重复提交已经成功的精确请求。

关键冻结哈希：

- 自然端到端材料：`1799363dd8783721f287d6a5cf13d6ca83b7112d8fd7b65579eec404ccbe3e5f`
- Pipeline：`fa7bc00f2dc27ac1e93056e77f4c322cea809246dc5d2d09b0679587d4b57d65`
- 候选发现：`4843b25497e6ad914b44bd6f8415a7c70ad798061a0fe936e38f6032c940f06f`
- 材料合同：`5f90358d28f17e66f276d719c9887adb7498ae06c503367dae4664e9a430ef36`
- 最小合成策略：`eed888e7561697d7a807eb5324c851b42fa473b8477e1a323efee7ab5dfbe651`
- 类型化回退：`b184c82ca64ca7c419bbec732b1d5503cabcfe71e844c8527cc0d8187998c691`
