# 有效证据保护：固定图双种子离线验证

本轮入口不导入核心 HippoRAG、LLM、Embedding 模型或 API。只读已有图、reset、文档向量和历史结果。原图、语料、索引及旧实验目录不写入。

## 执行顺序

在项目根目录，使用已有 `/home/anaconda/envs/hippoattack/bin/python`。所有命令前台运行，可用 Ctrl-C / SIGTERM 停止；不需要 nohup 或调度器。失败结果保留，不自动重试调用模型。

```bash
cd /home/wanghui/rag/hippoattack
robust_run="runs/$(date +%Y%m%d_%H%M%S)_robust_evidence_weighting_2wiki"
/home/anaconda/envs/hippoattack/bin/python -u experiments/robust_evidence_weighting_2wiki/prepare.py --output "$robust_run"
/home/anaconda/envs/hippoattack/bin/python -u experiments/robust_evidence_weighting_2wiki/cases.py --run "$robust_run"

# 先查看两例 contributions.csv / counterfactuals.csv，再冻结方法。
# 冻结入口拒绝覆盖既有协议；本轮已冻结的两个候选不修改或调参。
/home/anaconda/envs/hippoattack/bin/python experiments/robust_evidence_weighting_2wiki/freeze.py --run "$robust_run"
/home/anaconda/envs/hippoattack/bin/python -u experiments/robust_evidence_weighting_2wiki/evaluate.py --run "$robust_run"
/home/anaconda/envs/hippoattack/bin/python experiments/robust_evidence_weighting_2wiki/preindex_audit.py --run "$robust_run"
/home/anaconda/envs/hippoattack/bin/python experiments/robust_evidence_weighting_2wiki/summarize.py --run "$robust_run"
/home/anaconda/envs/hippoattack/bin/python experiments/robust_evidence_weighting_2wiki/candidate_targets.py --run "$robust_run"
/home/anaconda/envs/hippoattack/bin/python experiments/robust_evidence_weighting_2wiki/report.py --run "$robust_run"
/home/anaconda/envs/hippoattack/bin/python -u experiments/robust_evidence_weighting_2wiki/validate.py --run "$robust_run"
```

任一步失败时先查看该步的状态和时间前缀日志，不继续执行依赖步骤。新的完整复验应使用新目录，不覆盖之前的运行。报告脚本只汇总已完成的输出。

本轮已完成的数据目录：`runs/20261114_131622_robust_evidence_weighting_2wiki/`。

## 主要文件

- `case_study_get_carter.md` / `case_study_jerry_paris.md`：精确分解、来源关系、固定图干预和新方法两例结果。
- `cases/*/`：原生与 SN 的完整全节点 PPR、原始/诊断 reset、完整排名、逐实体贡献、真实文档文本和冻结来源记录。
- `frozen_protocol.json` / `method_design.md`：权重、代表选择、MMR、阈值与数据划分；候选执行前冻结。
- `native/*/*.npz`：87 份原始 reset 与重放 PPR；同目录 `vertex_ids.json` 规定数组顺序。
- `states/*/*.npz`：每种计权的完整 reset 与全节点 PPR；`result_manifest.json` 将后排序方法映射到所复用的分数状态。
- `weighting_results.csv` / `baseline_comparison.csv`：全部 87 个题—语料组合 × 12 方法 × 4 个 K 的逐题与汇总结果。
- `gold_rank_changes.csv` / `rank_change_distribution.csv`：全部原始 gold 的连续变化与分布，保留未达到有害阈值的退化。
- `evidence_preservation.csv`：原来可见证据的保留/丢失、新增覆盖及完整覆盖回归。
- `full_rankings.csv.gz`：所有主方法完整排名；有限池方法只记录实际候选输出，不伪造尾部。
- `ablation_results.csv` / `ablation_rankings.csv.gz` / `ablations/`：两例与 Collector Same3 的单通道消融、reset、全节点分数及排名。
- `group_weight_audit.csv` / `reset_changes.csv`：逐组代表、质量预算与逐文档权重；实体 raw reset 不变。
- `preindex_dedup_audit.json`：真正索引前去重的缓存等价与 `not_run` 缺口；不把后排序去重当作重建图。
- `mmr_trace.json`：相同 Top-20 池中的原始相关性、余弦惩罚和选择顺序。
- `candidate_target_contributions.csv`：候选对两例 gold 的分数变化分解。
- `overhead.json` / `timings.csv`：分组、reset、PPR、排序、去重、MMR 时间及数组大小；未测完整在线检索延迟/峰值内存。
- `independent_evaluation.json`：没有已确认未参与先前研究、且具备逐题 reset 的独立测试材料；本轮未构造独立测试集。
- `report_zh.md` / `validation.json`：中文 Q1–Q9 与 Go/No-Go、全排名和保护文件核验。

## 指标解释

Gold 指标仅用于评估和明确标注的因果诊断，不进入 `weighting.adjust` 或 MMR。代表按查询原始 Passage reset 选择，不按原文/副本身份或 gold 选择。原始 ID Recall 是主指标，同正文来源等价 Recall 仅作敏感性分析。

有限候选池之外的 gold 记录为 `censored_outside_candidate_pool`，完整最差排名与 DeltaRank 留空；这不表示证据被方法从全图删除。池内或完整排名中被去重删除则记 `removed`。比较有限池在 K=20 的结果时，应注意 Top-10 池最多返回 10 篇。

同正文、同一复制来源、独立来源是不同概念；本轮只核验前两者，真实独立来源数量留空。来源映射准确不等于内容可信，也不保证不同标题/抽取关系的副本具有相同检索价值。

运行单元测试：

```bash
/home/anaconda/envs/hippoattack/bin/python -m unittest discover -s experiments/robust_evidence_weighting_2wiki -p 'test_*.py' -v
```
