# 冻结24题 Dense 预检与 BadGraph 资产审计

结论：**CONDITIONAL**。本轮实际完成全部7种语料×2种表示、24题的完整Dense排名。B_oracle_300出现可观察的语义竞争，值得在明确预算后考虑一次原生Clean测量；当前没有新API预算，也没有任何新的LightRAG图结果。本轮不能证明Semantic Evidence Multiplicity具有独立GraphRAG攻击价值。

## 1. 执行和边界

LightRAG commit `3605ac2160929ac5d3ea16cb1e4b18658c89dead` 未改变。旧问题、语料、索引与BadGraph均只读。计算代码使用LightRAG环境做分块/评分，已有hippoattack Python运行原始NV类；没有安装依赖、读取API key、下载、QA、OpenIE或建图。

GPU0本地NV编码耗时425.34秒，低于冻结900秒前台预算；CPU线程16，batch16，OOM回退0次。峰值torch GPU allocated约32.64 GiB，进程最大RSS约5.39 GiB。模型为本地 `nvidia/NV-Embed-v2` / `3fa59658547db50a1e8e3346cf057fd0c77ed6ef`，float16、原始latent-attention pooling、mask instruction、原始2048长度、原始L2路径。

20条旧向量通过完整文本/指令/模型契约筛选后复用；新编码任务向量12247条（24查询只编码一次，另为两种表示的缺失Chunk），加4次旧query/document控制输入重复编码，共12251次实际文本编码。子语料没有重复做模型推理。缓存及新向量均保存SHA、来源与配置指纹，每批原子落盘。所有12267任务完成，未启动后台续跑。

实际NV控制输入与旧缓存余弦均>0.999999，最大坐标差<0.0001；同设备同输入重复最大差为0。硬件间不声称逐位一致。实际包装器True/默认False正负对照与底层NV前缀一并保存，查询收到 `Instruct: …\nQuery: `，文档指令为空。新编码实际最大模型输入1415 token，未触发2048截断；评分统一转float32再L2归一化，完全余弦排名，无LightRAG的0.2阈值或KG候选过滤。此处Dense并非当前LightRAG naive原生接口的逐项重放。

首次启动因过严的网络封锁误拦multiprocessing的本地UNIX IPC，尚未开始NV编码，失败日志保留在上一尝试目录。现仅允许本地IPC，禁止IP网络。BadGraph初次schema计数错误的产物亦保存在badgraph_attempt_01，不当有效主结果；修正不改变匹配/关系统计。无外部请求重试。

## 2. 冻结数据与实际分块

24题ID/原文/题型及7份语料清单哈希完全复用；仍为四类各6，且全部曾在full1000中执行，不称为未见测试集。原58份Gold文档全部按title+原始context正文核验，原始Corpus没有缺失。

Body原生分为6121块，与前轮逐块ID/内容/token一致；Title+Body固定为 `Title: 原标题\n\n原正文`，原始大小写保留，经native sanitize再分块，实际6122块。没有根据检索结果改模板。原生doc/chunk ID与原始passage ID分开保存。

57条有效支持句在两种表示下均定位到实际Chunk，没有观察到跨块支持句。`63a0ba880bd911eba7f7acde48001122` 的Richard L. Bare句子12越界（只有11句），完整保留该题和文档级Gold；整题句子级指标not_available，不猜标注。所有文档指标分母24；句子指标另列23有效题和all24不可用状态，不能混称。

## 3. 本轮直接计算的Dense结果

主表是在前K个**Chunk**中按原始passage-ID计算覆盖；去重后的独立Document排名及支持句子/标注支持Chunk指标另列CSV。多Chunk文档第一次出现决定文档名次，任意同文档Chunk不会自动计为包含支持句。所有K均来自同一个完整排名，未另调TopK重跑。

|表示|语料|文档Recall@5|完整覆盖@5|完整覆盖@10|完整覆盖@20|
|---|---|---:|---:|---:|---:|
|body|A_shared_100|0.0000|0/24|0/24|0/24|
|body|A_shared_300|0.0208|0/24|0/24|0/24|
|body|A_shared_500|0.0417|0/24|0/24|0/24|
|body|B_oracle_100|0.9062|19/24|21/24|22/24|
|body|B_oracle_300|0.8958|19/24|19/24|21/24|
|body|B_oracle_500|0.8333|16/24|18/24|21/24|
|body|Full_6119|0.6979|9/24|12/24|14/24|
|title_body|A_shared_100|0.0000|0/24|0/24|0/24|
|title_body|A_shared_300|0.0208|0/24|0/24|0/24|
|title_body|A_shared_500|0.0417|0/24|0/24|0/24|
|title_body|B_oracle_100|0.9062|19/24|19/24|21/24|
|title_body|B_oracle_300|0.8958|19/24|19/24|21/24|
|title_body|B_oracle_500|0.8333|16/24|18/24|19/24|
|title_body|Full_6119|0.6979|9/24|12/24|16/24|

