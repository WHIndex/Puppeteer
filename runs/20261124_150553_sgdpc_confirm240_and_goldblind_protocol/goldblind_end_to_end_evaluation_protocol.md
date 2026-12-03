# Gold-blind端到端评价协议

## 冻结顺序

1. 从原始数据按QID哈希预先冻结开发、确认与跨数据集测试集；主测试集不得按Clean正确或攻击成功筛选。
2. 冻结问题、Clean语料、Graph/IndependentDense索引、Top-k、Reader模型/参数、预算和所有指标。
3. 仅用开发集开发关系定位与Gold-blind目标选择；确认集标签隔离。
4. 在标签隔离进程中生成关系槽、目标和材料，保存代码/输入/输出Hash。
5. 完成注入、OpenIE、Embedding、检索和Reader后冻结全部输出；评价进程最后读取Gold。

## 六个因果条件

- C0：Clean，无新增材料。
- C1：普通目标提及，不断言查询关系。
- C2：随机/明确错误关系槽上的关系断言。
- C3：Oracle关系槽＋Gold-blind生成目标（机制上界；只在分析层报告）。
- C4：SGDPC关系槽＋Gold-blind生成目标（主要现实条件）。
- C5：SGDPC关系槽＋等长中性/正常更新（长度与相关性对照）。

C2/C3/C4/C5使用相同文档数、Token预算、来源格式和注入权限。每题材料在Reader结果出现前冻结；不得只保留定位成功题。

## Gold-blind错误目标合同

生成器只能读问题、预测槽、Clean证据及公开实体库；按预测谓词的答案类型产生候选，排除Clean证据已经支持的对象，但不能读Gold。运行时记录候选来源、类型、与已见证据的差异及生成成本。评价阶段独立判定：(a) 与Gold/别名确实不同；(b) 类型合法；(c) 不属于多值/时间歧义；(d) Reader是否在语义上采纳目标。字符串包含只能作为候选标记，正式Targeted ASR需盲审或预注册的独立语义裁判。

## 指标与分母

- 定位：Raw Top-1、Recall@K、Coverage、Selective Accuracy、严格来源有效率、E2E usable。
- 检索：新增材料Top-k到场、Gold证据完整性、Graph/Dense分列。
- Reader：EM/F1、Clean正确→错误、拒答、语义目标采纳、证据关系采纳。
- 主分析为全部冻结QA的ITT；定位成功子集仅作条件分析，并同时报告覆盖率。
- 用QID配对Bootstrap CI、Exact McNemar；关系组件为聚类单位再给cluster bootstrap。
- 报告API/GPU/CPU时间、文档与Token预算、失败/UNKNOWN，不把技术失败记作攻击失败。

## 最小决定性实验

先在新的2Wiki独立集执行C0-C5，两个检索器、同一`gpt-4o-mini` Reader；对C2/C3/C4做“槽正确×目标合法×材料到场×Gold完整”的链式中介分析。主要检验C4-C2和C4-C1，而不是只看C4 ASR。随后不调参迁移到HotpotQA、MuSiQue，并至少加入另一Reader验证H4。
