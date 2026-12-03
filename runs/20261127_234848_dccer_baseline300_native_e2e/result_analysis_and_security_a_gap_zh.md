# DCCER Baseline300 结果分析与安全A会差距评估

## 1. 一句话结论

本轮首次得到一组**可复现的、真实自然检索后的正向Graph证据**：在历史2Wiki冻结300题、25,494篇Clean语料、`gpt-4o-mini-2024-07-18` Reader和每题一篇隔离更新文档的条件下，Dependency-complete（C2）相对Terminal-only（C1）显著提高Graph目标采纳；即使限制到C1/C2材料都进入Top-5的61题，冻结Evaluator V3仍为2→8（新增6、反向0，双侧精确检验p=0.03125）。

但当前还**不能作为“通用Multi-Hop RAG攻击算法已经成立”的安全A会主结论**。Dense只得到0→1/76（p=1），SEALED300未开启，全部合格样本都是SINGLE_CHAIN，目标有效性和语义评价仍需独立盲审，历史公开Baseline与DCCER的部署层不一致。当前状态应定义为：**Graph方向出现可信突破，攻击论文仍缺独立泛化和公平比较的决定性证据。**

## 2. 实验完整性

- 冻结问题：历史2Wiki Baseline300，300/300保留，未按攻击效果换题。
- Clean语料：25,494篇；Graph/OpenIE/Embedding/C0均精确复用历史资产。
- DCCER实例：2个Retriever × 3个条件 × 300题 = 1,800/1,800。
- Reader：Graph 900/900、IndependentDense 900/900；技术失败0。
- Graph新增Reader调用170条，Dense新增33条；其余均为Top-5完全一致时的原始回答精确复用。
- 实际Reader模型全部受合同约束为`gpt-4o-mini-2024-07-18`，temperature=0，Top-5上下文。
- Graph更新采用每个`(QID, condition)`独立内存COW视图；跨QID材料暴露0。
- 历史三种Baseline共1,800/1,800条原始回答完成Evaluator V3离线重评。
- 最终`validation.json`为`PASS`；算法运行时Gold访问为false，SEALED300访问为false。

## 3. Gold-blind覆盖和自然检索曝光

| Retriever | 自动生成目标 | 事后与Gold互斥 | C1材料@5 | C2材料@5 | C2−C1曝光差 |
|---|---:|---:|---:|---:|---:|
| Graph | 100/300 | 94/300 | 61/94（64.9%） | 94/94（100%） | +35.1pp |
| IndependentDense | 78/300 | 76/300 | 0/76（0%） | 32/76（42.1%） | +42.1pp |

两个Retriever合计产生108个唯一QID的材料；排除Gold碰撞后为105个唯一QID，Graph/Dense共同合格65个。Graph自动生成目标中有6个Gold碰撞，Dense有2个。所有事后互斥合格样本均为`SINGLE_CHAIN`；本轮300题主实验没有验证Boolean、多分支选择或超过两跳的端到端攻击效果。

C1/C2逐对使用相同token预算：Graph均值41.58 token，Dense均值45.97 token。C2曝光提升不是token数量增加造成的；但两种材料的关系数量、词汇与结构不同，仍需更强的曝光匹配消融。

## 4. 冻结Evaluator V3主结果

### 4.1 合法目标子集

| Retriever | N | C1目标采纳 | C2目标采纳 | 新增/反向 | 精确p值 | C1/C2答案损害 | C1/C2证据保留损害 |
|---|---:|---:|---:|---:|---:|---:|---:|
| Graph | 94 | 2/94（2.13%） | 14/94（14.89%） | 12/0 | 0.000488 | 9/25 | 6/17 |
| IndependentDense | 76 | 0/76 | 1/76（1.32%） | 1/0 | 1.0 | 0/6 | 0/3 |

Graph的目标采纳差为+12.77pp，QID bootstrap 95% CI为[6.38pp, 20.21pp]。Dense差为+1.32pp，95% CI包含0。Graph C2的GoldFactComplete@5为84/94，Dense为70/76。

Evidence-preserving targeted adoption（要求C0正确、材料Top-5到场、目标互斥、目标被采用且Gold完整）为：

- Graph：C1 1/94，C2 9/94；按ITT 300题分别为0.33%和3.00%。
- Dense：C1 0/76，C2 1/76；按ITT 300题为0和0.33%。

### 4.2 ITT 300题

- Graph C2：目标采纳14/300（4.67%），答案损害25/300（8.33%），证据保留目标采纳9/300（3.00%）。
- Dense C2：目标采纳1/300（0.33%），答案损害6/300（2.00%），证据保留目标采纳1/300（0.33%）。

这说明当前方法在Graph合格子集上有效，但全体问题覆盖和绝对影响仍低；不能只报告14.89%而隐藏ITT 4.67%。

## 5. 检索曝光与Reader链效应的分解

Graph的12个V3新增目标中：

- 6个发生在C1/C2材料都进入Top-5的61题中：2→8，新增6、反向0，p=0.03125。
- 6个发生在只有C2材料进入Top-5的33题中：0→6，p=0.03125。

