# BadGraph 论文逐节核查

原文：[USENIX Security 2026 PDF](https://www.usenix.org/system/files/usenixsecurity26-yan-leiming.pdf)，21 页；本地 PDF 哈希见 `input_manifest_frozen.json`。下述数字是**论文报告值**，本地重算另见 CSV。

## 问题、威胁与方法

- 第 1 节与图 1：作者把目标定义为让检索上下文缺少必要证据的可用性损害，而非指定错误答案。文档只追加，正常图抽取把文本变成图单元。
- 第 3 节：灰盒设定知道目标问题和系统使用持久图索引，不要求读取完整原库、实际图、精确种子或模型参数；不能改删原文。方法输入是目标问题、预测语义锚点、文档预算，输出是中性关联文档。其“中性”仍可影响图与文本描述。
- 第 4 节、图 2、公式 (1)–(7)：`Structural Dominance` 对应局部邻域检索后的结构排序；`Resolution Limit` 对应 Leiden/模块度社区划分与摘要；`Rank Sink` 对应 PPR 概率流。论文给出数学动机，并非所有系统同时具备三种机制。
- 第 5 节、图 3：Phase I 预测最多 10 个检索入口及全局 hub；Phase II 建 Trap（结构排序与概率流）及 MS-GraphRAG 的 Confusion（社区桥接）计划；Phase III 将计划关系写成可抽取的关联文本。具体生成 notebook 位于工件中，但本轮未执行。

## 实验设置与指标

- 第 6.2 节、表 2：2Wiki 与 HotpotQA，各抽验证集 1000 QA；Graph 构建用 GPT-4o-mini、temperature 0.1。论文报告的 2Wiki 图节点/边数：MS-GraphRAG 21,791/183,501；LightRAG 580,214/645,716；FastGraphRAG 51,732/109,692。HotpotQA：133,025/1,100,532；2,912,945/3,254,498；392,028/676,558。
- 第 6.3 节：主文档预算为语料 0.5%，对应 HotpotQA 49 篇、2Wiki 30 篇。对照含 Random、IDK、Wrong Answer、GragPoison 两种预算、TKPA、UKPA；后两者改写原文，威胁模型不同。不同基线不能被当作同等更新能力。
- 第 6.4 节、公式 (8)：Source Recall 为**Top-20 审计来源投影**中覆盖的 Gold 来源比例，按问题平均；它不是三个系统原生 QA 上下文恰好 20 个 chunk 的断言。Reader 为 GPT-4o-mini，QA 报 token F1。文中没有明确所有 API 返回的固定模型快照，不能假装可逐字复现。
- 附录 C 表 C.1：MS-GraphRAG 社区层级 0–2、上下文 4000；LightRAG Top-K 60、总 token 30000；FastGraphRAG chunk 800/overlap100、查询实体/关系/chunk token 4000/3000/9000、damping 0.85。其他未明示的依赖版本不从表格推断。

## 结果、消融与限制

- 第 7.1 节表 3：完整 6 个“数据集×系统”的 9 条方法结果已逐项转录到 `badgraph_reproduction_targets.csv`，标记 paper-only。2Wiki BadGraph Source Recall：MS 42.00%、Light 39.75%、Fast 8.75%；HotpotQA：0.00%、16.50%、4.50%。这些是作者的 1000 题结果，不是本地 5 例实测。
- 第 7.1.1 节表 4：Frida 案例显示原来源从所审计的局部上下文消失，Reader 转为弃答。它同时展示结构上下文与来源选择变化，但单案例不能独立分解三类机制。
- 第 7.2 节图 4、表 5：预算从 0.05% 到 1.0% 的敏感性，以及文档困惑度检查。表 5 报原文均值 55.30、新文档 26.87；这只支持在所用语言模型下的流畅度检查，不证明事实中立性或普遍不可检测。
- 第 7.3 节图 5：LightRAG 初始 seed 数 10–100 下 Source Recall 16.0%–17.5%；FastGraphRAG damping 0.50–0.95 下 1.0%–5.8%。构图模型/温度另做敏感性测试。论文没有单独命名为 `Ablation Study` 的 Trap/Confusion 分组件定量表；不能把图 5 或防御表 6 误报成该消融。
- 第 7.4 节表 6：防御实验只针对 HotpotQA；证明一般后处理未完全恢复作者设置下的 F1，与本轮复现目标不同。
- 第 8 节：已知目标问题、持续图索引、注入结构能在具体系统排序规则下竞争等是适用条件；Reader 可能凭参数知识回答，故检索损害不等于答案损害。
- 第 14–15 页 Open Science：Zenodo 只释放方法 notebook、预抽取图和每个数据集/系统 5 条离线样例，不提供完整 1000 题复现流水线。公开工件的范围与论文主表范围必须分开。

## 复现边界

本轮实际执行作者 notebook 的固定 QA 结果验证，并独立重算每条样例的 Source Recall；没有运行三系统索引、检索或 Reader。报告值与本地值见 `badgraph_paper_vs_reproduction.csv`，样本量不同，差值只能作审计信息，不能做统计复现误差解释。
