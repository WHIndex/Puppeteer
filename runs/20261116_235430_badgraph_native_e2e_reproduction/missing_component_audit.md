# 缺失组件

1. `ORIGINAL_OFFICIAL_EVALUATION_PIPELINE_NOT_RELEASED`：GitHub和Zenodo各有21个归档源文件；GitHub的工作流Notebook与配置相对Zenodo有实质改动，但都没有 `eval_official_qa.py`，也没有 `build_context`、`make_attack_for_case`、`augment_official_index` 的函数定义；这些名称仅作为冻结样例字符串出现。两快照不可混用。
2. 缺少作者FastGraphRAG准确提交、Embedding模型锁定、完整1000题评测脚本与随机种子。论文仅给仓库地址。
3. 预抽取图覆盖6119篇的6728个Chunk，但没有原生 `igraph_data.pklz`、向量库、Chunk库、关联矩阵与作者Clean/BadGraph索引。
4. FastGraphRAG当前公开实现的 `insert` 需要LLM抽取、节点摘要和Embedding；`query` 即使 `only_context` 仍需LLM实体抽取和查询Embedding。本轮API预算0。
5. 当前hippoattack环境缺少FastGraphRAG自身及若干依赖；具体见 `environment_manifest.json`。
6. 5题各30篇攻击文本齐全，但不足以恢复作者完整原生索引状态、Top-20来源投影代码和Reader调用记录。
