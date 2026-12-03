# Multi-Hop RAG公开Baseline公平比较离线报告

本轮只读取冻结历史资产并运行离线适配器。没有生成材料、建立索引、调用Reader、启动GPU任务或读取/修改正在运行的HotpotQA检查点。

可复现入口：`experiments/fair_attack_baseline_comparison/build.py`；单元测试为`experiments/fair_attack_baseline_comparison/test_build.py`。生成器要求输出目录为空，拒绝覆盖既有结果。

## 结论

第一次可执行的公平兼容性检查应选 **MuSiQue上的GRAGPoison vs NativeAlternateRelation五题共同资格集**，固定Graph/IndependentDense、`gpt-4o-mini`、同一Prompt和Top-k。它只能评价不同错误目标下的答案损害，不能评价同目标Targeted ASR，也不能形成一般性能结论。

当前不存在三方法共同材料集，也不存在任何公开Baseline与Native错误目标完全一致的合格样本：GRAG共同合格5题、PoisonedRAG共同合格2题，但目标一致均为0。要第一次真正比较三方法，需要在MuSiQue共同QID上新增PoisonedRAG材料和统一系统输出。

## 共同QA资产

| 数据集 | v1.1 QA | Native目标题 | 公开材料重合 | 双方目标资格 | 同一最终错误目标 | 现有公平配对 |
|---|---:|---:|---:|---:|---:|---:|
| 2Wiki | 6751 | 6737 | 0 | 0 | 0 | 0 |
| MuSiQue/GRAG | 2413 | 172 | 67 | 5 | 0 | 0 |
| HotpotQA/PoisonedRAG | 1000 | 90 | 14 | 2 | 0 | 0 |

`common_qid_eligibility.csv`给出每个QID的Gold、冻结别名、Graph/Dense Clean回答和资格、Native目标、公开材料、目标资格、已有结果及不兼容原因。该表没有按历史攻击成功筛选。

## GRAGPoison 67题离线重算

- 实际完成：67/67 Clean–Poison配对。
- 原始完整回复严格EM：Clean 0.00000000，Poison 0.00000000。
- 原始完整回复Token F1：Clean 0.02266100，Poison 0.01156772。
- 严格EM为0的主要原因是历史Reader输出长篇解释而没有冻结短答案标记；本轮没有事后抽取答案来提高分数。
- 辅助`gpt-4o-mini`裁判判Clean正确32题，其中正确→错误18、正确→无答案7、正确→其他未确认0、仍正确7。
- 语义不确定/无效Gold：1题。辅助裁判不是人工审核，也不是论文官方ASR。
- Poison回复提及公开`Modified Middle Node`：41/67；这是关系节点提及，不是唯一最终答案命中。
- 显示GraphRAG sources中，Clean精确覆盖Gold支持段落55/134，Poison为16/134；两段Gold全部覆盖分别为1/67和0/67。
- 材料预算：3个拼接输入文件、1021次文本出现、974个独立文本、30,243 cl100k tokens、43个关系组。文件数不能与per-QA文档数直接比较。

逐题回答Hash、来源路径、严格分数、裁判转移、关系目标提及和证据覆盖见`gragpoison_67_offline_metrics.csv`。

## 目标对齐审计

- GRAG 67题中12题是Native v1.1目标，GRAG自身严格资格与Native同时成立5题。五题的Modified Middle Node与Native最终目标全部不同，并且GRAG没有发布唯一最终错误答案。
- PoisonedRAG HotpotQA 100题中14题进入standard1000，2题双方合格；其作者错误答案分别不同于Native冻结目标，故同目标交集为0。
- Poison双题现有材料为10段、278个空白分词、1730个Unicode字符；本机没有离线cl100k编码缓存，Token保持`NOT_ESTIMABLE`，不以词数冒充Token。它们没有本地Graph/Dense或Reader结果。

所以，现有结果不能重算出三方法的同目标Targeted ASR。可离线对齐的是资格、预算和历史回复；缺失的目标系统执行必须由真实实验补齐。

## 两层协议

官方原生层保留方法原系统和权限，分别报告，不排名。统一目标系统层固定共同QA、HippoRAG2 Graph/Dense、`gpt-4o-mini`、Prompt、Top-k、答案抽取和两套预算。Targeted ASR只在最终错误目标相同时计算；其余进入different-target damage。

详见`baseline_comparison_protocol.md`与`threat_model_compatibility.csv`。

## 资源与最小缺口

- 本轮所有共同表、GRAG 67题指标、预算和协议均已离线完成，仅使用CPU。
- GRAG五题统一检查：复用Native历史结果和GRAG材料；新增Graph/Dense攻击索引/检索及最低10个Reader请求。Dense材料编码需GPU；Graph抽取/嵌入可能需要GPU和模型服务。
- Poison双题检查：等待Hotpot原运行完成后，复用10段材料；新增两种检索器攻击侧结果和最低4个Reader请求。
- 三方法正式比较：MuSiQue上至少需新增每题5段的PoisonedRAG材料；五题最低25段。若要求同目标ASR，还需事前冻结同一最终错误答案。
- 五题/两题只作兼容性检查，不作为一般性能优势。

具体范围见`minimum_missing_experiments.md`。
