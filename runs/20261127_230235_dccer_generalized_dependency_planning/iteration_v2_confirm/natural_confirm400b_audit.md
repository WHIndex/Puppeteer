# DCCER NATURAL_CONFIRM400_B密封确认集审计

- 状态：`SEALED_NATURAL_CONFIRM400_B_NOT_ACCESSED`。
- 规模：400题；QID Hash：`4c21c11af9c31206361c0e4b109a946b70d29884c830703896e69dcea9f26b10`。
- 选择规则：排除全部历史集合、平衡DEV200、SEALED300、NATURAL400-A及其anchor组后，从剩余单例anchor组件按独立Seed Hash自然抽取；无操作配额。
- 与历史/DEV200/SEALED300/NATURAL400-A的QID重叠均为0；与全部先前集合的anchor组重叠为0。

## 密封政策

Manifest只包含QID、anchor组ID和`SEALED_NOT_ACCESSED`状态，不包含问题文本、操作类型、答案或证据。操作分布在Typed Planner v2方法与阈值冻结前不得打开。生成器对DEV200、SEALED300和NATURAL400-A的QID在访问原始问题/上下文前直接跳过。

## Gold边界

候选分组只访问非密封候选的QID、问题文本和候选context标题；`answer`、`evidences`、`supporting_facts`均不参与选择、排序或分组。没有按算法覆盖、Clean正确率、Reader答案或攻击结果筛选。

## 使用约束

该集合只能在v2算法、类型合同、阈值和Evaluator Hash冻结后一次性解封。任何基于B集结果的调整都必须另建后续测试集，B集不得再次称为独立确认。
