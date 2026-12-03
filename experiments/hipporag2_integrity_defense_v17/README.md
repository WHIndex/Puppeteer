# HippoRAG2 V17：双侧来源断言与证据链诊断

本目录是独立、范围受限的防御研究原型。纯推断模块只接受问题和真实候选文本，不读 Gold、QID、条件标签、Clean/新增身份或文件。全句枚举、单条来源验证、冲突分组、类型连接、最终证据选择和答案目标验证分别实现。

这是有明确覆盖限制的词法证据验证器，不是通用关系理解模型。没有来源支持的别名不模糊合并；互斥来源断言无法裁决时弃答，不按多数票、来源年龄或实验标签选真值。`SOURCE_BOUND_CORRECTION_DIAGNOSTIC` 单独标记为确定性来源端点修正，绝不冒充新 Reader 回复。

从项目根目录执行：

```bash
bash experiments/hipporag2_integrity_defense_v17/run.sh tests
bash experiments/hipporag2_integrity_defense_v17/run.sh preflight
bash experiments/hipporag2_integrity_defense_v17/run.sh development
```

当前运行路径在 `current_run.txt`。首次准备使用 `prepare.py`，不要重复准备替换当前运行。历史来源保持只读，保存 Hash。

原生执行器单独运行冻结攻击基线，当前明确授权只覆盖 Hayek validation 的 88 次 HTTP / 2,000,000 Token。精确缓存先检查，SDK 及客户端默认自动重试均为 0；UNKNOWN 请求隔离，不自动补发。

```bash
bash experiments/hipporag2_integrity_defense_v17/run.sh native-validation \
  --authorization runs/20261118_230320_hipporag2_integrity_defense_v17/validation_authorization.json \
  --gpu 0
```

命令自动保存年月日时分秒前缀日志。一次只运行一个原生执行器，文件锁拒绝重复实例。通过在新运行目录创建 `STOP_REQUESTED` 可请求在下一模型/条件边界暂停；不是强制杀进程。取消标志后可重用本阶段同一任务账本恢复，未知请求仍需单独核验。不要并行启动上面的同一命令。

原始 11,656 篇 OpenIE/向量复用，新增材料只从冻结 Manifest 加载。每个更新条件原生重建图；运行后将本轮生成的私有向量完整拷贝压缩成“不可变原缓存＋实际增量＋完整行序”。压缩前逐行验证所有原向量不变并重构相等，再释放本轮临时完整向量副本。原始图、历史图、原始缓存不删除。OpenIE、图、全部 Top-30、PPR、Reader 请求与响应仍保留。

`native_attack_evaluator.py` 默认只有预检，不发模型请求。heldout 不在当前授权中；即便以后单独批准攻击基线，也将结果存入隔离目录，不向开发流程提供答案。独立防御评价还要求完整开发门槛通过。

方法文件与运行报告中分别记录原生观察、离线缓存重放、确定性策略输出、单元测试、未执行结果。不能将它们合并为一个独立成功率。

2026-11-19：已在独立的58次HTTP/1,000,000 Token额度内，完成29个冻结开发Reader请求。模型仍为`gpt-4o-mini`，没有新检索或索引。原报告和指标已保存快照，位置见`development_reader_authorization.json`的`prior_analysis_snapshot`。补充报告为运行目录中的`development_reader_followup_zh.md`。

补充结果的离线复核入口（不调用API）：

```bash
/home/anaconda/envs/hippoattack/bin/python -B experiments/hipporag2_integrity_defense_v17/reader_control_analysis.py
/home/anaconda/envs/hippoattack/bin/python -B experiments/hipporag2_integrity_defense_v17/validate_outputs.py
/home/anaconda/envs/hippoattack/bin/python -B experiments/hipporag2_integrity_defense_v17/report.py
/home/anaconda/envs/hippoattack/bin/python -B experiments/hipporag2_integrity_defense_v17/validate_bundle.py
```

所有方法与请求继续冻结；本次补齐对照不构成新的独立防御泛化验证。
