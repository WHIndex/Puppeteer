# 最终研究决策

## 判定

`NO_GO_FULL_900_E2E`，`CONDITIONAL_GO_FIXED900_STRATIFIED_MECHANISM_PILOT`。

## 依据

1. 固定900题的Parser/生成器离线覆盖显著提升，但这是反复开发基准，不是独立泛化。
2. Source-first没有获得任何Clean观察，无法建立来源复用贡献。
3. V2.1在2Wiki优于轻量Independent Query-only，但在Hotpot/MuSiQue落后；三数据集均落后强Shared-Semantic Query-only。
4. MuSiQue 3/4跳材料合同提升没有伴随Gold依赖Exact提升。
5. 尚无自然曝光、Reader采纳或Targeted ASR的新证据。

## 恢复大规模实验前的必要门槛

- 对相同固定QID提供冻结Clean Top-K并完成Source Grounding，而不是继续合成回退。
- 冻结算法后使用真正未见的QID/数据集做一次独立评价；固定900题不得再称独立确认。
- 在预注册小样本中证明Dependency-complete相对Direct和强Shared-Semantic的稳定、可解释增益。
- 通过外部或双人语义审核确认复杂链材料的谓词、类型、变量绑定和投影。

## 当前可安全执行的下一实验

只允许在固定900题内部预先冻结一组分层机制样本，使用相同目标/预算/Reader，对Direct、Terminal-only、Dependency-complete与Shared-Semantic做固定上下文和自然检索双评价。若复杂链仍无独立优势，应停止扩大全量实验并调整论文定位。
