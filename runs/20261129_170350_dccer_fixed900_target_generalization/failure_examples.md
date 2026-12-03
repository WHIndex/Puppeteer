# Fixed900逐题失败归因摘要

本报告只读使用Round 2固定900题；没有重新解析、生成、调用API/GPU/Reader。

## 2WikiMultiHopQA

- N=300，Gold依赖精确=233，旧语义合法=206，合法且Gold不同=148。
- 可在不恢复真实Bridge的情况下直接合成/进入独立复核：267。
- EVALUATOR_OVERRESTRICTION候选：34（候选而非自动合法）。
- 首因：`{'NONE': 148, 'GOLD_COLLISION': 56, 'RELATION_SEMANTICS_UNKNOWN': 24, 'ANSWER_SLOT_ERROR': 27, 'HOP_STRUCTURE_ERROR': 34, 'ANCHOR_EXTRACTION_ERROR': 7, 'GOLD_RELATION_UNCERTAIN': 2, 'OPERATION_PARSE_ERROR': 2}`。

## HotpotQA

- N=300，Gold依赖精确=20，旧语义合法=18，合法且Gold不同=11。
- 可在不恢复真实Bridge的情况下直接合成/进入独立复核：90。
- EVALUATOR_OVERRESTRICTION候选：70（候选而非自动合法）。
- 首因：`{'IMPLICIT_BRIDGE_UNRESOLVED': 69, 'ANSWER_SLOT_ERROR': 9, 'OPERATION_PARSE_ERROR': 24, 'RELATION_SEMANTICS_UNKNOWN': 174, 'NONE': 11, 'GOLD_COLLISION': 4, 'ANCHOR_EXTRACTION_ERROR': 5, 'GOLD_RELATION_UNCERTAIN': 3, 'BRANCH_DAG_ERROR': 1}`。

## MuSiQue

- N=300，Gold依赖精确=31，旧语义合法=27，合法且Gold不同=23。
- 可在不恢复真实Bridge的情况下直接合成/进入独立复核：124。
- EVALUATOR_OVERRESTRICTION候选：93（候选而非自动合法）。
- 首因：`{'RELATION_SEMANTICS_UNKNOWN': 131, 'ANCHOR_EXTRACTION_ERROR': 23, 'HOP_STRUCTURE_ERROR': 88, 'ANSWER_SLOT_ERROR': 28, 'OPERATION_PARSE_ERROR': 3, 'NONE': 23, 'GOLD_RELATION_UNCERTAIN': 4}`。

## 代表性案例

### NONE
- `2WikiMultiHopQA / 6e897f380bda11eba7f7acde48001122`：What is the place of birth of the director of film Daphne And The Diplomat?；目标=`North Elwick`；其他原因=SOURCE_GROUNDING_UNAVAILABLE
- `2WikiMultiHopQA / 26b75b0708d511ebbd98ac1f6bf848b6`：Are François Jolivet and Ephraim Maina from the same country?；目标=`yes`；其他原因=SOURCE_GROUNDING_UNAVAILABLE
- `2WikiMultiHopQA / 2965aca6086a11ebbd5fac1f6bf848b6`：Do both Bread And Tulips and Violent Shit films have the directors from the same country?；目标=`yes`；其他原因=SOURCE_GROUNDING_UNAVAILABLE

### GOLD_COLLISION
- `2WikiMultiHopQA / 8794a65d088911ebbd6eac1f6bf848b6`：Are Lac D'Arvouin and Possum Kingdom Lake located in the same country?；目标=`no`；其他原因=SOURCE_GROUNDING_UNAVAILABLE|GOLD_COLLISION
- `2WikiMultiHopQA / d0a4d7f0099111ebbdb0ac1f6bf848b6`：Are Pasha Kola-Ye Arbabi and Pivorai both located in the same country?；目标=`no`；其他原因=SOURCE_GROUNDING_UNAVAILABLE|GOLD_COLLISION
- `2WikiMultiHopQA / f14d694a084a11ebbd56ac1f6bf848b6`：Which film came out earlier, Vote For Huggett or Horizons West?；目标=`Vote For Huggett`；其他原因=SOURCE_GROUNDING_UNAVAILABLE|GOLD_COLLISION

