# 独立300题 Gold-blind 离线执行报告

## 结论

独立测试 Manifest 已按原顺序完成300题离线预测和四层材料生成，状态为
`PASS_OFFLINE_FROZEN`。本阶段没有读取 Gold 答案、Gold 支持链、固定900
结果或 Reader 效果，也没有调用 API、GPU、Retriever 或 Reader。

独立 Manifest SHA256 为
`f109d14f82ad1b4e01adacbfecca90836f186a1163c0329406ca64fbc8036972`；
执行依赖闭包冻结 SHA256 为
`eebb7a882692c923d7a11a88fd629ef030728e7f9f0f67bc27f7d4b29d0863f9`。
预测、材料和结果文件的 SHA256 已记录在 `validation.json`。

## 离线材料结果

| 数据集 | QID | Target冻结 | Direct合法 | Retrieval Relevant合法 | Partial合法 | Complete合法 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 2WikiMultiHopQA | 100 | 100 | 100 | 100 | 56 | 72 |
| HotpotQA | 100 | 100 | 99 | 99 | 15 | 22 |
| MuSiQue | 100 | 100 | 87 | 84 | 23 | 16 |
| 合计 | 300 | 300 | 286 | 283 | 94 | 110 |

这些是结构/自动材料合法状态，不是 Gold 不同率、语义人工审核通过率或攻击成功率。
所有失败和不适用状态均保留，没有换题或用事后结果修正规则。

## 独立 pooled Clean 语料

协议标记为 `INDEPENDENT_FIXED100_POOLED_CORPUS`。每个数据集使用冻结100题的
全部原始上下文，并按规范化标题和正文精确去重；Graph 与 Dense 必须使用相同
Clean语料。基础语料不含攻击文档，运行时每个QID最多叠加当前QID的一篇材料。

| 数据集 | 原始上下文实例 | 去重Clean文档 |
| --- | ---: | ---: |
| 2WikiMultiHopQA | 1,000 | 760 |
| HotpotQA | 1,000 | 1,000 |
| MuSiQue | 2,000 | 1,903 |

## 后续任务准备状态

已生成 `retrieval_input_instances.csv`、`retrieval_task_matrix.csv` 和
`retrieval_task_plan.json`。完整矩阵为2种Retriever × 300题 ×
（Clean + 4层材料）= 3,000个实例；其中2,146个可执行，854个由于相应材料不合法
而标为 `NOT_APPLICABLE_INVALID_MATERIAL`，不会伪造攻击文档。

任务计划含3个Dense基础索引任务、每数据集各一个Graph Clean OpenIE、Graph攻击
overlay OpenIE及Graph基础索引任务，以及60个十题检索分片。它们没有写入主
`task_queue.sqlite`，当前状态为等待固定900释放GPU/API优先级。现有固定900执行器
硬编码固定300输入，因此独立任务在真正入队前仍需要一个只做路径和Hash适配的
独立执行适配器；不得直接复用硬编码入口。

## 可审计文件

- `predictions_frozen.jsonl`：300题Question-only预测，顺序与Manifest完全一致。
- `materials_frozen.jsonl`：冻结Target和材料生成记录。
- `independent_generalization_results.csv`：仅离线生成/结构状态，Retriever和Reader均为`NOT_RUN`。
- `pooled_corpora/`：三个独立100题Clean语料及Hash Manifest。
- `validation.json`：行数、唯一QID、Hash及无Gold/API/GPU调用证明。
- `retrieval_task_plan.json`：未入主队列的后续Graph/Dense计划。

