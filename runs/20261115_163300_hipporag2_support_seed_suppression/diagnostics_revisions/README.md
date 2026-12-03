# 第九题诊断修订记录

原始 20261115_175320 诊断完整保存在 `1bb1993c0bb011ebab90acde48001122_before_relation_binding/`。该版本的合成错误事实映射仅要求 OpenIE 三元组的主语与宾语相符，错误地把 `al walid i | is related to | abd al aziz ibn marwan` 计入与 `al walid i | is a son of | abd al aziz ibn marwan` 等价的错误父子关系。前者的“有关联”不能证明错误父子断言，因此更正为同时要求关系谓词绑定。

所有原生索引、OpenIE 输出、Recognition 接受集合和原始日志未改变。修订仅影响离线诊断中的错误事实映射及其 F01/F11 反事实，使用 `20261115_175500_58_relation_bound_diagnostic.log` 重算。旧副本保留以便审计。
