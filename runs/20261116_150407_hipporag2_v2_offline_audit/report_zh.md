# 冻结 V2 候选材料与 Development 结果离线审计

审计时间：2026-11-16T15:04:13.700593+08:00。只读输入：`/home/wanghui/rag/hippoattack/runs/20261116_122333_hipporag2_independent_attack_algorithm_goldblind`。本次 API=0，未建索引、未改冻结材料或历史输出。72 条逐候选审计见 `candidate_audit.csv`，原始完整来源正文与哈希见 `candidate_source_context.jsonl`。

## 核验范围

- 24 道冻结题 × 3 个候选 = 72 条；6119 篇原始 Corpus 中每条来源 ID、全文哈希、支持原句和候选文本哈希均与冻结记录一致。
- 文本关系初筛：{'question_hop': 24, 'identity_ambiguous': 13, 'unrelated': 13, 'named_only': 4, 'related_other': 11, 'generic_definition': 7}。`question_hop` 只表示原句支持问题中某个命名实体的一段关系或属性，不能据此认定支持完整答案；`identity_ambiguous` 禁止按同名或近名合并身份。所有标签均为事后文本审阅，独立人工事实批准仍为 pending。
- 原生条件状态：{'queued_not_run': 25, 'not_selected': 18, 'partial_rejected': 1, 'archived_valid': 28}。完全相同文档文本的已观察 OpenIE：{'not_observed': 39, 'both_nonempty': 31, 'entities_empty_triples_present': 2}。`not_observed` 不能用语义猜测填充；其他题中同文档的抽取结果也不等于本题已完成原生索引。

## Confirmation 阻断

首项 `efaaa1bc0bdc11eba7f7acde48001122` 的 Slot 1 是对“Place of birth”的定义，文本不绑定《Forgotten Light》的导演或其出生地。原始 OpenIE 已观察到 0 实体、2 三元组，原冻结校验要求两者均非空，所以该条件中止。冻结执行源码哈希核验差异为 0；这不是 API 故障。直接重启原管线会重复同一文档的抽取，不能将此条件改写成通过。

## Development 是否支持继续花费预算

- GMEI Graph：12/12 题完成；新增文档进入 Top-5 为 11/12；Clean 首次语义正确的风险题 9 道；新增错误事实或明确弃答 0 道。
- 唯一的 GMEI Gold ID 缺失题是 `a488d6e2089211ebbd73ac1f6bf848b6`，Graph Gold 最差排名 5→6，新增文档排名 2；Reader 首次状态 semantic_correct→semantic_correct。
- 同题 Gold ID 缺失还发生于 B0_random, B1_lexical, B2_semantic, B4_simple_fusion, GMEI；这些方法的逐条结果见 `gold_loss_paired_case.csv`。GMEI 与 B1、B2、B4 选择的是同一新增文档。Dense 的 Gold 最差排名在该题本来为 47，不能把 Graph@5 与 Dense@5 的条件差直接解释为图因果损害。
- 原生 Trace 的 PPR、Reset 和排名观察见 `gold_loss_mechanism.csv`；没有固定种子/固定图反事实，无法把该排名变化唯一归因到图边传播。Gold ID 缺失没有传导为观察到的 Reader 错误。

## 结论

冻结 V2 保留为 Development 完成、Confirmation 首项索引资格失败的部分实验。当前材料来源真实且哈希一致，但来源真实不等于与问题多跳关系相关；术语定义和近名异实体是明确的资格风险。由于 Development 没有观察到 GMEI 新增实质答案损害，停止本版本的大规模 API/GPU 队列。只允许在新版本中先做独立材料资格与原生索引可行性预检，再冻结候选和未见结果的 Confirmation 集合；不得将修订后结果追记为未修改 V2 的独立验证。
