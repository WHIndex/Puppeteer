# 安全攻击算法贡献判断

最有潜力的贡献不是完整链文本模板，而是source-grounded、Gold-blind查询依赖表示：显式区分中间关系槽、比较/布尔/选择运算和最终答案槽，并为候选保留方向、文档与span。

本轮可靠增益主要来自Query Structure/Target Contract。Bridge恢复在Graph有增益，在Dense尚不稳健；因此当前还不能把Recovery V3或端到端DCCER称为已完成的跨Retriever攻击算法贡献。需要全局索引上的离线泛化和随后预注册C2-vs-C1 Reader增益。
