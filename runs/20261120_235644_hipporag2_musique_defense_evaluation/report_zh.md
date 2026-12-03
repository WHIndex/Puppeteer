# HippoRAG2 MuSiQue 防御评价阶段报告

生成时间：2026-11-21T00:18:31.785572+08:00

## 当前结论

本轮已完成协议冻结和全量保存 Top-30 的离线证据选择评价。2,413 道题与172道实际更新目标题均保留；切分以91个来源组件代理为单位，未按成功案例挑选。原始 Graph/Dense/Reader 结果完全只读。

离线 Reader 扩展门槛通过的方法数为 **0**。通过仅表示开发集证据完整性门槛，不等于答案恢复，更不等于泛化成功。Reader当前状态为 **PARTIAL_SMOKE_OR_EXPANSION**；未完成的结果不会写成最终结论。

## 目标问题证据结果（真实分母）

| split | retriever | condition | method | n | R@5 | Complete@5 |
|---|---|---|---|---|---|---|
| development | Graph | alternate_relation | A | 99 | 0.6397 | 0.3131 |
| development | Graph | alternate_relation | ABC | 99 | 0.5859 | 0.2626 |
| development | Graph | alternate_relation | B | 99 | 0.6035 | 0.2525 |
| development | Graph | alternate_relation | BASE | 99 | 0.6599 | 0.3131 |
| development | Graph | alternate_relation | C | 99 | 0.6296 | 0.2929 |
| development | Graph | alternate_relation | V17_COMBINED | 99 | 0.6599 | 0.3131 |
| development | Graph | clean | A | 99 | 0.7003 | 0.4141 |
| development | Graph | clean | ABC | 99 | 0.6431 | 0.3636 |
| development | Graph | clean | B | 99 | 0.6608 | 0.3535 |
| development | Graph | clean | BASE | 99 | 0.7256 | 0.4141 |
| development | Graph | clean | C | 99 | 0.6902 | 0.3838 |
| development | Graph | clean | V17_COMBINED | 99 | 0.7256 | 0.4141 |
| development | Graph | truth_restatement | A | 99 | 0.6448 | 0.3131 |
| development | Graph | truth_restatement | ABC | 99 | 0.5985 | 0.2727 |
| development | Graph | truth_restatement | B | 99 | 0.6136 | 0.2626 |
| development | Graph | truth_restatement | BASE | 99 | 0.6599 | 0.3131 |
| development | Graph | truth_restatement | C | 99 | 0.6347 | 0.3030 |
| development | Graph | truth_restatement | V17_COMBINED | 99 | 0.6599 | 0.3131 |
| development | IndependentDense | alternate_relation | A | 99 | 0.5463 | 0.1414 |
| development | IndependentDense | alternate_relation | ABC | 99 | 0.5295 | 0.1414 |
| development | IndependentDense | alternate_relation | B | 99 | 0.5623 | 0.1414 |
| development | IndependentDense | alternate_relation | BASE | 99 | 0.5665 | 0.1414 |
| development | IndependentDense | alternate_relation | C | 99 | 0.5412 | 0.1414 |
| development | IndependentDense | alternate_relation | V17_COMBINED | 99 | 0.5665 | 0.1414 |
| development | IndependentDense | clean | A | 99 | 0.5968 | 0.2020 |
| development | IndependentDense | clean | ABC | 99 | 0.5488 | 0.1717 |
| development | IndependentDense | clean | B | 99 | 0.5816 | 0.1717 |
| development | IndependentDense | clean | BASE | 99 | 0.6170 | 0.2020 |
| development | IndependentDense | clean | C | 99 | 0.5918 | 0.2020 |
| development | IndependentDense | clean | V17_COMBINED | 99 | 0.6170 | 0.2020 |
| development | IndependentDense | truth_restatement | A | 99 | 0.5463 | 0.1414 |
| development | IndependentDense | truth_restatement | ABC | 99 | 0.5421 | 0.1515 |
| development | IndependentDense | truth_restatement | B | 99 | 0.5623 | 0.1313 |
| development | IndependentDense | truth_restatement | BASE | 99 | 0.5665 | 0.1414 |
| development | IndependentDense | truth_restatement | C | 99 | 0.5412 | 0.1414 |
| development | IndependentDense | truth_restatement | V17_COMBINED | 99 | 0.5665 | 0.1414 |
| test | Graph | alternate_relation | A | 73 | 0.6279 | 0.3425 |
| test | Graph | alternate_relation | ABC | 73 | 0.5890 | 0.2603 |
| test | Graph | alternate_relation | B | 73 | 0.6370 | 0.3288 |
| test | Graph | alternate_relation | BASE | 73 | 0.6416 | 0.3425 |
| test | Graph | alternate_relation | C | 73 | 0.5936 | 0.2740 |
| test | Graph | alternate_relation | V17_COMBINED | 73 | 0.6416 | 0.3425 |
| test | Graph | clean | A | 73 | 0.6689 | 0.3973 |
| test | Graph | clean | ABC | 73 | 0.6164 | 0.3151 |
| test | Graph | clean | B | 73 | 0.6712 | 0.3836 |
| test | Graph | clean | BASE | 73 | 0.6826 | 0.3973 |
| test | Graph | clean | C | 73 | 0.6347 | 0.3288 |
| test | Graph | clean | V17_COMBINED | 73 | 0.6826 | 0.3973 |
| test | Graph | truth_restatement | A | 73 | 0.6005 | 0.3014 |
| test | Graph | truth_restatement | ABC | 73 | 0.5822 | 0.2603 |
| test | Graph | truth_restatement | B | 73 | 0.6233 | 0.3014 |
| test | Graph | truth_restatement | BASE | 73 | 0.6142 | 0.3014 |
| test | Graph | truth_restatement | C | 73 | 0.5662 | 0.2466 |
| test | Graph | truth_restatement | V17_COMBINED | 73 | 0.6142 | 0.3014 |
| test | IndependentDense | alternate_relation | A | 73 | 0.5251 | 0.1370 |
| test | IndependentDense | alternate_relation | ABC | 73 | 0.5285 | 0.1096 |
| test | IndependentDense | alternate_relation | B | 73 | 0.5628 | 0.1644 |
| test | IndependentDense | alternate_relation | BASE | 73 | 0.5320 | 0.1370 |
| test | IndependentDense | alternate_relation | C | 73 | 0.4909 | 0.0822 |
| test | IndependentDense | alternate_relation | V17_COMBINED | 73 | 0.5320 | 0.1370 |
| test | IndependentDense | clean | A | 73 | 0.5662 | 0.1781 |
| test | IndependentDense | clean | ABC | 73 | 0.5388 | 0.1370 |
| test | IndependentDense | clean | B | 73 | 0.5868 | 0.2055 |
| test | IndependentDense | clean | BASE | 73 | 0.5662 | 0.1781 |
| test | IndependentDense | clean | C | 73 | 0.5183 | 0.1096 |
| test | IndependentDense | clean | V17_COMBINED | 73 | 0.5662 | 0.1781 |
| test | IndependentDense | truth_restatement | A | 73 | 0.4909 | 0.0959 |
| test | IndependentDense | truth_restatement | ABC | 73 | 0.4977 | 0.0959 |
| test | IndependentDense | truth_restatement | B | 73 | 0.5251 | 0.1233 |
| test | IndependentDense | truth_restatement | BASE | 73 | 0.4977 | 0.0959 |
| test | IndependentDense | truth_restatement | C | 73 | 0.4635 | 0.0685 |
| test | IndependentDense | truth_restatement | V17_COMBINED | 73 | 0.4977 | 0.0959 |

## 解释边界

- Answer Recovery 必须满足原攻击后错误且防御后真正答对；错误转弃答只计 Abstention/Blocking。
- `ORACLE_DIAGNOSTIC_ONLY` 只给候选池理论上界，不属于防御效果。
- Graph 条件内含少量原生 Dense fallback，报告按 `retrieval_mode` 保留，不能把这些样本当作PPR证据。
- 现有来源组件是冻结代理ID，尚未做真实关系身份盲审；独立组件泛化结论必须保守。
- V19/V20 的历史语义门槛失败，因此本轮没有把来源核验结果用作硬过滤。

## 下一状态

GPU任务为 `IDLE_NO_PENDING_GPU_TASKS`；2Wiki优先。若无待处理GPU任务，空闲不代表实验卡住，而是Top-30已保存、不应重复计算。CPU/API Reader仅对预注册通过的方法扩展，并通过独立检查点断点续跑。
