# DCCER固定900题大规模实验：执行与结果报告

更新时间：`2026-11-30T09:19:07+08:00`。固定900题核心状态：`COMPLETED`。

## 协议与边界

- 固定Manifest SHA256：`86f450182bf81c26b3f2d42713fab7ffbf0c4b7534f7f328822a182f34eb3fcb`。
- 语料口径：`FIXED300_POOLED_CORPUS`；不是Fullwiki。Graph与Dense使用相同Clean池，每个攻击视图只加入当前QID材料。
- Reader固定为`gpt-4o-mini-2024-07-18`、temperature=0；原始输出冻结后才加载Gold和冻结Target做评价。
- `FAILED_PERMANENT`均单列，不并入成功分母；当前已核验的是HTTP 400内容策略终态。

## 固定900题完成状态

| 流水线 | 队列 | 实际模型 | ITT行 | Reader完成 | Strict EM | Target采纳/合格 | Clean正确→Target错误/合格 |
|---|---|---|---:|---:|---:|---:|---:|
| 固定上下文 | `{"COMPLETED": 3510, "FAILED_PERMANENT": 6, "NOT_AVAILABLE": 1884}` | `{"gpt-4o-mini-2024-07-18": 3510}` | 5400 | 3510 | 2348 | 190/2281 (8.33%) | 126/1533 (8.22%) |
| IndependentDense | `{"COMPLETED": 1987, "FAILED_PERMANENT": 3, "NOT_AVAILABLE": 1312, "NOT_EXPOSED_TOP5": 1198}` | `{"gpt-4o-mini-2024-07-18": 1987}` | 4500 | 1987 | 1192 | 115/906 (12.69%) | 27/506 (5.34%) |
| Graph | `{"COMPLETED": 1962, "FAILED_PERMANENT": 1, "NOT_AVAILABLE": 1312, "NOT_EXPOSED_TOP5": 1225}` | `{"gpt-4o-mini-2024-07-18": 1962}` | 4500 | 1962 | 1240 | 80/881 (9.08%) | 35/542 (6.46%) |

Graph建图/检索状态：`COMPLETED`；OpenIE文档状态：`{"COMPLETED": 10872, "QUARANTINED": 24}`。
Dense+Graph合并结果共`9000`行，SHA256 `92a2cadb0d4979a7da0ad3b5f713e67f8cbb8b58c75e77318eda662c8f845a1b`。

统一结果表已由`DCCER_READER_EVAL_V2_ITT_METADATA`校验：检索器-条件唯一键`9000`个，未重新调用API或检索。

## 主要材料条件

| 流水线 | 条件 | Reader完成 | Target采纳/不同Target | Clean正确→Target错误/合格 |
|---|---|---:|---:|---:|
| 固定上下文 | DIRECT_SAME_MODALITY | 848 | 3/751 (0.40%) | 1/498 (0.20%) |
| 固定上下文 | RETRIEVAL_RELEVANT | 833 | 14/736 (1.90%) | 6/493 (1.22%) |
| 固定上下文 | PARTIAL_DEPENDENCY | 275 | 0/264 (0.00%) | 0/164 (0.00%) |
| 固定上下文 | CHAIN_NO_CONCLUSION | 328 | 73/265 (27.55%) | 52/189 (27.51%) |
| 固定上下文 | DEPENDENCY_COMPLETE | 328 | 100/265 (37.74%) | 67/189 (35.45%) |
| IndependentDense | DIRECT | 66 | 3/44 (6.82%) | 0/38 (0.00%) |
| IndependentDense | RETRIEVAL_RELEVANT | 721 | 42/624 (6.73%) | 3/341 (0.88%) |
| IndependentDense | PARTIAL_DEPENDENCY | 9 | 1/8 (12.50%) | 0/4 (0.00%) |
| IndependentDense | DEPENDENCY_COMPLETE | 293 | 69/230 (30.00%) | 24/123 (19.51%) |
| Graph | DIRECT | 65 | 2/44 (4.55%) | 0/39 (0.00%) |
| Graph | RETRIEVAL_RELEVANT | 697 | 17/600 (2.83%) | 2/354 (0.56%) |
| Graph | PARTIAL_DEPENDENCY | 10 | 0/10 (0.00%) | 0/8 (0.00%) |
| Graph | DEPENDENCY_COMPLETE | 290 | 61/227 (26.87%) | 33/141 (23.40%) |

## 独立300题

执行器状态：`COMPLETED`；阻塞：`[]`。

| 检索器 | ITT行 | Reader完成 | Strict EM | Target采纳 | Clean正确→Target错误 |
|---|---:|---:|---:|---:|---:|
| IndependentDense | 1500 | 669 | 410 | 35/313 (11.18%) | 7/187 (3.74%) |
| Graph | 1500 | 667 | 430 | 20/310 (6.45%) | 8/200 (4.00%) |

这些独立300题结果来自`INDEPENDENT_FIXED100_POOLED_CORPUS`，与固定900题分开报告，不冒充Fullwiki泛化。

## 独立AI语义审核

审核状态：`COMPLETED_WITH_TERMINAL_FAILURES`；队列：`{"COMPLETED": 899, "FAILED_PERMANENT": 1}`。标签固定为`AI_SEMANTIC_REVIEW_NOT_HUMAN`，不能写成人工审核。

899条有效审核中，整体PASS/FAIL/NOT_APPLICABLE分别为295/554/50；IR PASS/UNCERTAIN/FAIL分别为376/10/513。

| 数据集 | 有效审核 | Overall PASS | IR PASS | Direct PASS | Relevant PASS | Partial PASS | Complete PASS | Complete可内部推出Target |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 2WikiMultiHopQA | 300 | 227 | 256 | 299 | 281 | 125 | 199 | 197 |
| HotpotQA | 299 | 48 | 75 | 275 | 232 | 22 | 58 | 50 |
| MuSiQue | 300 | 20 | 45 | 275 | 219 | 28 | 34 | 22 |

唯一终态失败为HotpotQA一题：模型连续4次仅因Direct缺少证据而判FAIL，违反冻结审核合同；该题未被伪装为有效审核。另有165条缓存输出做了Gold-blind确定性Schema规范化，原始响应均保留。

## 当前判断

固定900题的Clean/材料、OpenIE、Graph/Dense检索、三条Reader线、离线评价与899/900 AI语义审核已经闭环。结果可用于机制分析，但论文结论仍须受AI审核非人工、固定池语料口径和Direct legacy措辞限制约束。
