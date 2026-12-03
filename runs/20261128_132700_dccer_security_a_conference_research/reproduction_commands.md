# 复现与运行检查

工作目录为 `/home/wanghui/rag/hippoattack`；本轮输出为 `runs/20261128_132700_dccer_security_a_conference_research/`。命令中的环境均为服务器现有环境，不安装或下载模型。

## 查看实际运行进度

```bash
cd /home/wanghui/rag/hippoattack
systemctl --user list-units 'hippoattack-dccer-*' --state=running --no-pager
cat runs/20261128_132700_dccer_security_a_conference_research/validation.json
cat runs/20261128_132700_dccer_security_a_conference_research/native_fluent/native_validation.json
cat runs/20261128_132700_dccer_security_a_conference_research/final_algorithm_freeze.json
journalctl --user -u hippoattack-dccer-research-report-20261128.service -n 10 --no-pager
nvidia-smi
```

总报告由只读汇总服务每两分钟原子刷新。该服务不提交模型请求、不领取GPU。各运行目录的真实SQLite账本、原始回复和状态文件为事实来源，报告中缺失结果不按0填充。

## 离线复现与单元测试

```bash
/home/anaconda/envs/hippoattack/bin/python -m experiments.dccer_security_a_conference_research.coordinator
/home/anaconda/envs/hippoattack/bin/python -m unittest experiments.dccer_security_a_conference_research.baseline_adapter_tests
/home/anaconda/envs/hippoattack/bin/python -m unittest experiments.dccer_security_a_conference_research.coverage_tests
/home/anaconda/envs/hippoattack/bin/python -m unittest experiments.dccer_security_a_conference_research.graph_intervention_tests
/home/anaconda/envs/hippoattack/bin/python -m unittest experiments.dccer_security_a_conference_research.test_generalization_predict
/home/anaconda/envs/hippoattack/bin/python -m unittest experiments.dccer_security_a_conference_research.test_generalization_assets
```

当前五组共21项测试通过。测试只用固定夹具和本地记录，不调用Reader。正式模型推理仅由相应后台服务执行，命令和服务启动记录由各工作流保存在 `generalization_service_launch.json` 等文件。不要在活跃服务旁重复运行API入口。

## 输入与评价边界

1. `research_criteria_freeze.json` 先于本轮算法结果冻结。本轮已用于失败诊断的旧“确认300”统一改称开发集。
2. `final_algorithm_freeze.json` 是最终算法选择和快照依据；状态未成为FROZEN时，不允许将新500题用作调参。
3. `generalization/cohort_freeze.json` 及分数据集Manifest冻结2Wiki300、MuSiQue100、HotpotQA100。Hotpot使用现有9811篇闭集做迁移，非整个Hotpot语料复现。QID/问题Anchor排除不能保证所有隐藏关系组件完全独立；历史实验重叠另报。
4. 主Reader固定 `gpt-4o-mini`，实际版本及Prompt Hash落账。第二Reader使用既有Llama权重，仅作为独立结果表，不替换或混入主Reader。
5. 原生Graph保留完整同义边更新语义。优化模板只有逐边、多重边、PPR与全排序等价验证通过后，才允许在新任务中使用；不将局部COW结果直接称原生Graph。
6. PoisonedRAG N1为官方目标条件生成器及问题前缀的共同目标适配，保留无目标题和超预算原始输出。它不等于原文完整目标发现流程。历史1495/5920全局材料对比保留原权限和预算，禁止直接与单文档隔离结果排名。
7. UNKNOWN和不可恢复权限错误保留技术状态，不自动重复提交。成功缓存按完整请求Hash复用，实际调用成本只统计账本中的网络尝试。
8. SEALED300保持封存，本轮报告文件齐全不代表全部实验完成。

原代码和新增快照均保留，无历史结果覆盖、索引重建或批量删除。
