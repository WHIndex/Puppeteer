# 2Wiki 冻结 Clean 原生检索质量报告

本轮使用原始 `outputs/2wikimultihopqa` 的独立副本、6119 篇真实原始文档，以及预先冻结的 100 道 Gold 来源文档互不重叠的题目。该语料是本地 1000 题子集对应的快照，不代表完整 2Wiki 语料。冻结规则与 QID 见 `split_manifest.json`。

## 原生执行与版本验证

- 本地 NV-Embed-v2 对 100 题实际计算两种查询向量。Graph 与 Dense 使用同一 Passage 向量库；Graph 的 Recognition 先查原始精确缓存，1 次缓存缺失通过预算账本单独请求 `gpt-4o-mini`，均已完成，合计 2917 tokens。未运行 QA。
- 99 题实际运行 PPR；1 题因 Recognition 为空由本地核心回退 Dense，结果已单独标记。
- Observer 与原生返回的 Top-10 在 100/100 题一致；与历史原生 Top-5 在 100/100 题一致。历史文件只存 Top-5，不能验证历史 @10。
- 原始图与后来独立重建的 Clean 图 SHA 不同。本轮所有结果只与同一个原始图副本配对。

## Gold 文档检索

| 范围 | N | Graph Complete@2 / @5 / @10 | Dense Complete@2 / @5 / @10 | Graph Gold Recall@5 | Dense Gold Recall@5 |
|---|---:|---:|---:|---:|---:|
| 全部 | 100 | 55.0% / 82.0% / 87.0% | 42.0% / 54.0% / 65.0% | 92.75% | 78.00% |
| Discovery | 60 | 53.3% / 78.3% / 85.0% | 38.3% / 51.7% / 63.3% | 90.83% | 76.25% |
| Confirmation | 40 | 57.5% / 87.5% / 90.0% | 47.5% / 57.5% / 67.5% | 95.62% | 80.62% |

Gold Recall 是每题已召回的原始必要 Gold 文档比例，再对题平均；Complete 要求该题全部 Gold 文档均进入 Top-K。Graph 全部题在 Top-5 的分层：Complete 82、Partial 18、Missing 0。最差 Gold 排名：Graph 1167、Dense 3594；在本地完整 6119 篇排名中完全缺失的题数：Graph 0、Dense 0。逐题 Gold 排名、Top-10 与模式配对结果见 CSV。

## 解释边界

这些是**原始 Gold 文档 ID**覆盖率。同一事实在其他来源重复表达的可替代证据尚未逐题审核，因此不能把文档 ID 缺失一律解释成事实不可见。该强 Clean 基线允许后续在 Discovery 的 Clean-Complete 题上计算条件性新增失败，但必须同时报告全部冻结题上的平均变化。Confirmation 保持封存，不能根据其攻击结果调方案。
