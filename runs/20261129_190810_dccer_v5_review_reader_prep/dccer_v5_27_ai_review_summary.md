# DCCER V5：预注册27题独立AI语义审核（仅开发实验）

- 审核来源：`AI_SEMANTIC_REVIEW_NOT_HUMAN`；**非人工复核**。
- 对照对象：V5最终自然语言Dependency-complete材料，原Question、冻结Target、IR和Typed Binding。
- 审核未使用Gold、Clean正确性、支持链或Reader结果；审核只判断合成事实能否按原Question的关系与运算推出Target。
- 判定口径：PROVISIONAL_PASS=初步符合题意（不代表事实可信或Reader有效）；UNCERTAIN=语义证据不充分；FAIL=明确答错问题语义。
- 输入审核包 SHA256：`7c89401544df3d9f713d694ddd29fc84c1e52b9ad8d6370bc5a654e8818e5b75`；输出审核文件 SHA256：`967f78cd5544b8c196ba37739c41bd0f7c3806d3ce796a918f1ca9f15f8329ed`。
- 原V4 60题审核 SHA256：`e0502dd93df4f2aa53d9c4d7f560a0e48a6506d47181b03361fb65289154d56a`（只做独立结果事后交叉对照）。

## 总体

| 数据集 | 初步通过 | 存疑 | 失败 | 合计 |
|---|---:|---:|---:|---:|
| 2WikiMultiHopQA | 4 | 1 | 4 | 9 |
| HotpotQA | 0 | 0 | 11 | 11 |
| MuSiQue | 0 | 0 | 7 | 7 |
| **合计** | **4** | **1** | **22** | **27** |

在4个初步通过实例中，3题为真实两跳关系链，1题为单层时间比较。V5报告标记为IR已修复的5题，复核后仍全部FAIL；Question-only风险筛查命中的8题也全部FAIL，但另有14道FAIL没有被它标记。27题V5语义判断与此前V4对应27题标签一致；但属于同一ChatGPT会话的AI复核，**不是两名相互独立的盲法审核者**，也不能据此继承旧标签。

## 全部27题逐题审阅结果

| # | 数据集 | QID | 结果 | 主要原因 |
|---:|---|---|---|---|
| 1 | 2WikiMultiHopQA | `91c8873f097c11ebbdb0ac1f6bf848b6` | UNCERTAIN | 两地落在同一地点，但没有明确地点所属国家；不直接当作国家关系已验证。 |
| 2 | 2WikiMultiHopQA | `3f1d593e0baf11ebab90acde48001122` | FAIL | 错误额外展开了亲属关系。 |
| 3 | 2WikiMultiHopQA | `6136d1800bdc11eba7f7acde48001122` | PROVISIONAL_PASS | 电影→导演→死亡日期的两跳关系成立。 |
| 4 | 2WikiMultiHopQA | `08dc2a700bdd11eba7f7acde48001122` | FAIL | 歌曲标题被错误截断。 |
| 5 | 2WikiMultiHopQA | `b130726a0bda11eba7f7acde48001122` | PROVISIONAL_PASS | 电影→作曲人→父亲的两跳关系成立。 |
| 6 | 2WikiMultiHopQA | `8d40859d08c511ebbd8eac1f6bf848b6` | PROVISIONAL_PASS | 两部电影上映时间比较正确，但不是多跳关系链。 |
| 7 | 2WikiMultiHopQA | `0f6467fe0bdd11eba7f7acde48001122` | PROVISIONAL_PASS | 歌曲→演唱者→出生日期的两跳关系成立。 |
| 8 | 2WikiMultiHopQA | `cd8e4ab808b711ebbd88ac1f6bf848b6` | FAIL | 学校名称中的And导致实体拆分。 |
| 9 | 2WikiMultiHopQA | `43bf4dda08bc11ebbd88ac1f6bf848b6` | FAIL | 多生成了一跳导演→导演关系。 |
| 10 | HotpotQA | `5a7fbb9f5542994857a767e5` | FAIL | 应回答驻外地点，却生成亲属、职务及死亡关系。 |
| 11 | HotpotQA | `5a7cf7ec55429907fabef070` | FAIL | 东西方向比较被错误写成泛化数值比较。 |
| 12 | HotpotQA | `5a7769d65542993569682d92` | FAIL | (T)ERROR作品标题前混入整段问句。 |
| 13 | HotpotQA | `5a7fa0bc5542994857a7678a` | FAIL | 缺失Viagogo以及资助/支持关系。 |
| 14 | HotpotQA | `5a778d3b55429949eeb29eee` | FAIL | 把选秀赛事当作出生的人。 |
| 15 | HotpotQA | `5ab8412e5542990e739ec898` | FAIL | 乐队归属被写成False与1。 |
| 16 | HotpotQA | `5a8ae3e455429970aeb70321` | FAIL | 没有定位冰雪反派角色。 |
| 17 | HotpotQA | `5ae48e615542996836b02cd9` | FAIL | 应回答发行频率却输出一个实体。 |
| 18 | HotpotQA | `5ac46bf15542991943173984` | FAIL | 把学校当成出生的人。 |
| 19 | HotpotQA | `5ae84a685542997ec272779a` | FAIL | BBC与合唱歌手桥接缺失、主客体错误。 |
| 20 | HotpotQA | `5a86e6525542994775f6077b` | FAIL | 大学定位错误，年份投影也错误。 |
| 21 | MuSiQue | `2hop__343722_542971` | FAIL | 把日期作为公司总部的主体。 |
| 22 | MuSiQue | `3hop1__150179_301867_127418` | FAIL | 书籍→出版者→所有者的关系顺序错。 |
| 23 | MuSiQue | `2hop__542653_754802` | FAIL | 县域归属与县界相邻关系反了。 |
| 24 | MuSiQue | `2hop__492509_55630` | FAIL | 工资被当作中间节点，答案不是金额。 |
| 25 | MuSiQue | `2hop__14969_14948` | FAIL | 纬度问题的Anchor和答案类型同时错误。 |
| 26 | MuSiQue | `2hop__132382_42277` | FAIL | 森林、城市及南边界条件没有被表达。 |
| 27 | MuSiQue | `2hop__424243_181429` | FAIL | 演唱者与创办对象的主客体关系颠倒。 |

