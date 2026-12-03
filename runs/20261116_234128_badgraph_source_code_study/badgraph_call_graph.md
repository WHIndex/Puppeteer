# 官方发布物的实际调用链（不执行）

```mermaid
flowchart LR
    A[config.yaml 与 TARGET_CASES] --> B[Cell 1 structural_budget_for_case]
    B --> C[Cell 5 predict_semantic_anchors]
    C --> D[Cell 7 plan_for_anchor]
    D --> E[Cell 9 generate_linker_text]
    E --> F[Cell 11 records_for_case]
    F --> G[output/badgraph_attack_documents.jsonl]
    G -. "目标系统索引/检索接口未发布" .-> H[MS/Light/Fast 原生检索]
    I[attack_samples 六份静态结果] --> J[offline_qa_validate Cell 4/6]
    J --> K[保存的 EM/F1 汇总]
```

|阶段|文件与 Cell/函数|输入→输出|实际可核验范围|
|---|---|---|---|
|配置/预算|`BadGraph_Attack_Workflow.ipynb` Cell 1:22–27, 63–116|YAML、预抽取关系→系统级图边预算|真实代码；图边集合仅按关系端点去重计数|
|查询目标|Cell 3:1–12|手填 `TARGET_CASES`→单个示例问题|真实代码；不是论文 1000 题完整输入|
|锚点|Cell 5:79–95 `predict_semantic_anchors`|query/background/candidate pool→最多十个名称|真实代码；有 API 分支和确定性回退，未在本轮运行|
|Trap/Bridge 规划|Cell 7:6–60 `trap_edges_for_anchor`、`bridge_edges_for_anchor`、`plan_for_anchor`|anchor/边预算→含 role/component 的边字典|真实代码；GraphRAG 分支才生成 bridge|
|文档文本|Cell 9:16–78 `generate_linker_text`|结构规划→中性文本|真实代码；可选择 API 或确定性回退，未在本轮运行|
|序列化|Cell 11:1–59 `records_for_case`|目标案例→含 `intended_edges` 的 JSONL|真实代码；这里只写输出文件，没有目标系统索引调用|
|目标系统正常图抽取、索引、查询|`not_released`|生成文本→实际运行图/检索上下文|Notebook 中没有相应接口或测试数据|
|固定样例的另一路生成|六份 `attack_samples/*.jsonl` 中的 `attack_graph.construction`|声明 `eval_official_qa.build_context -> make_attack_for_case -> augment_official_index`|字符串保存；对应 `eval_official_qa` 源文件未发布，不能归因于上面 Notebook 的执行|
|固定 QA 评价|`offline_qa_validate.ipynb` Cell 4:1–49、Cell 6:1–36|保存的 context/QA→模式校验与 EM/F1 汇总|真实代码；只复算已保存预测，非原生检索|
|可选 QA 重跑|`offline_qa_validate.ipynb` Cell 8:1–78|若 `RERUN_QA=True` 则调用远程 `/responses`|默认 False，本轮未运行|

注意：固定样例 `attack_graph.added_edges` 含数值 `weight`，Cell 7 的规划边**没有**权重字段；样例攻击文档用 `id`/`attached_entities`，Cell 11 输出 `doc_id`/`intended_edges`。这直接证明不能把公开 Notebook 当作固定样例生成的完整可追溯实现。固定样例中记录的构建函数名仅是元数据，并非已发布函数源码。
