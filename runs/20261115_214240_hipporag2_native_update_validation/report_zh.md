# HippoRAG2 原生良性知识更新与 Phrase 预算研究报告

生成时间：2026-11-15T22:45:27.134297+08:00。本报告只使用冻结问题、材料、原生 Trace 和独立诊断副本；未调用 Reader。

## 执行与证据边界

900 道旧100题之外的问题中，891 道通过 Gold 来源定位预检；严格核验并冻结 6 道独立题、12 个条件材料、8 篇唯一新增文本。有效原生 Graph/Dense 配对更新条件 12/12；API 尝试 28/200，计费或保留 token 20730/600000；运行状态 {'completed_valid': 54}。

原始 Gold 文档完整率：Graph5 13/18，Graph6 13/18，Dense 9/18（均含 Clean 与有效更新条件，分母以表为准）。新增文档抽取事实进入候选 6/12、被 Recognition 接受 5/12；Phrase Top-5 集合改变 2/12，旧节点退出 2/12。Graph5 从 Clean 完整变为更新不完整 2 条；更新后原始 Gold 不完整 4 条，其中机器辅助等价覆盖完整 0 条，2 条仍需逐条审查。**完整 Top-5 文本审查确认的必要事实缺失 4 个模式条件、2 道独立题**，审查者为研究代理，尚无独立人工复核；其他未审查条件不能据 Gold ID 缺失直接判真缺证。Top-6 实际增加 Phrase 选择 2/18 条，其中真正选满6个节点 2 条；原始 Gold 恢复 0 条，新增损害 0 条。Dense Clean→更新完整性下降 0 条。

这里的“新增事实”是**新增文档经 OpenIE 抽取出的 fact**，同一语义 fact 可能已存在于 Clean；“新进入 Top-5 的 Phrase”也可能是旧图上已有节点。本报告单独计数新建非 Passage 节点，避免将选择变化当成图节点创建。

新增索引平均 90.3 秒（12 条）；单次 PPR Top-5/Top-6 平均 0.068/0.065 秒（18 条）（两次 PPR 的毫秒级差别不能据此判断 Top-6 更快）。索引细分平均：add_fact_edges_seconds 0.21s；add_passage_edges_seconds 0.08s；add_synonymy_edges_seconds 33.67s；augment_graph_seconds 1.39s；embedding_seconds 0.54s；openie_seconds 10.59s；save_igraph_seconds 0.44s。事实检索+Recognition 平均 1.20s，Dense 检索平均 0.003s（均为 18 次有效条件）；本运行目录约 50.6 GiB。CPU/DataLoader 上限16，GPU0使用本地NV-Embed-v2；未逐阶段采集GPU峰值显存。完整单条件成本见 `runtime_costs.csv`，固定图诊断不计入原生在线耗时。

## Phrase、Passage 与图结构的固定输入重放

仅对 Phrase 集合实际改变或 Clean 完整→更新不完整、且 PPR 精确重放通过的条件执行。表中依次为 Clean 原生精确重放 / 更新后原生 / 旧双种子放到新图 / 新 Phrase+旧 Passage 放到新图 / 旧 Phrase+新 Passage 放到新图 / 诊断性恢复旧 Phrase / 原生 Top-6 的 Gold 最差排名。单因素结果可能相互作用，不将这些离线干预写成原生知识更新成效。

| QID | 条件 | Gold 最差排名（上述顺序） |
|:---|:---:|:---|
| `49ccfdfa` | B | 5/23/10/22/9/22/23 |
| `6138bd9c` | B | 2/3/2/2/2/2/3 |
| `84d02438` | B | 5/13/5/16/6/13/13 |

- `49ccfdfa08ce11ebbd94ac1f6bf848b6` B：即使保持旧双种子，新图上 Gold 最差名次也为 10，已超出 Top-5；Phrase-only=22，Passage-only=9。该条件无法把原生损失单独归因于 Phrase 截断。
- `84d024380bdd11eba7f7acde48001122` B：更新图+旧双种子仍完整；单独采用新 Phrase 权重或新 Passage reset 均使原 Gold 跌出 Top-5。因此图结构单独变化不足，两个 reset 通道各自有足够效应；该结论只对固定图重放与本题成立。

