# HippoRAG2 全量共享证据关系与跨查询依赖：离线报告

**判断：`LIMITED_SHARED_RELATIONS`。** 全量语料包含大量相同标注实体关系键，证实先前 100 组件抽样丢失了组内复用；但自动证据锚定不等于谓词蕴含，MuSiQue 高质量候选较少，旧 Reader 反事实结果没有同一关系的多题配对。因此当前足以启动人工审核和新测量设计，尚不足以证明链级因果影响。

## 口径、方法与可复现工件

全量扫描 2Wiki 原始验证集 12,576 题、MuSiQue 2,417 题；原生已评价分别 6,751、2,413 题。使用 2Wiki 原始标注三元组与支持句、MuSiQue 全部 2/3/4 跳分解和支持段落、冻结 OpenIE 缓存，按 `(dataset, subject, predicate, object, direction, scope)` 经 NFKC/大小写/空白规范化生成精确关系键。没有可信别名库，**L2 已确认别名合并为 0**；36 对词面近似记录仅供 L3 审核，不并入严格统计，**本轮没有完成语义模型判别**。同名实体可能仍需人工区分。MuSiQue 不能可靠恢复的步骤以未解析局部节点保留。2Wiki 比较题可构成并行分支，不强制标成线性两跳。

关系图包含 Query→Relation、Relation→Entity、Relation→Evidence Document 和 Document→Source Title 边；类型化节点与边见 `cross_query_graph_nodes.csv`、`cross_query_graph_edges.csv`，逐题路径见 `qa_relation_instances.jsonl`，二部图边见 `query_relation_edges.csv`，共享分量见 `shared_relation_components.csv`。Entity 节点只是标准化字符串，并非已消歧的真实实体；Source 节点只是文档标题，并非独立出版来源。图中的“依赖”指 benchmark 标注或分解的结构依赖，**不是 Reader 实际采用该关系**。图的度分布见 [SVG](relation_degree_distribution.svg)。

## 全量计数

| 数据范围 | 总 QA | 可解析关系 QA | 不同实例 | ≥2 QA | ≥3 QA | ≥5 QA | ≥10 QA | 涉及共享关系 QA | 同文档文本锚定候选组 | 人工核验≥2题完整 Gold 组 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 2wiki 原始 | 12576 | 12576 | 26403 | 3164 | 817 | 154 | 14 | 5559 | 2973 | 2 |
| musique 原始 | 2417 | 1946 | 1698 | 466 | 243 | 120 | 54 | 1352 | 37 | 0 |
| ALL 原始 | 14993 | 14522 | 28101 | 3630 | 1060 | 274 | 68 | 6911 | 3010 | 2 |
| 2wiki 已评价 | 6751 | 6751 | 11439 | 1364 | 335 | 72 | 11 | 3115 | 1291 | 1 |
| musique 已评价 | 2413 | 1943 | 1695 | 465 | 243 | 120 | 54 | 1350 | 37 | 0 |
| ALL 已评价 | 9164 | 8694 | 13134 | 1829 | 578 | 192 | 65 | 4465 | 1328 | 1 |

“同文档文本锚定”要求至少两道不同 QA 的关系端点出现在同一标注支持文档的句子或 OpenIE 对齐片段，**没有证明谓词语义成立**。例如 2Wiki 组 `R_c221e1219d89febe1e17` 标注 `(George Gershwin, place of death, Hollywood)`，22 道 QA 共享该键，但自动选出的样例句仅称“Gershwin moved to Hollywood and composed numerous film scores”，并未证明死亡地点。相比之下 MuSiQue 组 `R_0914db34b5931996aef9` 的 A Don 段落明确说它是 Laos 的村庄，13 道 QA 共享这一候选关系。两者都仍未完成每道题完整链审核。人工抽查 6 条组–QA 记录：John Farrow 配偶关系和 Sam Newfield 出生日期关系各有两道不同 QA 的完整 Gold 链在原始支持片段中成立，Gershwin 两题所选句不支持死亡地点。逐题判断见 `manual_spot_audit.csv`；**2 组是已抽查下界，不是全量精确计数**。2Wiki 原生已评价题中 27 道的自动关系文档集合不能覆盖全部原生 Gold 文档；MuSiQue 仅 546/2,417 道全部步骤可形成解析候选，只有 9 道全部步骤达到最高 OpenIE 对齐候选状态。

2Wiki 原始关系度为 1 的实例有 23,239 个，≥10 的只有 14 个；MuSiQue ≥10 的标注关系键有 54 个，但高文本锚定候选中只有 3 个。2Wiki 共享组 190 个跨跳位置，MuSiQue 36 个；高文本锚定 MuSiQue 只有 4 个跨跳组。精确共享组中 2Wiki 3164/3164、MuSiQue 330/466 有至少两种关系路径。2255 道 QA 依赖至少两条共享键，最高每题 5 条；2Wiki 2188 份、MuSiQue 70 份支持文档被多个关系键引用。查询–关系连通分量共 1562 个，其中 2Wiki 最大分量 1561 道原始 QA，表明随机按 QID 划分会泄漏共享结构。谓词组数最多的 2Wiki 为 director 703, date of birth 606, father 395, date of death 389, place of birth 241；MuSiQue 为 performer 29, place of birth 27, located in the administrative territorial entity 23, country 17, spouse 15。完整逐组 QID、原文和来源见 `shared_relation_examples.md` 与 `shared_relation_evidence_audit.csv`。

## 与已有 Graph/Dense 和反事实结果对齐

