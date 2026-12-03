# Gold-blind Target生成与质量门

1. Question与Clean标题确定IR，不读取Gold/support/Reader。
2. Reference的每条接受边必须来自唯一标题文档及精确Span。
3. Boolean/Temporal/Numeric必须恢复两个分支并执行EQUAL/ARGMIN/ARGMAX；Reference不严格即弃权，禁止Hash默认yes/no或默认分支。
4. Relation Composition允许保留原来已可执行、内部验证通过的合成反事实链；新修复链若无严格Reference则弃权。
5. 所有输出材料重新执行独立validator；失败Target保留attempt hash但正式候选置空。
