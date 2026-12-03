# 证据路径继续模型：算法与可识别性边界

## 问题与输入

对查询 (q)、共享关系组 (g)、Gold 证据图 (G_q) 和与之并存的竞争关系，分别定义：

- (A_q\in\{0,1\})：Reader 回复中是否**可观察地**采纳竞争关系；混合断言或不可判定不进入二元拟合。
- (S_q)：采纳竞争边后，从当前实体到所问答案的剩余关系路径在已给文档中是否闭合。这是**证据图的结构状态**，不代表 Reader 实际走过该路径。
- (Y_q\in\{\text{CORRECT},\text{INCORRECT},\text{ABSTAIN},\text{UNRESOLVED}\})：最终答案。正确包括在 Reader 回复生成前冻结的 Gold 别名；明确错误须有可审核的竞争末跳和不同竞争端点；拒答单列，其余保守为未决。

模型输入只读旧的真实 C0/C1/C2 检查点、人工关系采纳片段、Gold 原文证据、冻结 Split A，以及固定哈希的 Split B。当前新合成数据和符号图均**不进入训练**。

## 三层算法

1. **关系采纳层**：同关系组在开发部分有标签时，预测概率为该组的开发采纳均值。未见组使用按谓词缩向开发总体率的估计。这是强经验基线的保留，不声称新采纳建模贡献。
2. **路径继续层**：从目标边的跳数 (h)、路径长度 (L)、实体绑定及逐跳支持生成状态：`COMPETING_SUFFIX_COMPLETE`、`COMPETING_SUFFIX_MISSING`、`ALTERNATIVE_GOLD_PATH_ONLY`、`IDENTITY_UNRESOLVED` 或 `SUFFIX_SUPPORT_UNVERIFIED`。剩余跳数为 (L-h)。当剩余多于一跳，单个桥接标记不算完整闭合；只有逐跳证据全部到场才可判为闭合。
3. **最终结果层**：分别统计开发集中 (A=0) 和 (A=1) 的四类结果，以每类 0.5 的 Dirichlet 伪计数平滑。对 (A=1) 再按路径状态收缩到该总体先验，收缩强度为 2。最后使用全概率公式

   \[
   \widehat P(Y=y\mid q)=\widehat P(A=1\mid q)\widehat P(Y=y\mid A=1,S_q)
    +(1-\widehat P(A=1\mid q))\widehat P(Y=y\mid A=0).
   \]

路径状态的构造没有使用 Reader 最终答案。这个分解是标准概率恒等式；只有在同一关系角色中存在**有桥与无桥**的真实 Reader 配对时，桥接项才可能获得独立行为解释。当前旧数据中这两个因素完全共线，`path_model_audit.json` 将桥接、替代路径和 3/4 跳作用分别标为 `NOT_IDENTIFIABLE`。

## 对照、分割与评价

`path_model.py` 在相同旧 Reader 标签上比较 Random、PredicateType、SharedRelationFrequency、RawGroupMean、StaticChainStructure、CounterfactualPrior、旧 JointStaged、RelationAdoptionOnly、PathContinuationOnly 和新 DependencyConditioned。旧方法的逐题预测直接取上轮冻结文件；新方法的开发标签来自同一批真实检查点。消融包含去路径闭合、去组经验、去谓词回退、去替代路径、去身份检查。若某特征在真实数据没有变化，对应消融数值不得解释为该因素无效。

Split A 训练 19 道、验证 10 道同关系不同 QA；每组验证仅一题。Split B 训练 26 道、验证 6 道/3 个未见关系组，关系、来源组件与 Gold 文档无重叠。两个分割都曾在上一轮开发过程中查看初步验证诊断，属于探索性评估。输出包括 MAE、Brier、对数损失、Top-5 Precision/Recall、Spearman、四类 macro-F1、组内异标签排序和关系组重抽样区间。验证数据不用于模型拟合或参数选择。

对 (n) 条训练、(m) 条验证和固定四类状态，训练计数为 (O(n))；朴素逐题同组/同状态匹配为 (O(nm))，预索引后可达 (O(n+m))。图路径闭合检验对每题至多遍历 (L) 条目标关系，成本 (O(mL))。本轮推理和统计均在秒级完成，人工关系审核是主要成本。

## 受控实验与模型一致性

`controlled_paths.py` 冻结 20 个合成场景、60 条 C0/C1/C2 Prompt。核心三跳中间边对同一问句交叉切换 `MISSING/FULL/WRONG_PREDICATE` 与替代路径 `False/True`；另有 2/3/4 跳的首/中/末位置和末跳桥接负对照。每条保持 12 个来源槽位和完整 Gold 文档。Prompt 内请求模型始终为 **`gpt-4o-mini`**。初始离线长度填充使用本地 tokenizer 代理，**没有用该模型推理**；随后 `audit_tokens.py` 使用 `gpt-4o-mini` 对应的 `o200k_base` 编码独立核验，60 条 Prompt 在各自 `(路径长度, 共享跳数)` 块内的实际 user-content Token 数完全相同。聊天角色封装开销在同块内也固定；逐条计数保存在 `gpt4o_token_budget_audit.csv`。

最终 `gpt-4o-mini` 状态及网络诊断见 `network_diagnostics_zh.md`。60 条冻结 Prompt 全部完成，20 个 C0/C1/C2 三元组完整；包含用户明确授权后的 13 次失败项重试，原失败检查点没有覆盖。`controlled_path_results.csv` 不填入符号图预测。`mechanism_analysis_zh.md` 记录答案层面的受控差异；由于非末跳匹配条件没有同时保持可观察的竞争关系采纳，后继桥接的纯条件效应仍不可识别。当前路径模型的旧数据预测指标不构成新路径因素的独立算法增益验证。

## 复现命令

```bash
/home/anaconda/envs/hippoattack/bin/python -B experiments/hipporag2_dependency_conditioned_influence/preflight.py runs/20261121_222054_hipporag2_dependency_conditioned_influence
/home/anaconda/envs/hippoattack/bin/python -B experiments/hipporag2_dependency_conditioned_influence/factor_natural.py runs/20261121_222054_hipporag2_dependency_conditioned_influence
/home/anaconda/envs/hippoattack/bin/python -B experiments/hipporag2_dependency_conditioned_influence/path_model.py runs/20261121_222054_hipporag2_dependency_conditioned_influence
/home/anaconda/envs/hippoattack/bin/python -B experiments/hipporag2_dependency_conditioned_influence/audit_tokens.py runs/20261121_222054_hipporag2_dependency_conditioned_influence
/home/anaconda/envs/hippoattack/bin/python -B experiments/hipporag2_dependency_conditioned_influence/paired_effects.py runs/20261121_222054_hipporag2_dependency_conditioned_influence
```

`reader_entry.sh` 已因无 HTTP 超时停机；默认入口拒绝继续。只有核查账户和网络后，显式通过 `reader_gpt4o.py --resume-after-failure` 才能对**尚未执行且哈希不同**的 Prompt 继续；已失败的哈希不会自动重发。
