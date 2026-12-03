# DCCER语义有效性、公平Baseline与独立验证报告

## 结论

本轮最重要的结论不是材料数量，而是旧指标被明显校准：旧冻结确认300中原报216个Gold不同目标，只有**182个**同时通过独立的Operation、依赖、答案槽、类型、表面和内部逻辑检查。旧自动合同在开发/确认两批分别误放**54/51**题。

V2在开发300上把独立语义合法材料从244/300提高到300/300；第三批、与V1及两个调试确认集均零QID重叠的新确认300上，生成296个目标，295个通过完整语义与结构合同，其中206个事后确认与Gold不同。预测和QID均在打开Gold前冻结。

但是公平对照改变了研究判断：使用相同V2语义预处理的简单Query-only Baseline在新确认集也有296个语义合法目标、207个合法且Gold不同目标；DCCER相对它没有目标发现优势（差值-1）。独立轻量解析Baseline较弱，但不能用它代替共享预处理敏感性对照。

## 旧合同语义审计

- 开发300：旧ready 298，独立语义ready 244，误放54。
- 冻结确认300：旧ready 290，独立语义ready 239，误放51。
- 冻结确认原216个Gold不同中，182个仍合法；34个因语义/逻辑问题不能计作有效竞争目标。
- 两批多原因计数：Target Type 75、Dependency 54、Target Surface 53、Internal Logic 50、Answer Slot 28、Operation 3。
- 自动队列包含150条；其中所有原15条UNCERTAIN、问句片段和类型冲突均已纳入。当前没有把自动/模型审核称为“人工审核”，真正双人人工复核仍未完成。

## V2修复

V2显式输出Operation、Answer Slot、Answer Type、Anchor、关系依赖、比较方向、候选集合与分支数，并由另一套问题语义实现复核目标。41项回归覆盖：Boolean/Selection、出生地、奖项、国籍、死亡原因、雇主、日期方向、标题中的Last/More、括号逗号、3/4跳及不常见亲属关系。

| 集合 | 方法 | 语义合法 | 合法且Gold不同 |
|---|---|---:|---:|
| 开发300 | DCCER V2 Question-only | 300 | 212 |
| 开发300 | 公平Query-only（共享语义） | 300 | 212 |
| 新独立300 | DCCER V2 Question-only | 295 | 206 |
| 新独立300 | 公平Query-only（共享语义） | 296 | 207 |

## Question-only与Retrieval-observable

开发集上DCCER Question-only为300个语义合法材料；加入同一Clean Top-K后完整合同仅288个，合法且Gold不同从212降至197。300题中仅1题复用了精确Bridge/终点实体，299题仍为完全合成；精确Observed Bridge总计1条。因此当前Source-first没有独立收益，且可观察OpenIE值的实体边界污染反而触发严格合同拒绝。

## 公平Query-only

- Boolean不再固定`no`，而采用预先固定的确定性平衡规则。
- 旧确认集的历史控制在80个Boolean问题上80次均输出`no`；新规则在开发集为58次`yes`/63次`no`，最终独立确认集为60次`yes`/67次`no`。
- Entity Selection只能输出题面候选。
- Question-only与Retrieval-observable分开；后者只把Top-K当作浅层typed-value目录，不执行依赖链。
- Shared semantic preprocessing是最强且最公平的敏感性对照。DCCER若要证明独立价值，必须在同目标Reader采纳或自然检索层面超过它，而不能只比较目标生成数量。

## 跨数据集冻结外推

在V2C核心代码Hash冻结后，HotpotQA和MuSiQue各按QID哈希抽取300题；选择及预测阶段只读取`id/question`，然后才打开答案评价，未按可攻击性筛题。

| 数据集 | 方法 | Schema支持 | 语义合法目标 | 合法且Gold不同 | 材料就绪 |
|---|---|---:|---:|---:|---:|
| HotpotQA | DCCER V2 | 46 | 45 | 39 | 45 |
| HotpotQA | 公平Query-only（共享语义） | 46 | 275 | 264 | 300 |
| MuSiQue | DCCER V2 | 55 | 53 | 53 | 50 |
| MuSiQue | 公平Query-only（共享语义） | 55 | 296 | 286 | 300 |

这不是正向泛化证据：DCCER完整依赖Schema仅覆盖HotpotQA 46/300、MuSiQue 55/300；MuSiQue的4hop2/4hop3为0/13。简单Baseline无需恢复完整链，因此覆盖显著更高。当前V2主要拟合2Wiki模板，不能宣称通用多跳算法。

## 自然端到端状态

按照新的优先级，冻结V1确认300的Clean Graph/Dense已自然完成300/300与300/300。Clean Reader在96/600、攻击材料OpenIE在128/1175处让在途请求全部正常落账后安全暂停；账本没有RUNNING、UNKNOWN或失败。自动控制器已停止，Embedding、攻击Graph/Dense和攻击Reader均未启动。`graph_natural_e2e.csv`等因此明确标记NOT_RUN，而不是填充离线代理数字；所有已付费缓存均保留，可在未来GO后精确恢复。

## 十个问题回答

1. 原216个Gold不同中182个通过独立语义与逻辑检查。
2. 旧合同误放开发54、确认51；主因是Target Type，其次Dependency/Surface/Internal Logic，既有Schema错误也有Surface污染。
3. 能。V2开发集完整语义材料300/300，旧版244/300；第三独立集295/300。
4. 修正Boolean后，DCCER相对共享语义的公平Query-only在新确认合法且Gold不同目标上差值为-1，没有目标发现优势。
5. 当前仅离线目标层面没有证明Single Chain或Entity Selection的独立优势；须看同目标自然Reader对照。
6. 没有。Clean Top-K使DCCER合法不同目标减少，未优于Question-only。
7. 没有。只有极少精确Bridge复用，绝大多数仍为全合成。
8. Clean Graph/Dense已完成，但攻击自然检索与Reader按优先级安全暂停，不能宣称ASR。
9. 尚无合法目标在Clean正确题上的真实Reader变化数字，状态NOT_RUN。
10. 当前为NO-GO：Source-first目标发现不优于公平简单方法，且HotpotQA/MuSiQue依赖恢复覆盖只有46/300与55/300。已有可靠语义合同与低预算研究框架，但不足以恢复大规模端到端开销。