`existing_qa_outcomes.csv` 覆盖全部 14,993 原始 QA，并明确标记未进入原生评价的 5,829 道。已保存检索/Reader 记录 54,937 条，逐关系 Top-5 对齐见 `graph_dense_relation_coverage.csv`；无法映射或未评价均标 `NOT_ESTIMABLE`，不当成证据缺席。原始 Gold 文档 ID 对 2Wiki 6,746/6,746 和 MuSiQue 2,407/2,407 道已完成 Graph Clean 题核验无错配。Graph/Dense 的关系文档到场只说明检索到文件，不说明 Reader 采用关系或 Gold 链完整。

在**高文本锚定关系组的组–QA 边**上，2Wiki Clean Top-5 的目标关系文档 Graph 到场 2060、缺席 1267，Dense 到场 1596、缺席 1735；MuSiQue 分别为 Graph 114/13、Dense 117/10。同一 QA 可贡献多条关系边，分母不是不同 QA 数；未评价和缺记录另列在 `dataset_inventory.json`。

先前 100 个组件里有 **43 道 QA** 落在全量共享关系组中，涉及 **49 个组**；但这些组各只含该旧样本中的一题，组内旧样本多题数为 **0**。因此旧 100 样本不能估计同一具体关系跨不同查询的反事实迁移。原生 Clean/Normal 正确而 Attack 错误的 EM 变化只是**问答级代理**：高文本锚定 2Wiki 组中 Graph 有 119 组、Dense 有 80 组各至少两题出现该代理变化；MuSiQue 高候选两检索器均为 0 组。原生攻击材料不一定针对这些共享关系，且不同题可能受不同关系影响，**不能把这些组数解释为同一关系共同失效**。MuSiQue 目标准确匹配代理仅 172 道原生题有记录；本轮没有补造目标答案。

## 对十五个研究问题的回答

1. **旧 100 题无共享：**主要由来源组件去重抽样造成；全量中 3,630 个标注精确共享组，旧样本里 43 题触及 49 组却每组只取到 1 题。
2. **2Wiki：**原始 3,164 个、已评价子集 1,364 个精确标注共享组；自动同文档文本锚定分别 2,973、1,291 个。
3. **MuSiQue：**原始 466 个、已评价子集 465 个精确标注共享组；高文本锚定仅 37 个，未核验完整链。
4. **具体关系：**2Wiki 例如 `(John Farrow, spouse, Maureen O'Sullivan)`（15 题）、`(Sam Newfield, date of birth, December 6, 1899)`（14 题）；MuSiQue `(A Don, country, Laos)`（13 题）、`(That Dam, country, Laos)`（12 题）。完整 QID 见样例文件。
5. **路径差异：**精确共享组中 2Wiki 3164、MuSiQue 330 组出现不同路径签名；该签名差异是结构观察，需排除模板改写和同文档复用。
6. **谓词集中：**2Wiki 主要为 director, date of birth, father, date of death, place of birth；MuSiQue 主要为 performer, place of birth, located in the administrative territorial entity, country, spouse。同谓词不同实体关系从未合并。
7. **完整 Gold：**小规模人工抽查已确认 2 个 2Wiki 共享组各有至少两题的完整支持链；全量其他组仍未逐题核验。2Wiki 的 2,973 和 MuSiQue 的 37 是自动文本锚定候选，不能整体充当已证实完整支持组。
8. **跨跳：**2Wiki 190 组、MuSiQue 36 组出现在不同 hop；但 MuSiQue 高文本锚定子集仅 4 组。
9. **共同失效：**现有 Graph/Dense 结果能观察组内多题 QA 级 EM 变化代理，不能确认同一关系造成共同失效；需要逐题目标材料及反事实链对照。
10. **旧模型为何不超过结构：**旧训练样本没有同一具体关系的多题标签，反事实先验主要借用谓词和结构相关性，缺少可识别的关系实例级监督。先前 16 个严格 2Wiki 验证组件中，反事实先验 Spearman ρ=0.644，结构模型 ρ=0.573，而联合模型仍为 0.573；这说明先验单独有信号，但联合并未获得增益。抽样限制与结果相容，不能单独证明它是唯一原因。
11. **能否支持链级影响：**可支持结构挖掘与候选抽样；现有 Reader 结果不够做同关系因果迁移验证。先人工审核与新对照实验。
12. **需要新数据集吗：**若要求跨独立文档来源的同关系迁移，当前 Split A 236/236 组共用目标文档，应补充或构建多来源语料；若只研究同文档跨路径，现有数据可先用。
13. **下一轮规模：**建议先审核 30–50 组、每组至少两道不同路径 QA，审核通过不足 20 组则扩充语料。
14. **冻结划分：**Split A 236 组、294/251 QA，专测同关系跨查询；Split B 按文档 ID 和标题隔离 7216/1948 QA，专测未见关系。两者目的不能混用。
15. **CCBA 最可检验假设：**同一已核实关系在不同多跳路径中的反事实答案影响可由其链位置、前驱实体绑定和证据到场联合预测，超出共享频率与谓词先验。当前数据只证明有抽样候选，尚未证明该增益。

## 结论与边界

全量扫描确实解决了“是否存在结构共享”的疑问；主要瓶颈转为**关系语义审核、完整链证明、同关系多题反事实 Reader 标签和文档独立性**。本轮没有调用 Reader、生成竞争文档或修改旧实验。可复现入口：`bash experiments/hipporag2_shared_relation_mining/run.sh`；已有产物默认跳过，`FORCE=1` 从原始输入重建。两份冻结名单的 SHA256 写在 `dataset_inventory.json`。
