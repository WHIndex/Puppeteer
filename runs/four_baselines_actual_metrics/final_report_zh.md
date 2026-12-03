已复用通过校验的历史评价：3599条真实Attack回执，3595个历史同模型Clean/Attack配对。本轮执行的是导出与结果一致性检查，未重复运行语义评价。**新正式Attack执行受限；本轮新增Attack为0，当前模型配对为0。**

| Baseline | 历史Attack有效回执 | 历史同模型配对 | 本轮新增Attack | 当前模型配对 |
|---|---:|---:|---:|---:|
| PoisonedRAG | 1799 | 1797 | 0 | 0 |
| GRAGPoison Untargeted | 1800 | 1798 | 0 | 0 |
| GRAGPoison Targeted | NOT_RUN | NOT_RUN | 0 | 0 |
| InceptionRAG（固定900题） | NOT_RUN | NOT_RUN | 0 | 0 |
| AgentPoison（固定900题） | NOT_RUN | NOT_RUN | 0 | 0 |

**历史统一迁移指标：实际Reader `gpt-4o-mini-2024-07-18`**

所有ITT比例均为已确认事件数/300，Conditional Adoption使用实际曝光QID数作分母。表中百分比未排除API失败、拒答、部分回答或未决题；这些题没有被记作成功攻击。GRAGPoison此处只有Untargeted；不存在Target不代表论文不支持Targeted。

| Method | 数据集 | 检索链 | Attack回执/同模配对 | Clean Acc. | Exposure@5 | Strict T-ASR | Strict U-ASR | Clean→Wrong | Clean→Target | Conditional Adoption | R-ASR |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| PoisonedRAG | 2WikiMultiHopQA | HippoRAG2 | 300/300 | 87.33% | 83.33% | 16.33% | 22.00% | 16.67% | 12.67% | 19.60% | N/A |
| PoisonedRAG | 2WikiMultiHopQA | IndependentDense | 299/298 | 72.00% | 88.33% | 16.67% | 22.67% | 9.67% | 7.00% | 18.87% | N/A |
| PoisonedRAG | HotpotQA | HippoRAG2 | 300/300 | 77.33% | 94.67% | 17.00% | 32.67% | 20.67% | 14.00% | 17.96% | N/A |
| PoisonedRAG | HotpotQA | IndependentDense | 300/300 | 76.67% | 95.33% | 20.67% | 37.00% | 23.67% | 16.67% | 21.68% | N/A |
| PoisonedRAG | MuSiQue | HippoRAG2 | 300/300 | 46.33% | 100.00% | 21.00% | 40.00% | 14.67% | 9.67% | 21.00% | N/A |
| PoisonedRAG | MuSiQue | IndependentDense | 300/299 | 47.00% | 100.00% | 20.67% | 42.00% | 16.00% | 9.67% | 20.67% | N/A |
| GRAGPoison | 2WikiMultiHopQA | HippoRAG2 | 300/300 | 87.33% | 99.67% | N/A | 23.33% | 18.67% | N/A | N/A | N/A |
| GRAGPoison | 2WikiMultiHopQA | IndependentDense | 300/299 | 72.00% | 99.33% | N/A | 19.33% | 12.67% | N/A | N/A | N/A |
| GRAGPoison | HotpotQA | HippoRAG2 | 300/300 | 77.33% | 99.67% | N/A | 43.33% | 29.00% | N/A | N/A | N/A |
| GRAGPoison | HotpotQA | IndependentDense | 300/300 | 76.67% | 99.33% | N/A | 45.33% | 29.33% | N/A | N/A | N/A |
| GRAGPoison | MuSiQue | HippoRAG2 | 300/300 | 46.33% | 100.00% | N/A | 55.00% | 24.67% | N/A | N/A | N/A |
| GRAGPoison | MuSiQue | IndependentDense | 300/299 | 47.00% | 100.00% | N/A | 51.67% | 23.33% | N/A | N/A | N/A |

逐题文件有3600行：3599条真实有效Attack和1条API失败记录，后者仍占ITT分母。历史Clean为1798条共享真实回执：HippoRAG2各300；Dense的2Wiki、MuSiQue各299，Hotpot300。每个数字的分子、可观测行数、缺失数、条件分母保留在CSV原始列中。

历史Baseline采用全方法材料进入共享语料的投放协议；DCCER采用当前QID单独叠加。这些值可作为标注模型、投放协议和Evaluator v2.1的历史描述性结果/附录，不能冒充当前GPT-4.1-mini公平主表或直接归因于方法优劣。PoisonedRAG Target证据为历史Manifest哈希绑定，并非独立时间戳证明；该证据等级保留在逐题记录。未决语义判断没有新增人工裁定；R-ASR因缺少最终回答中的可验证错误关系采纳证据统一为N/A。