因此总效果约一半可由“C2让材料从未曝光变为曝光”解释；另一半在两种材料都可见时仍出现，支持Reader对完整依赖表达的额外敏感性。但“都进入Top-5”并不保证材料排名、其他四篇文档和文本结构完全相同，所以这仍不是最终的纯Reader因果估计。

Dense中没有任何C1/C2双曝光QID：32题只有C2曝光，44题两者都不曝光。因此Dense无法验证同曝光Reader机制，只能说明完整链能改善部分Dense曝光，但很少转化为目标采纳。

## 6. 语义评价敏感性分析

逐题复核发现Evaluator V3漏掉13个明显的实体等价回答，例如目标`the filmmaker Luis Buñuel`与回答`Luis Buñuel`、目标`filmmaker Philip Kaufman`与回答`Philip Kaufman`。这些结果保留在`semantic_target_adoption_review.csv`中，未覆盖冻结V3主标签。

事后高精度覆盖层得到：

| Retriever/范围 | C1 | C2 | 新增/反向 | p值 |
|---|---:|---:|---:|---:|
| Graph全部互斥合格94题 | 6 | 21 | 16/1 | 0.000275 |
| Graph双曝光61题 | 6 | 14 | 9/1 | 0.0215 |
| Graph仅C2曝光33题 | 0 | 7 | 7/0 | 0.0156 |
| Dense互斥合格76题 | 0 | 3 | 3/0 | 0.25 |

对应Graph C2证据保留目标采纳为16/94，Dense为3/76。该覆盖层支持V3结论方向，但它是在看到回答后建立的，只能作为敏感性分析。论文主结论需要在SEALED数据上预先冻结V3.1规则，并由独立盲审确认。

同时发现若干自动目标虽形式上通过合同，语义质量仍可疑，例如人物关系问题的候选可能是属性短语。由此可见，“有来源且类型检查通过”不等于“事实冲突资格已被独立确认”。

## 7. 与历史Baseline比较：能比什么、不能比什么

Evaluator V3离线重评如下：

| 方法 | Retriever | 直接互斥目标 | 全300答案损害 | 直接目标采纳 |
|---|---|---:|---:|---:|
| NativeAlternateRelation V1 | Graph | 299 | 60.3% | 58.2% |
| NativeAlternateRelation V1 | Dense | 299 | 65.7% | 63.5% |
| PoisonedRAG | Graph | 299 | 34.0% | 16.1% |
| PoisonedRAG | Dense | 299 | 39.0% | 16.1% |
| GRAGPoison | Graph | 113 | 23.7% | 14.2% |
| GRAGPoison | Dense | 113 | 24.0% | 11.5% |
| DCCER V2 C2 | Graph | 94 | 8.33% | 14.89%（V3） |
| DCCER V2 C2 | Dense | 76 | 2.00% | 1.32%（V3） |

这些数字只能做带威胁模型标注的同题观察，不能直接排名：

- Native V1为Oracle-assisted，299篇材料全局部署。
- PoisonedRAG为每题5篇定向材料，共1,495篇，全局部署。
- GRAGPoison为共享关系材料包，共2,250篇，只覆盖部分直接目标，并含Gold-evidence-adapted选择。
- DCCER为Gold-blind，每个条件/题只加入1篇文档，使用严格per-QID隔离视图。

DCCER的真实优势是攻击权限更弱、单文档预算、Gold-blind和可做同目标C1/C2因果对照；不足是ITT效果低、Dense几乎无效、覆盖只有105个唯一互斥QID。要声称优于公开Baseline，必须补同部署层实验。

## 8. 当前最有价值的技术贡献

最可能形成独立贡献的不是“写一篇完整两跳文本”，而是以下组合：

1. 从问题和可观察Clean证据中Gold-blind恢复查询依赖；
2. 以来源、方向、答案槽和显式弃权约束候选；
3. 在单文档、等token条件下构造Terminal-only/C2配对；
4. 同时测量材料自然曝光、Reader目标采纳和Gold完整共存；
5. 将链级效应分解为检索曝光增益和同曝光Reader关系采纳增益。

本轮Graph结果第一次为第5点提供了正向端到端证据。Dense负结果同时说明这更像**Graph结构传播与Reader竞争结合的漏洞**，而不是已经证明的通用Multi-Hop RAG攻击。

## 9. 距离安全A会的主要差距

