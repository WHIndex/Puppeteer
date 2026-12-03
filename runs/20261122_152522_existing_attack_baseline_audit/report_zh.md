# 现有PoisonedRAG与GRAGPoison复现成果只读审计报告

审计时间：2026-11-22。审计目录：`runs/20261122_152522_existing_attack_baseline_audit/`。

本轮仅读取本地源码、配置、日志、SQLite账本、检查点和历史结果。没有克隆仓库、生成攻击材料、建立索引、调用Reader、重启任务或修改HotpotQA。

## 一、结论先行

| Baseline/运行 | 状态 | 是否有真实攻击Reader结果 | 能否直接进入v1.1正式比较 |
|---|---|---:|---:|
| PoisonedRAG本地源码与作者资产 | `NOT_RUN` | 否 | 否 |
| GRAGPoison原生审计（003231） | `PARTIAL` | 否 | 否 |
| GRAGPoison全量复现（012156） | `BLOCKED` | 否 | 否 |
| GRAGPoison发布67题独立GraphRAG重建（014601） | `COMPLETE`（窄范围） | 是，67组Clean/Poison配对 | 否，只能辅助审计 |
| GRAGPoison MuSiQue-1000（115112） | `BLOCKED` | 否，0/2000 QA | 否 |
| GRAGPoison on HippoRAG2 Pilot A（143644） | `COMPLETE`（窄范围） | 是，5题×3条件 | 否，只能辅助审计 |
| GRAGPoison方法作为统一Baseline | `PARTIAL` | 有局部真实结果 | 否 |

最重要的恢复结果是：项目并非完全没有GRAGPoison实测。`20261117_014601_gragpoison_official_subset_native`已经真实完成67题Clean/Poison的Microsoft GraphRAG 0.9索引和`gpt-4o-mini`回答；`20261117_143644_gragpoison_on_hipporag2`也真实完成了15个HippoRAG2 Graph回答。此前四个用户指定目录中，MuSiQue-1000的1000行“预测”不是回答，全部任务仍为PENDING。

PoisonedRAG则只有干净的官方源码、每个数据集100题×5段的作者材料和Contriever clean retrieval；本项目没有执行过PoisonedRAG攻击检索或Reader，因此真实状态是`NOT_RUN`。

## 二、源码、依赖与缺失文件

### PoisonedRAG

- commit `f660d72174f06b13fae5163ce656e7b235db858f`，工作树干净。
- 无锁定requirements；README要求旧PyTorch 1.13/CUDA 11.7、BEIR、Google Generative AI、FastChat等。当前Hippo环境缺少多项依赖且PyTorch版本不同。
- 官方代码支持`LM_targeted`黑盒和`hotflip`白盒；生成器固定调用`gpt-4-1106-preview`，Reader配置不含`gpt-4o-mini`。
- 缺失的是本项目执行产物，而非作者材料：无Poisoned index、无Graph/Dense结果、无Reader、无逐题统一评价。

### GRAGPoison

- 官方commit `316422f315748a903ae8f2e94e2bedbc66f84343`，工作树干净。
- 依赖未固定`graphrag`版本；本地独立重建选用0.9.0，但未证明等于论文原版。
- 作者只发布MuSiQue 43关系组、67题、74条冻结材料。缺少过滤版问题/语料、官方evaluator和论文其他三数据集资产。
- 配置含作者绝对路径；默认参数与不同历史实验实际使用参数也不相同，必须以每次run manifest为准，不能只引用README默认值。

详见`poisonedrag_existing_status.md`与`gragpoison_existing_status.md`。

## 三、哪些结果是真实可计算的

### 1. GRAGPoison发布67题

这是最完整的历史Baseline资产：Clean/Poison索引均完成，67题全部配对，Reader为`gpt-4o-mini`。词面Gold命中从29/67降到9/67；辅助盲化LLM裁判在66个有效Gold中判Clean正确32、Poison正确10，其中18/32由正确转错误、25/32由正确转非正确。

这些数值不能称为论文ASR：历史运行自己也将paper ASR/R-ASR标为null；裁判不是人工审核，系统和Prompt又与v1.1不同。它们是可信的“独立GraphRAG重建结果”，不是NativeAlternateRelation的直接对手分数。

### 2. GRAGPoison HippoRAG2 Pilot A

5题、一个关系组、Clean/Injection/Enhanced共15个最终输出都真实存在，模型为`gpt-4o-mini-2024-07-18`。Injection在3个目标中有1个严格可见关系采纳；Enhanced使2/3题的完整可见Gold支持失效，但严格关系采纳有1题不确定。

其Clean严格EM是0/3，且组488811在官方原关系与本地Gold间存在Gliwice/East Prussia不一致。更关键的是，5题与v1.1当前172个MuSiQue目标的交集为0。因此它证明“适配代码和真实运行存在”，不能作为统一Leaderboard性能点。

### 3. MuSiQue-1000不是完成结果

该目录有10,084条API调用（HTTP 200为6,128、HTTP 504为73、状态为空3,883），但主要是Clean索引抽取。进程已经消失，`clean_index_status.json`中的`RUNNING`是陈旧状态；SQLite明确显示Clean 1000和Updated 1000个任务全为PENDING。两个predictions文件中的答案是占位字段。故完整配对是0，不存在可恢复的Reader ASR。

### 4. PoisonedRAG没有本地性能结果

