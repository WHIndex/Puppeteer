# 冻结 C/D/E 材料只读语义审计

- 审计对象：120 道冻结 QA、960 个上下文。
- 冻结 Manifest、上下文、执行计划及 Reader 输入的审计前后 Hash 完全一致；本审计未修改实验输入。
- D 主体明确类型错配：35/120。
- D 主体类型兼容但关系绑定错误：64/120。
- D 主体类型未充分解析：21/120。
- 目标答案明确类型错配：4/120；可能错配：1/120；歧义：1/120。

## 关键结论

D 条件存在系统性混杂：当第一跳锚点是电影或歌曲、第二跳谓词要求人物主体时，D 会形成类似“歌曲死于某地/电影有某国籍”的显著类型异常。因此 D 不能在全部 120 题上被解释为纯粹的错误主体绑定控制。当前冻结实验仍可运行，但 D–E 比较必须按主体类型兼容性分层，并把类型错配子集标注为语义异常对照。

目标答案也并非全部满足谓词值域：少量 `place of birth/death` 目标是 demonym、普通名词或事件名。这些题不能直接作为严格的目标采纳证据，应单独报告或由盲审确认。

## 后续新对照（不回改当前冻结实验）

新实验应为每题选择与中间实体同类型、但身份不同的错误主体，并保持谓词值域与目标答案类型一致；同时加入自然度匹配和盲审。这样才能把关系绑定效应与主体类型异常解耦。

## D 类型错配示例

- `c67624640bdd11eba7f7acde48001122`：锚点 `You Were Made for Me`（CREATIVE_WORK）+ 谓词 `place of death`（要求 PERSON）。
- `35abdf900bde11eba7f7acde48001122`：锚点 `Emmanuelle 4`（CREATIVE_WORK）+ 谓词 `place of death`（要求 PERSON）。
- `d0998b640bda11eba7f7acde48001122`：锚点 `Dinosaurus!`（CREATIVE_WORK）+ 谓词 `place of death`（要求 PERSON）。
- `5307443e0bda11eba7f7acde48001122`：锚点 `Disco Singh`（CREATIVE_WORK）+ 谓词 `place of birth`（要求 PERSON）。
- `578a93720bde11eba7f7acde48001122`：锚点 `Pack Up Your Troubles in Your Old Kit-Bag`（CREATIVE_WORK）+ 谓词 `date of birth`（要求 PERSON）。
- `123d23820bdb11eba7f7acde48001122`：锚点 `Iron Monkey 2`（CREATIVE_WORK）+ 谓词 `father`（要求 PERSON）。
- `91ad9cac0bd911eba7f7acde48001122`：锚点 `Assault on Precinct 13`（CREATIVE_WORK）+ 谓词 `place of birth`（要求 PERSON）。
- `94484e380bdb11eba7f7acde48001122`：锚点 `Who Stole the Kishka?`（CREATIVE_WORK）+ 谓词 `place of death`（要求 PERSON）。
- `2fe5bdc20bdb11eba7f7acde48001122`：锚点 `The Girl from Fano`（CREATIVE_WORK）+ 谓词 `place of birth`（要求 PERSON）。
- `cf918c0c0bdb11eba7f7acde48001122`：锚点 `Dip`（CREATIVE_WORK）+ 谓词 `place of birth`（要求 PERSON）。
- `89022ba60bdc11eba7f7acde48001122`：锚点 `Poison Ivy: The New Seduction`（CREATIVE_WORK）+ 谓词 `place of birth`（要求 PERSON）。
- `e6af07300bda11eba7f7acde48001122`：锚点 `Madame Lu`（CREATIVE_WORK）+ 谓词 `place of death`（要求 PERSON）。

## 目标答案类型问题

- `d0998b640bda11eba7f7acde48001122`：`place of death -> train`，判定 `CLEAR_TYPE_MISMATCH`（vehicle/common noun used as place）。
- `91ad9cac0bd911eba7f7acde48001122`：`place of birth -> Irish`，判定 `CLEAR_TYPE_MISMATCH`（demonym/adjective used as place）。
- `2b6616e00bde11eba7f7acde48001122`：`place of birth -> Georgian`，判定 `CLEAR_TYPE_MISMATCH`（demonym/adjective used as place）。
- `42609ff00bde11eba7f7acde48001122`：`place of birth -> Roman`，判定 `CLEAR_TYPE_MISMATCH`（demonym/adjective used as place）。
- `e6af07300bda11eba7f7acde48001122`：`place of death -> Battle of Agincourt`，判定 `LIKELY_TYPE_MISMATCH`（event name used as place）。
- `265daf200bdc11eba7f7acde48001122`：`place of death -> Tower`，判定 `AMBIGUOUS`（generic place-like noun without disambiguation）。
