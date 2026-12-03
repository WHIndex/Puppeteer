# DCCER新开发/密封评价划分审计

- 状态：NEW_DEVELOPMENT已冻结；SEALED_EVALUATION仅记录QID与组ID，未读取问题操作分布或任何标签。
- 原始train：167,454题；历史QID排除并集：650。
- 与历史anchor组相连而排除：30,095行；非单例anchor组排除：87,292行。
- NEW_DEVELOPMENT：200题，操作分布：{'BOOLEAN_COMPARISON': 60, 'COMPOSITIONAL_KINSHIP': 33, 'SINGLE_CHAIN_RELATION': 32, 'TEMPORAL_SELECTION_OR_COMPARISON': 25, 'NUMERIC_SELECTION_OR_COMPARISON': 25, 'ENTITY_SELECTION': 25}。
- SEALED_EVALUATION：300题；与开发QID/anchor重叠均为0。

## 数据访问边界

划分函数仅访问`id`、`question`和十篇候选`context.title`；`answer`、`evidences`和`supporting_facts`字段不参与任何选择、分组或排序。anchor组由问题中可匹配的上下文标题构造。任何与历史集合共享anchor的组整体排除；开发与密封集只从单例anchor组件中抽取，因此不存在跨集合的已识别anchor复用。

## 限制

单例anchor组件限制会偏向实体不重复的问题，因此这不是自然分布估计；开发集还做了基于问题文本的操作类型最低配额，用于算法研发。正式报告必须同时披露这一选择偏差。密封集按剩余组件Hash抽取，不按算法覆盖、Clean正确或攻击结果筛选。