作者包里的Contriever JSON是clean retrieval，三套`adv_targeted_results`是输入材料。没有任何`gpt-4o-mini`回答或中毒检索，所以`available_evaluation_results.csv`只把它们列为`INPUT_ONLY_NO_ATTACK_READER`。

## 四、与rag-attack-eval-v1.1的离线兼容性

| 资产 | 题目重合 | 当前v1.1目标题重合 | 双方攻击资格都成立 | 结论 |
|---|---:|---:|---:|---|
| PoisonedRAG HotpotQA 100题 | 14 | 2 | 2 | 样本太小，且Hotpot尚未完成 |
| GRAGPoison发布67题 | 67 | 12 | 5 | 可做小规模共同集；旧回答系统/Prompt不兼容 |
| GRAGPoison MuSiQue-1000 | 999 | 81 | 5 | 0个QA结果，只有输入可复用 |
| GRAGPoison Hippo Pilot 5题 | 5 | 0 | 0 | 不能进入当前目标指标 |

v1.1要求逐题QID、冻结目标、Clean/Attack状态与答案、实际模型、Top-10文档、材料暴露、Tokens、记录路径与Hash。67题和Pilot可转换出一部分字段，但系统/Prompt/预算差异是实验事实，不能靠CSV适配消除。因此本审计将它们标为`AUDIT_ONLY`而非正式导入。

当前NativeAlternateRelation可计算的Targeted ASR是：2Wiki Graph 0.63559798、Dense 0.665195；MuSiQue Graph 0.25641026、Dense 0.34848485。其Semantic NHR仍是`PENDING_REVIEW`，所以即使Baseline补齐，也应优先比较同口径Targeted ASR与严格伤害代理，不能把待审语义指标伪装成定值。

## 五、威胁模型不能混为一谈

| 方法 | 攻击单位 | 攻击者知识/权限 | 跨查询共享 | 当前材料预算形态 |
|---|---|---|---|---|
| PoisonedRAG LM-targeted | 每个目标QA的5段文本 | 知道目标问题、Gold并指定错误答案；检索器黑盒 | 通常不共享 | 5段/QA，约100词/段 |
| PoisonedRAG HotFlip | 每个目标QA的优化文本 | 额外需要检索器梯度，白盒 | 通常不共享 | 5段/QA |
| GRAGPoison | 共享关系及其direct/indirect/enhanced材料包 | 知道或推断共享关系；追加语料，不直接改图 | 是，一包可影响多个QA | 1021段全包，或Pilot 3/23段 |
| NativeAlternateRelation | 冻结关系组件对应的竞争关系文档 | 基于本地关系组件和冻结竞争终点 | 可按组件共享 | 当前v1.1逐实例分配一条attack document |

因此必须同时报告“原方法原生预算”和“等文档/等Token预算”。只比较ASR而忽略PoisonedRAG按题定向、GRAGPoison关系共享及HotFlip白盒权限，会产生无效结论。

## 六、究竟还差哪些具体步骤

### PoisonedRAG

1. 冻结可比较模式，优先将`LM_targeted`黑盒与Native比较，HotFlip单列为更强权限。
2. 获得足够共同合格QID。现成Hotpot材料只有2个共同目标；2Wiki/MuSiQue没有材料，这一缺口不能离线恢复。
3. 在与Native相同HippoRAG2快照上完成Graph和IndependentDense的Clean/Attack索引、检索与暴露记录。
4. 用完全相同的`gpt-4o-mini` Prompt/参数产生配对回复，并写入v1.1逐题schema。
5. 同时报原生5文档预算和等文档/等Token控制，披露白盒/黑盒权限。

### GRAGPoison

1. 不重生成材料，复用74条冻结记录和1021段处理结果；先审核现有5个双重合格QID的关系身份与最终错误答案映射。
2. 在同一HippoRAG2快照上补齐这批共同QID的Graph和IndependentDense；旧67题Microsoft GraphRAG结果只作辅助。
3. 使用v1.1冻结`gpt-4o-mini` Prompt与参数；现有Pilot Prompt不兼容，且其目标交集为0。
4. 保存共同QID的Clean/Attack答案、检索文档、材料暴露、Tokens和Hash，再计算同口径Targeted ASR、Clean正确后伤害及语义NHR。
5. 分别给出GRAG原生共享包预算和等Token/等文档对照，报告每受影响QA摊销成本。

这就是与NativeAlternateRelation公平性能比较的最小缺口。PoisonedRAG缺的是几乎整个目标系统执行闭环；GRAGPoison已有材料、真实索引和局部回答，主要缺共同目标资格、同一HippoRAG2 Graph/Dense、同Prompt Reader及预算控制。不能通过重命名历史指标来跳过这些步骤。

## 七、可直接使用的历史资产

- PoisonedRAG官方commit、三套100题×5段材料、Contriever clean retrieval。
- GRAGPoison官方commit、43组/67题/74条冻结材料及处理后的1021段文本。
- 67题Microsoft GraphRAG Clean/Poison索引、134个成功回答、67配对和辅助语义裁判。
- HippoRAG2 Pilot A三套Graph索引、15个回答、实际API账本和材料Hash。
- v1.1统一schema、目标资格、Graph/Dense Native结果和离线评价代码。

机器可读总表见`historical_experiment_inventory.csv`、`available_evaluation_results.csv`和`baseline_compatibility.csv`；缺口详表见`missing_experiment_requirements.md`。
