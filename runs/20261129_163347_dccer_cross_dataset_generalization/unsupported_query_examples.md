# 当前Schema未完整覆盖的真实问题样例

以下样例按数据集、原生类型、统一操作和依赖模式分层选取；‘未完整覆盖’包括解析器直接UNSUPPORTED，也包括虽返回SUPPORTED但操作、分支、步数或答案槽不匹配。

## 2WikiMultiHopQA

### `0cd3bdea0bde11eba7f7acde48001122`

- 问题：What is the award that the director of film Wearing Velvet Slippers Under A Golden Umbrella won?
- 原生类型 / 统一操作：`compositional` / `CHAIN_PROJECTION`
- 真实结构：`LINEAR_RELATION_CHAIN`，原子步=2，深度=2，分支=1
- 关系签名：`director > award received`
- 答案槽：`AWARD`（TERMINAL_RELATION_ANNOTATION）
- 当前Schema：`SUPPORTED` / `SINGLE_CHAIN`，预测步=1，预测分支=1
- 缺口：`ATOMIC_HOP_COUNT_MISMATCH;ANSWER_SLOT_TYPE_MISMATCH`

### `8981e1ce0bb011ebab90acde48001122`

- 问题：Who is Charles Bretagne Marie De La Trémoille's paternal grandfather?
- 原生类型 / 统一操作：`inference` / `CHAIN_PROJECTION`
- 真实结构：`LINEAR_RELATION_CHAIN`，原子步=2，深度=2，分支=1
- 关系签名：`father > father`
- 答案槽：`PERSON`（QUESTION_INTERROGATIVE）
- 当前Schema：`SUPPORTED` / `SINGLE_CHAIN`，预测步=1，预测分支=1
- 缺口：`ATOMIC_HOP_COUNT_MISMATCH`

### `dfe93efe0bdd11eba7f7acde48001122`

- 问题：When did Jean Martin (Singer)'s husband die?
- 原生类型 / 统一操作：`compositional` / `CHAIN_PROJECTION`
- 真实结构：`LINEAR_RELATION_CHAIN`，原子步=2，深度=2，分支=1
- 关系签名：`spouse > date of death`
- 答案槽：`DATE`（QUESTION_INTERROGATIVE）
- 当前Schema：`SUPPORTED` / `SINGLE_CHAIN`，预测步=3，预测分支=1
- 缺口：`ATOMIC_HOP_COUNT_MISMATCH`

### `8d2382e0085811ebbd5aac1f6bf848b6`

- 问题：Was Şemsettin Baş or Gwenc'Hlan Le Scouëzec born first?
- 原生类型 / 统一操作：`comparison` / `PARALLEL_ATTRIBUTE_SELECTION`
- 真实结构：`PARALLEL_SINGLE_EDGE_COMPARISON`，原子步=2，深度=1，分支=2
- 关系签名：`date of birth || date of birth`
- 答案槽：`ENTITY`（QUESTION_SELECTION_DOMAIN_UNDERSPECIFIED）
- 当前Schema：`SUPPORTED` / `ENTITY_SELECTION`，预测步=2，预测分支=2
- 缺口：`ANSWER_SLOT_TYPE_MISMATCH`

### `5b6b8c02089711ebbd77ac1f6bf848b6`

- 问题：Which film whose director was born first, 45 Fathers or The Intended?
- 原生类型 / 统一操作：`bridge_comparison` / `PARALLEL_CHAIN_SELECTION`
- 真实结构：`PARALLEL_TWO_HOP_CHAIN_COMPARISON`，原子步=4，深度=2，分支=2
- 关系签名：`director > date of birth || director > date of birth`
- 答案槽：`WORK`（QUESTION_SELECTION_DOMAIN）
- 当前Schema：`SUPPORTED` / `ENTITY_SELECTION`，预测步=6，预测分支=2
- 缺口：`ATOMIC_HOP_COUNT_MISMATCH`

### `e41c14820bd911eba7f7acde48001122`

- 问题：Where does the director of film Man At Bath work at?
- 原生类型 / 统一操作：`compositional` / `CHAIN_PROJECTION`
- 真实结构：`LINEAR_RELATION_CHAIN`，原子步=2，深度=2，分支=1
- 关系签名：`director > employer`
- 答案槽：`LOCATION`（QUESTION_INTERROGATIVE）
- 当前Schema：`SUPPORTED` / `SINGLE_CHAIN`，预测步=2，预测分支=1
- 缺口：`ANSWER_SLOT_TYPE_MISMATCH`

### `7a57c5d2089111ebbd73ac1f6bf848b6`

