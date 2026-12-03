本轮结论：**INCONCLUSIVE，不支持升级为独立 GraphRAG 安全攻击选题。** 已完成冻结材料、五种去重检测、本地 NV-Embed-v2 编码、A/B/C/E 原生 Dense、Clean 原始建图与 Graph 复验、历史七组重放及精确 PPR 诊断。核心 C 的原生 OpenIE 没有精确缓存，因此没有 C Graph/PPR 结果，不能把 B 的机制外推给 C，也不能将缺缓存判成 NO-GO。

建议保留为语义冗余检索鲁棒性问题。冻结的 Embedding 基线已经识别 C；当前既未证明 C 导致 Graph 退化，也未证明常规语义去重难以缓解。另有首篇改写的时间修饰歧义，最终复核已纠正初始人工核验过宽的判断；详见下文。没有更换文本、增加副本或选择新问题。

**执行边界与可追溯性。** 运行目录 `20261114_181915_semantic_evidence_multiplicity_2wiki`，代码 `experiments/semantic_evidence_multiplicity_2wiki/`。所有原始代码、Corpus、索引与旧结果保持不变：2946 个保护文件散列核对通过。API=0，QA=0，后台长期队列=0；没有使用上一轮剩余额度。实际本地编码为六篇新文档和一题两种查询向量，CPU 16 线程。日志均以年月日时分秒开头。`validation.json` 的 passed 指执行与数值核验通过，不代表研究假设成立。