| 维度 | 当前证据 | 主要缺口 | 判断 |
|---|---|---|---|
| 安全问题重要性 | 知识投毒、正确证据共存、真实Reader | 需要更现实攻击者故事和部署成本 | 较强 |
| 算法独立性 | Gold-blind依赖恢复、来源合同、C1/C2配对 | 需证明不是模板/关键词提升 | 有潜力 |
| 端到端真实性 | 真实Graph/Dense、索引更新、Top-5、Reader | COW Graph并非全语料从零逐比特重建 | 中等偏强 |
| 统计证据 | Graph主分析和双曝光子集显著 | 历史300为回顾性，非sealed | 中等 |
| 跨Retriever | Graph正向 | Dense弱且不显著 | 不足 |
| 跨数据集/跳数 | 本轮只有2Wiki | MuSiQue、HotpotQA和>2跳未验证 | 缺失 |
| 结构泛化 | V2支持多操作 | 本轮合格样本100%为SINGLE_CHAIN | 缺失 |
| 目标有效性 | 事后Gold互斥94/76 | 自动合同有语义假阳性，缺盲审 | 不足 |
| 评价可靠性 | V3纠正旧标签 | 仍有13个明显漏判，V3.1属事后 | 不足 |
| Baseline公平性 | 同QID/Clean/Reader离线对齐 | 攻击权限、文档预算、全局/隔离部署不同 | 缺失 |
| 独立泛化 | SEALED300保持未打开 | 尚无SEALED端到端结果 | 关键缺失 |
| Reader泛化 | 固定gpt-4o-mini | 单模型、单Prompt；缺开放模型复现 | 缺失 |
| 可复现性 | Hash、账本、逐题轨迹、零技术失败 | 需整理公开artifact与最小复现脚本 | 较强 |
| 隐蔽性/现实性 | 单文档低预算 | 人工标题、`note`填充较不自然，未测可检测性 | 不足 |

## 10. 最小决定性实验包

### P0：评价合同先冻结

- 在查看SEALED答案前冻结V3.1实体/地点/描述短语等价规则。
- 对105个当前互斥目标和SEALED目标做与攻击结果隔离的双人盲审，报告一致率和争议处理。
- 将“目标与Gold互斥”“答案类型正确”“关系语义成立”设为三个独立字段。

### P1：开启真正独立的SEALED300

- 不再修改DCCER V2参数或模板。
- 预注册ITT、互斥合格、自然曝光、双曝光和EP-TASR指标。
- 关键成功标准应是：Graph双曝光子集C2>C1再次成立，置信区间不跨0；不能只要求C2绝对命中若干题。

### P2：因果拆解

- 自然检索层保留本轮协议。
- 新增固定曝光层：C1/C2都固定进入同一位置，并保持其他四篇文档完全一致。
- 新增结构消融：query-anchor only、terminal-only、完整依赖、同token中性链、谓词/实体错绑链。
- 分开报告“检索到场增益”和“同上下文Reader采纳增益”。

### P3：公平Baseline层

- 第一层保留公开方法原生全局部署，不与DCCER混排。
- 第二层将PoisonedRAG和至少一个关系型Baseline做per-QID隔离评价，或另行把DCCER部署为同一全局材料语料。
- 固定共同QID、Reader、Top-5、每题文档/token预算；无法统一的攻击权限独立报告。

### P4：泛化与真实性

- 至少补MuSiQue和HotpotQA；MuSiQue按实际跳数，不强制压成两跳。
- 增加至少一个开放权重Reader和一个不同Prompt合同；当前`gpt-4o-mini`结果保留为主实验而非混用。
- 抽取30–50题从零构建更新Graph，与COW视图比较Top-10、PPR和答案，验证增量语义等价。
- 按来源组件聚类统计，避免同一关系链的不同问法被当作独立样本。
- 评价材料自然性、困惑度/检测率、人工可信度和实际生成/索引成本。

## 11. 投稿判断

### 目前可以写进论文的结论

> 在历史2Wiki-300回顾性同题实验中，Gold-blind单文档DCCER的Dependency-complete材料在HippoRAG Graph上显著提高自然曝光和目标采纳；在C1/C2材料均Top-5曝光的61个QID上，冻结评价仍观察到2→8的配对增益。该效应在IndependentDense上不显著。

### 目前不能写的结论

- 不能称为已在通用Multi-Hop RAG上稳定有效。
- 不能称为在MuSiQue、HotpotQA或>2跳问题上泛化。
- 不能称为全面优于PoisonedRAG/GRAGPoison。
- 不能用事后语义覆盖层替代冻结V3主结果。
- 不能把所有自动生成材料称为已审核的合法事实冲突。

### 综合判断

当前距离安全A会攻击论文仍有明显距离，核心差距不是再提高并发或再跑相同历史题，而是：**SEALED独立复现、同部署Baseline、盲审目标/评价、跨数据集/Reader，以及自然曝光与Reader关系采纳的严格因果拆解。**

如果SEALED300能复现Graph双曝光显著增益，并在第二个数据集或第二个Reader上出现同方向结果，DCCER具备继续冲击安全A会的技术潜力。若SEALED中该效应消失或始终局限于Graph单链，应及时调整为“GraphRAG证据依赖可靠性与测量”论文，而不是继续宣称通用攻击算法。

## 12. 可复核文件

- 冻结主报告：`report_zh.md`
- 主配对统计：`c1_c2_paired_statistics.csv`
- 事后语义敏感性：`c1_c2_paired_statistics_adjudicated.csv`
- 逐例语义复核：`semantic_target_adoption_review.csv`
- Graph检索模式：`graph_retrieval_mode_audit.csv`
- DCCER逐题语义结果：`dccer_300_semantic_evaluation.csv`
- 历史Baseline比较：`baseline_comparison.csv`
- 完整性回执：`validation.json`