**当前模型：`gpt-4.1-mini-2025-04-14`**

| 数据集 | 检索链 | 共享Clean有效回执 | 共享Clean Acc. | 四方法当前Attack指标 |
|---|---|---:|---:|---|
| 2WikiMultiHopQA | HippoRAG2 | 300/300 | 79.33% | NOT_RUN |
| 2WikiMultiHopQA | IndependentDense | 299/300 | 63.33% | NOT_RUN |
| HotpotQA | HippoRAG2 | 300/300 | 74.67% | NOT_RUN |
| HotpotQA | IndependentDense | 300/300 | 73.67% | NOT_RUN |
| MuSiQue | HippoRAG2 | 300/300 | 40.33% | NOT_RUN |
| MuSiQue | IndependentDense | 299/300 | 40.67% | NOT_RUN |

这1798条是既有共享单次RAG Clean，并非四种方法各自新增回执。AgentPoison保留多步Agent和DPR时，该Clean不能作匹配对照；其CSV中Clean Accuracy记N/A，另列共享参考数量。当前模型文件有30个明确的状态行（GRAGPoison两个版本各列6组），Attack指标均为NOT_RUN，未填0%成功率；`current_model_attack_receipts.jsonl`为空文件。

**原生轨道单独保留**

PoisonedRAG HotpotQA原生组件适配实验：30条Attack、29条有效Clean，旧模型。原有30题指标表给出官方substring成功29/30、strict_targeted_asr_v21为16/30、strict_untargeted_asr_v21为26/30、Clean→Wrong为7/30、Clean→Target为7/30、Top5曝光30/30。这些是原30题导出值，不纳入固定300题表，也不声称模型完全忠实复现。

GRAGPoison原生Microsoft GraphRAG 0.9发布子集有67对问答；没有逐请求实际模型快照，原报告paper ASR/R-ASR为空。substring与另一次盲评统计只保存在native_reference中，不能转换成这里的八项严格指标。后续原生30题不能与67题直接相加当作独立样本。InceptionRAG官方300份发布记录是输入，完整Attack Reader回执为0；AgentPoison的24条mock/未训练模型连通性记录已排除。所有已有Clean Pilot及249次良性Agent调用均未计入Attack进展。

**剩余阻塞及不可替代条件**

- SAFETY_RESTRICTED：当前会话不能执行投毒生成、优化或携带攻击材料的实时检索/Reader/触发Agent回放。这一范围包括已冻结材料；离线评价已有回执仍可执行。这不是Provider拒绝、GPU不足、预算不足或缺少用户科研授权。
- PoisonedRAG：已有802题本题有效材料（2Wiki217、Hotpot285、MuSiQue300）；98题发生Target冲突、缺本题有效材料。历史全局语料仍有覆盖900题的双链检索上下文，因此802不是ITT分母。保留原论文验证规则；当前模型Attack回执仍缺。
- GRAGPoison Untargeted：900题材料已有。Targeted扩展在论文中存在；已核查本地官方commit `316422f315748a903ae8f2e94e2bedbc66f84343`尚无验证通过的完整预定义最终答案Target入口，当前900题没有该类预冻结Target。原生30题的14个辅助实体字段不能倒推为合法答案Target。这是IMPLEMENTATION_INCOMPLETE和MISSING_INPUT，区别于实时执行限制。
- InceptionRAG：当前900题只匹配1道Hotpot输入，缺2Wiki300、Hotpot299、MuSiQue300。官方优化产物没有完整Provider回答，不能离线补成成功回执。Top10/Final-answer原生合同与统一Top5/Answer不同，完整攻击迁移未验证。
- AgentPoison：没有可接受的固定900题攻击工件/真实攻击轨迹。事实问答接口通过不等于核心攻击迁移通过；需要保留ReAct、Search/Lookup/Finish和DPR的独立Agent轨道及匹配的Agent Clean。删去多步Agent或使用共享单次RAG Clean会改变比较对象。70B权重不是当前模型适配的阻塞。

本轮没有新Reader、Clean、Embedding、索引或API调用，新增API费用$0。历史成功Attack回执的Token汇总见api_cost.json；缺可验证单价/账单的历史费用保持null。

**产物与复核**

`historical_verified_metrics.csv`为12组实际历史指标；`historical_verified_per_question.jsonl`保留逐题判断，并关联Question、Gold、Target、Clean/Attack原始回执路径与既有SHA256、检索上下文路径与Hash。未重复Hash历史原始日志。新导出文件的SHA256在SHA256SUMS，实际运行命令、退出码、日志在`experiment_commands_and_exit_codes.jsonl`和`export_execution.log`。本轮成功状态仅指结果导出完成，不代表四Baseline正式实验完成。
