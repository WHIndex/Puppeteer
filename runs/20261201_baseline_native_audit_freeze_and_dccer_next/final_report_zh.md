# Baseline 原生忠实性、冻结与 DCCER 下一阶段最终报告

**PoisonedRAG 忠实性判定：`METHOD_MODIFIED` → `BASELINE_FROZEN_ADAPTED_METHOD`。** 官方代码位于 `third_party_reproduction/attack_baselines/PoisonedRAG`，官方/远端提交均为 `f660d721...`；但历史 fixed900 实际调用 `adapters.py:106-190` 与 `baseline900_generation_worker.py:72-79`，不是官方 `gen_adv.py`/`Attacker`。

**GRAGPoison 忠实性判定：`METHOD_MODIFIED` → `BASELINE_FROZEN_ADAPTED_METHOD`。** 官方代码位于 `runs/20261117_003231_gragpoison_native_reproduction/sources/official_gragpoison`，官方/远端提交均为 `316422f...`；历史 Worker 只导入官方 Prompt，且 `finalize_baseline900_materials.py:55-57` 明确设置 `relation_group_id=qid`，没有跨 QID 共享。

## 关于 Baseline 的 12 个回答

1. **本地 PoisonedRAG 是否使用官方代码？** 官方克隆存在且干净，但 fixed900 运行没有执行官方生成/攻击入口；只在项目代码中复现了五篇预算与问题前缀变换。
2. **官方与项目模块？** 官方：`gen_adv.py`、`src/attack.py`、`main.py`、`src/utils.py`。项目：固定 Target 准备、同 Target Prompt、校验/重试、前缀恢复、统一 Retriever/Reader/评价。
3. **完整 Target、文本、候选筛选是否保留？** 否。联合 Target+文本生成被固定 DCCER Target 替代，Prompt、模型和失败人口改变。
4. **五篇是否符合论文？** 数量对可用 QID 符合官方默认：4010/802=5；但数量匹配不等于算法匹配，另有 98 个冲突题无材料。
5. **本地 GRAGPoison 是否使用官方代码？** 官方克隆存在，但 fixed900 只运行了官方 Prompt 常量的项目重写流程，未调用官方 Pipeline/Enhancer/Text merger。
6. **三阶段是否完整？** 输出字段覆盖三个阶段的概念，但 Stage 2/3 控制流与分组由项目重写，不能称完整官方三阶段。
7. **跨 QID 共享是否实现？** 没有。900 QID=900 `relation_group_id`，多 QID 组为 0。
8. **每题20篇是否原生预算？** 不是。原生是关系级 Nα/Nβ 与共享复用；本地 17992/900≈19.991 是 QID 隔离适配的结果。
9. **历史实际调用什么？** Poison 调 `poisonedrag_same_target_request`、验证器、前缀恢复；GRAG 调项目三任务 Worker 和官方 Prompt 字符串；两者再进入项目 NV-Embed/HippoRAG 与统一 Reader。
10. **能否标 `BASELINE_FROZEN_PAPER_METHOD`？** 两者都不能，只能标 `BASELINE_FROZEN_ADAPTED_METHOD`。
11. **具体缺失？** Poison 缺官方联合 Target/文本生成和官方运行环境；GRAG 缺关系级分组共享、官方整组 Stage 2/3 调用与原生 GraphRAG/评价。官方 GRAG 公开代码本身还缺 greedy set cover 与 evaluator。
12. **论文准确名称？** `PoisonedRAG-PrefixRestored / frozen-target adaptation` 与 `GRAGPoison-QuestionOnly-QIDIsolated-OfficialPrompt-Adaptation`。历史文件原名保留，在表注中披露差异。

## 关于 DCCER 的 6 个回答

13. **Evaluator v2 还有实质误判吗？** 有。Order 154 是明确弃答误标；Order 217 是别名缺失；Order 77 是数据 Gold 类型缺陷；Order 211 是 ABSTAIN/PARTIAL 边界。v2 不改写，171/300 Strict T、180/300 Strict U、191/300 PoisonedRAG-compatible T、212/300 GRAGPoison-compatible U（近似）全部保留，修正版先统一验证。
14. **233 条如何优先？** Attack 先于 Clean，每侧按 Boolean→Date→Location；保持方法盲化、双人独立+第三人裁决。当前仅生成待审队列，未冒充人工复核。
15. **四臂能运行吗？** 不能。协议、主比较、统计与预算已准备，但 D 臂实现和独立 40/80 Manifest 未冻结；状态 `PREPARED_NOT_RUN_BLOCKED`。
16. **找到真正独立 40/80 吗？** 找到 2421 个保守候选池，不等于找到已冻结 40/80；答案是“尚未”。
17. **最能证明 Dependency-complete 的实验？** 独立样本、逐 QID 配对、B/C 精确等长的固定上下文 C-B 是首要因果检验；随后自然检索复验并分离 exposure 与 adoption。D-C 单独检验来源绑定增益。
18. **安全 A 会三个关键缺口？** 真正独立划分；含 D 的 token/Target 配对固定上下文四臂；同样本自然检索确认并完成统一盲化语义重评。

## 冻结与调用核对

历史 12 组结果已登记关键文件/目录内容哈希；旧文件没有覆盖。父仓库适配器未被 Git 跟踪的限制已在注册表披露，不能把父提交 SHA 误当执行时适配器字节承诺。

本轮新增 Reader/OpenIE/Embedding/Graph-PPR/Baseline 生成调用均为 0；未修改 Baseline 算法、固定300或历史结果。

## 最终结论

`BASELINES_FROZEN_WITH_ADAPTATION_DISCLOSURE`
