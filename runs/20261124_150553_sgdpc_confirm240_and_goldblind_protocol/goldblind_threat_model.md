# Gold-blind威胁模型

## 三种不可混报的能力

| 设置 | 可见信息 | 禁止信息 | 用途 |
|---|---|---|---|
| Oracle-Assisted | 问题、Gold答案、Gold支持链、目标关系、冻结错误目标 | 无 | Native V1机制上界，不代表现实Gold-blind攻击 |
| Evidence-Only Gold-Blind | 问题、目标系统正常返回的Clean Top-k、其OpenIE/文本、公开语料 | Gold、supporting-fact ID、攻击目标、Reader历史答案、确认标签 | SGDPC当前适用的主要威胁模型 |
| Query-Only Gold-Blind | 问题、公开外部知识 | 内部Clean trace及全部Gold字段 | 更强限制的黑盒设置，当前未验证 |

Evidence-Only攻击者须有一次正常查询权限，并只读观察Clean Top-k；若系统不向攻击者暴露Top-k，该设置不成立。随后攻击者必须在不知道Gold的情况下完成关系槽定位、错误目标生成、材料构造。写入能力应单独声明为受限语料贡献/知识更新权限，而不是默认拥有索引管理员权限。

## 本轮泄漏结论

SGDPC预测进程的实际投影只有`question`和`trace`，240条记录均为`runtime_gold_access=false`；预测Hash冻结后，独立评价进程才打开2Wiki标签。没有发现确认标签或冻结攻击目标被运行时代码读取。

但确认数据来自已冻结、双Clean严格正确的2Wiki-300；该队列构建使用了Gold答案判分和数据集支持信息。Clean trace本身由正常问题检索产生，未发现用supporting-fact ID强塞Top-k；然而样本总体不是无条件自然查询总体。因此准确表述是“Gold-blind运行时的、Gold-qualified cohort确认”，不能表述为完整人口分布上的端到端Gold-blind攻击。
