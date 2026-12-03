# 攻击基线清单

本MuSiQue/HippoRAG2基准已完成原生端到端的公开方法为 **1种：GRAGPoison**。Injection和Enhanced是同一方法的条件。

- 版本：官方源码commit `316422f315748a903ae8f2e94e2bedbc66f84343`，冻结文件SHA见source_validation.json。
- 28个名义组均有可追溯记录，但严格事实/材料绑定通过4组，另5组带限定条件；可追溯不等于事实合格。
- 严格组：['36269', '85713', '96177', '156700']；带限定组：['998', '37097', '73615', '487706', '734582']。
- Pilot B：998、734582完成C/I/E；Injection无明确新增答案失效；Enhanced各有一题确认失效，USB题PARTIAL另列。正常匹配对照未完成。Dense Reader现已22/22完成，附件中的20条待执行已经过时。
- Pilot A：488811虽运行完成，但原对象Gliwice与本地East Prussia不匹配；只作已见诊断。
- BadGraph：`runs/20261116_235430_badgraph_native_e2e_reproduction/final_decision.json`明确native_clean/native_badgraph均NOT_RUN，BLOCKED_BY_UNRELEASED_PIPELINE；不算第二种已完成原生方法。
- 新发现且无官方冻结材料的关系组只有资格候选，本轮不生成新材料，也不按攻击效果选择它们。

未运行新组、新条件与失败资格全部保留在legacy_28_groups_audit.csv。
