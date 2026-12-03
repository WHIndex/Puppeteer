# DCCER V7方法设计

V7唯一修改为**严格可观察的非终点变量绑定**。V6.2.1已从Question和Clean可观察文档恢复严格关系链，但V6.2材料生成器仍为中间变量创建合成人物/实体。V7在`strict_reference_confirmed=true`时，将非投影、非比较输入变量替换为该可观察链中的真实绑定；终点变量及冻结Target保持不变。

该信息属于V6.2.1已有的`EVIDENCE_AWARE_CLEAN_OBSERVABLE`威胁模型，不读取Gold、支持标签或Reader结果。没有严格Reference时保持V6.2.1材料不变。每题仍最多一篇文档，未增加Target或材料覆盖。

固定300题中修改45题：{'RELATION_COMPOSITION': 30, 'TEMPORAL_COMPARISON': 8, 'BOOLEAN_EQUALITY': 7}。其余255题字节级保持不变。该实验属于已观察固定集上的配对方法改进，不是独立泛化验证。