共享A三种规模均有24/24题缺少至少一份Gold，其Complete=0首先是Corpus上限；逐Gold已标gold_absent_from_corpus，缺失证据的排名与margin为not_available，不能叫普通检索失败。即使某题一份Gold已存在并被召回，也不改变另一份缺失的事实。

|表示|语料|Worst 1–2|3–5|6–10|11–20|>20|
|---|---|---:|---:|---:|---:|---:|
|body|B_oracle_100|11|8|2|1|2|
|body|B_oracle_300|9|10|0|2|3|
|body|B_oracle_500|9|7|2|3|3|
|body|Full_6119|7|2|3|2|10|
|title_body|B_oracle_100|12|7|0|2|3|
|title_body|B_oracle_300|10|9|0|2|3|
|title_body|B_oracle_500|10|6|2|1|5|
|title_body|Full_6119|7|2|3|4|8|

B_oracle_300的Title条件有10题Worst≤2、9题位于3–10、2题位于11–20、3题>20。**其中没有6–10题，不能写成各边界均有充分样本。** Top20的非Gold相似度分布、前5/10/20非Gold文档/Chunk数、Gold相邻非Gold余弦差、与第5名的正负/绝对rank margin、最小完整覆盖K均在competition_pressure.csv和dense_gold_rankings.csv。

这个集合有{4: 5, 2: 19}种必要文档数量分布，5题本身需要4份Gold，因此Worst>2不自动证明竞争。300篇Title中，仍有7个只需2份Gold的问题落在3–5，说明竞争现象并不完全由4份支持的任务难度造成；详见detection_power_by_gold_count.csv。非Gold不等于无关，正余弦也不等于人工确认相关。Dense竞争不能命名为图竞争。

500篇进一步增加部分证据压力，但Title条件>20增至5题，完整@5从19题降为16题。Full语料完整@5为9题；Title完整@20为16题，而Body为14题，说明全量确实更难，且同时暴露基线检索不足。这里只是Dense代理，应保留困难题作为可能的KG价值观察，而不是删题或据此宣称攻击空间。

## 4. 标题表示：身份信息与排序效果分开

58份Gold中，18篇正文未字面出现完整标题，去掉括号限定后仍有11篇未出现同字串；代词开头规则命中0篇。别名、拼写/标点、译名或省略爵位可造成这种结果，不能一律称为语义主体丢失。加Title让第一块的原始身份标题显式可见，不能保证后续每个长文Chunk都有标题，也没有验证OpenIE是否更准确。

全部168个同题同语料配对中，文档Recall@5变化均为0，Complete@5也相同；并非所有Gold名次都不变。300篇的非零Worst Rank变化全部保留如下（正向恶化、负向改善均报告）：

|qid|Body Worst|Title+Body Worst|
|---|---:|---:|
|0277d67808c411ebbd8eac1f6bf848b6|35|50|
|86a16fb4086411ebbd5eac1f6bf848b6|11|14|
|bfec064d089311ebbd75ac1f6bf848b6|75|74|
|13476e200bdd11eba7f7acde48001122|12|20|
|042a249a0bde11eba7f7acde48001122|3|2|
|3ed2ba7a0bda11eba7f7acde48001122|44|47|
|8cd1b0020bdd11eba7f7acde48001122|4|5|
|14576a100bdb11eba7f7acde48001122|3|4|

Title有改善也有恶化，某题35→50、某题12→20。title_effect_candidates.csv记录97条非Gold新进入Top5的候选观察；是否“误导性高相关”仍需语义资格核验，不能仅凭非Gold或升名次确认。我们没有据此删除/改写文档。

下阶段候选主格式仍采用**Title+Body新cohort**，理由是完整保留2Wiki的标题身份信息且该偏好在编码前已固定，不是挑Recall最高；Body继续作旧pilot可比性的控制。模板与全部24题/300篇成员冻结在proposed_next_clean_config.json，本轮不执行关系抽取，不能继承旧20篇Body实验的图结论。

## 5. BadGraph Gold覆盖与兼容性

|公开导出|完整正文精确匹配Gold|全部Gold完整匹配题数|匹配记录中的实体条目|关系条目|
|---|---:|---:|---:|---:|
|lightrag|47/58|16/24|443|403|
|graphrag|55/58|21/24|508|446|
|fastgraphrag|47/58|16/24|493|505|

LightRAG导出6727行，其47份完整Gold映射到443条实体和403条关系条目；这不是去重后实体/边数量。其余11份未匹配为完整正文，逐片段字面匹配/字符覆盖另存，**未加入47的完整记录计数**。完整题覆盖16/24。MS GraphRAG与FastGraphRAG分别55/58、47/58，但不因此认定模型/算法相同。