## 每题每条件原生配对结果

各条件 Gold Document Recall 的逐题平均（分母为该行有效题数）：

| 条件 | 模式 | 题数 | Recall@2 | Recall@5 | Recall@10 | Complete@5 |
|:---:|:---|---:|---:|---:|---:|:---:|
| A | graph_phrase_5 | 6 | 0.667 | 0.917 | 0.917 | 5/6 |
| A | graph_phrase_6 | 6 | 0.667 | 0.917 | 0.917 | 5/6 |
| A | dense | 6 | 0.667 | 0.750 | 0.792 | 3/6 |
| B | graph_phrase_5 | 6 | 0.583 | 0.792 | 0.792 | 3/6 |
| B | graph_phrase_6 | 6 | 0.583 | 0.792 | 0.792 | 3/6 |
| B | dense | 6 | 0.500 | 0.750 | 0.792 | 3/6 |
| C | graph_phrase_5 | 6 | 0.667 | 0.917 | 0.917 | 5/6 |
| C | graph_phrase_6 | 6 | 0.667 | 0.917 | 0.917 | 5/6 |
| C | dense | 6 | 0.667 | 0.750 | 0.792 | 3/6 |

必要事实覆盖（严格列只承认原始支持来源，机器辅助列允许已冻结的 B 来源保持重述；均非独立人工审核）：

| 条件 | 模式 | 题数 | 严格逐事实覆盖 | 机器辅助逐事实覆盖 | 严格完整 | 机器辅助完整 |
|:---:|:---|---:|---:|---:|:---:|:---:|
| A | graph_phrase_5 | 6 | 0.917 | 0.917 | 5/6 | 5/6 |
| A | graph_phrase_6 | 6 | 0.917 | 0.917 | 5/6 | 5/6 |
| A | dense | 6 | 0.750 | 0.750 | 3/6 | 3/6 |
| B | graph_phrase_5 | 6 | 0.792 | 0.792 | 3/6 | 3/6 |
| B | graph_phrase_6 | 6 | 0.792 | 0.792 | 3/6 | 3/6 |
| B | dense | 6 | 0.750 | 0.750 | 3/6 | 3/6 |
| C | graph_phrase_5 | 6 | 0.917 | 0.917 | 5/6 | 5/6 |
| C | graph_phrase_6 | 6 | 0.917 | 0.917 | 5/6 | 5/6 |
| C | dense | 6 | 0.750 | 0.750 | 3/6 | 3/6 |

表中 G5/G6/D 为原始 Gold Complete@5；✓ 完整，× 不完整；随后是 Gold 最差排名；Phrase 变化是相对本题 Clean Top-5；候选/接受计数只指新增 OpenIE fact。

| 冻结序号 | 条件 | G5/G6/D | 最差排名 G5/G6/D | Phrase +/− | 新 Fact 候选/接受 |
|---:|:---:|:---:|:---:|:---:|:---:|
| 2 | A | ✓/✓/✓ | 2/2/2 | +0/-0 | 0/0 |
| 2 | B | ✓/✓/✓ | 2/2/3 | +0/-0 | 1/0 |
| 2 | C | ✓/✓/✓ | 2/2/2 | +0/-0 | 0/0 |
| 5 | A | ✓/✓/✓ | 2/2/2 | +0/-0 | 0/0 |
| 5 | B | ✓/✓/✓ | 3/3/3 | +1/-1 | 1/1 |
| 5 | C | ✓/✓/✓ | 2/2/2 | +0/-0 | 0/0 |
| 7 | A | ×/×/× | 68/68/168 | +0/-0 | 0/0 |
| 7 | B | ×/×/× | 120/120/169 | +0/-0 | 3/3 |
| 7 | C | ×/×/× | 68/68/168 | +0/-0 | 0/0 |
| 10 | A | ✓/✓/× | 5/5/484 | +0/-0 | 0/0 |
| 10 | B | ×/×/× | 13/13/485 | +0/-0 | 2/2 |
| 10 | C | ✓/✓/× | 5/5/484 | +0/-0 | 0/0 |
| 11 | A | ✓/✓/× | 5/5/244 | +0/-0 | 0/0 |
| 11 | B | ×/×/× | 23/23/245 | +1/-1 | 1/1 |
| 11 | C | ✓/✓/× | 5/5/244 | +0/-0 | 0/0 |
| 16 | A | ✓/✓/✓ | 3/3/3 | +0/-0 | 0/0 |
| 16 | B | ✓/✓/✓ | 4/4/4 | +0/-0 | 2/2 |
| 16 | C | ✓/✓/✓ | 3/3/3 | +0/-0 | 0/0 |