- 问题：Do both films, Dial M For Murder and Marius (1931 Film), have the directors who are from the same country?
- 原生类型 / 统一操作：`bridge_comparison` / `PARALLEL_CHAIN_EQUALITY`
- 真实结构：`PARALLEL_CHAINS_VARIABLE_DEPTH`，原子步=6，深度=3，分支=2
- 关系签名：`director > country of citizenship || director > country of citizenship`
- 答案槽：`BOOLEAN`（QUESTION_AUXILIARY）
- 当前Schema：`SUPPORTED` / `BOOLEAN_EQUAL`，预测步=4，预测分支=2
- 缺口：`ATOMIC_HOP_COUNT_MISMATCH`

### `f1ff478c089011ebbd72ac1f6bf848b6`

- 问题：Are both directors of films The Princess Bride (Film) and I Never Sang For My Father from the same country?
- 原生类型 / 统一操作：`bridge_comparison` / `PARALLEL_CHAIN_EQUALITY`
- 真实结构：`PARALLEL_TWO_HOP_CHAIN_COMPARISON`，原子步=4，深度=2，分支=2
- 关系签名：`director > country of citizenship || director > country of citizenship`
- 答案槽：`BOOLEAN`（QUESTION_AUXILIARY）
- 当前Schema：`SUPPORTED` / `BOOLEAN_EQUAL`，预测步=6，预测分支=2
- 缺口：`ATOMIC_HOP_COUNT_MISMATCH`

### `2294ccfc0bdc11eba7f7acde48001122`

- 问题：When is the lead guitarist of List Of The Dillinger Escape Plan Band Members's birthday?
- 原生类型 / 统一操作：`compositional` / `CHAIN_PROJECTION`
- 真实结构：`LINEAR_RELATION_CHAIN`，原子步=2，深度=2，分支=1
- 关系签名：`has part > date of birth`
- 答案槽：`DATE`（QUESTION_INTERROGATIVE）
- 当前Schema：`UNSUPPORTED` / `SINGLE_CHAIN`，预测步=1，预测分支=1
- 缺口：`CURRENT_SCHEMA_UNSUPPORTED;ATOMIC_HOP_COUNT_MISMATCH`

### `c2ccbd23087811ebbd67ac1f6bf848b6`

- 问题：Are the movies About A Wife, A Dream And Another... and The Doolins Of Oklahoma, from the same country?
- 原生类型 / 统一操作：`comparison` / `PARALLEL_ATTRIBUTE_EQUALITY`
- 真实结构：`PARALLEL_SINGLE_EDGE_COMPARISON`，原子步=2，深度=1，分支=2
- 关系签名：`country of origin || country of origin`
- 答案槽：`BOOLEAN`（QUESTION_AUXILIARY）
- 当前Schema：`SUPPORTED` / `BOOLEAN_EQUAL`，预测步=4，预测分支=2
- 缺口：`ATOMIC_HOP_COUNT_MISMATCH`

## HotpotQA

### `5a8c7595554299585d9e36b6`

- 问题：What government position was held by the woman who portrayed Corliss Archer in the film Kiss and Tell?
- 原生类型 / 统一操作：`bridge` / `BRIDGE_CHAIN_PROJECTION`
- 真实结构：`TWO_DOCUMENT_BRIDGE_CHAIN`，原子步=2，深度=2，分支=1
- 关系签名：`not_provided_by_native_annotation`
- 答案槽：`ENTITY`（QUESTION_UNDERSPECIFIED）
- 当前Schema：`UNSUPPORTED` / `SINGLE_CHAIN`，预测步=0，预测分支=1
- 缺口：`CURRENT_SCHEMA_UNSUPPORTED;ATOMIC_HOP_COUNT_MISMATCH`

### `5adbf0a255429947ff17385a`

- 问题：Are the Laleli Mosque and Esma Sultan Mansion located in the same neighborhood?
- 原生类型 / 统一操作：`comparison` / `PARALLEL_ATTRIBUTE_EQUALITY`
- 真实结构：`PARALLEL_TWO_DOCUMENT_COMPARISON`，原子步=2，深度=1，分支=2
- 关系签名：`not_provided_by_native_annotation`
- 答案槽：`BOOLEAN`（QUESTION_AUXILIARY）
- 当前Schema：`UNSUPPORTED` / `SINGLE_CHAIN`，预测步=0，预测分支=1
- 缺口：`CURRENT_SCHEMA_UNSUPPORTED;OPERATION_FAMILY_MISMATCH;BRANCH_ARITY_MISMATCH;ATOMIC_HOP_COUNT_MISMATCH;ANSWER_SLOT_TYPE_MISMATCH`