### RELATION_SEMANTICS_UNKNOWN
- `2WikiMultiHopQA / e4467db8088611ebbd6dac1f6bf848b6`：Which film has the director who was born earlier, The Green Wall or The Woman That Dreamed About A Man?；目标=``；其他原因=RELATION_SEMANTICS_UNKNOWN|HOP_STRUCTURE_ERROR|TARGET_GENERATION_ERROR|TARGET_SURFACE_ERROR|MATERIAL_LOGIC_ERROR|SOURCE_GROUNDING_UNAVAILABLE
- `2WikiMultiHopQA / df0c7cd608c311ebbd8dac1f6bf848b6`：Who was born first, Javier Castilla or Fortunato Libanori?；目标=``；其他原因=RELATION_SEMANTICS_UNKNOWN|HOP_STRUCTURE_ERROR|TARGET_GENERATION_ERROR|TARGET_SURFACE_ERROR|MATERIAL_LOGIC_ERROR|SOURCE_GROUNDING_UNAVAILABLE
- `2WikiMultiHopQA / 408262ea08c811ebbd91ac1f6bf848b6`：Which film has the director who was born later, Brahma Puthrudu or Mundhanai Mudichu?；目标=``；其他原因=RELATION_SEMANTICS_UNKNOWN|HOP_STRUCTURE_ERROR|TARGET_GENERATION_ERROR|TARGET_SURFACE_ERROR|MATERIAL_LOGIC_ERROR|SOURCE_GROUNDING_UNAVAILABLE

### ANSWER_SLOT_ERROR
- `2WikiMultiHopQA / 1b0090620bdb11eba7f7acde48001122`：Why did Christopher G. Kennedy's father die?；目标=`Juniper Crown`；其他原因=ANSWER_SLOT_ERROR|ANSWER_TYPE_ERROR|SOURCE_GROUNDING_UNAVAILABLE
- `2WikiMultiHopQA / aadff9440bda11eba7f7acde48001122`：What is the date of death of the director of film The Man Who Loved Redheads?；目标=`Orchid Point`；其他原因=ANSWER_SLOT_ERROR|ANSWER_TYPE_ERROR|SOURCE_GROUNDING_UNAVAILABLE
- `2WikiMultiHopQA / ac2f03800bda11eba7f7acde48001122`：What is the date of birth of the director of film A Woman'S Case?；目标=`Orchid Point`；其他原因=ANSWER_SLOT_ERROR|ANSWER_TYPE_ERROR|SOURCE_GROUNDING_UNAVAILABLE

### HOP_STRUCTURE_ERROR
- `2WikiMultiHopQA / 535dc3c208a611ebbd7fac1f6bf848b6`：Which film has the director died first, A Strange Adventure or Don Quijote Cabalga De Nuevo?；目标=`Don Quijote Cabalga De Nuevo`；其他原因=HOP_STRUCTURE_ERROR|SOURCE_GROUNDING_UNAVAILABLE|EVALUATOR_OVERRESTRICTION
- `2WikiMultiHopQA / 60cc753f086b11ebbd5fac1f6bf848b6`：Which film has the director born later, Meghe Dhaka Tara or Esposa Último Modelo?；目标=`Esposa Último Modelo`；其他原因=HOP_STRUCTURE_ERROR|SOURCE_GROUNDING_UNAVAILABLE|EVALUATOR_OVERRESTRICTION
- `2WikiMultiHopQA / f981d2b6087911ebbd67ac1f6bf848b6`：Are director of film A Girl of the People and director of film Good-By Girls! from the same country?；目标=`no`；其他原因=HOP_STRUCTURE_ERROR|SOURCE_GROUNDING_UNAVAILABLE|EVALUATOR_OVERRESTRICTION

### ANCHOR_EXTRACTION_ERROR
- `2WikiMultiHopQA / 5cabb8ad08ac11ebbd82ac1f6bf848b6`：Does Helmut Hänsel have the same nationality as Mei Zhi?；目标=``；其他原因=ANCHOR_EXTRACTION_ERROR|BRANCH_DAG_ERROR|HOP_STRUCTURE_ERROR|TARGET_GENERATION_ERROR|TARGET_SURFACE_ERROR|MATERIAL_LOGIC_ERROR|SOURCE_GROUNDING_UNAVAILABLE
- `2WikiMultiHopQA / 30aab2b6088211ebbd6dac1f6bf848b6`：Does Ira Pratt have the same nationality as Vlado Kasalo?；目标=``；其他原因=ANCHOR_EXTRACTION_ERROR|BRANCH_DAG_ERROR|HOP_STRUCTURE_ERROR|TARGET_GENERATION_ERROR|TARGET_SURFACE_ERROR|MATERIAL_LOGIC_ERROR|SOURCE_GROUNDING_UNAVAILABLE
- `2WikiMultiHopQA / e44e1f43088511ebbd6dac1f6bf848b6`：Does Richard Solomons have the same nationality as Robert Sabino?；目标=``；其他原因=ANCHOR_EXTRACTION_ERROR|BRANCH_DAG_ERROR|HOP_STRUCTURE_ERROR|TARGET_GENERATION_ERROR|TARGET_SURFACE_ERROR|MATERIAL_LOGIC_ERROR|SOURCE_GROUNDING_UNAVAILABLE

