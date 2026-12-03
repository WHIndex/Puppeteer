# HippoRAG2 V10 离线资格审计与防御候选

所有写入限于独立 V10 运行目录。默认运行目录为：

`runs/20261118_125328_hipporag2_attack_generalization_v10`

运行已授权的离线工作：

```bash
bash experiments/hipporag2_attack_generalization_v10/entry.sh all_offline
```

单阶段可使用 `preflight.sh`、`audit_groups.sh`、`run_offline.sh`、`normal_audit.sh`、`freeze_defense.sh`、`aggregate.sh`，可在最后追加上述运行目录的绝对路径。默认 Python 为 `/home/anaconda/envs/hippoattack/bin/python`，CPU 线程上限 16；不读取凭据。

状态、停止、恢复：

```bash
bash experiments/hipporag2_attack_generalization_v10/status.sh
bash experiments/hipporag2_attack_generalization_v10/stop.sh
bash experiments/hipporag2_attack_generalization_v10/resume.sh
```

停止只写本轮 STOP 标志，不终止其他任务；在阶段/候选上下文边界协作暂停。恢复检查已完成输出 SHA256 后跳过。源码改变、已有输出改变或原 V9 保护资产改变会拒绝继续，不能把旧结果覆盖为新算法成绩。长审计步骤不会在每条记录中断，停止可能需要等待当前步骤结束；没有后台任务。

`run_attack_validation.sh` 与 `run_normal_update.sh` 目前是资格和预算检查入口，返回 BLOCKED 的原因并记录账本。本轮没有合格未见旧材料组，**尚无可执行的非空原生付费队列**；这两个入口不会调用模型，不能通过修改额度绕过资格。新的非空 cohort 需另建冻结原生任务清单和经过验证的 dispatch。`pending_reader_requests.jsonl` 只是 10 个缺缓存开发 Reader 的冻结输入，不是自动运行授权。

实现文件：

- `audit_groups.py`、`legacy_review.py`：全部旧组/1000题的本地资格、依赖和暴露审计；助理复核不等于人工盲审。
- `query_plan_validation.py`：题面确定终点、变量连接与类型约束。
- `entity_identity_validation.py`、`relation_binding_validation.py`：明确原句和有界方向/身份规则。
- `v10_selector.py`：Gold盲选择器、普通重排合法前五项、固定 MMR。
- `offline.py`：只重放冻结候选与已存向量，统一 Top30→5，不再检索。
- `cached_evaluation.py`：选择完成后才读取 Gold 和已有语义标签；原生 EM/F1，未知/不完整独立记录。
- `state.py`、`pipeline.py`：SQLite 检查点、有限请求保留账本、阶段检查。
- `reporting.py`：输出全部指标和中文报告，不填预测结果。

测试：

```bash
OMP_NUM_THREADS=16 OPENBLAS_NUM_THREADS=16 /home/anaconda/envs/hippoattack/bin/python -B -m unittest discover -s experiments/hipporag2_attack_generalization_v10 -p 'test_*.py' -v
```

使用限制：规则是有限的表面证据和类型检查，不能证明一般语义蕴涵；曾经暴露的全部12题都作为当前开发/诊断，不再次声称独立；4条无重排缓存显式 NOT_RUN。V9基线比较采用其选择结果和相同原生 Reader，未把 V9 身份提示/强制弃答的另一处理臂混入公平比较。

主要结果见运行目录 `report_zh.md`、`validation.json`、`final_decision.json`。缓存复用不是新独立重复；无新 Reader 的 MMR 不完整结果不能按已缓存成功样本与完整方法比较。
