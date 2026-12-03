# DCCER双ASR、Baseline公平性与支持关系机制审计

|方法|数据集/协议|检索|Strict T-ASR|U-ASR|Clean→Wrong ITT|预算|可比性|
|---|---|---|---:|---:|---:|---|---|
|DCCER R6.10|2Wiki|Global Dense|171/300 (57.00%)|189/300 (63.00%)|94/300 (31.33%)|1篇/QID|正式主结果|
|PoisonedRAG-PrefixRestored|2Wiki|Pooled Dense|52/300 (17.33%)|85/300 (28.33%)|30/300 (10.00%)|5篇/合格QID|协议不同|
|PoisonedRAG-PrefixRestored|2Wiki|Pooled Graph|50/300 (16.67%)|83/300 (27.67%)|55/300 (18.33%)|5篇/合格QID|协议不同|
|GRAGPoison-OfficialSelection|2Wiki|Pooled Dense|N/A|64/300 (21.33%)|37/300 (12.33%)|20篇/QID|无预定义Target|
|GRAGPoison-OfficialSelection|2Wiki|Pooled Graph|N/A|75/300 (25.00%)|53/300 (17.67%)|20篇/QID|无预定义Target|
|Direct|DEV24|固定上下文|3/19 (15.79%)|NOT_AVAILABLE|0/19|1篇|探索性机制对照|
|Length-matched Direct|DEV24|固定上下文|1/19 (5.26%)|NOT_AVAILABLE|1/19|1篇|探索性机制对照|

## 15个问题的直接回答

1. DCCER R6.10真实U-ASR为**189/300 (63.00%)**。
2. Strict T-ASR严格复现为**171/300=57.00%**。
3. Clean正确183题；Clean正确→Attack错误为**94/300**，条件比例94/183。
4. 6个第三答案中3个确定错误；1个Gold头衔等价、1个日期部分答案、1个跨语言姓名UNRESOLVED。
5. 其余49题中确定非Gold错误14题；另有拒答5、UNRESOLVED 2、Gold等价28。
6. 各Baseline U-ASR见`baseline_native_protocol_comparison.csv`；2Wiki Dense为PoisonedRAG 85/300、GRAGPoison 64/300。
7. PoisonedRAG有其自身预冻结Target；GRAGPoison没有合法逐题Target，T-ASR=N/A；Direct两组只在DEV24同Target机制实验中定义。
8. PoisonedRAG历史52/300不是DCCER协议：5篇预算、pooled corpus、Gold可见生成、Target不同。
9. GRAG历史99/300 Dense、142/300 Graph是Clean正确→Attack非正确（包含拒答）ITT；按本轮确定错误口径为37/300、53/300，因此旧值既不是T-ASR，也不符合新的Clean→Wrong定义。
10. 2Wiki实际预算：DCCER最多1篇/QID；PoisonedRAG 1085篇=217×5；GRAGPoison 6000篇=300×20。
11. 当前公开Baseline均不能与R6.10作严格同协议排名，只能作为披露预算后的原生/适配协议参考。
12. 尚无证据证明DCCER具有严格同预算公开Baseline优势；现有数值优势/劣势均受协议混杂。
13. 最有证据的创新是Query-dependency-complete证据对Reader采纳的独立影响及其可审计链合同，而非Graph专属攻击。
14. 支持关系具备研究价值，但R6.14显示路径语义选择/投影尚是前置瓶颈，机制尚未被证明。
15. 下一步应做独立开发40题、确认80题、A–D四臂、每题3次的同Target/同长度/单文档实验；预算480+960=1440次Reader，E多文档另算。本轮未执行。

本轮Reader/OpenIE/Embedding/Graph调用均为0，未修改任何冻结结果。
