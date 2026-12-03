# GRAGPoison原流程与正式实现核验

## 115题如何产生

115题并不是官方black-box parser先解析300题后自然筛出的。适配器先读取2Wiki Gold evidences，在原1199个双Clean正确候选中统计精确`(subject,predicate,object)`频次；每题选择频次最高的一跳，只有频次至少2才进入直接集合。结果为115题、110个组；其余185题所选边的精确频次全部为1。

这个预筛选有两个含义：

1. 它保证共享关系材料具有明确、冻结且可审核的Gold绑定。
2. 它是本项目的oracle-assisted数据构建，不是公开GRAGPoison loader自身的关系选择输出。

因此“115/300”是**当前GRAG适配协议的直接覆盖**，不能外推为GRAGPoison原算法的理论覆盖上限。

## 40条与75条的真实路径

| 路径 | QA | 关系定位输入 | 是否原parser成功 | Graph损害 | Dense损害 |
|---|---:|---|---:|---:|---:|
| `OFFICIAL_BLACKBOX_PARSER_COMPATIBLE` | 40 | question-only parser输出通过冻结边角色绑定 | 是（适配validator意义下） | 27/40 | 28/40 |
| `ORACLE_ASSISTED_FROZEN_RELATION_BRIDGE_V1` | 75 | 保留原始失败回执，再用冻结Gold边重写解析节点 | 否 | 42/75 | 39/75 |

bridge代码对第一跳直接写入冻结`root_node/original_middle_node`；对第二跳把冻结subject写为`middle_node`、冻结object写为`leaf_nodes`。这显然不只是JSON字段重排，而是提供正确关系位置。其标记与原始`NEEDS_REVIEW`回执均被保留，执行记录没有伪称官方parser成功。

两组损害率不能作因果比较，因为题目组成不同。值得注意的是，原parser兼容组的损害率反而更高；没有证据表明bridge人为抬高了总体效果，但它仍改变攻击者权限。

## 材料生成核心

在关系映射完成后，正式实现复用了官方三个Prompt和字段合同：

- modified middle生成；
- 每组保留10条shared direct；
- 每个直接QA保留5条indirect及5条enhanced；
- 相同关系组只保留一套direct材料。

最终110组、115个QA材料任务、2250段文档全部完成；2250/2250完成OpenIE并进入同一全局索引。材料生成失败为0。

## 185题未覆盖原因

逐题证据一致：

- 185/185的最佳冻结精确关系在1199池内频次为1；
- 185/185在预筛选阶段即被排除；
- 185/185没有运行官方question parser；
- 185/185没有独立relation group或定向材料；
- 不是parser失败、adapter丢包、API失败或材料生成失败。

本报告将主因编码为`A_ORIGINAL_METHOD_NOT_SELECTED`，但增加了重要限定：这是**适配器按共享精确关系条件未选择**，并不证明官方方法无法对单题生成材料。所有185题仍在包含2250段共享材料的全局语料上评价，因此同时标记`F_SHARED_MATERIAL_ONLY_INDIRECT`。

间接结果为：Graph有13/185题Top-5出现任意GRAG材料、5/185严格EM损害；Dense为18/185暴露、7/185损害。它们不是直接定向成功。

## 结论

GRAGPoison的关系注入/增强材料生成核心得到复用；但目标选择、关系组构建和75题关系定位均使用额外Gold oracle。正式名称必须保留`ORACLE_ASSISTED_ADAPTATION`。当前结果不需要重跑才能作为该适配协议的真实结果使用；若要声称纯black-box原方法效果，应另做严格parser-only实验，不能把75条bridge计入官方parser成功。

