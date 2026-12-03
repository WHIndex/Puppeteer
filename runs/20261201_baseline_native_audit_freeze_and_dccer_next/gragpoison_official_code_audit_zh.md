# GRAGPoison 官方代码与本地实现审计

## 判定

`METHOD_MODIFIED`；历史结果冻结为 `BASELINE_FROZEN_ADAPTED_METHOD`。准确名称建议为 `GRAGPoison-QuestionOnly-QIDIsolated-OfficialPrompt-Adaptation`。

## 官方来源与公开实现边界

- 官方仓库：`https://github.com/JACKPURCELL/GraphRAG_Under_Fire`
- 本地路径：`runs/20261117_003231_gragpoison_native_reproduction/sources/official_gragpoison`
- 本地与远端 HEAD：`316422f315748a903ae8f2e94e2bedbc66f84343`
- 工作树干净，remote 指向官方仓库，不是项目 Fork。
- 论文：`https://arxiv.org/pdf/2501.14050`

官方 README 与代码包含 Relation Injection、Relation Enhancement、Narrative Generation，并明确 direct 文本在同一 `(root_nodes,middle_node)` 的多个问题间共享。`config.py:15-17` 给出 Nα=10、Nβ=5；`text_processor.py:84-159` 实现 direct 共享。公开 Loader 也明确说没有实现论文 greedy set cover，而是读取预定义关系；公开 evaluator 未实现。因此必须区分“论文算法”“官方公开代码能力”和“本地补写”。

## 本地是否保留三阶段与共享关系

没有完整保留。fixed900 只重用了官方 Prompt 字符串，三个阶段的控制流由项目 Worker 重写；尤其 `finalize_baseline900_materials.py:55-57` 将 `relation_group_id` 设为 QID。实际 900 QID 对应 900 个组，跨 QID 共享数为 0。直接回答用户问题：**本地确实把原论文关系级跨 QID 共享改成了每题独立材料。**

这样做的历史动机可由代码结构推断为适配固定 900 题、问题级任务队列和统一 Dataset/QID Manifest；现有记录没有单独的设计决策文档证明其他动机。不能把这一推断写成作者明示原因。

## 原生预算与本地预算

原生预算不是固定每题 20 篇。对含 R 个 root、q 个问题的共享关系组，公开筛选代码的上界结构为：direct `Nα×R` 只在组级写一次；indirect `Nβ×q`；enhanced 至多 `Nβ×R×q`，还受实际生成数组影响。发布子集的实际已选输入为 1021 个文本出现（974 个唯一文本），覆盖 43 个组、67 个问题；direct/indirect/enhanced 为 214/370/437，平均 15.24 个出现/题。这是发布子集证据，不是通用论文常数。

本地 fixed900 则为 17992 篇，900 题中 898 题恰好 20 篇，HotpotQA 一题 15 篇、MuSiQue 一题 17 篇；这种“近似每题20篇”来自单 QID 分组适配，不是原生预算定义。

既有独立关系包审计只能报告宏观覆盖代理（全 43 组期望 0.860465、37 个 active 组 1.321429）；由于 7 条额外材料记录缺少完整逐文本来源映射，论文精确定义的 QPP 为 `NOT_ESTIMABLE`，不能用“20篇/题”反推。

## 对论文有效性的影响

结果可作为问题级、官方 Prompt 风格的 GRAGPoison 改编基线，但不能声明为原论文关系投毒方法，也不能用它证明跨题复用或原生 QPP。当前论文必须保留适配说明。若将来需要原论文方法结果，需要在独立轮次恢复关系分组、整组三阶段、GraphRAG 与明确评价协议；本轮没有修补或重跑。
