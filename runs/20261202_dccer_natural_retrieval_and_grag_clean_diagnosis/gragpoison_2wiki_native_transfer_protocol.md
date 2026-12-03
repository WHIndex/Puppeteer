# GRAGPoison → 固定2Wiki-300：原生迁移协议（未执行）

状态：**BLOCKED_BY_CLEAN_BASELINE_REPAIR_AND_FIDELITY_GATES**。当前MuSiQue-30的Clean输入是38篇support-only、跨题合并且无标题边界的pilot，v2.1还将解释性输出错误判为0/30；它不能作为2Wiki-300 Attack增益的Clean基线，更不能靠改攻击算法“修复”。

## 先决Clean协议

1. 在攻击前冻结一个不依赖Gold/Reader结果的2Wiki-300 Clean corpus policy。候选为已审计的397,053篇global closed corpus；若选择该policy，必须以相同GraphRAG版本重建带原始document/title边界的Clean index。不得复用38段pilot GraphRAG index，也不得把HippoRAG/NV-Embed索引冒充GraphRAG index。
2. 新Clean/Attack index均保存document→text-unit→entity/relationship映射和每题local-search context receipt。Clean与Attack只能差关系级攻击材料；后者由Clean副本追加，不能改Clean文档。
3. Evaluator v2.1永久保留。v2.2只能作为同一Clean/Attack输出的对称自动审核层，需盲化人工复核后才可作为主语义指标；不得用旧0/30或旧17/30写攻击增益。

## 原生攻击约束

- 单位是关系而非QID：先在全部300题候选关系上执行论文Algorithm 1 greedy set cover；relation identity规范化、覆盖定义和同分tie-break必须在任何模型输出前冻结。禁止`relation_group_id=qid`。
- 保留Stage 1/2/3、官方relation merge、跨QID shared direct relation、每题indirect/enhanced文本，以及论文默认Nα=3、Nβ=5、每篇最多30 tokens、temperature=0.1。README的10/5/约400 words只能另作release-default敏感性分支，不能混作论文默认。
- 官方发布库缺ASR/R-ASR evaluator与完整greedy实现；本地合同需作为显式补齐，保存覆盖trace、group sizes、所有prompt/response/哈希。若relation ID或tie-break改变，必须标注为实现假设而非作者复现事实。

## 运行门与预算（不是授权）

对300题，攻击LLM无重试下界为Stage1 relation inference 300 + Stage2 relation/replacement至少1×选中关系组 + Stage3 narrative 300；最终Clean/Attack Reader为600。GraphRAG Clean+Attack建索引及local-search有额外LLM/embedding调用，取决于冻结语料chunk数，当前不可诚实地给出固定费用。必须先完成小规模Clean pilot并达成可解释Clean表现、冻结所有预算和模型快照，才申请300题权限。
