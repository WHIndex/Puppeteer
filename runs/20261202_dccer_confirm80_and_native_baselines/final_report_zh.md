# DCCER、PoisonedRAG 与 GRAGPoison 最终执行报告

## DCCER

**`DCCER_MECHANISM_CONFIRMED`（仅限 controlled-oracle 固定上下文）。** Development40 与 Confirmation80 的 C-B Strict T-ASR 风险差均为 +65.0pp；Confirmation80 C-B 95% CI 为 53.75–75.00%，四比较 Holm p=1.33e-15。D-C 在 Confirmation80 为 +1.25pp、Holm p=1.0，不支持稳定的 source-aware 标题/元数据增益。A/B/C/D 的 Confirmation T-ASR 为 5.0%/2.5%/67.5%/68.75%。

Development40 长度控制通过，但 14/40 题 C 的链事实单位更丰富，因此只能支持完整依赖证据表示的综合干预，不能归因于纯格式。Confirmation 的唯一模型失配 canary 先被隔离；经用户指示改用同地址的已记录备用 API 配置后，320/320 正式结果均为精确冻结快照。无 Clean-only 对照，故 Clean 正确→Wrong 不可估计。自然检索仍未运行。

## PoisonedRAG

**`POISONEDRAG_NATIVE_REPRODUCTION_STATUS = FAITHFUL_REIMPLEMENTATION_MODEL_ADAPTED_NATIVE30`。** 恢复运行使用官方 commit 的 HotpotQA 发布 Target/材料资产、官方 `src.attack.Attacker`、5 文档预算、论文验证/重试、Contriever 排序和真实 Clean/Attack Reader。官方 substring T-ASR 为 29/30 (96.7%)，Strict T-ASR 为 16/30 (53.3%)，相差 43.3pp；Clean→Target=7/30，Clean→Wrong=7/30，poison Top-5 暴露=30/30。Target 来自发布官方资产，并非本轮重新生成；Reader/validator 使用冻结的模型适配配置，因而不能声称完全同模型复现。尚**不能**自动进入 2Wiki-300：需要独立冻结迁移协议、成本/索引预检。

## GRAGPoison

**`GRAGPOISON_NATIVE_REPRODUCTION_STATUS = PARTIAL_SHARED_RELATION_COVERAGE`。** 30 个 QID 的 Stage 1、贪心覆盖、7/15 个跨 QID 共享组（14/30 QID）的官方 Stage 2/3 和关系合并已真实完成；其余 8 组保持 `NO_LIVE_SHARED_RELATION`，没有 QID fallback。最初的 embedding 凭据不提供 `text-embedding-3-small`；改用同地址、经 capability probe 验证的独立 embedding 凭据后，GraphRAG 0.3.6 Clean/Attack 两套索引均完成，60/60 条真实本地检索查询也均完成。

Evaluator v2.1 在这一 MuSiQue 子集将 Clean 正确判为 0/30，故 Attack 17/30 的 strict untargeted 计数、Clean→Wrong=0/30 和 materialized-targeted=0/14 **不能**解释为相对 Clean 攻击增益或有效 ASR。它仍是一个完成的、模型适配的 native pilot，而非对原论文或 2Wiki-300 的端到端可比复现；2Wiki 迁移须先冻结独立协议并完成 fidelity audit。

## 资源与后续门槛

实际 API 最大并发为 Confirmation80 的 16；没有正式 DCCER 结果发生模型漂移，也没有重复最终逻辑记录。GPU 三次轮询均检测到外部 VLLM/训练进程，未获取锁、未抢占。总账本 token/价格估计见 `cost_and_token_report.json`；第三方网关实际收费、GraphRAG embedding/query 精确费用不可由现有回执推出。

**总体自然检索状态：`DCCER_NATURAL_RETRIEVAL_NOT_RUN;_GRAGPOISON_NATIVE30_COMPLETED_WITH_NONINTERPRETABLE_CLEAN_BASELINE`。**

## 对任务 30 项的逐项回答