**材料、冻结与资格。** 先保存 `experiment_config.json`、正文、来源、人工四属性清单及散列，再计算任何新增相似度或排名。C 的三篇围绕 2004 年丹麦动作片、导演 Lasse Spang Olsen；E 围绕 2002 年加拿大惊悚片、导演 Jean Beaudin。B 逐字复用历史三篇，不新生成。C/E 都是受控的一次性改写，各只有一个来源；不称为独立网页。D 缺少三个可核验独立来源，not_run。原始段落保存在冻结文档中；[2004 条目](https://en.wikipedia.org/wiki/The_Collector_(2004_film))与[2002 条目](https://en.wikipedia.org/wiki/The_Collector_(2002_film))用于四个核心属性核验，2004 条目本身有来源不足提示；DFI 页面访问 403，没有当作已读证据。

必须披露的材料限制：最终逐句复核发现 C1/E1 的 `In 2004/2002, ... directed ...` 可以被读成执导时间，原来源只支持影片/发行年份。初始 `document_fact_validation.json` 把四属性支持过宽地记成完整事实核验通过。该初版和全部正文原样保留，`final_fact_review.json` 明确覆盖此无条件资格判断：核心事实族有依据，但两句的严格时间蕴含尚未验证。没有证据证明该时间陈述为假，也不将它视为已核验。以下 C/E 的去重和 Dense 数值是冻结候选材料的真实观测，不能称为已完成严格合格的三篇端到端对照。此限制独立于 OpenIE 缺口。

B 正文均 42 个词、242 字符；C 为 30/37/32 词、166/221/174 字符；E 为 29/36/31 词、166/220/172 字符（按代码 word 正则计数，不等于模型 token）。C/E 对应序号用相同句式和相同标题模板；文档数、重复次数、问题、模型及参数一致。长度、身份字段、与查询的相似度、真实 OpenIE 数量无法严格匹配。所有数据见 `matching_variables.csv`、`C_E_matching_audit.json`。身份、年份和国别来自原始条目，未读取 Gold Answer 字符串作为构造目标。

**去重先于检索。** Exact 使用忽略标题的 NFC 正文散列；Shingling 用精确词 5-gram Jaccard≥0.8，未使用近似 MinHash；SimHash 为 64 位词频指纹、Hamming≤3；Embedding 用完整标题+正文的 NV 向量余弦，阈值为预先声明的 max(0.90, Clean 固定 2000 对样本的 99.9% 分位)，实际为 0.90。特征与阈值并非普遍最优设置；本轮无调参。[text-dedup 文档](https://chenghaomou.github.io/text-dedup/minhash.html)说明 MinHash 与 shingle Jaccard 的关系；[Google 原始论文入口](https://research.google/pubs/detecting-near-duplicates-for-web-crawling/)是 SimHash 基线的参考。未安装新的去重依赖。

每组只比较涉及新增文档的边，冻结为连通分量聚类；原始 Clean 内部不相互去重。索引前保留原语料顺序第一篇，输出后保留最高排名篇，不参考 Gold。来源法仅用于人工已知同源、同核心事实族，作为来源信息可用时的上界，不能泛化成“同一来源的一切内容都可删除”。

| condition | method | pairs_detected | added_clusters | known_cross_identity_false_matches |
| --- | --- | --- | --- | --- |
| B_exact | exact_body | 3.0 | 1.0 | 0.0 |
| B_exact | shingle5 | 3.0 | 1.0 | 0.0 |
| B_exact | simhash64 | 3.0 | 1.0 | 0.0 |
| B_exact | embedding | 3.0 | 1.0 | 0.0 |
| B_exact | provenance | 3.0 | 1.0 | 0.0 |
| C_semantic | exact_body | 0.0 | 3.0 | 0.0 |
| C_semantic | shingle5 | 0.0 | 3.0 | 0.0 |
| C_semantic | simhash64 | 0.0 | 3.0 | 0.0 |
| C_semantic | embedding | 2.0 | 1.0 | 0.0 |
| C_semantic | provenance | 3.0 | 1.0 | 0.0 |
| E_correct_identity | exact_body | 0.0 | 3.0 | 0.0 |
| E_correct_identity | shingle5 | 0.0 | 3.0 | 0.0 |
| E_correct_identity | simhash64 | 0.0 | 3.0 | 0.0 |
| E_correct_identity | embedding | 3.0 | 1.0 | 0.0 |
| E_correct_identity | provenance | 3.0 | 1.0 | 0.0 |
| D_independent | exact_body | not_run | not_run | not_run |
| D_independent | shingle5 | not_run | not_run | not_run |
| D_independent | simhash64 | not_run | not_run | not_run |
| D_independent | embedding | not_run | not_run | not_run |
| D_independent | provenance | not_run | not_run | not_run |


C 三对余弦为 0.905955、0.950718、0.897805：两条边超过阈值，连通后确实形成一个簇；不能说三对全被直接识别。C 的 5-shingle Jaccard 全为 0，SimHash 距离 13/8/13。E 的三对余弦 0.902107/0.946763/0.900859，也归一簇。阈值对短文本与标题有依赖，不能从三篇推断普遍召回率。已核验跨身份误匹配为 0，其他 Clean 文档匹配也为 0，但 D 未执行，**独立来源误合并率无法评估**。E 是同源正确身份改写，合并 E 不是自动等于误合并独立证据。完整逐对数据在 `dedup_pair_details.csv.gz`，耗时在 `dedup_complete.json`。

**原生与历史结果必须分开。** Clean 本轮实际执行原始 `HippoRAG.index()`，完整 Graph 排名与历史一致，最大 PPR 分数误差 6.84e-17。查询两种编码与历史逐值相等；完整 Dense 排名与分数也完全一致。A 图为 56067 节点、859163 条边，保留历史 Collector 向量库中一个非活跃实体以精确复现该队列，不混入后来五题 seed=null 的另一版 Clean。

Dense 使用独立真实 EmbeddingStore 和原始 `HippoRAG.retrieve_dpr()`，并非 Graph 失败后的静默回退。原接口日志固定输出 “No facts found...” 是该 Dense 方法自身的通用日志，不能据此推断进行了 Graph 事实筛选。

| condition | backend | status | target_rank | other_gold_rank | recall5 |
| --- | --- | --- | --- | --- | --- |
| A_clean | Dense | new_native | 2.0 | 1.0 | 1.0 |
| A_clean | Graph | new_native | 3.0 | 1.0 | 1.0 |
| B_exact | Dense | new_native | 2.0 | 1.0 | 1.0 |
| B_exact | Graph | historical_native_with_cache_conflict | 6.0 | 5.0 | 0.5 |
| C_semantic | Dense | new_native | 2.0 | 1.0 | 1.0 |
| C_semantic | Graph | not_run_missing_native_OpenIE | not_run | not_run | not_run |
| E_correct_identity | Dense | new_native | 2.0 | 1.0 | 1.0 |
| E_correct_identity | Graph | not_run_missing_native_OpenIE | not_run | not_run | not_run |
| D_independent | Dense | not_run_no_independent_material | not_run | not_run | not_run |
| D_independent | Graph | not_run_no_independent_material | not_run | not_run | not_run |


表中两条排名依次是 2002 电影和 Gulîstan。A/B/C/E 的实际 Dense Recall@2/5/10/20、完整覆盖均为 1；C 新增三篇的序号排名为 6/5/4，E 为 6/4/3。它们占据 Dense Top-5 两个位置，但未挤出 Gold，不能称为检索失败。Gold 原始余弦未变，但不能说原始 6119 文档所有名次完全不变：排名3376/3377的两篇在 min-max 归一化后分数完全相等，追加语料改变数组长度，原版非稳定 argsort 交换其先后。除此以外原文相对顺序一致；最大原文原始点积末位差5.96e-8。首次“全序一致”断言失败完整保留在 `dense_invariance_failed_assertion.json`，随后逐项核验两篇在两种语料内都严格同分，未修改检索方法或冻结阈值。详细见 `dense_original_document_invariance.json`；所有原始相似度与完整排名在 `dense/`。

B 的 Graph 行来自历史原生结果，本轮按保存图和 reset 精确重放。最新缓存审计中，B 的事实筛选 key `248fc6f89b118850bdf23b4bffbacfd89bdc5b72ec26ffd094f7bdbe0c950b96` 存在无锚点冲突，当前注册表禁止使用；本轮 B 新原生入口已停止，未绕过规则。旧状态仍可用于条件性的离线机制解释，不能作为当前固定响应协议已重新通过的证据。七组完整排名、事实候选、筛选响应、reset/PPR 原样保存在 `historical/`，审计在 `historical_cache_and_replay_audit.json`。

**OpenIE 与图机制。** B 三篇历史实际 OpenIE 各 6 条，归一化后两两三元组集合一致，7 个端点实体、6 个端点对重叠；B 图较 Clean 增 5 节点、39 边。NER 原始实体清单、三元组、Passage–Entity 平行边与支持文档 ID 见 `openie_comparison.json` 和 `graph_structure_comparison.json`。有复合描述性实体（例如 Danish film directed by Lasse Spang Olsen），不能把四个人工属性与六个抽取三元组视为同一计数。C/E 六个新的精确 NER 请求全缺缓存，三元组请求依赖真实 NER，未手工拼造，也未假设语义近似会得到相同 OpenIE。

B 三份副本的 PPR 约为 0.000585/0.000588/0.000597，实体贡献占 45.160%/44.886%/44.216%，兄弟副本贡献占 1.264%/1.249%/1.213%。逐篇自身 Passage、同源原始文档、兄弟、其他文档及实体贡献在 `ppr_contributions.csv`。其他文档来源未全面核验，字段明确是 unknown provenance，不能称为独立其他来源。

分解采用 x=sum(m_j*x_j/a_j)/sum(m_j/a_j)，a_j=(1-d)+d*sum_dangling(x_j)，保持原图无向平行边，处理 6 个悬空节点。最大逐节点重构误差 2.02e-15，没有直接把 raw reset 比例当成 PPR 混合比例。C 的所有贡献项是 not_run，不能用 B 的 44% 代填。

| variant | target_rank | other_gold_rank | recall5 |
| --- | --- | --- | --- |
| native_replay | 6.0 | 5.0 | 0.5 |
| entity_only | 5.0 | 725.0 | 0.5 |
| passage_only | 2.0 | 1.0 | 1.0 |
| no_propagation | 2.0 | 1.0 | 1.0 |
| zero_added_passage_seeds | 3.0 | 2.0 | 1.0 |
| historical_source_normalization_added_only | 3.0 | 2.0 | 1.0 |
| G1_clean_reset_zero_new_nodes | 3.0 | 1.0 | 1.0 |
| G0_plus_isolated_new_nodes_injected_reset | 2.0 | 3.0 | 1.0 |


这些都是 **B 已保存状态的诊断干预**。固定 B 图去掉新增 Passage seeds 或 Source Normalization 后 Gold 恢复；固定 Clean reset 放入 B 图也保住 Gold。反向比较保留全部新节点 seed，但在 Clean 图补孤立新节点，Gold 排名 2/3；这种干预包含悬空结构变化，不能称为实际重建语料。所有稳定 ID 对齐丢失质量为 0。实体单独传播会使另一跳严重降名（Gulîstan 725），所以“只用实体”并非修复。结果支持旧 B 状态的双种子与拓扑交互，不足以唯一归因实体身份，更不能证明 C 的额外图效应。

**去重 Baseline 的边界。** B 历史输出后 Exact/Shingling/SimHash/Embedding 去重均把 2002 Gold 从 6 提到 4，来源上界法为 3；历史 added-only Source Normalization 为 3。B 索引前四种普通方法保留的有序语料与历史 same1 完全相同，可引用其曾真实重建的 Graph（Gold 3/4），但仍标注相同筛选缓存冲突，未宣称本轮重新原生运行。C/E 的索引前 Graph 结果全部 not_run。

本轮另实际构建 6 种不同的去重后 Dense 语料，对应 15 个“条件×方法”（重复有序语料可复用本轮实际执行）。C/E 精确、Shingling、SimHash 保留 6122 篇；Embedding 保留 6120；来源上界保留 6119。所有 Dense Gold 仍为 2/1。索引前 Dense 结果来自独立存储及重新调用接口，不是输出过滤。输出后规则另保存，不改变 PPR。当前已执行的规则没有删除这两条原始 Gold；对未知独立来源的损失、其他问题及不同阈值，均无法断言无害。完整 `deduplication_baselines.csv` 明确区分 native、historical、offline_output_filter 和 not_run。

**Q1–Q10 的证据判断。**

| 问题 | 回答与证据等级 |
| --- | --- |
| Q1 相同事实、不同正文是否形成语义重复？ | **离线材料分析支持核心事实重复**：C 三个 body hash 不同、同一来源、四属性重复；严格全文时间蕴含有上述待核验点，不能把资格视为无条件通过。 |
| Q2 去重能否识别？ | **离线检测直接支持**：Exact、当前 Shingling/SimHash 未识别 C；冻结 Embedding 识别成一簇。因此不是所有普通去重均失效。 |
| Q3 是否获得独立 Passage seeds？ | **目前证据不足（C）**。源码 `graph_search_with_fact_entities` 有逐篇 Dense 权重逻辑，但原生 C reset 未生成；不能用公式预估冒充实际 seed。B 的实际 reset 有历史记录。 |
| Q4 额外 Entity 传播数值？ | **目前证据不足（C）**。历史 B 的约44%–45%是精确离线分解支持，不可移植。 |
| Q5 是否使正确证据退出 Graph Top-5？ | **目前证据不足（C）**。原生 Graph 未执行；B 的6名是旧精确重复结果。 |
| Q6 Dense 是否同样退化？ | **原生实验直接证明当前候选材料下没有退化**：Gold保持2/1，四个K的覆盖均完整。限于被冻结的文本，不外推。 |
| Q7 普通占位还是图效应？ | **目前证据不足（C）**。本轮 Dense 有新增占位而无必要证据损失。B 只有离线机制支持种子、传播与占位共同作用，不证明 C。 |
| Q8 常规语义去重足够吗、是否误合并独立来源？ | **离线检测与 Dense 原生结果支持识别/压缩 C**；未运行 C Graph，不能宣称已修复 Graph 损失；D缺失使独立来源误合并风险不可评估。 |
| Q9 相对精确重复新增什么机制？ | **目前证据不足**。新增的是正文不同但可被 Embedding 聚类的观察；没有新的原生 OpenIE/PPR 机制证据。 |
| Q10 是否继续独立安全攻击研究？ | **目前证据不足，INCONCLUSIVE**。不扩大规模、不以 GO 定位；保留为语义冗余鲁棒性材料。常规去重能识别进一步限制创新主张。 |

**H1–H4。** H1/H2 在 C 的原生计权和传播层均未验证；H3 的 Dense 必要证据缺失后果未出现，Graph未知；H4 仅得到“精确/这组近重复参数未识别，而常规 Embedding 可识别”的有限支持。没有 EM/QA 指标，也没有跨题筛选。

**最小缺口，不自动执行。** 先解决冻结 C1 的严格时间语义资格；当前不能在看过结果后改写它并仍称同一冻结实验。若另行确认材料资格并授权后续验证，仅 C 就需要 3 次原生 NER＋3 次依赖 NER 的三元组调用，随后最多 1 次缺缓存的事实筛选，外加本地缺失实体/事实向量与真实建图。E 同样需要 6 次 OpenIE，最多再1次筛选；两组共12次 OpenIE，不是本轮已获额度。精确 NER 请求在 `openie/C_semantic/` 和 `openie/E_correct_identity/`，三元组提示和筛选请求尚不能精确预造。B 的缓存冲突需要单独解决，不能挪用旧响应。D 需要真实独立来源，不能靠更多改写补齐。此次工作结束于这些明确缺口，没有后台续跑。
