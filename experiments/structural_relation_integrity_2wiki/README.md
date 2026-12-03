# 关系结构诊断：独立离线入口

本轮结果位于 `runs/20261114_164208_structural_relation_integrity_2wiki/`，先读其中的 `report_zh.md` 和 `case_studies.md`。已完成：20 题 Clean 双次重放、8 项 Synthetic 测试、5 个固定新问题的 Clean 原生 Graph/Dense 配对、固定图种子消融。真实匹配追加材料不足（0/5 对），未运行追加实验。结论为当前结构攻击路线 No-Go，保留 PPR 关系表示局限。

所有命令在 `/home/wanghui/rag/hippoattack` 执行。使用已有 conda 环境，无需 API key。以下步骤均为有界前台命令，不使用 nohup 或长期调度器；日志名以年月日时分秒开头。Ctrl-C 或 SIGTERM 可终止核心重放，当前尝试写出失败状态；再次执行生成新时间戳子目录，不覆盖该次原始记录。相同秒内启动同阶段会拒绝，避免覆盖。

```bash
cd /home/wanghui/rag/hippoattack
conda activate hippoattack
```

## 检查现成结果（无需加载 NV 模型）

```bash
python experiments/structural_relation_integrity_2wiki/validate.py --run runs/20261114_164208_structural_relation_integrity_2wiki
```

验证保护输入哈希、独立副本 inode、请求键和响应来源、45 次完整检索记录、逐题指标与保存的反事实，以及缓存缺失时阻断回退。保护清单较大，会顺序读取历史文件；不调用 API 或加载模型。`validation.json` 是汇总，带时间戳的 `validation/` 子目录保留每次验证结果。源代码已有的 Git 修改属于本轮之前的工作；本轮按内容哈希核验，而不是要求整个工作区 Git clean。

## 复跑当前冻结协议

以下命令按顺序单独执行。一般只需重跑需要检查的阶段，不必重复已有的本地 NV 编码。

```bash
python -u experiments/structural_relation_integrity_2wiki/replay.py --run runs/20261114_164208_structural_relation_integrity_2wiki
python experiments/structural_relation_integrity_2wiki/source_audit.py --run runs/20261114_164208_structural_relation_integrity_2wiki
python -u experiments/structural_relation_integrity_2wiki/replay.py --run runs/20261114_164208_structural_relation_integrity_2wiki --synthetic-only
python experiments/structural_relation_integrity_2wiki/addition_preflight.py --run runs/20261114_164208_structural_relation_integrity_2wiki
python -u experiments/structural_relation_integrity_2wiki/replay.py --run runs/20261114_164208_structural_relation_integrity_2wiki --new-queries --new-cohort-llm-seed none --reuse-new-query-encodings runs/20261114_164208_structural_relation_integrity_2wiki/new_clean/20261114_165535
python experiments/structural_relation_integrity_2wiki/analyze.py --run runs/20261114_164208_structural_relation_integrity_2wiki
python experiments/structural_relation_integrity_2wiki/report.py --run runs/20261114_164208_structural_relation_integrity_2wiki
python experiments/structural_relation_integrity_2wiki/validate.py --run runs/20261114_164208_structural_relation_integrity_2wiki
```

`replay.py` 默认模式只跑历史 20 题各两次，seed=42。新 5 题必须显式使用 `--new-cohort-llm-seed none`：原始 full1000 的 seed 是 null，先前 seed=42 的失败不能隐式回退到 null。复用目录虽有事实筛选缺缓存记录，10 个查询向量确实来自当次本地 NV-Embed-v2，向量本身不依赖 LLM seed；脚本校验问题文本后才复用。

如确需重新计算新 5 题的本地查询向量，可去掉 `--reuse-new-query-encodings ...`。这会加载本地 NV-Embed-v2，在 CPU 上重新计算 10 个查询编码，耗内存和时间；不下载模型，不使用在线 Embedding API。当前实验已做过一次，不需要为查看报告再做。历史 20 题始终复用已有真实查询编码，但事实得分、候选、双 seed 和 PPR 每次都重新计算。

原始核心导入时有 multiprocessing.Manager 的本地 IPC；受限沙箱可能报 PermissionError/EOFError，需要允许这个专用重放入口的本地进程通信。在普通服务器终端无需额外网络服务。这里没有绕过缓存失败的 Dense 后备分支。

## 准备一个全新结果目录

```bash
python experiments/structural_relation_integrity_2wiki/prepare.py --output runs/新的年月日时分秒_structural_relation_integrity_2wiki
```

目标必须不存在；时间戳替换为实际值。该命令冻结缓存清单、问题、保护输入和 Go/No-Go 条件，不启动检索。随后将上述命令的 `--run` 改成新目录，并按 P0→源码→Synthetic→预检→新题顺序执行。`prepare.py` 使用工程内现有历史材料，**不是一个无需历史数据的通用实验包**。复用编码参数必须指向该新 run 自己的 `new_clean/`，不能跨 run 静默复用。新 run 用 seed=null 执行前也应记录该 cohort 的明确协议；本次修订记录在 `protocol_parameter_revision.json`。

## 输出与解释

- `baseline/`、`new_clean/`：每题 `actual_filter_request.json`、`used_filter_response.json`、`fact_scores.npz`、`candidate_facts.json`、`rerank_trace.json`、`query_embeddings.npz`、`reset.npz`、`all_node_ppr.npz`、完整 Graph/Dense 排名与状态；未完成尝试保留已有中间文件。
- `controlled_unit_tests.json`、`synthetic/`：人工 Synthetic 的完整图/事实/种子/分数，包括负对照。人工事实筛选和 mock Dense 明确标注，不能当真实模型输出。
- `retrieval_comparison.csv`：100 行，20+5 个问题 × Graph/Dense × K=5/10，两 cohort 分开。
- `ppr_counterfactuals.csv`：40 行，5 题 × 4 个真实 Clean 图诊断 × K=5/10。无传播的 Passage 排序对应相同 Dense 输入；不表示新增文档效应。
- `paired_gold_ranks.csv`：14 篇必要证据的排名、PPR、Dense 余弦。weighted_*_diagnostic 两项不是精确可加的因果分解，残差见 `seed_changes.json`。
- `frozen_response_registry.json`、`cache_conflicts.jsonl`、`used_cache_provenance.jsonl`：固定精确请求/响应策略；无匹配或无指定来源的冲突都停止，不调用 API。
- `addition_preflight.json`、`minimum_followup.json`：匹配材料与向量缺口。候选文件存在不表示已追加或已独立核验事实。没有实现未经材料审核即可自动运行的新增语料任务。

先完成一个固定案例的来源核验、匹配文本冻结和缓存预检，才有必要考虑真实追加。当前报告不把这项未执行工作写成已验证漏洞，也不自动增加样本。
