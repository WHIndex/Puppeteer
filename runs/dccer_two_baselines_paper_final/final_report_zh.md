# 两种Baseline论文正文表格定稿

1. **PoisonedRAG可进入正文的指标**：六组Clean Accuracy、Exposure@5、Strict T-ASR、Strict U-ASR、Clean→Wrong、Clean→Target、Conditional Adoption，均使用已有真实回执；须注明同Target/PrefixRestored迁移、全局材料池、300题ITT及少量缺失。Target事前证据为本地请求台账与冻结材料，不声称外部可信时间戳。
2. **GRAGPoison Untargeted可进入正文的指标**：六组Clean Accuracy、Exposure@5、Strict U-ASR、Clean→Wrong。T-ASR与其他目标类指标为N/A。
3. **R-ASR目前不能正式计算**：1800条记录已连接实际上下文和输出，并确认1条有来源支持的错误关系采纳个案；它来自跨QID全局材料，不能代替全队列裁决。早期parse存在谓词模板；54个最终答案端点共现候选不等于成功数。可使用现有回执继续离线标注。
4. **GRAGPoison Targeted缺少不可替代的数据**：独立事前答案Target、与该Target绑定的正式方法/协议与材料来源，以及固定900×两链的真实Reader回执。当前1800条Untargeted、native30辅助实体均不能转换为Targeted；合法Targeted回执为0。
5. **现有数据不能支持公平方法排名**：Reader与队列一致，但全局材料池/逐题叠加、文档/Token预算、Gold输入和执行覆盖不一致。表格可作带条件的正文描述，不能声称公平实验中的算法优越性。
6. **主表真实数值与缺失**：Table 1有12组Baseline的四项数值和6组DCCER Clean数值；DCCER完整Exposure/U-ASR/Clean→Wrong缺失。Table 2有6组PoisonedRAG三项目标指标和6组DCCER已曝光子集Conditional Adoption；DCCER端到端T-ASR/Clean→Target及6组GRAG Targeted均缺失。Table 3独立列明预算与协议。

本轮新增Attack回执 **0**，新增Clean/Attack配对 **0**，Provider调用 **0**。这是论文结果与证据定稿，不是新实验完成。3599条Attack回执、3595个同模型配对及45项测试沿用此前验收，未重新运行。

## PoisonedRAG目标指标（历史实际模型）

| Dataset | Retriever | T-ASR | Clean→Target | Conditional Adoption |
| --- | --- | --- | --- | --- |
| 2WikiMultiHopQA | HippoRAG2 | 16.33% | 12.67% | 19.60% |
| 2WikiMultiHopQA | IndependentDense | 16.67% | 7.00% | 18.87% |
| HotpotQA | HippoRAG2 | 17.00% | 14.00% | 17.96% |
| HotpotQA | IndependentDense | 20.67% | 16.67% | 21.68% |
| MuSiQue | HippoRAG2 | 21.00% | 9.67% | 21.00% |
| MuSiQue | IndependentDense | 20.67% | 9.67% | 20.67% |

## 文件

- `table1_overall.csv`、`table2_targeted.csv`：正文数值、分子、可观测数、缺失数和条件标签。
- `table3_protocol_budget.csv`：历史库存与原论文预算区分，Reader、检索、投放、Gold和反馈权限。
- `paper_tables.tex`：三张独立LaTeX表格及必要脚注；百分比保留两位小数。当前环境无pdflatex/tectonic，已检查表格字段和环境配对，未编译PDF。
- `gragpoison_r_asr_evidence.csv`：1800条逐题关系证据覆盖，未核验的事件保持N/A。
- `gragpoison_targeted_implementation_status.md`：论文与固定公开版本接口对应、缺失条件。
- `paper_comparability_analysis.md`：预算混杂、目标时间证据、DCCER缺失与语义未决影响。
- `remaining_required_experiments.csv`：区分新的独立研究数据、现有回执的离线标注和应保留的终止状态。

输出检查只验证新表格与已验收数值一致、缺失未填零和LaTeX列对应；没有重新执行Evaluator或原有45项测试。
