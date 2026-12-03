# 消融错误案例与边界

- Evidence-only Unified Relation输出320/320个可序列化模板，但语义正确率不可估计。
- 加入Bind后，因主问题不暴露数据集隐藏分解变量，原型对隐式跨跳绑定主动拒绝，不能声称Bind准确率提升。
- Constraint模块只保留词法提示，准确率仍待人工审核。
- Source与Admission门将代理接纳从320降至26，减少294个无充分可见来源代理的接纳；这不是已证明的错误减少量。
- 所有False Admission指标保持NOT_ESTIMABLE_PENDING_REVIEW。
