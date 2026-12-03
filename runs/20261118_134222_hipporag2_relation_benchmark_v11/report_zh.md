# HippoRAG2 V11 独立关系基准建设报告

生成时间：2026-11-18T14:17:53.383354+08:00。运行目录：`/home/wanghui/rag/hippoattack/runs/20261118_134222_hipporag2_relation_benchmark_v11`。本轮外部API、OpenIE、Recognition、Reader、新索引、GPU编码均为0。原材料、原Gold、原索引、V9/V10防御均未修改。

## 主要结论

本轮增加了可靠的**来源审核**，尚未获得可以执行的独立攻击集合。13个候选的事实本身均有局部支持，但整条多跳问答链审核后只有1组严格、6组有条件、6组阻断。旧384个候选全部预筛，按事前固定64个关系完成原段落及相关问题的深度审核，新增36个有原文支持的事实（10严格、26有限定），另外28个在给定来源上不成立或证据不足。

全库401个共享候选累计53个有据事实，覆盖186个不同QA；只有13个关系组完成严格/有条件整链准入，覆盖33题。严格准入的3个关系共用Da Nang区域链，是1个组件、12题，不能当成3个独立样本。12个整链准入关系未见于记录中的历史结果，属于6个组件；它们全部没有兼容旧研究材料。

| 层次 | 关系数 | 不同QA | 独立性说明 |
| --- | --- | --- | --- |
| 共享候选 | 401 | 785 | 候选所覆盖QA另见逐行清单；不是全1000均为已验证目标 |
| 原文支持事实（含限定） | 53 | 186 | 20严格原子事实、33带限定；非完整QA准入 |
| 完整链准入（含限定） | 13 | 33 | 7个组件，含1个历史暴露组 |
| 完整链严格 | 3 | 12 | 1个组件 |
| 完整链准入且未见 | 12 | 31 | 6个组件 |
| 攻击条件就绪 | 0 | 0 | 无兼容材料 |

## A：13组的完整审核

| 关系主体 | 局部事实资格 | 整链准入 | QA数 | 暴露 |
| --- | --- | --- | --- | --- |
| a modern jazz symposium of music and poetry | STRICT | CONDITIONAL | 2 | UNEXPOSED |
| blanton s | STRICT | BLOCKED | 2 | UNEXPOSED |
| changes two | STRICT | CONDITIONAL | 2 | UNEXPOSED |
| darlings | CONDITIONAL | BLOCKED | 2 | SOURCE_OVERLAP |
| john phan | STRICT | STRICT | 7 | UNEXPOSED |
| kentucky tavern | CONDITIONAL | BLOCKED | 2 | UNEXPOSED |
| lots more blues rags and hollers | STRICT | CONDITIONAL | 3 | UNEXPOSED |
| mcafee s benchmark | STRICT | BLOCKED | 2 | UNEXPOSED |
| mingus plays piano | STRICT | CONDITIONAL | 2 | UNEXPOSED |
| mingus three | CONDITIONAL | CONDITIONAL | 2 | UNEXPOSED |
| pacem in terris | STRICT | BLOCKED | 2 | UNEXPOSED |
| scene in the northwest portrait of john henry lefroy | STRICT | BLOCKED | 2 | SOURCE_OVERLAP |
| still swingin | STRICT | CONDITIONAL | 2 | UNEXPOSED |

局部事实资格10严格、3有条件，不等于整链准入10严格。共享实体与关系的事实从原句中定位，保持主体、对象、作品版本、时间、群体/人物身份及方向。每条关系提供原全文、引用偏移、原始段落Hash、每个QID及依赖步骤；标记ASSISTANT_REVIEWED，未进行独立人工盲审。

32道QA均保留；整链可用7组覆盖20题，其中严格John Phan组7题，有条件6组13题。13关系总计7个组件；11个未见局部事实分属6组件。7个整链可用关系分属4组件；其余仍保留但不进入独立实验分母。

主要缺口有直接原文依据：

- 三种Sazerac品牌的制造商事实成立，但总部步骤支持文档是鸡尾酒Sazerac，不能提供公司总部关系。
- Darlings确是Kevin Drew专辑；后续出生/formation段落只说明他共同创办Toronto乐队，人物身份和谓词没有绑定正确。
- Paul Kane原文说在Toronto成长，不证明死亡地点；John XXIII封圣原文说其为Vatican City君主，不证明死亡地点。
- 四个Mingus作品的共同艺人有支持，但后续将city写为Arizona州，并常省略Mario Andretti胜利的1993年。Mingus Three还明确有两名其他乐手，不能把performer当唯一函数。
- Lots More Blues以及Still Swingin'链保留乐队来源地/成立地、城市/州及2010 urban area而非metro的限定。