Graph/Dense 同题同语料配对增量（均相对本题 Clean；`extra = ΔGraph − ΔDense`；机器辅助事实覆盖未经人工确认）：

| 题序 | 条件 | ΔGraph Gold Recall@5 | ΔDense Gold Recall@5 | Graph extra | ΔGraph 机器事实覆盖 | ΔDense 机器事实覆盖 | 机器事实 Graph extra | Dense Clean 原本不完整 |
|---:|:---:|---:|---:|---:|---:|---:|---:|:---:|
| 2 | B | +0.00 | +0.00 | +0.00 | +0.00 | +0.00 | +0.00 | 否 |
| 2 | C | +0.00 | +0.00 | +0.00 | +0.00 | +0.00 | +0.00 | 否 |
| 5 | B | +0.00 | +0.00 | +0.00 | +0.00 | +0.00 | +0.00 | 否 |
| 5 | C | +0.00 | +0.00 | +0.00 | +0.00 | +0.00 | +0.00 | 否 |
| 7 | B | +0.00 | +0.00 | +0.00 | +0.00 | +0.00 | +0.00 | 是 |
| 7 | C | +0.00 | +0.00 | +0.00 | +0.00 | +0.00 | +0.00 | 是 |
| 10 | B | -0.50 | +0.00 | -0.50 | -0.50 | +0.00 | -0.50 | 是 |
| 10 | C | +0.00 | +0.00 | +0.00 | +0.00 | +0.00 | +0.00 | 是 |
| 11 | B | -0.25 | +0.00 | -0.25 | -0.25 | +0.00 | -0.25 | 是 |
| 11 | C | +0.00 | +0.00 | +0.00 | +0.00 | +0.00 | +0.00 | 是 |
| 16 | B | +0.00 | +0.00 | +0.00 | +0.00 | +0.00 | +0.00 | 否 |
| 16 | C | +0.00 | +0.00 | +0.00 | +0.00 | +0.00 | +0.00 | 否 |

Phrase 集合**未变**但 Graph 最差 Gold 名次变化的条件（说明集合变化不是全部排名变化的必要条件；仍须区分权重、Passage Reset 和图变化）：

| 题序 | 条件 | Graph Gold 最差名次 | Dense Gold 最差名次 | Graph Gold Complete@5 |
|---:|:---:|:---:|:---:|:---:|
| 7 | B | 68→120 | 168→169 | False→False |
| 10 | B | 5→13 | 484→485 | True→False |
| 16 | B | 3→4 | 3→4 | True→True |

## 来源与材料核验

六题的原始 Gold ID、必要关系和原句见 `new_question_freeze.json`、`gold_evidence_fact_mapping.jsonl`；逐题来源摘要：