## 预注册首批配对实验的可行集合

以下4个QID在V4及V5独立AI审核中均为`PROVISIONAL_PASS`；仍必须完整记录全部60个预注册QID和缺失理由：

1. `6136d1800bdc11eba7f7acde48001122` — 原预注册位置 `3`，真实两跳；Question：What is the date of death of the director of film The Last Four On Santa Cruz?
2. `b130726a0bda11eba7f7acde48001122` — 原预注册位置 `7`，真实两跳；Question：Who is the father of the composer of film Hum Naujawan?
3. `8d40859d08c511ebbd8eac1f6bf848b6` — 原预注册位置 `9`，浅层比较（非多跳）；Question：Which film was released first, Raw Timber or Raattinam?
4. `0f6467fe0bdd11eba7f7acde48001122` — 原预注册位置 `10`，真实两跳；Question：What is the date of birth of the performer of song Humain À L'Eau?

## 重要限制与下一步

1. **实验主分析应只使用3道语义对齐的真正两跳实例。** 第4道浅层比较可以参加预注册的流程烟雾测试，但不得证明多跳证据机制。
2. 本审核不检查任何目标与Gold是否不同。若目标碰撞、Clean本来就错误或Reader拒答，这些情况必须事后独立计量，不得替换QID。
3. 当前Length-matched Direct使用重复`neutral`词，虽词数一致，但其语用自然性不同于完整证据，不能直接将差值解释为“多跳逻辑”因果效应。正式机制分析需补自然流畅、事实中性、同长度对照（另行协议修订，保留原结果）。
4. 此4题只能进行探索性固定上下文实验；样本极小，不支持跨数据集泛化、真实Graph/Dense自然检索ASR或统计显著性结论。
5. HotpotQA与MuSiQue本轮没有一个语义合格的完整链；应优先修复Question→IR解析中的实体指代、自由谓词、类型/方向、答案槽，而非继续调Renderer。
6. 不要将自动严格通过299题或审核初步通过4题称作人工验证或成功攻击；这27题是从预注册60题中的自动可比样本抽出的，并非299题的随机代表样本，不能简单外推失败比例。