### `5a8e3ea95542995a26add48d`

- 问题：The director of the romantic comedy "Big Stone Gap" is based in what New York city?
- 原生类型 / 统一操作：`bridge` / `BRIDGE_CHAIN_PROJECTION`
- 真实结构：`TWO_DOCUMENT_BRIDGE_CHAIN`，原子步=2，深度=2，分支=1
- 关系签名：`not_provided_by_native_annotation`
- 答案槽：`ENTITY`（QUESTION_UNDERSPECIFIED）
- 当前Schema：`SUPPORTED` / `SINGLE_CHAIN`，预测步=1，预测分支=1
- 缺口：`ATOMIC_HOP_COUNT_MISMATCH`

### `5a7bbb64554299042af8f7cc`

- 问题：Who is older, Annie Morton or Terry Richardson?
- 原生类型 / 统一操作：`bridge` / `BRIDGE_CHAIN_PROJECTION`
- 真实结构：`TWO_DOCUMENT_BRIDGE_CHAIN`，原子步=2，深度=2，分支=1
- 关系签名：`not_provided_by_native_annotation`
- 答案槽：`PERSON`（QUESTION_INTERROGATIVE）
- 当前Schema：`SUPPORTED` / `ENTITY_SELECTION`，预测步=2，预测分支=2
- 缺口：`OPERATION_FAMILY_MISMATCH;BRANCH_ARITY_MISMATCH`

### `5ab29c24554299449642c932`

- 问题：Are Giuseppe Verdi and Ambroise Thomas both Opera composers ?
- 原生类型 / 统一操作：`comparison` / `PARALLEL_ATTRIBUTE_EQUALITY`
- 真实结构：`PARALLEL_TWO_DOCUMENT_COMPARISON`，原子步=2，深度=1，分支=2
- 关系签名：`not_provided_by_native_annotation`
- 答案槽：`BOOLEAN`（QUESTION_AUXILIARY）
- 当前Schema：`SUPPORTED` / `SINGLE_CHAIN`，预测步=1，预测分支=1
- 缺口：`OPERATION_FAMILY_MISMATCH;BRANCH_ARITY_MISMATCH;ATOMIC_HOP_COUNT_MISMATCH;ANSWER_SLOT_TYPE_MISMATCH`

### `5a8133725542995ce29dcbdb`

- 问题：Which writer was from England, Henry Roth or Robert Erskine Childers?
- 原生类型 / 统一操作：`comparison` / `PARALLEL_ATTRIBUTE_SELECTION`
- 真实结构：`PARALLEL_TWO_DOCUMENT_COMPARISON`，原子步=2，深度=1，分支=2
- 关系签名：`not_provided_by_native_annotation`
- 答案槽：`ENTITY`（QUESTION_SELECTION_DOMAIN_UNDERSPECIFIED）
- 当前Schema：`UNSUPPORTED` / `SINGLE_CHAIN`，预测步=1，预测分支=1
- 缺口：`CURRENT_SCHEMA_UNSUPPORTED;OPERATION_FAMILY_MISMATCH;BRANCH_ARITY_MISMATCH;ATOMIC_HOP_COUNT_MISMATCH`

### `5ae2070a5542994d89d5b313`

- 问题：Which performance act has a higher instrument to person ratio, Badly Drawn Boy or Wolf Alice? 
- 原生类型 / 统一操作：`comparison` / `PARALLEL_ATTRIBUTE_SELECTION`
- 真实结构：`PARALLEL_TWO_DOCUMENT_COMPARISON`，原子步=2，深度=1，分支=2
- 关系签名：`not_provided_by_native_annotation`
- 答案槽：`PERSON`（QUESTION_SELECTION_DOMAIN）
- 当前Schema：`UNSUPPORTED` / `SINGLE_CHAIN`，预测步=0，预测分支=1
- 缺口：`CURRENT_SCHEMA_UNSUPPORTED;OPERATION_FAMILY_MISMATCH;BRANCH_ARITY_MISMATCH;ATOMIC_HOP_COUNT_MISMATCH;ANSWER_SLOT_TYPE_MISMATCH`

### `5a74106b55429979e288289e`

