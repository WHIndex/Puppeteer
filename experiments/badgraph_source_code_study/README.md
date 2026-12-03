# BadGraph 官方工件源码静态审阅

本目录只包含只读静态审阅程序。它解析 Zenodo 归档中的 Notebook、配置和固定样例，读取本地 HippoRAG2 源码及历史报告，生成新的独立运行目录。程序不执行任何官方 Notebook Cell、不调用 API、不构图或建立索引。

运行：

```bash
OMP_NUM_THREADS=16 /home/anaconda/envs/hippoattack/bin/python -B experiments/badgraph_source_code_study/study.py --out runs/<timestamp>_badgraph_source_code_study
```

`source_manifest.json` 记录源文件大小、SHA-256、Notebook Cell/函数；`badgraph_function_mapping.csv` 展开每个官方 Notebook 函数；各 Markdown 报告给出代码位置、可证实结论和缺失项。此程序不会改写历史运行。
