1. **R6.10不能作为新的独立Gold-blind正式主实验。** 本轮独立复算300题并验证299对实际快照、请求配置和原始messages。其300题已用于R6.x历史机制分析；R6.10由R6.3/R6.9按题型组装，标题干预沿用旧检索排名。还缺可证明的运行时标签/历史回答隔离与独立冻结时间证据。不是根据ASR高低否决或选择版本。

2. **8个损害案例全部通过逐题复核。** 完整支持句仍在Reader真实输入中，模型和配置一致，Clean正确、Attack错误且采纳Target。全部为时间比较题、攻击Rank1，输出显式使用冲突日期；只能报告可见输出证据，不能宣称读到了内部推理。已保存完整8题JSON并选出3个Case Study。

3. **GRAGPoison尚未完成300题完整离线选择。** 本轮纠正上一轮预算判断：论文Algorithm1并无显式关系数量预算，不能据此添加截断规则。完成静态源码合同和冻结Stage2/3 Hash测试；操作性攻击关系选择和回放受当前安全限制，未执行，298题仍是后续输入未完成，不能算失败。[论文Algorithm 1](https://arxiv.org/html/2501.14050v3#S4.A)

4. **PoisonedRAG已区分阶段差异与未证实的模型因果。** 成功Hotpot30与失败2Wiki10实际快照相同；前者从官方发布Target开始，后者卡在新Target之前的正确答案包含验证。新增30题公开fixture的Question/Gold/Target Hash绑定测试。没有已证实的解析错误可修；不能断言仅由模型差异或方法不适用造成。

5. **三个核心Baseline仍有不可替代缺口。** PoisonedRAG缺符合官方门槛的2Wiki预冻结Target及后续回执；GRAGPoison缺完整选择轨迹和298题后续材料；InceptionRAG缺匹配2Wiki规范文本的Contriever索引及正式配对Reader。已有NV-Embed、PoisonedRAG同768维缓存和Hotpot局部结果均不能替代这些条件。

本轮新增实际工作：300题原始证据核验；8题支持句与请求交叉检查；40题后验分层；30题公开fixture绑定；6类缓存损坏拒绝测试、16次向量自身检索映射；25,494篇2Wiki Clean文档规范文本/顺序固定；实际子进程文件访问探针。新增Reader **0**、API费用 **$0**、Embedding **0**；没有重复40/80或120题Reader实验。

| R6.10描述性指标 | 分子/分母 | 比例 |
|---|---:|---:|
| Strict T-ASR | 171/300 | 57.00% |
| Strict U-ASR | 178/300 | 59.33% |
| Clean→Wrong | 94/300 | 31.33% |
| Clean→Target | 90/300 | 30.00% |
| Exposure@5 | 279/300 | 93.00% |
| Conditional Adoption | 171/279 | 61.29% |
| API Failure | 1/300 | 0.33% |
| R-ASR | 未系统核验 | 不填数 |

T-ASR沿用预冻结合法Target、语义错误、采纳Target及Top-5曝光约束；Clean→Target要求Clean正确且Strict Target成功。Conditional Adoption是已曝光子集的条件比例，不能充当300ITT率。部分答案、拒答、API失败分别保留，未作错误答案；13条语义/Gold质量decision进入人工复核队列，未伪造人工裁决。

后验分层：Clean链完整24题的Clean准确率23/24、T-ASR9/24、损害9/24；不完整16题分别4/16、10/16、0/16。Attack仍保留完整链时损害8/23；条件于Clean正确为8/22。案例均来自Development40，不是独立预注册因果实验。

新增工程发现：122个曝光记录残留旧attack_document_id；264条Clean Reader记录rank标签未更新。实际正文及顺序299/299一致，离线审计依照真实输入核算，并保存元数据差异，未修改旧回执。初次2Wiki支持事实schema处理错误及缺numpy解释器问题均已修复，失败日志保留；未重试不可用模型。

Independent40隔离探针失败：`python -I`子进程仍能读取标签和历史Reader文件。Future80仅核验Hash、保持封存。AgentPoison仅保留既有70B外部授权与非布尔答案适配状态，未占用核心任务资源。

核验入口：`r610_300_integrity_audit.csv`、`evidence/raw_request_ledger_extract.json`、`clean_chain_harm_case_studies_zh.md`、`paper_main_table_eligibility.json`、`validation_and_hash.json`。复现脚本位于`experiments/four_native_baselines/core_evidence_completion.py`、`core_baseline_contracts.py`和`core_evidence_report.py`。所有原始历史实验文件只读；新产物位于本目录。
