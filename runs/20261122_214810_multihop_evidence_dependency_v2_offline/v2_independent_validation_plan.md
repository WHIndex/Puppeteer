# V2独立验证计划

1. 从未参与规则设计的MuSiQue/HotpotQA QA中按来源组件冻结独立集，保持跳数与答案类型分布。
2. 冻结结构指标：Relation谓词/方向、Bind实体、Constraint类型、Source跨度；攻击结果不得参与筛选。
3. Oracle-assisted与Evidence-only分开运行和报告；前者仅作为上界。
4. 至少双人独立审核并报告一致性；在此之前所有队列保持NOT_REVIEWED。
5. 比较V1规则、V2规则、去Bind、去Constraint、去Source validator；只评价结构和资格预测，不生成攻击材料。
6. 当前Hotpot standard1000和MuSiQue 2413均已用于开发分析，不作为未见最终测试集。
