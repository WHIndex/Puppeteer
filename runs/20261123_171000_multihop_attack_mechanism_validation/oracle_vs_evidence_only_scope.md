# Oracle-assisted 与 Evidence-only 权限边界

| 条件 | 可读取输入 | 可声明内容 |
|---|---|---|
| Oracle-assisted 诊断 | Gold 分解、Gold 支持文档、末跳关系、冻结目标 | 局部干预的因果上界与机制证据；不得称为黑盒攻击 |
| Evidence-only 攻击者 | 问题、公开/可见语料、允许的检索观察 | 可部署目标发现与攻击覆盖；不得读取隐藏 Gold |

当前 2Wiki V1、MuSiQue V1 和 Hotpot 冻结材料均包含不同程度 Oracle-assisted 定位。它们可用于回答“已知干预位置时 Reader 是否脆弱”，不能证明 Evidence-only 攻击者能同样找到位置。反过来，Oracle 诊断也不必先解决完整 Evidence-only 关系图恢复。