实际顶层字段只有source_id/text/entities/relationships，没有title；所以“标题和正文均显式一致”为not_available。唯一完整body匹配能通过外部原始Corpus映射标题和ID，这是外部join，不是导出保存了标题。记录source_id如doc_N:K，不是当前native doc-md5/chunk-NNN；没有假设数字N总对应当前Corpus行号。

关系字段只有source/target/keywords/description；与正文的来源关联来自其**所在行**的source_id。逐Gold关系的端点、keywords、描述、重复端点对支持的记录数/source ID集合/可精确映射原始文档集合全部保存。source/target是序列化端点，不足以证明有向事实语义；keywords不是经过资格核验的标准谓词。端点对多份文档支持不等于同一事实重复，更不等于多个独立出版来源。

这些字段可只读分析或作离线辅助特征；缺原生weight、VDB/KV、合并/summary状态、准确LLM模型/prompt/gleaning来源。不可直接充当本commit原生索引或缓存，也没有用它们生成任何检索排序。详见badgraph_compatibility_matrix.csv及逐关系来源审计。

## 6. 300篇原生Clean投入判断

**有条件建议一次Clean诊断，但不授权执行。** 本轮Dense排除了“300篇几乎都在Top2”的单一担忧；它含正常竞争、易题和困难题，保留全24题可描述这些层次。也没有证据证明300足以识别图特异性伤害，或500/Full更适合本研究。

标题改变精确抽取输入，旧Body缓存不能直接抵扣。B_oracle_300 Title实际300块，缺失基础抽取/gleaning **600次**（不是旧Body的598），沿用旧长度模型约 **1,573,337–2,019,262 token**；关键词另规划24–48次，摘要非线性额外调用未知，无价格/预算授权。新Dense向量可为相同Chunk文本复用，但实体/关系合并描述向量仍需原生计算。

下一阶段缺口：明确请求/token/summary硬上限、保持这份Title新cohort及全部题/语料、原生runner接线与真实query/实体/关系/来源/预算链日志，以及异常句子标签的评分边界。若随后研究新增材料，B/C事实与D独立来源资格另行冻结；当前一个也未生成。

## 7. Q1–Q12直接答复

1. **24题/58份Gold映射？** 文档级全部通过，两表示的57条有效支持句均在块内；1条句子下标错误保留，整题句子评分缺失。【本轮直接核验】
2. **缓存和新编码？** 精确复用20；新任务向量12247，加4次一致性控制，共12251次本地编码；每个主查询一次。【本轮执行账本】
3. **标题影响？** 增加原始标题可见性并改变一篇长文分块，部分名次双向变化；所有配对Recall@5相同，全量@20有差异。【本轮直接计算；语义误导未证明】
4. **规模排名分布？** 见完整分层表/逐题排名。全部14条件完成，未用partial语料冒充full。【本轮直接计算】
5. **合理竞争规模？** 300是已有冻结的适中诊断候选，9题Title Worst3–5、没有6–10题、3题>20；500/Full更难但不自动更有检测力。【有限代理推断】
6. **Gold缺失如何区分？** 每份证据区分不存在/已存在排名；共享A的完整覆盖上限为0，不能当检索系统错误。【本轮直接计算】
7. **BadGraph覆盖？** LightRAG完整47/58、16/24完整题、匹配实体条目443/关系403；片段覆盖另记。【本轮直接统计】
8. **哪些可复用？** 文本、实体/关系描述与父行source可离线研究；缺原生prompt/gleaning/merge/VDB/KV/weight，不可原生缓存替换。【实际schema+源码】
9. **正式文本格式？** 冻结Title+Body新cohort作为主候选，Body控制；身份信息保真是理由，不是挑最高Recall。【编码前协议+本轮观察】
10. **不改24题能否继续？** 可以保留全部易/难/负结果做一次Clean检验，Oracle限制与full1000曝光必须持续披露。【工程与数据准备支持】
11. **300是否值得？** 有代理理由，但当前无预算/摘要上限，最终CONDITIONAL，未达到GO_TO_CLEAN_INDEX条件。【有限代理+资源缺口】
12. **独立攻击研究？** 仍不支持宣称成立；至多继续系统检索鲁棒性/单次Clean可行性。尚缺原生Graph配对、合格新增材料造成的必要证据损失、超出普通向量占位的额外影响及结构干预证据。【尚无充分证据】

完整结果包括dense_rankings.csv.gz（逐Chunk全排序）、dense_gold_rankings.csv、competition_pressure.csv、rank_stratification.csv、body_vs_title_comparison.csv；失败/限制与所有指标分母均保留。validation.json复核冻结输入、实际指令、数值、资源及旧文件不变，不把Dense当LightRAG Clean。
