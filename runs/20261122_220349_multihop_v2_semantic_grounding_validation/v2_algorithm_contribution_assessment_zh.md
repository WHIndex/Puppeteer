# V2算法贡献评估

工程改进：自然语言规则扩展、统一分母、Schema序列化、审核队列和泄漏测试。这些本身不能称为新算法。

潜在算法贡献：权限隔离的证据依赖恢复接口、显式Bind/Constraint、来源验证和保守Admission。但本轮没有人工语义标签，Relation/Direction/Binding/Constraint/Source Precision及False Admission均不可估计。

Evidence-only得到清晰关系代理48/320、关系+可见来源代理26/320，但因隐藏Bind不可恢复，完整多跳接纳为0/320。Oracle自动可靠代理为126/320；差距反映Gold分解/来源权限和原型能力，不是准确率差。Constraint实现了表示但未验证正确性；Source门在清晰关系集合中独立减少22个无充分可见来源代理。

结论：值得继续独立结构验证，但尚未具备宣称统一方法优于V1的准确性证据。
