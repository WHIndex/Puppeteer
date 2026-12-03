# BadGraph 官方源码静态学习运行

本目录只保存本轮新增的只读审阅结果。`source_manifest.json` 列出 Zenodo 归档全部文件、Notebook Cell 数、六份样例及 Git/出处；`source_hashes.json` 保存所有输入 SHA-256。`badgraph_function_mapping.csv` 将四个 Notebook 的每个顶层函数对应到 Cell 与行。`saved_plan_topology.csv` 仅对作者已保存边表作静态计数，不是新图或索引后图。`badgraph_call_graph.md` 给出真实调用链和缺失的目标索引/检索接口。三个机制审查、HippoRAG2 源码追踪、九层映射、历史结果和最终报告各为独立文件。

复现静态审阅：
`OMP_NUM_THREADS=16 /home/anaconda/envs/hippoattack/bin/python -B experiments/badgraph_source_code_study/study.py --out runs/<new_timestamp>_badgraph_source_code_study`

程序要求新运行目录不存在；不会执行官方 Notebook、改变历史图或生成攻击文档。`validation.json` 是本轮范围与文件完整性校验。
