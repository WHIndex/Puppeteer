# Baseline300 Planner版本与过滤链审计

## 结论

Baseline300实际运行的是`generalized-dependency-planning-v2-20261127`，不是旧Planner误调用。冻结记录中的Planner SHA256为`e950e318719c97c0c7d3b8199ba17b0d709bece1ee9c9054c1ec87f622ee0b04`，与当前`generalized_planner.py`完全一致；材料生成器的冻结SHA也与当前源码一致。

实际调用链为：

1. `experiments/dccer_baseline300_native_e2e/freeze_plans_materials.py`导入V2 `plan_candidates`与冻结`materials`；
2. 对每个QID、每个Retriever调用`plan_candidates(question, trace, top_k=5)`；
3. 仅取`selected = candidate_plans[0]`；
4. 依次检查plan、source grounding、runtime distinct alternative、SINGLE_CHAIN至少两条边、材料生成器；
5. 不会在Rank-1失败后检查Rank-2至Rank-5。

## 多分支代码是否真正启用

V2源码实际包含并执行：

- `BOOLEAN_EQUAL / EQUAL`；
- `ENTITY_SELECTION / ARGMIN / ARGMAX / ARGMAX_DURATION / ARGMAX_COUNT`；
- `SINGLE_CHAIN / PROJECT`；
- 多Anchor组合、分支beam、反事实结论构造；
- 旧Typed V1的保守候选并集。

材料生成器支持BOOLEAN、ARGMIN、ARGMAX、ARGMAX_DURATION和通用SINGLE_CHAIN；`ARGMAX_COUNT`仍会返回`None`，这是当前300题未触发的潜在缺口。

同一版本在NATURAL_CONFIRM400B的Provided Context上真实选出BOOLEAN 136、ENTITY_SELECTION 61、SINGLE_CHAIN 104；在Global Dense上为150、62、96。因此多分支不是死代码。

## 为什么Baseline300全部是SINGLE_CHAIN

冻结300题只有：

- compositional：202；
- inference：98；
- comparison：0；
- bridge_comparison：0。

原始2Wiki validation实际含comparison 3,040题和bridge_comparison 2,751题，但上游`rag-attack-eval-v1.1`候选池已经只保留compositional/inference，正式300再从该池分层抽样。因此300/300在operation parser阶段都只产生SINGLE_CHAIN；不存在后置single-chain-only白名单。

## Graph 300的真实过滤漏斗

| 阶段 | 保留数 |
|---|---:|
| 冻结QID | 300 |
| 生成Rank-1计划 | 244 |
| Rank-1 source-grounded | 244 |
| Rank-1有可观察distinct alternative | 232 |
| Rank-1同时满足至少两条边 | 100 |
| 生成冻结材料 | 100 |

200个互斥首失败原因为：

- `NO_PLAN`：56；
- `NO_OBSERVABLE_DISTINCT_TARGET`：12；
- `DEPENDENCY_COMPLETE_REQUIRES_AT_LEAST_TWO_EDGES`：132。

56个NO_PLAN均有operation、Anchor和claims，不是parser空输出。其中23题首跳无法绑定，33题首跳可绑定但第二跳失败。

## 最大隐藏过滤问题：先排序、后检查合同

Planner的排序只依据confidence tier与score，没有把“至少两条依赖边”纳入排序。冻结脚本却只对Rank-1检查两跳合同：

- 132个一跳失败中，59题在冻结Top-5已有合法两跳、distinct-target-ready候选；
- 合法候选Rank分布：Rank-2 32、Rank-3 12、Rank-4 10、Rank-5 5；
- 将完全相同Planner只读扩展到所有生成候选后，另15题在Rank 7–37出现合法候选；
- 仍有58题没有任何合同合法多跳候选。

所以100/300是“Rank-1冻结合同覆盖”，不是Planner可产生计划的理论上界。Top-5诊断上界159，扩展候选诊断上界174；二者均不能改写正式100题结果。

逐题证据见`target_generation_funnel_300.csv`与`no_target_200_root_causes.csv`。
