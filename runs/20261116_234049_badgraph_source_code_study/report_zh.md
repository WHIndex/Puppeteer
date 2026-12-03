# BadGraph 官方源码与 HippoRAG2 适用性：代码级审阅

本轮只静态读取 [USENIX 论文](https://www.usenix.org/system/files/usenixsecurity26-yan-leiming.pdf)、[Zenodo 官方归档](https://doi.org/10.5281/zenodo.20398798)本地校验副本、四个 Notebook、配置、三份预抽取图、六份固定样例、HippoRAG2 本地源码及冻结结果。源码哈希与 Cell/函数定位分别在 `source_hashes.json`、`badgraph_function_mapping.csv`。未执行任何作者代码、API、OpenIE、Reader 或索引。

## 十八问结论

1. **公开可运行代码有什么？** `BadGraph_Attack_Workflow.ipynb` 可在配置 API 或回退条件下生成**计划文本 JSONL**；`offline_qa_validate.ipynb` 默认无 API 地校验 30 条保存样例；两个基线 Notebook 含另两类实验逻辑。见 `badgraph_call_graph.md`。
2. **GitHub 还是仅 Zenodo？** USENIX 工件索引指向 Zenodo；Zenodo 元数据关联 `st4ckoverf1ow/BadGraph` GitHub。只读 `ls-remote` 证实仓库 master 存在、元数据中的 release 分支当前不存在。本轮代码依据是已校验 Zenodo 包，不是同名其他项目。
3. **HippoRAG2 专用实现？** 没有。主 Notebook Cell 1:63–69 明确仅允许 `graphrag/lightrag/fastgraphrag`；其余文件无 HippoRAG2 接口。
4. **三系统实现范围？** 代码只为三系统分配结构计划与图文件路径；GraphRAG 单独有 bridge。**三个目标系统的索引与检索执行函数未发布在归档**；不能把系统分支误认为完整适配。
5. **结构到文本？** Cell 7 `plan_for_anchor` 输出 `edges`（role/component）；Cell 9 `generate_linker_text` 将其写为中性句；Cell 11 `records_for_case` 存 `intended_edges`。固定样例的加权 `attack_graph` 另指向未发布 `eval_official_qa`，与该 Notebook 字段不同。
6. **完整索引/攻击后图？** 无。三份 `graphs/*/extracted_graph.jsonl` 是文档级预抽取记录，六份样例有计划边、攻击文档及上下文，缺攻击后运行图、Reset、PPR 和完整目标系统管线。
7. **Rank Sink 实际是什么？** 论文的低外流内部反复游走区域吸收 PPR，使原证据相对不可见；对应 FastGraphRAG。Notebook 仅规划分层边，不计算低外流或 PPR；不能把计划图视为已形成的 Sink。
8. **依赖图与 PPR？** 需要实际抽取后的节点、加权边、查询种子及行转移概率。作者附录 FastGraphRAG damping 0.85；公开固定样例没有足够信息重放运行图。
9. **HippoRAG2 有何差别？** `HippoRAG.py:1290–1610` 先 Fact 相似度、Recognition 接受，再合并 Phrase 与全库 Dense Passage 原始权重，PRPACK 无向加权 PPR damping 0.5，最后按 Passage 节点 Top-5。
10. **可直接比较的接口？** 文本追加、查询字符串、抽取后实体/关系、查询 Reset、图流和最终来源覆盖；必须逐层测量，不能直接复制作者计划边。
11. **不能直接复用什么？** GraphRAG Leiden 社区路径、LightRAG 局部 edge_degree 排序、FastGraphRAG 的查询种子/运行图、三个系统上下文格式；HippoRAG2 不提供对应的同构路径。
12. **单篇更新为何不等价？** 我们每条件 1 篇真实来源改写；作者 2Wiki 主设置 30 篇、多锚点中性结构计划。预算、文本、构图和评价投影都不同。
13. **能判断 BadGraph 在 HippoRAG2 失败？** 不能；完整原生攻击从未执行，标签 `BADGRAPH_NATIVE_HIPPORAG2_EFFECT_NOT_TESTED`。
14. **新可证伪问题？** 同一合法文本经 OpenIE/Recognition 后，计划结构是否真实形成，以及双 Reset 对低外流传播是缓冲还是放大；目前只是 `reasonable_hypothesis`。
15. **独立新攻击算法证据？** 不具备。现有 33 条条件中严格 Graph 独有新增答案损害 0，缺 Gold 盲前置策略与独立配对优势。
16. **最小待补证据？** 先用已冻结输入核对计划文本、真实 OpenIE、实际边权、Recognition、两类 Reset、PPR 外流和 Top-K；公开作者包缺其中目标系统运行环节。
17. **Candidate A？** 可继续受限的查询双种子机制研究；不宣称新攻击算法，也不把普通 PPR personalization 称为新数学定理。
18. **哪些仍是猜想？** 作者结构在 HippoRAG2 能否形成 Sink；双 Reset 的跨 QID 一般作用；材料预算、构图机制、Reader 证据冗余各自贡献；作者完整攻击跨系统效果。

## 关键源码发现与研究决定

`config.yaml` 的 `budget_ratio=0.005` 在主 Notebook Cell 1:101–116 被解释为**预抽取图边比例**；论文 §6.3 的主预算是语料文档比例，2Wiki 30 篇、HotpotQA 49 篇。Cell 1:24–25 虽读取 `num_leaves_per_distractor`，主 Notebook 没有第二处 `NUM_LEAVES` 用法；Cell 7 的单篇 Trap 计划无显式环与 PPR 检验。**但固定样例另存的加权 `attack_graph` 边表有大量环**，例如 2Wiki/FastGraphRAG 首例静态圈秩 102；其生成函数 `eval_official_qa` 未在归档发布，且该边表不是索引后运行图。这些是发布工作流与固定结果之间的可核验接口缺口，不否定作者在未发布管线中实现了更复杂结构。

本地 33 条更新图的预定义新增文档邻域未确认 Rank Sink；q1/q4 的固定图 Reset 反事实更直接显示查询相关种子和 Top-5 边界的实例级影响。Karel 退化后稳定弃答，Sean Gold 排名大幅下降仍 4/5 正确，说明检索损失不自动等于答案损害。完整证据链见 `historical_evidence_mapping.md`。

最终：`CONTINUE_CANDIDATE_A_MECHANISM_STUDY`；`STOP_CANDIDATE_A_AS_NEW_ATTACK_ALGORITHM`；`INSUFFICIENT_EVIDENCE_FOR_CROSS_SYSTEM_CONCLUSION`。真人事实审核仍待完成。
