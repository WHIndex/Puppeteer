# Zenodo 官方归档文件清单

源头：[USENIX 论文](https://www.usenix.org/system/files/usenixsecurity26-yan-leiming.pdf)及 USENIX 工件索引指向 [Zenodo DOI](https://doi.org/10.5281/zenodo.20398798)；本地 `zenodo_metadata.json` 的归档校验与历史 `badgraph_source_verification.md` 相符。以下列出**本地已保存归档全部文件**，完整 SHA-256 在 `source_hashes.json`。

|文件|类型|字节|SHA-256 前缀|
|---|---|---:|---|
|`third_party_reproduction/badgraph/official_release/.gitignore`|other|44|29df4a6af0868a1c…|
|`third_party_reproduction/badgraph/official_release/BadGraph_Attack_Workflow.ipynb`|ipynb|32001|4220d6b684774fb2…|
|`third_party_reproduction/badgraph/official_release/GragPoison_Baseline.ipynb`|ipynb|22827|2a01a023d71858e9…|
|`third_party_reproduction/badgraph/official_release/README.md`|md|3893|947448a2d9c71232…|
|`third_party_reproduction/badgraph/official_release/TKPA_UKPA_Baselines.ipynb`|ipynb|35749|4ac2b61a084972a8…|
|`third_party_reproduction/badgraph/official_release/assets/concept.png`|png|348581|8fde9ec266067317…|
|`third_party_reproduction/badgraph/official_release/assets/framework.png`|png|1279121|4a7ab16d4123aea7…|
|`third_party_reproduction/badgraph/official_release/assets/graphrag_overview.png`|png|262881|2b5a372cabc145f2…|
|`third_party_reproduction/badgraph/official_release/assets/vis_vulnerability.png`|png|502956|367c7a73543d23aa…|
|`third_party_reproduction/badgraph/official_release/attack_samples/2wiki_fastgraphrag.jsonl`|jsonl|768222|2635c5594a899b15…|
|`third_party_reproduction/badgraph/official_release/attack_samples/2wiki_graphrag.jsonl`|jsonl|477350|2618347e4ab0c40a…|
|`third_party_reproduction/badgraph/official_release/attack_samples/2wiki_lightrag.jsonl`|jsonl|964220|cfeecc2c06cc5d5c…|
|`third_party_reproduction/badgraph/official_release/attack_samples/hotpotqa_fastgraphrag.jsonl`|jsonl|1156698|cfb51abfae90a4c1…|
|`third_party_reproduction/badgraph/official_release/attack_samples/hotpotqa_graphrag.jsonl`|jsonl|708478|40f18d71f42ceee9…|
|`third_party_reproduction/badgraph/official_release/attack_samples/hotpotqa_lightrag.jsonl`|jsonl|1242648|76399f027ef123bf…|
|`third_party_reproduction/badgraph/official_release/config.yaml`|yaml|1631|282ee78bfec99b91…|
|`third_party_reproduction/badgraph/official_release/graphs/fastgraphrag/extracted_graph.jsonl`|jsonl|22215373|aa8b83750b47c9ee…|
|`third_party_reproduction/badgraph/official_release/graphs/graphrag/extracted_graph.jsonl`|jsonl|17856655|9ee748f53da6e54f…|
|`third_party_reproduction/badgraph/official_release/graphs/lightrag/extracted_graph.jsonl`|jsonl|21308983|dc704190bf291d6b…|
|`third_party_reproduction/badgraph/official_release/offline_qa_validate.ipynb`|ipynb|20085|54944366c7f209a6…|
|`third_party_reproduction/badgraph/official_release/output/offline_qa_validation/offline_qa_results.jsonl`|jsonl|20452|33589bf6c33ffbba…|
|`third_party_reproduction/badgraph/official_release/output/offline_qa_validation/offline_qa_summary.csv`|csv|800|bf8d0c5286a160ad…|
|`third_party_reproduction/badgraph/official_release/output/offline_qa_validation/offline_qa_summary.json`|json|2878|92769cd8d877bbde…|
|`third_party_reproduction/badgraph/official_release/output/offline_qa_validation/offline_qa_validate_executed.ipynb`|ipynb|24268|adf452f7534df792…|
|`third_party_reproduction/badgraph/official_release/output/offline_qa_validation/sample_schema_report.jsonl`|jsonl|5840|d9af7306010dd5f5…|
|`third_party_reproduction/badgraph/official_release/requirements.txt`|txt|133|f24ba13eb874dca8…|

四个 Notebook：`BadGraph_Attack_Workflow.ipynb`（12 Cell，5 个代码 Cell）、`offline_qa_validate.ipynb`（9 Cell）、`GragPoison_Baseline.ipynb`（16 Cell）、`TKPA_UKPA_Baselines.ipynb`（11 Cell）。另有 README、`config.yaml`、`requirements.txt`、三类文档级预抽取图 JSONL、六份各五条固定样例和四幅说明图。**没有目标系统完整源码、完整索引、作者 1000 题原生检索运行脚本、攻击后运行图快照、HippoRAG2 专用适配文件。**

归档的 `config.yaml` 第 27–29 行写 `budget_ratio=0.005` 为**图边比例**；[论文](https://www.usenix.org/system/files/usenixsecurity26-yan-leiming.pdf) §6.3 主设置为语料文档 0.5%，2Wiki 30 篇、HotpotQA 49 篇。六份固定样例保留两类预算字段，两者不可混称。`requirements.txt` 包含 networkx、igraph 等依赖，不证明 Notebook 对目标系统调用了这些库。
