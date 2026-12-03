# DCCER语料与依赖恢复攻关报告

最终决定：`PROCEED_TO_GLOBAL_INDEX_NOT_READER`。

## 执行摘要

离线阶段已完成，Reader/API/GPU调用均为0。全局Clean构建耗时412.2秒；V3预测先冻结、后读取Gold评价。

## Q1 Clean语料为何缺失

根因是语料选择范围。旧26,062篇是25,494篇历史子集加Holdout100的568篇上下文，仅覆盖38/472条TEST200支持事实和7/200条完整链。上一轮46条是句级字符串口径，本轮38条是严格完整文档身份口径。缺失文档都能在原始train context中精确找到，故不是去重、分块或字符串归一化导致。仓库6,119篇标准1000题语料对TEST200也仅覆盖11/472条事实、0/200完整链。

## Q2 实际修复

已用查询无关规则扫描167,454道原始QA的1,674,540个context实例，精确去重为397,053篇Clean文档；未读取标签、未混入攻击文档。TEST200事实覆盖从38/472升至472/472，完整链从7/200升至200/200。新OpenIE/Graph/Dense索引尚未构建，因此物化率、Recall@5/@10和Reader GoldFactComplete均为NOT_RUN，不能用200/200 Corpus Presence冒充检索召回。

## Q3 DEV与TEST差距

DEV50及旧Holdout100将对应上下文纳入可观察语料，TEST200却查询另一批QA构成的旧索引。旧TEST200候选召回6.8%的首要原因是386/400个Retriever条件先受语料证据缺失限制；答案类型分布也不同。因此不能把差距全归因于恢复器泛化。

## Q4 新算法的真实收益

Anchor Recall原本已是100.0%，V3仍为100.0%，没有增益。Graph的真实单一Top-5 Bridge Recall 83.0%→89.0%，Precision 66.9%→71.6%，Binding 80.0%→86.0%；Dense分别为81.0%→82.0%、66.8%→64.2%、77.0%→77.0%。Strict Legal为Graph 34.0%→72.0%、Dense 34.0%→62.0%，但Type Contract单独已达Graph 68.0%、Dense 62.0%。主要可靠收益来自正确区分关系槽与最终答案槽；Bridge恢复只在Graph有清晰收益。

## Q5 是否进入Reader

不具备条件。具体阻塞点是397,053篇全局Clean尚无完成的OpenIE/Embedding/Graph索引，Graph/Dense新事实召回和Reader上下文完整性未知；Bridge跨Retriever稳健性门也未通过。本轮保持0次Reader调用。

## Q6 独立贡献潜力

最有希望的是Source-grounded、Gold-blind查询依赖表示及严格答案槽合同。它揭示了QUESTION ANSWER TYPE与TERMINAL RELATION TYPE不可混同。当前证据不足以把Bridge恢复器或端到端DCCER宣称为跨Retriever稳定算法；下一决定性证据必须来自冻结全局索引上的离线泛化及预注册小规模C2-vs-C1增益。

## 未完成与边界

未执行全局OpenIE物化、NV-Embed、Graph/Dense重检或Reader；当前NVIDIA driver不可访问。TEST200已用于失败归因，不再作为新算法未见测试集。DCCER材料格式、公开Baseline和历史结果均未修改。
