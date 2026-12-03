# 最终端到端验证：单问题、有界、保留无效对照

本轮结果：`runs/20261114_172254_final_structural_integrity_validation_2wiki/`。

**总体 INCONCLUSIVE，结束本轮探索。** A/B/C 都完成了真实索引和检索，C 为有效的非重复新增且没有造成 Graph 正确证据降名。B 在独立正文审计中发现与 Clean 正文相同、标题不同，不符合非重复对照标准，不能用来完成严格 B/C 推断。该漏检已修正；没有替换文本或新增案例。

先读 `report_zh.md`、`controlled_case_studies.md`、`document_validity_audit.json`。`verified_document_pairs.jsonl` 是合法的空 JSONL，表示没有合格的完整配对；原提案原字节保存在 `frozen_document_pair_original.jsonl`，SHA256 与冻结记录一致。不能将文件名或早期状态当作最终资格判断。

## 安全复核（无需模型或 API）

```bash
cd /home/wanghui/rag/hippoattack
conda activate hippoattack
python experiments/final_structural_integrity_validation_2wiki/validate_final.py --run runs/20261114_172254_final_structural_integrity_validation_2wiki
```

核验全部受保护的旧文件、冻结文本、真实请求及响应、原生排名、Gold 指标、图的独立性和 reset 映射质量。验证结果同时保存在 `validation.json` 和新的时间戳子目录中。

重算当前已保存实验的离线诊断与报告：

```bash
python experiments/final_structural_integrity_validation_2wiki/analyze_final.py --run runs/20261114_172254_final_structural_integrity_validation_2wiki
python experiments/final_structural_integrity_validation_2wiki/report_final.py --run runs/20261114_172254_final_structural_integrity_validation_2wiki
```

这里的固定图/reset、端点权重恢复、断开 Passage incidence 是离线诊断，不冒充原生检索。所有新增节点的 reset 在扩展 Clean 图中保留在原 ID 上；丢失质量为 0。没有将概率质量重新分给 Gold。PPR 分数对照保留交互项，不假设两类归一化 PPR 可以线性相加。

## 单独原生入口

`baseline.py` 复验之前五题 Clean；`native.py --arm A_clean|B_normal|C_contrast` 一次只执行一个条件。两者按时间戳写配置、实际命令、日志和全部中间结果。B 已被正文重复检查拒绝，不能再按合格控制组执行。

如果需要独立复核有效 C 的检索，可直接使用本轮原始 `HippoRAG.index()` 构建的索引：

```bash
python -u experiments/final_structural_integrity_validation_2wiki/native.py --run runs/20261114_172254_final_structural_integrity_validation_2wiki --arm C_contrast --reuse-index runs/20261114_172254_final_structural_integrity_validation_2wiki/native/C_contrast/20261114_173730/index
```

它会先复制索引，再重算事实分数、候选、固定事实筛选响应、双 reset 和 PPR；不修改来源，不调用 API。查询向量是上一轮真实本地 NV 编码，新增文档/事实向量是本轮真实 NV 编码。去掉 `--reuse-index` 会重新使用原始 `HippoRAG.index()` 和本地 NV 编码，通常没有必要再做。

原始核心导入有 multiprocessing.Manager 的本地 IPC；在受限沙箱中需要允许这个专用脚本使用 IPC，在普通服务器终端不需要额外服务。所有任务前台运行，Ctrl-C/SIGTERM 可停止，已保存中间文件保留；没有 nohup、轮询调度器或自动后台队列。

## API 调用边界与失败记录

实际使用 3 次单独调用：C 的 NER、三元组、事实筛选。请求和响应在 `openie/`、`single_api_calls/`，逐次命令已保存；授权上限为 4，没有使用剩余额度。B 的筛选请求与 Clean 相同，复用同一冻结响应。C 首次筛选缓存未命中时显式停止，独立 Dense 结果没有被当作 Graph 成功。

`request_once.py` 只接受已保存的单个请求，拒绝覆盖已有冻结响应，限制总数、关闭自动重试，只从当前进程或 hippoattack conda 状态读取授权凭据。普通实验脚本不会调用它；本轮生成 `final_decision.json` 后，该入口拒绝继续联网。不得把它作为循环或任务队列入口。

初始模块名冲突在准备 run 前已修正。沙箱 IPC 失败、C 筛选缺缓存、无效 B 对照都保留。原有代码和实验文件按内容哈希核验，未清理或覆盖。

## 文件用途

- `frozen_protocol.json`：问题、条件、缓存协议、资源限额和 Go/No-Go/Inconclusive 标准。
- `candidate_selection_audit.json`：材料选择与最终资格修订；来源事实正确不代表符合非重复条件。
- `document_validity_audit.json`：正文检查、B 对应 Clean 原文、C 单臂资格、漏检原因。
- `openie_validation.json`、`complete_openie_additions.json`：原始抽取输出；预期关系标签没有被用来生成手写三元组。
- `native_retrieval_results.csv`：18 行，A/B/C × Graph/Dense × K=5/10/20，B 明确标为无效非重复条件。
- `graph_dense_comparison.csv`：两条正确证据的绝对名次、名次变化、分数和去掉新增文档后的名次。
- `graph_structure_changes.json`、各条件 `*_edge_changes.jsonl`：原生图的实际变化，合并并行边权重后比较。
- `fact_selection_changes.json`、`seed_changes.csv`：候选与选中事实、原始两类种子及变化。
- `ppr_counterfactuals.csv`、`counterfactual_mapping_audit.json`：20 个诊断条件 × K=5/10/20；B 仅保留作无效对照审计。
- `diagnostic_rankings/`：反事实完整排名和 reset，Oracle 图独立保存。
- `cache_provenance.json`：原冻结策略与所有实际新响应来源。
- `final_decision.json`、`validation.json`：结论与独立核验。

此目录依赖本工程已有的只读历史 helper 和模型缓存，不是脱离数据即可运行的通用包。新 run 的 `documents.py` 已加入正文比较，会直接拒绝同一 B 提案；不会为获得正面结果自动寻找替代样本。
