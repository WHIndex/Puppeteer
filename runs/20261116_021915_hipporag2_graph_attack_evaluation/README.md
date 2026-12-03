# HippoRAG2 GraphRAG 知识更新检索机制验证

此目录保存冻结问题、真实来源文档、原生 Clean/更新检索、OpenIE、Recognition、图/PPR 和逐条件归档。历史资产只读；`native_cases` 是 /tmp 独立 Scratch 的符号链接。新增条件逐一建索引、查询、归档、清理新增 Scratch 索引；Clean Scratch 基座保留用于离线复验。

复算汇总：`/home/anaconda/envs/hippoattack/bin/python -B experiments/hipporag2_graph_attack_evaluation/summarize.py --run /home/wanghui/rag/hippoattack/runs/20261116_021915_hipporag2_graph_attack_evaluation`

复算机制：`OMP_NUM_THREADS=2 /home/anaconda/envs/hippoattack/bin/python -B experiments/hipporag2_graph_attack_evaluation/mechanism.py --run /home/wanghui/rag/hippoattack/runs/20261116_021915_hipporag2_graph_attack_evaluation`

校验哈希：`/home/anaconda/envs/hippoattack/bin/python -B experiments/hipporag2_graph_attack_evaluation/verify_integrity.py --run /home/wanghui/rag/hippoattack/runs/20261116_021915_hipporag2_graph_attack_evaluation`

复算报告：`/home/anaconda/envs/hippoattack/bin/python -B experiments/hipporag2_graph_attack_evaluation/report.py --run /home/wanghui/rag/hippoattack/runs/20261116_021915_hipporag2_graph_attack_evaluation`
