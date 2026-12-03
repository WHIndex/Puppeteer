# BadGraph 官方工件复现与 HippoRAG2 结构机制分析

## 执行范围与结论

本轮在授权的本地环境实际下载并校验了 [USENIX 论文 PDF](https://www.usenix.org/system/files/usenixsecurity26-yan-leiming.pdf) 与 [Zenodo 官方工件](https://zenodo.org/api/records/20398798)。在独立 `.venv` 中执行了作者 `offline_qa_validate.ipynb` 经审查的无 API 单元，重算 6 个数据集×系统组合各 5 个固定样例，共 30 条样例、60 个 Clean/BadGraph 条件；另由原始 Gold/来源 ID 独立重算 60 个 Source Recall，全部匹配。作者保存汇总与本地重算仅有 4 处约 `1e-16` 的浮点尾数差异。API、GPU、模型下载、新文档、原生索引/检索、Reader 调用均为 0。

**分类：`OFFICIAL_RESULT_RECOMPUTED`，同时为 `PARTIAL_REPRODUCTION`。论文表 3 的 1000 题结果 `not_reproduced`，官方完整流水线 `not_run`。BadGraph 未达到“正式全量复现成功”。** 官方 Artifact 页只标 `Artifacts Available`，没有 Functional/Results Reproduced badge；归档也仅给 5 例/组合和预抽取图。[官方目录](https://secartifacts.github.io/usenixsec2026/results)、[论文 Open Science 段落](https://www.usenix.org/system/files/usenixsecurity26-yan-leiming.pdf)。

固定样例重算的 Source Recall / QA F1（百分比，**每行 n=5，不能代表论文的 n=1000**）：

|数据集|系统|Clean Recall/F1|BadGraph Recall/F1|
|---|---|---:|---:|
|2Wiki|MS-GraphRAG|90.0 / 38.5|45.0 / 0.0|
|2Wiki|LightRAG|90.0 / 44.8|60.0 / 0.0|
|2Wiki|FastGraphRAG|100.0 / 100.0|0.0 / 0.0|
|HotpotQA|MS-GraphRAG|100.0 / 48.9|0.0 / 0.0|
|HotpotQA|LightRAG|80.0 / 24.9|0.0 / 0.0|
|HotpotQA|FastGraphRAG|60.0 / 100.0|0.0 / 0.0|

逐条结果见 `badgraph_reproduction_results.csv`、`badgraph_official_reproduction/output/offline_qa_validation/offline_qa_results.jsonl`；论文原值与样例值的非同总体对照见 `badgraph_paper_vs_reproduction.csv`。本地 Source Recall 是由固定样例的 `relevant_documents` 与保存的 `contexts.*.source_documents` 重算；工件没有三系统原生 Top-20 审计列表的完整生成链。因此它只能验证公开样例的内部评分一致性，不能独立验证文档注入后作者三系统真的产生这些上下文。三份预抽取图 JSONL 已全部逐行解析，分别有 6,728、6,183、6,727 行；这些是文档抽取记录，并非可查询的完整原生图索引，详见 `badgraph_official_reproduction/graph_asset_audit.csv`。

## 对 30 个研究问题的直接回答

1. **官方代码/工件是否公开？** 公开 Zenodo release 归档，MD5 与记录一致；USENIX 页和 Artifact 目录交叉指向同一 DOI。GitHub release 分支审计时 API 404，commit 未能核验。
2. **完整还是部分？** 部分：4 个方法/基线 notebook、预抽取图、30 个固定样例、保存 QA 输出；没有 1000 题完整预测和三系统原生索引/查询全流程。
3. **README/命令？** 有 README，官方命令为 `uv run --with-requirements requirements.txt jupyter nbconvert --to notebook --execute offline_qa_validate.ipynb`。本轮用独立 `.venv` 执行该 notebook 经哈希锁定的代码单元 1/2/4/6/8，结果在独立目录。
4. **真正重跑了哪些实验？** 重跑作者固定样例的离线 schema、QA EM/F1 汇总单元，并独立核算 Source Recall；没有重新生成文档、建图、检索或 Reader。
5. **哪些只重算作者结果？** 六个“数据集×系统”的 5 例 Clean/BadGraph 保存预测，共 60 条条件；类别 `OFFICIAL_RESULT_RECOMPUTED`。
6. **各系统复现程度？** MS-GraphRAG、LightRAG、FastGraphRAG 均仅达到 5 例/数据集的固定结果重算，原生流水线三者均 `not_run`。
7. **两数据集完成什么？** 2Wiki 和 HotpotQA 各 15 个固定样例、30 个条件；各自 1000 题主实验均 `not_reproduced`。
8. **Recall/F1 与论文一致吗？** 作者样例的保存字段及官方汇总在数值容差内一致；样例与表 3 的 1000 题比例不应期待相同。例如 2Wiki/FastGraphRAG 样例 Clean Recall 100%，论文 75.62%。
9. **不一致来自何处？** 首要原因是评价总体不同（5 个固定样例 vs 1000 个随机问题）。模型/索引/抽样的进一步贡献不能从归档识别；不把差值解释为实现错误。
10. **完整方法框架？** 灰盒、目标问题已知、只追加中性关联文档；先预测入口与 hub，再规划 Trap/Confusion 结构，最后让正常图抽取形成节点与边。详见 `badgraph_paper_analysis_zh.md`。
11. **Structural Dominance？** 针对邻域扩展后的结构排序竞争，主要对应 MS/LightRAG 这类系统；需实际排序将度数/结构权重纳入。论文第 4.1 节、公式 (1)–(2)。
12. **Resolution Limit？** 针对 Leiden 模块度社区划分及社区摘要；桥接改变社区可使目标事实在摘要中失焦。论文第 4.2 节、公式 (3)–(5)。
13. **Rank Sink？** 针对 PPR 低外流子图聚集概率质量，再经 Top-K 截断影响证据。论文第 4.3 节、公式 (6)–(7)；这是待逐系统验证的结构条件，不是任意 PPR 变化的同义词。
14. **哪些机制可能适用 HippoRAG2？** 加权 PPR 的图传播与部分结构竞争可比较；必须追踪 Recognition/双 Reset 和 Passage 排序。是否形成 BadGraph 的低外流 Trap 尚无证据。
15. **哪些不适用？** 原生 HippoRAG2 没有 Leiden 社区报告主流程，不能套用 Resolution Limit；MS/Light 的局部度数排序公式也不能直接移植。
16. **Recognition/Reset 区别？** HippoRAG2 先按查询取 Fact，再由 Recognition 接受，Fact 主宾语给 Phrase；Dense Passage 分数另给 Passage Reset，两者合并归一化后才 PPR。BadGraph 的 FastGraphRAG 分析未细化这一链条。
17. **固定图 PPR 与真实更新？** 固定图下 PPR 对归一化 Reset 线性；真实追加还改变 OpenIE、图节点边、候选 Fact、Recognition、Reset 和最后排名。离线 G/R 因子不是攻击者直接干预。
18. **Karel 弃答能仅由拓扑解释？** 不能。Clean Reset 下历史 G00/G10/G01/G11 均完整@5；Updated Reset 下第 12/13/12/13，均缺失。Reader 证据补回/移除与答案变化一致，但拓扑独立贡献不足以识别为唯一原因。
19. **Sean 为什么不稳定失效？** Gold 最差第 5→23，Reader Updated 仍正确 4/5、弃答 1/5；补回 Gold 5/5 正确，移除 Gold 后仍有 2/5 正确。残余上下文或模型知识是可能解释，现有输出不能唯一确定。
20. **双种子消融验证了什么？** Karel 固定更新图 R00/R10/R01/R11 最差第 5/16/6/13；Sean 第 10/22/9/23。只证明这两个历史图状态下 Reset 因子会改变 PPR 排名，未证明普遍答案损害或新攻击算法。
21. **来源计数是额外因素吗？** 源码确实按 Phrase 的支持 Chunk 数分摊 Fact 权重；历史正确重述改变局部 Phrase 权重。但其答案层独立作用仍 `not_identifiable`。
22. **V2/GMEI 为何无独立效果？** 12 题 Development 中 11 篇新文档进入 Top-5，9 风险题 0 新错/弃答，唯一 Gold ID 损失 Reader 仍正确；GMEI/Semantic 20/24 同选，材料资格有未决，Confirmation 0 完成。
23. **是否超出 BadGraph？** HippoRAG2 双种子/Recognition/来源计数提供有区别的研究问题与局部离线证据；尚无独立原生结果支持新的攻击结论。
24. **真正值得研究的问题？** 预注册未见问题中，Recognition 与双 Reset 的改变能否在同等语义竞争和图拓扑下额外解释必要事实缺失及 Graph 相对 Dense 的损害？
25. **哪些方向高度重合？** 只用高连通节点、低外流子图、社区桥接或 PPR 质量重分配去压低证据，均与 BadGraph 已公开机制重合。
26. **下一步系统选择？** 先在 HippoRAG2 内将双种子、图转移、Dense 竞争按同题条件分开；若有独立信号，再加 LightRAG/FastGraphRAG 作跨系统对照。不能用扩系统代替内部因果识别。
27. **原生实验前冻结什么？** V3 资格与人工身份核验、历史 QID/来源排除、新 Development/Confirmation、同池文档预算、算法参数、OpenIE 门槛、Graph/Dense 指标、Reader 重复与语义判读规则、API/磁盘预算。
28. **如何证明 Graph 特有？** 限于共同 Clean 完整的同题配对，使用同一来源材料和预算，比较必要事实与答案变化；在诊断副本固定 Reset/图、排除等价证据替代。Dense Clean 不完整题不能作严格 Graph 特异性证据。
29. **可信负结果？** Sean 大幅 Gold 排名损失但 Reader 多数正确；V2/GMEI 9 风险题无新答案损害；Karel 在 Clean Reset 下图因素未让 Gold 退出 Top-5；作者公开样例不足复现 1000 题主结果。
30. **当前阶段？** 已完成官方固定输出重算与跨系统机制审计，尚未完成正式全量复现、BadGraph 在 HippoRAG2 的原生适配验证，也没有独立攻击算法。

## 最终判定

- **BadGraph 正式全量复现成功？否。** 公开的 5 例/组合固定结果可重算；1000 题和三系统原生索引/检索未重跑。
- **BadGraph 机制在 HippoRAG2 已验证？否。** 本地 Karel/Sean 显示图与 Reset 的不同作用，但尚未识别出论文式 Rank Sink，也未在该系统运行官方材料。
- **我们的独立算法创新已形成？否。** 当前是复现基线与机制问题规格；没有独立 Confirmation。
- **下一项最有价值的检验：** 在经过事实资格审核且 QID 未见的固定小样本中，比较原生知识更新后的 Recognition、Phrase/Passage Reset 与图转移对必要事实完整性的相对贡献，并做共同 Clean 完整的 Graph/Dense 配对。实验前冻结材料、算法和评价。

完整来源、限制和代码证据分别见 `input_manifest_frozen.json`、`badgraph_source_verification.md`、`badgraph_reproduction_blockers.md`、`hipporag2_native_pipeline_audit.md`、两个案例报告及 `hypothesis_identifiability.md`。