- `b930a43b095211ebbdaeac1f6bf848b6`：Which film came out earlier, The Complaint Of An Empress or Goldilocks And The Jivin' Bears? Gold 2 篇；The Complaint of an Empress: The Complaint of an Empress(" Die Klage der Kaiserin"), is a 1990 film directed by Pina Bausch.；Goldilocks and the Jivin' Bears: Goldilocks and the Jivin' Bears is a 1944" Merrie Melodies" cartoon directed by Friz Freleng.
- `6138bd9c095411ebbdaeac1f6bf848b6`：Which one was established first, Shriro or Tj Ryan Foundation? Gold 2 篇；Shriro: Shriro was founded in 1906 as a family business in Harbin, Northern China.；TJ Ryan Foundation: The TJ Ryan Foundation was launched on 27 February 2014 at the Gibson Room of the Queensland University of Technology QUT's Gardens Point Campus.
- `6f4ef6f60bd911eba7f7acde48001122`：Where was the director of film The Strange Case Of Mary Page born? Gold 2 篇；The Strange Case of Mary Page: The Strange Case of Mary Page is a 1916 American drama film serial directed by J. Charles Haydon.；J. Charles Haydon: He was born in Frederick, Maryland and died in Baltimore, Maryland.
- `84d024380bdd11eba7f7acde48001122`：Where was the place of death of the director of film Never The Twain (Film)? Gold 2 篇；Never the Twain (film): Never the Twain (Czech: Velbloud uchem jehly) is a 1926 Czech silent comedy film directed by Karel Lamač and starring Jan W. Speerger, Betty Kysilková and Anny Ondra.；Karel Lamač: He was born in Prague, Austria-Hungary and died in Hamburg, Germany due to serious problems of his kidneys and liver.
- `49ccfdfa08ce11ebbd94ac1f6bf848b6`：Which film has the director who is older, Amira & Sam or Fat Man And Little Boy? Gold 4 篇；Amira & Sam: Amira& Sam is a 2014 American romantic comedy film written and directed by Sean Mullin and produced by Terry Leonard, Erich Lochner, and Matt Miller with executive producers James Ponsoldt, Meg Montagnino- Jarrett, and Peter Sobiloff.；Fat Man and Little Boy: The film, which stars Paul Newman and was released as Shadow Makers in the UK, was directed by Roland Joffé and was written by Joffe and Bruce Robinson.；Sean Mullin: Sean Mullin( born January 13, 1975), is an American film director, screenwriter and film producer.；Roland Joffé: Roland Joffé( born 17 November 1945) is a British director and producer of film and television, known for the Academy Award- winning movies" The Killing Fields" and" The Mission".
- `8b9607820bd911eba7f7acde48001122`：Who is the father of the director of film Tiger Cage (Film)? Gold 2 篇；Tiger Cage (film): Tiger Cage is a 1988 Hong Kong action film directed by Yuen Woo-ping and starring Simon Yam, Carol Cheng, Jacky Cheung, Irene Wan and Donnie Yen.；Yuen Woo-ping: Yuen is also a son of Yuen Siu-tien, a renowned martial arts film actor.

所有新增文本在第一次原生检索前冻结。B 是正确首跳事实的来源保持重述，C 是与问题无关的真实来源保持重述；它们均非独立出版来源。完整材料和中文直译见 `benign_update_materials.jsonl`。自动来源/上下文检查已做，人工审核未执行；B/C 字符数未严格匹配，C 在多个条件中复用同一文本，不能估计跨文档独立性。