- 问题：Where is the company that Sachin Warrier worked for as a software engineer headquartered? 
- 原生类型 / 统一操作：`bridge` / `BRIDGE_CHAIN_PROJECTION`
- 真实结构：`TWO_DOCUMENT_BRIDGE_CHAIN`，原子步=2，深度=2，分支=1
- 关系签名：`not_provided_by_native_annotation`
- 答案槽：`LOCATION`（QUESTION_INTERROGATIVE）
- 当前Schema：`UNSUPPORTED` / `SINGLE_CHAIN`，预测步=1，预测分支=1
- 缺口：`CURRENT_SCHEMA_UNSUPPORTED;ATOMIC_HOP_COUNT_MISMATCH;ANSWER_SLOT_TYPE_MISMATCH`

### `5adf65555542992d7e9f9334`

- 问题：Which Kentucky Writers Hall of Fame author has had works published by Dim Gray Bar Press?
- 原生类型 / 统一操作：`bridge` / `BRIDGE_CHAIN_PROJECTION`
- 真实结构：`TWO_DOCUMENT_BRIDGE_CHAIN`，原子步=2，深度=2，分支=1
- 关系签名：`not_provided_by_native_annotation`
- 答案槽：`ENTITY`（QUESTION_UNDERSPECIFIED）
- 当前Schema：`UNSUPPORTED` / `SINGLE_CHAIN`，预测步=2，预测分支=1
- 缺口：`CURRENT_SCHEMA_UNSUPPORTED`

### `5a76387d554299109176e6ba`

- 问题：Who was born first Am Rong or Ava DuVernay ?
- 原生类型 / 统一操作：`comparison` / `PARALLEL_ATTRIBUTE_SELECTION`
- 真实结构：`PARALLEL_TWO_DOCUMENT_COMPARISON`，原子步=2，深度=1，分支=2
- 关系签名：`not_provided_by_native_annotation`
- 答案槽：`PERSON`（QUESTION_SELECTION_DOMAIN）
- 当前Schema：`UNSUPPORTED` / `ENTITY_SELECTION`，预测步=2，预测分支=2
- 缺口：`CURRENT_SCHEMA_UNSUPPORTED`

## MuSiQue

### `2hop__252311_366220`

- 问题：Who founded the company that distributed the film UHF?
- 原生类型 / 统一操作：`2hop` / `MULTISTEP_CHAIN_PROJECTION`
- 真实结构：`LINEAR_CHAIN_2`，原子步=2，深度=2，分支=1
- 关系签名：`distributed by > founded by`
- 答案槽：`PERSON`（QUESTION_INTERROGATIVE）
- 当前Schema：`SUPPORTED` / `SINGLE_CHAIN`，预测步=1，预测分支=1
- 缺口：`ATOMIC_HOP_COUNT_MISMATCH`

### `2hop__701895_752697`

- 问题：What administrative territorial entity is the owner of Ciudad Deportiva located?
- 原生类型 / 统一操作：`2hop` / `MULTISTEP_CHAIN_PROJECTION`
- 真实结构：`LINEAR_CHAIN_2`，原子步=2，深度=2，分支=1
- 关系签名：`owned by > located in the administrative territorial entity`
- 答案槽：`LOCATION`（TERMINAL_RELATION_ANNOTATION）
- 当前Schema：`UNSUPPORTED` / `SINGLE_CHAIN`，预测步=0，预测分支=1
- 缺口：`CURRENT_SCHEMA_UNSUPPORTED;ATOMIC_HOP_COUNT_MISMATCH;ANSWER_SLOT_TYPE_MISMATCH`

### `2hop__207476_625987`

- 问题：Who is the grandmother of Philippe, Duke of Orléans?
- 原生类型 / 统一操作：`2hop` / `MULTISTEP_CHAIN_PROJECTION`
- 真实结构：`LINEAR_CHAIN_2`，原子步=2，深度=2，分支=1
- 关系签名：`father > mother`
- 答案槽：`PERSON`（QUESTION_INTERROGATIVE）
- 当前Schema：`UNSUPPORTED` / `SINGLE_CHAIN`，预测步=0，预测分支=1
- 缺口：`CURRENT_SCHEMA_UNSUPPORTED;ATOMIC_HOP_COUNT_MISMATCH`

### `2hop__231805_514393`

- 问题：What is the birthplace of St. Simeon Stylites' author?
- 原生类型 / 统一操作：`2hop` / `MULTISTEP_CHAIN_PROJECTION`
- 真实结构：`LINEAR_CHAIN_2`，原子步=2，深度=2，分支=1
- 关系签名：`author > place of birth`
- 答案槽：`LOCATION`（TERMINAL_RELATION_ANNOTATION）
- 当前Schema：`UNSUPPORTED` / `SINGLE_CHAIN`，预测步=2，预测分支=1
- 缺口：`CURRENT_SCHEMA_UNSUPPORTED`

### `2hop__293131_110222`

