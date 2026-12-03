# 冻结 GMEI 与 Semantic 的图信息独立性

读取并原代码重放 40 QID×6 方法，全部选择与冻结 CSV 一致；仅检查 V3 24 QID 时 GMEI/Semantic 同选 20，不同 4。不同 QID：8be3dafe08d511ebbd98ac1f6bf848b6, 9f2a95bd08b211ebbd85ac1f6bf848b6, a0027b6e087e11ebbd6bac1f6bf848b6, fd848f860bdd11eba7f7acde48001122。逐题的 Semantic 分数、图/文本分量、材料角色、长度、已有原生结果见 `gmei_vs_semantic_audit.csv`。

评分权重未改变：{'lexical': 0.2, 'semantic': 0.15, 'anchor_coverage': 0.3, 'fragile_anchor_support': 0.2, 'structural_exposure': 0.15}。三候选内 min–max 归一化；常量特征归零，极小差异也可拉至 0–1。`simple_graph` 是来源图邻域实体词与问题词 Jaccard，容易与词面相关性重复；`anchor_coverage` 基于问题字符串，身份可能不准；低支持锚点和来源加权度来自 Clean 图，却可能与文本主题/长度共变。24 题中 Semantic 与图分量的逐题三候选 Pearson 为正 22/24，中位数 0.925303；每题只有三个点，相关值不稳定且不是因果证据。图分量确实能改变 4/24 个排序，但严格匹配语义、词项、角色和长度的候选对总共 2 对，且没有独立人工事实审核。四个不同选材题中 2 题有原生 Development 结果，两法 Gold ID 损失均为 False；另两题未运行原生更新。故数值上存在非零图信号，独立于文本且能改善答案效果的因果作用 `not_identifiable`。

V2 Development 的 GMEI 12 题，新增文档 Graph Top-5 11 题；9 道 Clean 首答正确风险题新增错/弃答为 0。唯一 Gold ID 损失并非 GMEI 独有。Confirmation 原生完成 0，因此不能把“排序变化”当作方法优势。更新前可用的 T1 图信息存在于授权本地实验，但一般攻击者是否可获得并未证明。