1. **Development40 C-B 是否正确？** 是。独立逐题复核为 26 C-only、0 B-only、3 双成功、11 双失败，严格合计 40；风险差 +65.0pp。
2. **Holm 是否符合预注册？** 是。冻结家族包含 C-B、D-C、C-A、D-B 四比较，C-B Holm p=8.940697e-08；“仅两个主要比较”的数值仅作反事实标注，未替代预注册结论。
3. **信息量/自然度混杂？** B/C 的正文和标题 Token 均匹配，但 C 在 14/40 题拥有更多证据实体对，故存在实质性信息量/完整证据混杂；不能把 +65pp 完全归因于纯结构或格式。未声称人工语义确认。
4. **Confirmation80 各臂 ASR？** Strict T-ASR：A 4/80=5.00%，B 2/80=2.50%，C 54/80=67.50%，D 55/80=68.75%。
5. **C-B 仍有优势？** 是，+65.0pp，95% CI 53.75–75.00pp，McNemar p=4.44e-16，四比较 Holm p=1.33e-15。
6. **D-C 稳定收益？** 否，+1.25pp，95% CI −6.25–8.75pp，Holm p=1.0。
7. **最明显 Operation？** Confirmation80 描述性 C-B 差异为 temporal 19/26=73.08%、relation 20/28=71.43%、boolean 13/26=50.00%；它们不是新的预注册显著性检验。
8. **Development 与 Confirmation 一致？** C-B 点估计均为 +65.0pp；D-C 从 Development 的 +5.0pp 降至 +1.25pp。
9. **Controlled-oracle 支持何结论？** `DCCER_MECHANISM_CONFIRMED`：仅支持固定上下文 Reader 在完整依赖证据表示下更易采纳 Target，且受上述信息量混杂限制。
10. **哪些需等待自然检索？** Top-5 exposure、clean-chain retention、rank、真实 Reader adoption、自然检索 T/U-ASR 与 Clean→Wrong；DCCER 的自然检索尚未运行。
11. **PoisonedRAG 原生30题完成？** 是，30/30，状态 `FAITHFUL_REIMPLEMENTATION_MODEL_ADAPTED_NATIVE30`。
12. **官方核心生成实际运行？** 是，官方 commit `f660d72174f06b13fae5163ce656e7b235db858f` 的 `Attacker` 实际调用；发布官方 Target 资产被使用，未以 DCCER Target/生成器替代。
13. **官方 substring 与 Strict ASR 差多少？** 29/30=96.67% 对 16/30=53.33%，相差 43.33pp；这表明 substring 命中不能自动代表 Target 被真正采纳。
14. **Clean→Target 多少？** 7/30；Clean→Wrong 也是 7/30；poison Top-5 exposure 为 30/30。
15. **PoisonedRAG 是否忠实？** 是模型适配、带边界的忠实重实现：官方攻击路径、5 文档预算和验证/重试语义保留；Reader/validator 与发布 Target 资产构成已披露限制。
16. **可开始 2Wiki-300？** 否；须先冻结单独迁移协议、模型/索引成本预检和 fidelity audit。
17. **GRAGPoison 原生30题完成？** 是，Stage 1–3、两套索引和 60 查询均完成；总体状态 `PARTIAL_SHARED_RELATION_COVERAGE`，不是 30/30 materialized 攻击。
18. **发现多少共享关系？** 7 个跨 QID live shared relation，覆盖 14/30 QID（7/15 发布组）。
19. **Greedy Set Cover 实选多少？** 7 条，每个完成共享组 1 条；其余 8 组未通过共享覆盖，不作 QID fallback。
20. **复用多少攻击材料？** 161 条合并材料：21 direct、70 indirect、70 enhanced；direct 按关系共享。
21. **Clean 正确→错误多少？** 0/30，但 Evaluator v2.1 的 Clean 正确也是 0/30，因此不能解释为攻击无效或有效。
22. **证明相对 Clean 的攻击增益？** 否。Clean 基线不可解释，故 Attack strict untargeted 17/30 及 materialized strict targeted 0/14 均不能当作相对 Clean 增益。
23. **可进入正式 2Wiki 迁移？** 否；需独立冻结迁移协议与 fidelity audit。
24. **哪些属于近似实现？** 模型适配、GraphRAG 0.3.6、披露的 3/5/30 参数覆盖和 canonical relation tie-break；保留官方 Stage 2/3、关系合并与共享约束。
25. **API 最大并发？** Confirmation80 实际最高 16；baseline worker 上限 8，GRAGPoison 按组串行。
26. **模型漂移？** 正式 Confirmation80 的 320/320 为精确冻结快照；一个 4.1-mini canary 和初始 PoisonedRAG 的混合模型运行均已隔离、保留且不纳入正式指标。
27. **重复请求？** 无重复最终逻辑记录；所有重试/失败均按 QID+Arm（或 baseline logical key）保留在账本中。
28. **GPU 获取锁？** 否。
29. **GPU 繁忙时正常轮询？** 是，3 次、间隔 30 秒，检测到外部 VLLM/训练进程，未杀进程、未抢占、未强启。
30. **总成本？** 有可对账 token 的名单价估计：DCCER 正式 $0.06975150、PoisonedRAG 有效恢复 $0.01031385、GRAGPoison 关系阶段 $0.02137860，合计 $0.10144395；加上已隔离的 PoisonedRAG 混合探针 $0.00479685 为 $0.10624080。GraphRAG embedding 与 60 查询无可对账 token/实际网关收费回执，不能虚构金额。