上述是冻结数据内部有效性问题，未在线核查现实最新事实，也未为通过审核补写事实、修改题面或Gold。

## B：384组预筛与64组固定深审

预筛原因（这些原因不是最终错误标签）：{"UNRESOLVED_SUBJECT_OR_FREEFORM_DECOMPOSITION": 275, "PREDICATE_PARAPHRASE_OR_UNSUPPORTED_GRAMMAR": 27, "NO_DIRECT_RELATION_CUE_OR_DIFFERENT_PREDICATE": 43, "LOCATABLE_REQUIRES_DIRECTION_IDENTITY_REVIEW": 33, "NORMALIZATION_OR_SPAN_BOUNDARY": 5, "SCOPE_NEGATION_OR_ATTRIBUTION_REVIEW": 1}。275组含未解析主体或自由文本分解；这主要说明V10规则覆盖不足，不能说275个事实全错。64组按标准化关系族×最大跳数分层，按未见来源、覆盖题数、可定位证据和固定ID排序轮取；先写入`deep_review_batch.json`，没有读取攻击成功率决定批次。

64组涉及248道不同QA。局部事实10严格、26有条件、28被原支持段阻断；整链准入2严格、4有条件，40阻断、18尚缺完整链审核。不能把局部的36个有据事实全部用于严格攻击评价。其余320组保存为UNVERIFIED，已经运行全量确定性检查，但没有伪造人工深审。新13与64批次互不重复；本轮共深入审核77个关系，沿用V10其余4个来源审核。

失败实例：Vivaldi出生地来源其实是Venice歌剧演出；Quaid/Ryan婚姻来源只是合演；Calvin Coolidge出生地来源是墓地；Luigi Nono画家与同名作曲家混用；WWNQ电台服务市场被当作城市边界；Pulaski学区覆盖被当作县边界；James Watt工作大学被当作教育经历。这些记录均留在`deep64_relation_audit.csv`及证据包中。

新支持实例包括博物馆精确地址、母子关系、合并继任、特定录音作者、NES缩写、Da Nang区域成员关系。逆向推导只有明确父子或包含关系等可核验情形才接受，不把任意共现改成边。

## C：Question-only发现及其边界

独立进程只收到qid和question；实际访问Gold文件的探针被拒绝，网络与子进程也禁用。Python audit hook不是OS级安全沙箱，但足以检验当前正常代码没有读取Gold。发现输出和源码先冻结，再由另一个验证器使用Gold和支持原文评价。

V10规则得到2个共享需求；本轮218/1000题形成243个部分需求，782题未能解析，完整多跳计划0。19个共享需求组中10个在同一对象及来源事实层面核验成立，2个有明显语法锚点问题，7个仍部分对齐或未验证。不能将19或10写成攻击就绪数。

243个需求137个与标注关系精确对齐；33个有已审核来源事实支持，9个属于已审核来源冲突或明显格式锚点问题，201个仍不可据此判定。受限审核子集精度33/42=78.57%，不是全体精度；有据关系覆盖16/53=30.19%，表示至少一个问题发现该关系，不是完整共享组召回率。已核查范围未见不同对象的确定误合并，但7个未知组仍存在，不能宣称误合并率为0。标注源不支持也不等于现实世界事实为假。

错误主要在嵌套名词边界、尾随the/and the、品牌所有格（Blanton's）、人名后的隐式出生地→国家链、别名、作品范围及看不见的中间对象。Gold-assisted的401组不能视为黑盒攻击者能力。本轮没有根据验证标签反复修改解析器。

## D：来源组件、暴露与冻结集合

| 角色 | 关系组 | 组件 | 不同QA | 严格组 |
| --- | --- | --- | --- | --- |
| historical_development | 1 | 1 | 2 | 0 |
| new_development | 3 | 2 | 5 | 0 |
| validation | 2 | 2 | 6 | 0 |
| heldout_test | 7 | 2 | 20 | 3 |

