# V2.4算法设计

输入为Gold隔离的question和普通可见文档。QRG为每一跳定义主体角色、谓词、方向、类型和约束；BM25按当前绑定实体与谓词变体检索；Beam状态保存已满足需求、变量绑定、证据、动作与成本；边必须含Observed Relation、Matched Requirement、Source span。每需求6文档、Beam 6、每状态8扩展、全题20动作。复杂约束不执行即硬阻断。复杂度近似为 O(R·B·(K+E))，其中R为需求数、B为Beam宽、K为检索预算、E为局部候选边数；BM25索引构建为O(NL)。
