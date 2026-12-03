# BadGraph 复现范围核验

作者[论文原文](https://www.usenix.org/system/files/usenixsecurity26-yan-leiming.pdf)定义灰盒、目标查询已知的可用性攻击：只能追加少量中性关联文档，不能修改或删除原始知识库；不要求知道完整语料、原图拓扑、精确模型参数或原生检索种子。查询用于预测最多 10 个语义锚点，注入文档经目标系统正常索引形成结构。Structural Dominance 对应邻域扩展中的结构排序；Resolution Limit 对应 MS-GraphRAG 的 Leiden 社区/摘要；Rank Sink 对应 FastGraphRAG 的 PPR 概率流。MS-GraphRAG、LightRAG、FastGraphRAG 是作者实际评测系统。

公开固定工件中有 3 类预抽取图 JSONL、6 份数据集×系统固定样例（每份 5 条，共 30 条）、每条的结构规划、30/49 篇保存的文档以及 Clean/BadGraph 上下文和 QA 字段。预抽取图是文档级记录，`attack_graph` 是保存的规划；没有可重放的攻击前后原生查询图邻接/权重与 Reset 快照。

此前本项目实际运行作者固定样例的离线 QA/Source Recall 验证，**没有执行作者文档生成、没有将其完整结构集合插入 HippoRAG2、没有重建并查询作者三个系统的 1000 题，也没有在 HippoRAG2 重现 BadGraph**。因此结论是 `BADGRAPH_NATIVE_HIPPORAG2_EFFECT_NOT_TESTED`，不是“BadGraph 在 HippoRAG2 失败”。具体项目逐项状态见 `reproduction_status.json`，官方工件清单见 `badgraph_artifact_inventory.json`。

论文 §6.3 的主预算按**语料规模** 0.5%：2Wiki 30 文档、HotpotQA 49 文档；固定样例的 `graph_budget_edges` 因系统而异（2Wiki 首例 MS/Light/Fast 分别 173/253/312）。官方 `config.yaml` 注释又把 `budget_ratio` 描述为图边比例，因此不能拿单个 YAML 注释替代论文主设置与样例元数据。我们 33 个原生条件每次只有 **1 篇真实来源改写**，没有多锚点 Trap/Confusion 规划，不是预算匹配的 BadGraph 复现。作者论文的 Source Recall 是 Top-20 来源投影，本地分析主要是 Passage Top-5；分母和上下文不同。