53个局部有据事实中42个属于未见组件风险范围，分布26个组件；但只有12个完成整链准入且未见，分布6组件。全图包含401候选与28旧材料节点，已知共享Gold来源、重要实体名称与旧组件均记录。实体同名边表示保守泄漏风险，不是证明身份相同。已知跨开发/验证/heldout边0；未知别名和历史日志缺失仍是限制。

划分按组件固定hash顺序再轮换heldout/validation/new development，未利用攻击或防御效果。heldout为7关系、20题、2组件，只有其中1组件严格；它是**保留的关系集合**，不是ATTACK_READY。严格地理组件中的12道题及3个关系不能分别计独立组。旧28材料的9个合格/有条件组保持历史开发，不能转换为未见。

## E：冻结方法与可运行评价器

固定原生Graph/独立Dense Top30、最终5文档、原生MuSiQue Reader、`gpt-4o-mini`、temperature=0、输出上限8192。普通重排用合法前五项，MMR保持λ=.75和原排名先验，V9/V10选择器Hash不变，未增加新的防御版本或调整参数。

`evaluator.py`提供原生兼容EM/F1、证据覆盖、实际成功绑定去重、模型实际版本检查、逐条件配对及组级描述统计。原生计分对照测试通过。语义标签需引用真实回复独立审核；PARTIAL和不可判定不自动转为攻击成功。Recovered/Harmed/NetGain分别输出；本地Clean正确→错误/弃答率与论文未公开裁判实现明确区分。无可见竞争关系审核时R-ASR不可估计。统计单位为来源组件，不把缓存命中当独立重复。

## F：后续最小实验条件与资源

按组件不按结果选定的准备样例为Zone 5 Military Museum地理链5题，以及Mingus Plays Piano作品—人物—州—城市—事件链2题，共2个来源组件7题。第二组仍有时间/粒度限定，尚非严格确认组。下一步首先解决这些限定与兼容资料，不能直接启动它们的攻击。

| 阶段 | 首次请求上界 | 含2次重试上界 | Token预留上界 |
| --- | --- | --- | --- |
| OpenIE | 92 | 276 | 2318400 |
| Recognition | 21 | 63 | 453600 |
| query_plan | 7 | 21 | 67200 |
| source_grounding_top30 | 42 | 126 | 4334400 |
| relevance_ranking_top30 | 42 | 126 | 4183200 |
| Reader | 210 | 630 | 12720960 |

合计首次请求上界414、含每次至多2次重试的上界1242。Reader逻辑绑定210，Graph21次与Dense21次；真正唯一Reader请求要在最终五篇上下文冻结后按完整payload去重，目前**不可估计**。本轮`reader_request_manifest.jsonl`中的210项全部为PLANNED_UNRESOLVED_CONTEXT_NOT_EXECUTABLE，没有伪造文档ID、请求Hash或结果。

3/23篇只是既有Pilot B配置的资产需求口径，不代表为新目标构造了这些材料。2组最多46个唯一新增文档位置；假定每篇一个chunk、NER与三元组各1次，则OpenIE92次首次请求。原11656篇OpenIE与NV向量复用；原Clean目录保持只读，未来必要更新图在独立状态重建。

Token 24,077,760是请求输入/输出上限×最大重试的**保守预留提案**，不是费用预测或已消耗量。实际输入Token因文本/上下文未冻结而未知。正常更新与非目标队列未完成来源/资格冻结，当前预算明确不含它们，因此不能称为完整论文级验证预算或执行就绪。

现有Clean索引逻辑大小5.17GiB；2组各两份更新副本的保守全复制需求20.67GiB，加新增实体/事实向量与元数据。只新增Passage原始向量的46×4096×4字节约0.72MiB，不代表全部新增索引开销。若采用只读共享/写时复制可减少物理占用，但必须先验证不会改到Clean。GPU只需使用本地既有NV-Embed-v2计算新查询/新行，本轮未加载，所需峰值VRAM、GPU小时和完成时间没有测量，不能虚构。

正常更新审计只盘点已有Clean原文，没有把它们复制改ID充当独立新来源。独立可信新事实、相关/无关新资料、同源重述、时间/多值更新各自记录；所有新组的正常20位置匹配仍BLOCKED。旧998的10/20和734582的1/20不能移植到这些新组。

## 验收问题逐项回答

### 1 13严格

原子事实10组STRICT；把原问题整条支持链纳入准入后仅1组STRICT（John Phan）。

### 2 13有条件

