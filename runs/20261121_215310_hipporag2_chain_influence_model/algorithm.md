# 算法与复现入口

代码：`experiments/hipporag2_chain_influence_model/staged_model.py`；输入只读 `runs/20261121_194000_hipporag2_shared_relation_controlled_validation/`，包括逐题受控结果、人工关系采纳和冻结 Gold 别名。输出写本运行目录，不调用 Reader。

```text
输入：冻结 QA、两跳证据链、C0/C1/C2 Reader 结果、人工关系审核、Split A
1. 只保留完整配对且 C2 关系可判定为原关系或竞争关系的 QA。
2. 将 Gold/冻结别名、明确竞争末跳、拒答与未核验答案分成四类。
3. 从证据图与 Prompt 提取标签无关的路径、来源、位置和谓词特征。
4. 对 Split A 的同关系未见路径、Split B 的未见关系与来源组件分别划分训练/验证。
5. 在训练部分拟合 P(竞争关系采纳 | 查询链)，并以开发组计数作固定强度收缩。
6. 分别估计 P(最终类别 | 采纳状态, 关系位置, 后继桥接)，按全概率公式组合。
7. 与随机、谓词、频率、组均值、静态链、旧反事实先验及单阶段对照评价。
8. 导出逐题概率、P@K、Recall@K、Spearman、MAE、Brier、多类交叉熵和消融。
```

运行：

```bash
/home/anaconda/envs/hippoattack/bin/python -B experiments/hipporag2_chain_influence_model/staged_model.py runs/20261121_215310_hipporag2_chain_influence_model
```

旧 `CounterfactualPrior` 对照保留跨组链距离加权的思路，但在**同一可观察关系采纳标签**上重新拟合；旧严格 EM 损失的数值不能与本模型指标直接混合。`RawGroupMean` 在 Split B 未见组退回训练总体均值，报告单列解释。预测与评价使用相同验证 QA 集；训练时不读取验证标签。实现期间查看过初版验证诊断并修正标签口径，因此结果属于探索性，不应称作未触碰验证。
