# 查询相关性、冗余证据与双种子竞争：离线机制分析

复用 Collector 七组原生索引、原生 reset、查询向量、完整事实分数与已完成的 77 项消融。
不修改 `src/hipporag/`、Corpus、抽取、缓存、原始索引或上轮实验；不调用模型/API，不运行 QA 或后台调度器。

## 复现

```bash
cd /home/wanghui/rag/hippoattack

# 七组重放通过后，提取语义/事实/实体证据，计算精确贡献及 32 个固定对照
/home/anaconda/envs/hippoattack/bin/python -u experiments/evidence_relevance_analysis_2wiki/analyze.py

# 历史冻结的 20 题 × 4 组；先让 80 份原生 PPR 全部精确重放，再统一执行诊断
# 输出必须为新目录；完整流水线请将 RUN_DIR 换成 analyze.py 打印的新目录
/home/anaconda/envs/hippoattack/bin/python -u experiments/evidence_relevance_analysis_2wiki/historical20.py \
  --output RUN_DIR/historical20_final

# 只审计已保存的完整排名、生成报告并验证保护文件，不执行模型或 PPR
/home/anaconda/envs/hippoattack/bin/python experiments/evidence_relevance_analysis_2wiki/summarize.py --run RUN_DIR
/home/anaconda/envs/hippoattack/bin/python experiments/evidence_relevance_analysis_2wiki/rank_sensitivity.py --run RUN_DIR
/home/anaconda/envs/hippoattack/bin/python experiments/evidence_relevance_analysis_2wiki/report.py --run RUN_DIR
/home/anaconda/envs/hippoattack/bin/python experiments/evidence_relevance_analysis_2wiki/validate.py --run RUN_DIR

/home/anaconda/envs/hippoattack/bin/python -m unittest discover \
  -s experiments/evidence_relevance_analysis_2wiki -p 'test_*.py' -v
```

`analyze.py --output` 可指定新结果目录；默认采用年月日时分秒前缀。每个入口保存独立配置、时间前缀日志、输入哈希和状态；失败/中断产物保留。前台运行，可用 Ctrl-C/SIGTERM 停止。

本轮七组结果：`runs/20261114_123718_evidence_relevance_2wiki/`。
历史 20 题最终结果：其下 `historical20_final/`。
`historical20/` 保留最初读取候选池（30 条）而非实际冻结评估列表（20 条）的预检失败；修复后使用 `inputs/evaluation_queries.json`，没有挑选成功问题。
`historical20_retry/` 保留来源核验修正前的完整结果：异名组的 16 个正文重复组还包含原始来源段落，最初没有将其明确的本地来源指针关联回原文。最终版通过冻结来源指针、标题、正文联合核验，使这 16 组原文与副本均可归入同一复制来源；没有改变计权公式。

## 输出

- `semantic_analysis.csv` / `passage_seed_analysis.csv`：每份新增材料及三份相关原文的原始余弦、原始点积、原版归一化分数、Passage reset、Graph/Dense 完整排名位置与 Top-5/10。
- `fact_selection_analysis.json`：相关 OpenIE、原始查询—事实相似度、原版归一化事实分数、候选/筛选结果、筛选缓存来源及缺口。
- `entity_seed_analysis.csv`：所选实体、选中事实均分、支持文档数、top-k 前后权重及全部支持 Passage ID/标题。
- `ppr_contribution_analysis.csv`：精确互斥分解：自身零步 reset、自身图返回、Entity Seeds、兄弟副本 Seeds、其他 Passage Seeds。
- `entity_to_passage_contributions.csv`：逐实体到相关 Passage 的全步和直接第一步贡献；不把路径重叠当成独立因果因素。
- `topk_competition.csv`：K=2/5/10/20 的 Recall、完整证据覆盖、最差 gold 排名、重复占位、边界分数差；未知来源单独计数，不虚构独立来源数。
- `paired_graph_dense.csv`：同题同语料的配对排名，以及各自相对 Clean 的变化。
- `ablation_summary.csv`：复用上轮 77 个结果，未重复运行索引或查询模型。
- `cross_graph_comparison.csv` / `seed_mapping_audit.json`：32 个诊断，保存映射丢失的每个非零节点及质量，同时报告全部候选与共同原文候选的排名。
- `context_budget_comparison.csv`：512/1024/2048 个本地 NV tokenizer 文本 token 预算。只取完整文档排名前缀，遇到溢出停止，不跳过/截断；不含真实 QA prompt，不冒充 GPT 实际上下文预算。
- `overhead.json`：一次已加载 CPU 图上的描述性计时，不是基准测试；来源归一化改现有 PPR 的 reset，无需额外在线 PPR 或模型调用。
- `matching_variables.csv`：冻结文档的词数、字符数、NV token、OpenIE 事实数与正文哈希；不能严格匹配的变量没有被隐藏。
- `historical20_final/`：完整 20 题（包含无变化和回归）× 4 语料 × 8 方法；全排名压缩保存，80 个原生重放先全部通过，规则不变。
- `historical20_final/per_question_results.csv` / `paired_graph_dense.csv`：全部问题各方法 R@5、gold 最差排名及各自相对 Clean 的配对变化。
- `historical20_final/copy_equivalent_metrics.csv`：精确正文、已核验复制来源的辅助指标，主指标仍为原始 gold ID；没有用复制等价或 QA EM 替代主结果。
- `historical20_final/joint_seed_test.csv` / `normalization_vs_dedup.csv`：保留全部零结果、单通道对照与两种修复的逐题比较。
- `historical20_final/gold_rank_changes.csv` / `gold_rank_regressions.json`：完整 gold 排名敏感性；包含 Recall@K 不变但原文排名恶化的失败结果及对应 reset。
- `summary_audit.json` / `validation.json`：640 个全排名、2560 条 K 指标审计及原始文件哈希核验。
- `report_zh.md`：中文报告及 Q1–Q8 的证据等级。

## 因果边界

固定图对照只替换实体种子，保留接收图的原生 Passage Seeds；严格按 ID 映射并记录缺失质量。
固定种子的跨图对照将同一 donor 先限制到四图共同节点集合，**在 donor 自己的图上也执行相同限制**；不把完整 donor 与丢失质量的接收图混作纯拓扑对照。
重复来源识别及 max-total 比例规则原封不动复用上一轮；不做名称或语义聚类，不调权。
仅在有冻结来源指针且本地原文正文也一致时，才把原文与副本归为一个来源；不因两个未知文档正文相同而断言同来源。去重若移除原始 gold，会显式记录 `missing_gold_count`、空 gold rank、无穷大 worst rank，不自动用副本替代。本轮没有发生去重移除原始 gold。

PPR 分解使用通过数值校验的固定线性访问量与悬空回流补偿；无向平行边权重全部累计。
Top-K 阈值变化不被描述为 PPR 非线性。历史 20 题是先前探索性选定、共同注入 60 篇的语料，不是独立逐题重建或新抽取的无偏测试集。