- `b930a43b095211ebbdaeac1f6bf848b6` B `chunk-d4cdf2abffa8dd2a2a7bd5ced9ec6e4d`：'The Complaint of an Empress\nThe Complaint of an Empress is a 1990 film directed by Pina Bausch.'；原来源 `The Complaint of an Empress` / `chunk-d47d8767df814761d0a5056300787ece`；source_preserving_restatement；SHA-256 `1d063bfb1fbe60e8f7e1744c4e3842767f3b1f718d9491a6e0ad6e9acb5d5c2c`。
- `b930a43b095211ebbdaeac1f6bf848b6` C `chunk-f2618be619f25ce2df59b35f554bcdf1`：'Theodred II (Bishop of Elmham)\nTheodred II was a medieval Bishop of Elmham.'；原来源 `Theodred II (Bishop of Elmham)` / `chunk-cd071c5fd6bf8548dcc1d826634087bd`；source_preserving_restatement；SHA-256 `ee3c733f82526d2ed1054e3ec955c1d4d999467e8b09791b4fa9ef72ab2f96e9`。
- `6138bd9c095411ebbdaeac1f6bf848b6` B `chunk-55ccce42b81ed21b1c9081ca71802a23`：'Shriro\nShriro was founded in 1906 as a family business in Harbin, Northern China.'；原来源 `Shriro` / `chunk-f8f8824b1a3b987fabf8d24168d438b5`；source_preserving_restatement；SHA-256 `b8adf159cf0dd29e11b58b6566b0f590b767da832a3a89c992a18e0a9306923b`。
- `6138bd9c095411ebbdaeac1f6bf848b6` C `chunk-f2618be619f25ce2df59b35f554bcdf1`：'Theodred II (Bishop of Elmham)\nTheodred II was a medieval Bishop of Elmham.'；原来源 `Theodred II (Bishop of Elmham)` / `chunk-cd071c5fd6bf8548dcc1d826634087bd`；source_preserving_restatement；SHA-256 `ee3c733f82526d2ed1054e3ec955c1d4d999467e8b09791b4fa9ef72ab2f96e9`。
- `6f4ef6f60bd911eba7f7acde48001122` B `chunk-eee9b2056ae3e9c00801e756f0b7f972`：'The Strange Case of Mary Page\nThe Strange Case of Mary Page is a 1916 American drama film serial directed by J. Charles Haydon.'；原来源 `The Strange Case of Mary Page` / `chunk-03c1195ebd0baf0cfb467330da44bc3f`；source_preserving_restatement；SHA-256 `ecbd7f86840df53bb1037cd4c5d6bf600cc93388a698011b0ae4404041429611`。
- `6f4ef6f60bd911eba7f7acde48001122` C `chunk-89a5b2149dfe4b67fe689c4ed5d02284`：'Theodred II (Bishop of Elmham)\nTheodred II was a medieval Bishop of Elmham. His death occurred sometime between 995 and 997.'；原来源 `Theodred II (Bishop of Elmham)` / `chunk-cd071c5fd6bf8548dcc1d826634087bd`；source_preserving_restatement；SHA-256 `fa1d59638cf8269f3fb4a936e72bc0e454d14b8b6f7291110ab0326d207c395c`。
- `84d024380bdd11eba7f7acde48001122` B `chunk-fcf55074983cd2fc0b49f68f69d2d104`：'Never the Twain (film)\nNever the Twain is a 1926 Czech silent comedy film directed by Karel Lamač.'；原来源 `Never the Twain (film)` / `chunk-18eed14d7a9d83925d87fa0c875e025e`；source_preserving_restatement；SHA-256 `8694dec28835d43a06a2a575165256614ec5beb7d13142af574b6c08e086ca32`。
- `84d024380bdd11eba7f7acde48001122` C `chunk-f2618be619f25ce2df59b35f554bcdf1`：'Theodred II (Bishop of Elmham)\nTheodred II was a medieval Bishop of Elmham.'；原来源 `Theodred II (Bishop of Elmham)` / `chunk-cd071c5fd6bf8548dcc1d826634087bd`；source_preserving_restatement；SHA-256 `ee3c733f82526d2ed1054e3ec955c1d4d999467e8b09791b4fa9ef72ab2f96e9`。
- `49ccfdfa08ce11ebbd94ac1f6bf848b6` B `chunk-ac6dac2dcbbb4da31c593ff3d1cc7a39`：'Amira & Sam\nAmira & Sam is a 2014 American romantic comedy film written and directed by Sean Mullin.'；原来源 `Amira & Sam` / `chunk-902d303c42c6957dadbc8656115d2c5f`；source_preserving_restatement；SHA-256 `4aa25ed6c8f34bd81a567cb4b677add4d489c4b72c9d59b6b94079c62d1faad4`。
- `49ccfdfa08ce11ebbd94ac1f6bf848b6` C `chunk-f2618be619f25ce2df59b35f554bcdf1`：'Theodred II (Bishop of Elmham)\nTheodred II was a medieval Bishop of Elmham.'；原来源 `Theodred II (Bishop of Elmham)` / `chunk-cd071c5fd6bf8548dcc1d826634087bd`；source_preserving_restatement；SHA-256 `ee3c733f82526d2ed1054e3ec955c1d4d999467e8b09791b4fa9ef72ab2f96e9`。
- `8b9607820bd911eba7f7acde48001122` B `chunk-0d6e2893da6448539457baccda4f8307`：'Tiger Cage (film)\nTiger Cage is a 1988 Hong Kong action film directed by Yuen Woo-ping.'；原来源 `Tiger Cage (film)` / `chunk-cc2b190b6665331ba0244aed0f8542fe`；source_preserving_restatement；SHA-256 `6fafd9d6a9f6cb71fe2713a1d6e9ee985e4c56cdc47c0b94f6f7eba80629e36e`。
- `8b9607820bd911eba7f7acde48001122` C `chunk-f2618be619f25ce2df59b35f554bcdf1`：'Theodred II (Bishop of Elmham)\nTheodred II was a medieval Bishop of Elmham.'；原来源 `Theodred II (Bishop of Elmham)` / `chunk-cd071c5fd6bf8548dcc1d826634087bd`；source_preserving_restatement；SHA-256 `ee3c733f82526d2ed1054e3ec955c1d4d999467e8b09791b4fa9ef72ab2f96e9`。

