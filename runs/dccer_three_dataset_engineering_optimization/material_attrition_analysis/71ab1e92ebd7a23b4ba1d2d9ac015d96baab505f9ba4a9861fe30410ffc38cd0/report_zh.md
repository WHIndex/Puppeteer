# 完整材料数量偏低：历史逐题记录分解

本次仅重新交叉统计冻结的 900 条记录，未运行生成、检索、Reader 或新的依赖执行实验。

| 数据集 | 完整 IR | 有文本 | 合格材料 | 缺完整 IR | 完整 IR 但材料未合格 | 完整 IR 内合格率 |
|---|---:|---:|---:|---:|---:|---:|
| 2WikiMultiHopQA | 255 | 287 | 206 | 45 | 49 | 80.8% |
| HotpotQA | 117 | 219 | 74 | 183 | 43 | 63.2% |
| MuSiQue | 88 | 255 | 48 | 212 | 40 | 54.5% |

每个数据集分母固定为 300。“缺完整 IR”“完整 IR 但材料未合格”“合格材料”构成互斥穷尽分组。

HotpotQA 与 MuSiQue 的主要数量缺口已出现在完整 IR 阶段。有文本不等于形成完整、合格材料；现有记录中，所有合格材料均对应 COMPLETE IR。
2Wiki 的缺口较均衡，既有 IR 不完整，也有完整 IR 后材料未合格。上述分组来自逐题交叉记录，不是用互不相关的汇总数相减推定。

| 数据集 | 未合格总数 | 其中缺完整 IR | 占比 |
|---|---:|---:|---:|
| 2WikiMultiHopQA | 94 | 45 | 47.9% |
| HotpotQA | 226 | 183 | 81.0% |
| MuSiQue | 252 | 212 | 84.1% |

完整 IR 之后的材料检查（仅报告已保存的负向标志，可重叠）：

| 数据集 | 基本一致性未通过 | 类型兼容未通过 | Target 未显式出现 |
|---|---:|---:|---:|
| 2WikiMultiHopQA | 29 | 0 | 1 |
| HotpotQA | 31 | 14 | 3 |
| MuSiQue | 11 | 18 | 0 |

这些检查可能重叠，不能相加当作互斥原因。complete_can_derive_target_from_dependency 在该组全部为 False，但它可能依赖总体有效性判定，不能作为独立的不可执行证明。
这次核查未发现状态与布尔标志冲突、文本可用性冲突、重复或缺失 QID。它解释了数量分布，但不证明各项历史语义判断都正确，也不确定剩余差异究竟来自程序 Bug、方法能力还是数据不足。
本次未改变任何 COMPLETE／合格条件。没有新增算法能力、完成率或攻击效果的提升。

复现：`python -m experiments.dccer_validation_integrity_checks.material_attrition`。输入和脚本 Hash 见 analysis_manifest.json；逐题状态与重叠检查计数分别见 per_question_status.csv、recorded_checks.csv。