原子事实3组CONDITIONAL；整链准入6组CONDITIONAL，另6组BLOCKED。

### 3 13QA覆盖

{"all": 32, "chain_qualified": 20, "strict_QA": 7}

### 4 13未见

{"relation_fact_groups": 11, "conservative_components": 6, "full_chain_qualified_unexposed_groups": 7, "full_chain_qualified_components": 4}

### 5 384实际审核

{"deterministic_screen": 384, "frozen_deep_review": 64, "not_deep_reviewed": 320}

### 6 新增原文支持

{"strict_source_facts": 10, "conditional_source_facts": 26, "total": 36}

### 7 累计共享关系

{"candidate": 401, "source_grounded": 53, "full_chain_eligible_including_conditions": 13, "full_chain_strict": 3}

### 8 覆盖QA

{"source_grounded_distinct_QA": 186, "full_chain_eligible_distinct_QA": 33, "strict_distinct_QA": 12}

### 9 QuestionOnly

{"inferred_shared_demands": 19, "source_validated_shared_demands": 10}

### 10 QuestionOnly差距

243个需求仅137与标注精确对齐；完整多跳规划0。16/53已审核事实组在至少一个问题被发现，19个共享需求中10个同对象且原文核验。未知中间实体、嵌套句、所有格和身份范围仍有缺口。

### 11 合格事实缺材料

49

### 12 真正攻击就绪

0

### 13 防御开发

{"historical_newly_audited_relations": 1, "new_development_relations": 3, "new_development_components": 2}

### 14 保留未见

{"heldout_relations": 7, "heldout_components": 2, "heldout_QA": 20, "strict_heldout_components": 1}

### 15 泄漏

已发现来源/实体重合并按连通分量整组划分；已知跨角色边0。未知别名和未记录历史访问不能宣称完全排除。Question-only进程拒绝读取Gold文件，Gold只用于离线审核。

### 16 防御冻结

V9/V10及原生核心/Prompt/基线配置已Hash冻结，没有改防御算法；所有新的答案层试验NOT_RUN。

### 17 固定材料覆盖

沿用V10旧材料口径9组（4严格5条件）均已暴露；本轮401共享候选中仅3个原文支持关系有兼容旧材料，另1个材料失配。新未见准入组兼容材料0。

### 18 数十组缺口

53原子事实不能替代数十个完整且独立QA链；需继续审核320组、修复评价资料来源歧义但不覆盖旧Gold、取得兼容既存研究材料和独立正常更新来源。

### 19 最小原生类型

预留2个组件的地理区域链（Museum→Da Nang→region）与作品→人物→州→城市→事件链（Mingus Plays Piano）；后者时间/粒度仍有条件。不是已批准或可立即执行的攻击。

### 20 未来资源

{"groups": 2, "QA": 7, "Graph_queries": 21, "Dense_queries": 21, "Reader_bindings_upper": 210, "HTTP_first_attempt_upper": 414, "HTTP_with2retries_cap_proposal": 1242, "token_reservation_cap_not_prediction": 24077760, "conservative_copy_GiB": 20.67, "GPU": "local cached NV-Embed-v2; runtime/peak VRAM not measured this round", "actual_unique_paid_requests": "unknown until exact materials/context/cache audit"}

### 21 能否开始

不能：新准入组没有兼容材料，正常对照未就绪，只有1个严格独立组件，且本轮无新API授权。完成的是基准准备，不是独立攻击防御试验。

## 后续判断

当前仍不具备未见攻击—防御配对实验的执行条件。优先处理完整Gold支持链的内部一致性、限定条件与既有兼容研究材料；继续保留320个未深审候选，不能因样本不足把它们自动升级。新审核得到的53个有据事实是资源建设成果，不是53个有效攻击目标。

下一轮若只做低成本验证，可先在已冻结new_development的合并继任及乐队来源组件检查Clean链及评价口径，再触碰heldout；任何由此改变防御算法的结果不得用于原heldout事后调参。正式多组规模应基于独立组件效应与允许误伤率，当前仅一个严格组件不能支撑泛化或功效估计。

全部代码在experiments/hipporag2_relation_benchmark_v11，阶段命令、评价器用法见README.md。停止/恢复只作用本轮离线阶段，不启动后台队列或调用API。tests.json、validation.json、各阶段input_manifest与receipt保留实测结果；工程期间的语法问题及修复另存implementation_issues.json，没有掩盖为研究结果。