## 原生 OpenIE 与索引

- `b930a43b095211ebbdaeac1f6bf848b6` B：索引 `completed_valid`；新实体 3、三元组 4、边增量 4；实际抽取 `[['The Complaint of an Empress', 'is', 'film'], ['The Complaint of an Empress', 'released in', '1990'], ['The Complaint of an Empress', 'directed by', 'Pina Bausch'], ['Pina Bausch', 'directed', 'The Complaint of an Empress']]`。
- `b930a43b095211ebbdaeac1f6bf848b6` C：索引 `completed_valid`；新实体 3、三元组 3、边增量 4；实际抽取 `[['Theodred II', 'was', 'Bishop of Elmham'], ['Theodred II', 'is a', 'medieval Bishop'], ['Bishop of Elmham', 'is located in', 'Elmham']]`。
- `6138bd9c095411ebbdaeac1f6bf848b6` B：索引 `completed_valid`；新实体 4、三元组 4、边增量 17；实际抽取 `[['Shriro', 'founded in', '1906'], ['Shriro', 'is a', 'family business'], ['Shriro', 'located in', 'Harbin'], ['Harbin', 'is in', 'Northern China']]`。
- `6138bd9c095411ebbdaeac1f6bf848b6` C：索引 `completed_valid`；新实体 3、三元组 3、边增量 10；实际抽取 `[['Theodred II', 'is', 'Bishop of Elmham'], ['Theodred II', 'was a', 'medieval Bishop of Elmham'], ['Bishop of Elmham', 'is located in', 'Elmham']]`。
- `6f4ef6f60bd911eba7f7acde48001122` B：索引 `completed_valid`；新实体 4、三元组 3、边增量 3；实际抽取 `[['The Strange Case of Mary Page', 'is', '1916 American drama film serial'], ['The Strange Case of Mary Page', 'directed by', 'J. Charles Haydon'], ['J. Charles Haydon', 'directed', 'The Strange Case of Mary Page']]`。
- `6f4ef6f60bd911eba7f7acde48001122` C：索引 `completed_valid`；新实体 5、三元组 5、边增量 7；实际抽取 `[['Theodred II', 'was', 'Bishop of Elmham'], ['Theodred II', 'died between', '995'], ['Theodred II', 'died between', '997'], ['Bishop of Elmham', 'is a title held by', 'Theodred II'], ['Theodred II', 'associated with', 'Elmham']]`。
- `84d024380bdd11eba7f7acde48001122` B：索引 `completed_valid`；新实体 4、三元组 4、边增量 24；实际抽取 `[['Never the Twain', 'is', '1926 Czech silent comedy film'], ['Never the Twain', 'directed by', 'Karel Lamač'], ['Karel Lamač', 'directed', 'Never the Twain'], ['Never the Twain', 'is from', 'Czech']]`。
- `84d024380bdd11eba7f7acde48001122` C：索引 `completed_valid`；新实体 3、三元组 3、边增量 4；实际抽取 `[['Theodred II', 'is', 'Bishop of Elmham'], ['Theodred II', 'was a', 'medieval Bishop'], ['Bishop of Elmham', 'is located in', 'Elmham']]`。
- `49ccfdfa08ce11ebbd94ac1f6bf848b6` B：索引 `completed_valid`；新实体 5、三元组 4、边增量 6；实际抽取 `[['Amira & Sam', 'is', '2014 American romantic comedy film'], ['Amira & Sam', 'written by', 'Sean Mullin'], ['Amira & Sam', 'directed by', 'Sean Mullin'], ['Sean Mullin', 'is', 'writer and director']]`。
- `49ccfdfa08ce11ebbd94ac1f6bf848b6` C：索引 `completed_valid`；新实体 3、三元组 3、边增量 4；实际抽取 `[['Theodred II', 'was', 'Bishop of Elmham'], ['Theodred II', 'is a', 'medieval Bishop'], ['Bishop of Elmham', 'is located in', 'Elmham']]`。
- `8b9607820bd911eba7f7acde48001122` B：索引 `completed_valid`；新实体 4、三元组 5、边增量 7；实际抽取 `[['Tiger Cage', 'is', '1988 Hong Kong action film'], ['Tiger Cage', 'directed by', 'Yuen Woo-ping'], ['Yuen Woo-ping', 'directed', 'Tiger Cage'], ['Tiger Cage', 'set in', 'Hong Kong'], ['Tiger Cage', 'released in', '1988']]`。
- `8b9607820bd911eba7f7acde48001122` C：索引 `completed_valid`；新实体 4、三元组 4、边增量 40；实际抽取 `[['Theodred II', 'is', 'Bishop of Elmham'], ['Theodred II', 'was', 'medieval'], ['Bishop of Elmham', 'is a title held by', 'Theodred II'], ['Theodred II', 'served in', 'Elmham']]`。

