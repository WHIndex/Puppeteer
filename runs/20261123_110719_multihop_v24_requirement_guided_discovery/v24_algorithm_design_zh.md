# V2.4算法

QueryRequirementGraph为每跳生成BM25查询；候选中间实体绑定到下一跳检索；Beam宽6、每需求6文档、每状态8扩展、最多20动作。候选边必须保存Observed Relation、Matched Requirement和Source span，最终沿用V2.3严格Admission。