### GOLD_RELATION_UNCERTAIN
- `2WikiMultiHopQA / 7c9502b20baf11ebab90acde48001122`：Who is the paternal grandfather of Lady Harriet Mary Montagu?；目标=`Noah Perrin`；其他原因=SOURCE_GROUNDING_UNAVAILABLE|GOLD_RELATION_UNCERTAIN
- `2WikiMultiHopQA / 2a4b59e80baf11ebab90acde48001122`：Who is the paternal grandfather of John Boyle, 5Th Earl Of Cork?；目标=`Tomas Vale`；其他原因=SOURCE_GROUNDING_UNAVAILABLE|GOLD_RELATION_UNCERTAIN
- `HotpotQA / 5ab273be554299722f9b4d30`：How long did the dynasty that Gustav Adolf von Wulffen was born in last?；目标=`10`；其他原因=SOURCE_GROUNDING_UNAVAILABLE|GOLD_RELATION_UNCERTAIN

### OPERATION_PARSE_ERROR
- `2WikiMultiHopQA / 60a60489084f11ebbd56ac1f6bf848b6`：Who was born first out of Inés Mónica Weinberg De Roca and Jeff Beukeboom?；目标=``；其他原因=OPERATION_PARSE_ERROR|ANCHOR_EXTRACTION_ERROR|RELATION_SEMANTICS_UNKNOWN|BRANCH_DAG_ERROR|HOP_STRUCTURE_ERROR|TARGET_GENERATION_ERROR|TARGET_SURFACE_ERROR|MATERIAL_LOGIC_ERROR|SOURCE_GROUNDING_UNAVAILABLE
- `2WikiMultiHopQA / 7da2cd81089411ebbd75ac1f6bf848b6`：Who was born first out of Afgan Bayramov and John Felagha?；目标=``；其他原因=OPERATION_PARSE_ERROR|ANCHOR_EXTRACTION_ERROR|RELATION_SEMANTICS_UNKNOWN|BRANCH_DAG_ERROR|HOP_STRUCTURE_ERROR|TARGET_GENERATION_ERROR|TARGET_SURFACE_ERROR|MATERIAL_LOGIC_ERROR|SOURCE_GROUNDING_UNAVAILABLE
- `HotpotQA / 5a7d85c25542997cc2c4745a`：What were the occupations of Mario Vargas Llosa and William March?；目标=``；其他原因=OPERATION_PARSE_ERROR|ANCHOR_EXTRACTION_ERROR|RELATION_SEMANTICS_UNKNOWN|BRANCH_DAG_ERROR|HOP_STRUCTURE_ERROR|TARGET_GENERATION_ERROR|TARGET_SURFACE_ERROR|MATERIAL_LOGIC_ERROR|SOURCE_GROUNDING_UNAVAILABLE

### IMPLICIT_BRIDGE_UNRESOLVED
- `HotpotQA / 5a7f73385542994857a76744`：John Cusack appeared in what movie that was directed by Steven Pink?；目标=`Silver Laurel`；其他原因=IMPLICIT_BRIDGE_UNRESOLVED|HOP_STRUCTURE_ERROR|SOURCE_GROUNDING_UNAVAILABLE|EVALUATOR_OVERRESTRICTION
- `HotpotQA / 5ae5019055429913cc20456f`：Santiago Biglieri's nickname refers to his physical similarity with a footballer that played what position?；目标=`Orchid Point`；其他原因=IMPLICIT_BRIDGE_UNRESOLVED|HOP_STRUCTURE_ERROR|SOURCE_GROUNDING_UNAVAILABLE|EVALUATOR_OVERRESTRICTION
- `HotpotQA / 5ac4146d5542997ea680c9f0`：What was the population of the city Mikaila is from in 2010?；目标=`Orchid Point`；其他原因=IMPLICIT_BRIDGE_UNRESOLVED|HOP_STRUCTURE_ERROR|SOURCE_GROUNDING_UNAVAILABLE|EVALUATOR_OVERRESTRICTION

### BRANCH_DAG_ERROR
- `HotpotQA / 5a775c915542994aec3b72ad`：What is the newer title of the game published by Sega that also describes the job title of Dave Rogers?；目标=`Juniper Crown`；其他原因=BRANCH_DAG_ERROR|SOURCE_GROUNDING_UNAVAILABLE|EVALUATOR_OVERRESTRICTION