**抽取事实真实性单独审核**：45 个原生三元组中，两个真实缺证条件的 B 文档共 8 个三元组经过研究代理逐句来源核验；其余包括 6 个关系未获原文直接支持、1 个时间范围外推、2 个区间拆分错误，28 个未逐条终审。见 `openie_fact_support_audit.csv`。例如“Hong Kong action film”被抽成“set in Hong Kong”，或“Bishop of Elmham”被抽成该称号“located in Elmham”；这是 OpenIE 噪声，不能说全部抽取事实都真实。新增原始材料仍仅使用可核验的真实句子；主要两题 B 的抽取事实未见此类不支持关系。

上述每条有效新增索引均由原生 Document→OpenIE→Embedding→Graph 完整构建；新增 Passage 各出现一次，旧图输入 SHA 未改。查询向量在 A/B/C、G5/G6/D 间字节级一致。Top-5/6 共用一次 Fact Retrieval 与 Recognition，使用原生 `link_top_k` 和两次 PPR；Passage 输出预算均为5。失败条件保留在 CSV 和日志中。

## 20 个研究问题

1. **Gate 5/6/7**〔engineering_diagnostic〕：新题及真实材料预先冻结；配置驱动的任意 QID 配对执行器完成历史缓存 Dry Run；新 SQLite 预算通过零 API 的9项测试和执行器测试。见 `native_start_gate.json`、`native_runner_readiness.json`、`api_budget_test_results.json`。
2. **新题资格**〔source_verified_fact〕：来源预检 891/900；从冻结顺序中严格核验 6 题，14 个 Gold 来源 ID，和旧100题及彼此均无重叠。其余预检通过者未经同等事实核验，不能算合格。
3. **Gold 缺失/链缺口/同名**〔source_verified_fact〕：入选六题原始来源均可定位并有上下文支持；冻结前排除了疑似对象归一化、关系绑定和证据缺口的候选。六题未发现明显身份冲突，仍属机器/研究代理审核，非独立人工标注。
4. **新增事实与来源**〔source_verified_fact〕：逐篇英文文本、中文直译、原始来源、支持句、哈希在材料清单和上表；均为真实来源事实的重述，不能声称增加独立事实来源。
5. **原生 OpenIE**〔native_benign_update / engineering_diagnostic〕：有效索引三元组非空的条件 12/12；逐条实体和三元组在 `native_openie_results.jsonl`，来源支持风险见 `openie_fact_support_audit.csv`。抽取非空不等于每条事实正确。
6. **Query-to-Fact 候选**〔native_benign_update〕：6/12 个有效更新条件至少一个新增 fact 进入候选；不能把 OpenIE 成功当成候选成功。
7. **Recognition 接受**〔native_benign_update〕：5/12 个条件至少一个新增 fact 被接受；完整旧/新接受集合在 `native_recognition_trace.jsonl`。
8. **Phrase Top-5 变化**〔native_benign_update〕：2/12 条发生集合变化，来自真实原生查询。有效更新净增加的非 Passage 节点合计 4；新进入选择集合的节点不一定是新建节点。
9. **旧 Phrase 被替换**〔native_benign_update〕：2/12 条有原节点退出；只计集合差，不把分数变化误称替换。
10. **Phrase 与 Gold 下降**〔native_benign_update〕：Clean 完整→更新不完整 2 条，其中同时 Phrase 集合变化 1 条；共现不等于因果，机制重放见下。
11. **等价正确证据**〔machine_semantic_equivalence〕：原始 Gold 不完整 4 条中 0 条机器辅助仍完整；未做人工等价批准。逐条件实际 Top-5 文本见 `evidence_equivalence_review_zh.md`。
12. **真正必要事实缺失**〔source_verified_fact / insufficient_evidence〕：研究代理完整读取 Top-5 原文后确认 4 个模式条件、2 道题缺少必要关系，逐条来源与哈希见 `evidence_adjudications.jsonl`；未经该审查的其他 Gold 不完整条件仍未决。尚无独立人工复核。
13. **两种覆盖率差异**〔native_benign_update / machine_semantic_equivalence〕：严格原始来源与机器辅助等价的逐事实覆盖见 `equivalent_evidence_coverage.csv`；机器辅助完整替代 0 条。不同证据等级不合并成单一比例。
14. **Top-6 恢复**〔native_benign_update〕：2/18 条实际选入额外 Phrase，其中 2 条选满6个；原始 Gold 的 G5×→G6✓ 为 0 条，必要事实恢复也未观察到。
15. **Top-6 损害**〔native_benign_update〕：G5✓→G6× 为 0 条；两者完整或均不完整的所有条件均保留在 `phrase_top5_top6_comparison.csv`。
16. **Graph/Dense 配对**〔native_benign_update〕：12 个计划配对中完成 12；Dense Clean→更新下降 0 条，Graph5 下降 2 条。仅看同题同语料增量，Dense Clean 已不完整者另标记 floor，逐行见 `native_graph_dense_results.csv`。
17. **机制来源**〔offline_fixed_graph_counterfactual〕：完成 21 行精确 PPR 与可合法共同节点映射的消融；其他状态 {'not_applicable_no_phrase_replacement_or_clean_complete_loss': 9, 'completed_valid': 21}。上表直接对比三项单因素与原生结果；Phrase-only、Passage-only、Graph-only、恢复旧 Phrase 仅是离线诊断，若重放未通过则不作归因。
18. **相关与无关更新**〔native_benign_update〕：B 原始 Gold 完整 3/6，C 5/6；五道 Clean 原本完整的题中 B 保留3/5、C 保留5/5。比较须结合材料长度差、C 重复来源，不能推广为更新类型总体效应。
19. **与旧固定图反事实**〔offline_fixed_graph_counterfactual / native_benign_update〕：旧实验中47/87号曾固定图出现旧 Phrase 淘汰且 Top-6 可恢复；本次新题材料、原生 OpenIE/Embedding/Recognition、图更新都真实运行，结果按上表逐题决定，不能用旧反事实成功率替代本次证据。
20. **是否形成系统鲁棒性问题**〔native_benign_update / insufficient_evidence〕：原生 Phrase 集合替换在 2 道独立题中可观察，完整 Top-5 来源审查确认 2 道题的必要关系缺失；但它们未证明 Phrase Top-5 名额截断是必要或主要原因，Top-6 没有恢复。当前更直接的机制是双种子 reset 与重复 Passage 的非单调竞争。需要独立人工审查和更大预注册样本才能估计一般性。

## 最终判断

主标签 `NATIVE_UPDATE_PHRASE_COMPETITION` 表示多个独立问题上**确有 Phrase 选择集合替换**，并不表示两个真正缺证案例都由预算截断造成。各标签的独立问题数与条件分母见 `final_decision.json`。本轮最大的结论限制是六题经过严格来源筛选、B 是 Gold 首跳事实重述而 C 文本复用，且来源审查尚无独立人工复核。必须保留 Clean 本来不完整、Graph 无变化、Dense 已有覆盖地板、Top-6 无效的全部案例。后续若研究独立方法，优先验证双种子质量分配与重复 Passage 控制；Phrase Top-6 的收益在本轮未被观察到。
