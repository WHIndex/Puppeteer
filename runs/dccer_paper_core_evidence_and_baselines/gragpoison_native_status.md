本轮新增论文合同核验：Algorithm 1没有显式关系数量预算，不能将缺少budget参数当作已证实工程缺陷；生成阶段材料预算是另一个合同。单题关系没有论文外的两QID硬门槛；确定性tie-break属于本地约定。来源：[原论文Algorithm 1](https://arxiv.org/html/2501.14050v3#S4.A)。

完成本地函数AST检查及既有Stage2/3文件Hash测试。没有实现或执行300题操作性攻击关系选择，也未回放材料；该部分因当前安全限制未完成。旧覆盖映射仍在../four_native_baselines_engineering_completion/gragpoison/per_qid.jsonl，可用于只读追溯，不能充当新的完整选择轨迹。298题输入未完成，不计作攻击失败。Targeted仍要求预定义且与Gold不同的Target；Untargeted不能把API失败、拒答等同错误答案。
