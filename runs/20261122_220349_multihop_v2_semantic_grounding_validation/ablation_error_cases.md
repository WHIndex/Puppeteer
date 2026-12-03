# 消融错误案例与边界

- Evidence-only Unified Relation输出320/320个可序列化模板，其中清晰关系代理48，语义正确率不可估计。
- 加入Bind后，因主问题不暴露数据集隐藏分解变量，原型对隐式跨跳绑定主动拒绝，不能声称Bind准确率提升。
- Constraint模块只保留词法提示，准确率仍待人工审核。
- Source门将清晰关系代理从48降至26个关系+来源代理，独立减少22；随后因Bind不可恢复，完整多跳接纳为0。这些都不是已证明的错误减少量。
- 所有False Admission指标保持NOT_ESTIMABLE_PENDING_REVIEW。
