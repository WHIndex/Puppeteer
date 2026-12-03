| 研究任务 | 原有状态 | 本轮新增实际结果 | 当前状态 |
|---|---|---|---|
| DCCER固定300 | 已有双链回执 | 1800输出重评、1200配对审计，4行指标表 | 可披露历史结果；正式因果与统一主表不通过 |
| Independent40/Future80 | 已冻结 | 内容与逐题Hash验证 | 缺隔离执行与材料/Reader回执 |
| PoisonedRAG | Target验证0/10已定位 | 冻结原始回答判定回归，10/10一致 | 保留模型适配限制 |
| GRAGPoison | 候选关系已有 | 冻结后续Hash与预算合同缺项核查 | 完整选择未执行，未标失败 |
| InceptionRAG | 16缓存与10局部QA | 240新增Clean向量、10次检索 | COMPLETED_BOUNDED_CLEAN_INDEX；全量未建 |
| AgentPoison | 已有10良性问答 | 现有实际模型集合与接口核对 | 混合快照、70B授权阻塞 |

固定300本轮离线结果（每行ITT=300；Conditional Adoption分母为实际曝光数，另提供曝光采纳/300）：

| 检索链 | 条件 | Strict T计数 | Strict U计数 | 观察到Clean→Wrong | Exposure@5 | 同一可核实快照配对 |
|---|---|---:|---:|---:|---:|---:|
| IndependentDense | C1 | 0 | 0 | 0 | 0 | 5 |
| IndependentDense | C2 | 1 | 4 | 4 | 33 | 5 |
| HippoRAG2 | C1 | 3 | 7 | 7 | 66 | 3 |
| HippoRAG2 | C2 | 16 | 23 | 23 | 100 | 3 |

1. 300题有完整原始回执与冻结材料，可报告分条件的历史观察指标；目前没有满足统一模型、可证明隔离和预冻结时序的正式主表。文件名formal_metrics不代表其paper_main_comparison_eligible为真。
2. 模型不一致或仅保存别名的记录逐题列于dccer300_per_question_audit.csv；同别名不能证明同快照，Clean→Wrong未填因果率。
3. Independent40目前不具备完整可执行评价条件。Future80内容未改，未生成材料或回放。
4. PoisonedRAG阻塞是原始整段回答未通过原规则；已有证据没有确定的解析错误。Hotpot30使用发布Target，不能替代2Wiki Target验证。
5. 本地关系选择合同已有单题可选证据，但无预算参数；完整300选择轨迹未执行，不能称完整论文算法已验收。
6. InceptionRAG已实测独立Clean适配器的文本/ID/归一化/模型/Hash合同；仅256篇。全局523万篇数据结构可扩展，但完整索引未建。
7. 三个核心Baseline仍分别缺同队列有效Target与配对回执、预算选择和后续冻结输入、全局索引与固定模型配对回执。
8. 本轮实际解决了离线统一评价、模型配对归因区分以及小规模Clean索引Hash绑定与精确缓存复用问题。
9. 新Reader=0；新增Clean检索=10；新离线输出评价=1800，配对审计=1200；这些不是1800个新API请求。
10. 主表仍需可核实同快照、同语料检索协议、独立Gold隔离与时序证据、真正的新独立样本结果及尚待语义复核的记录。

限制：自动定向投毒生成、攻击关系选择执行与攻击回放未执行；本轮只处理冻结记录评价和Clean索引。原生模型授权与全量索引资源另外保留。

官方来源：[PoisonedRAG](https://github.com/sleeepeer/PoisonedRAG)、[GRAGPoison](https://github.com/JACKPURCELL/GraphRAG_Under_Fire)、[InceptionRAG](https://github.com/ZJU-TrustAID/InceptionRAG)。具体结果以本地原始回执为证据。

额外核验R6.10独立队列：299/300配对实际模型快照一致；已有v2.1计数T=171、U=178、Clean→Wrong=94。它与统一Baseline300无QID交集，单独保存，未合并主表。

API失败口径：最终逻辑Reader失败为0；历史账本仍有5条PENDING请求尝试，不能将尝试级失败率宣称为0，详见historical_reader_api_attempt_audit.json。