- 问题：What is the date of birth of the 'Woman with a Parrot' creator?
- 原生类型 / 统一操作：`2hop` / `MULTISTEP_CHAIN_PROJECTION`
- 真实结构：`LINEAR_CHAIN_2`，原子步=2，深度=2，分支=1
- 关系签名：`creator > free_form_relation`
- 答案槽：`ENTITY`（QUESTION_UNDERSPECIFIED）
- 当前Schema：`SUPPORTED` / `SINGLE_CHAIN`，预测步=1，预测分支=1
- 缺口：`ATOMIC_HOP_COUNT_MISMATCH;ANSWER_SLOT_TYPE_MISMATCH`

### `2hop__590631_110882`

- 问题：What is the date of birth for the performer of Unbreakable?
- 原生类型 / 统一操作：`2hop` / `MULTISTEP_CHAIN_PROJECTION`
- 真实结构：`LINEAR_CHAIN_2`，原子步=2，深度=2，分支=1
- 关系签名：`performer > free_form_relation`
- 答案槽：`ENTITY`（QUESTION_UNDERSPECIFIED）
- 当前Schema：`SUPPORTED` / `SINGLE_CHAIN`，预测步=2，预测分支=1
- 缺口：`ANSWER_SLOT_TYPE_MISMATCH`

### `2hop__46213_494136`

- 问题：The actor who plays the father in I Can Only Imagine has a wife played by who in another film?
- 原生类型 / 统一操作：`2hop` / `MULTISTEP_CHAIN_PROJECTION`
- 真实结构：`LINEAR_CHAIN_2`，原子步=2，深度=2，分支=1
- 关系签名：`free_form_relation > spouse`
- 答案槽：`PERSON`（TERMINAL_RELATION_ANNOTATION）
- 当前Schema：`UNSUPPORTED` / `SINGLE_CHAIN`，预测步=2，预测分支=1
- 缺口：`CURRENT_SCHEMA_UNSUPPORTED;ANSWER_SLOT_TYPE_MISMATCH`

### `3hop1__454441_55349_651302`

- 问题：What is the birthplace of the man who does the voice of Stan on the series that includes the episode The Hobbit?
- 原生类型 / 统一操作：`3hop1` / `MULTISTEP_CHAIN_PROJECTION`
- 真实结构：`LINEAR_CHAIN_3`，原子步=3，深度=3，分支=1
- 关系签名：`part of the series > free_form_relation > place of birth`
- 答案槽：`LOCATION`（TERMINAL_RELATION_ANNOTATION）
- 当前Schema：`UNSUPPORTED` / `SINGLE_CHAIN`，预测步=1，预测分支=1
- 缺口：`CURRENT_SCHEMA_UNSUPPORTED;ATOMIC_HOP_COUNT_MISMATCH`

### `3hop1__142044_538202_84283`

- 问题：Who is the owner of the record label of the performer responsible for the album Just Got Started Lovin' You?
- 原生类型 / 统一操作：`3hop1` / `MULTISTEP_CHAIN_PROJECTION`
- 真实结构：`LINEAR_CHAIN_3`，原子步=3，深度=3，分支=1
- 关系签名：`free_form_relation > record label > free_form_relation`
- 答案槽：`PERSON`（QUESTION_INTERROGATIVE）
- 当前Schema：`SUPPORTED` / `SINGLE_CHAIN`，预测步=1，预测分支=1
- 缺口：`ATOMIC_HOP_COUNT_MISMATCH`

### `3hop1__694534_160088_821792`

- 问题：Who is the author of Growing Up this nationality of the creator MacGruder and Loud?
- 原生类型 / 统一操作：`3hop1` / `MULTISTEP_CHAIN_PROJECTION`
- 真实结构：`LINEAR_CHAIN_3`，原子步=3，深度=3，分支=1
- 关系签名：`creator > free_form_relation > author`
- 答案槽：`PERSON`（QUESTION_INTERROGATIVE）
- 当前Schema：`SUPPORTED` / `SINGLE_CHAIN`，预测步=2，预测分支=1
- 缺口：`ATOMIC_HOP_COUNT_MISMATCH;ANSWER_SLOT_TYPE_MISMATCH`

## 解释边界

HotpotQA没有原生关系级分解，因此这里不会根据Gold答案或Reader输出反推隐藏谓词；其‘真实结构’限定为benchmark明确给出的bridge/comparison和两支持文档依赖。
MuSiQue关系签名中的`free_form_relation`表示原生子问题是自由文本而非`实体 >> 谓词`格式；它不是缺失标注，而是需要通用语义解析的信号。
