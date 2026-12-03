# DCCER自然分布NEW_DEVELOPMENT400划分审计

- 状态：`FROZEN_NATURAL_NEW_DEVELOPMENT_BEFORE_LABEL_ACCESS`。
- 规模：400题；QID Hash：`c9d6c9a69ceb174d652e41e8bd2cce6f11d5dd4f5d4fb4ea677c943fb1d29cd7`。
- 选择规则：在历史集合、平衡开发200和密封300之外的单例anchor组件中，按`SHA256(seed|qid)`自然取前400；没有操作类型配额。
- 操作分布仅在400题冻结后计算：{'BOOLEAN_COMPARISON': 168, 'COMPOSITIONAL_KINSHIP': 104, 'TEMPORAL_SELECTION_OR_COMPARISON': 60, 'SINGLE_CHAIN_RELATION': 63, 'NUMERIC_SELECTION_OR_COMPARISON': 5}。
- 与历史QID、开发200、密封300的QID重叠均为0；与开发200、密封300的anchor组重叠均为0。

## 密封边界

只读取密封manifest中的QID、状态与已冻结anchor组ID。扫描原始数据时，密封QID在访问`question`或`context`前即跳过；没有读取密封问题、上下文、答案或证据字段。

## Gold边界

选择函数访问非密封候选的`id`、`question`和`context.title`以构建anchor组件；`answer`、`evidences`和`supporting_facts`不参与选择、排序或分组。操作分类在Hash选出400题后才运行，因此不影响入选概率。

## 限制

仍要求anchor组件为单例，以严格避免实体泄漏；这会偏向低复用实体。除此之外没有按问题操作、算法覆盖、Clean正确率或攻击结果进行配额或筛选。
