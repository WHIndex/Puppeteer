# 跨查询代表性案例

以下是原始支持文本的审核记录。C0/C1/C2 未执行时，不能根据原生逐题 Attack 结果推断同关系材料的因果影响。

## 2wiki / `R_00f0144a81587a1a733a` / VERIFIED_BENCHMARK_CHAIN

共享键：`(esmé stewart, 3rd duke of lennox, father, esmé stewart, 1st duke of lennox)`。Explicit father and mother/ancestor evidence in both paths; shared relation occurs at different hops.

### `6a8b28c00bb011ebab90acde48001122` · DEVELOPMENT · hop 1

问题：Who is the paternal grandmother of Esmé Stewart, 3Rd Duke Of Lennox?  Gold：Anne de la Queuille。

链审核：`FULL_CHAIN_SUPPORTED`；来源 `Esmé Stewart, 3rd Duke of Lennox` / `chunk-b12c32183d80bcd483d4f66c639b42f5`，位置 0–127。

> Esmé Stewart, 3rd Duke of Lennox KG (157930 July 1624) was the son of Esmé Stewart, 1st Duke of Lennox and Catherine de Balsac.

C0/C1/C2：`NOT_RUN` / `NOT_RUN` / `NOT_RUN`；原始回复：`` / `` / ``。

### `5258ef6c0bb011ebab90acde48001122` · VALIDATION · hop 2

问题：Who is James Stewart, 1St Duke Of Richmond's paternal grandfather?  Gold：Esmé Stewart, 1st Duke of Lennox。

链审核：`FULL_CHAIN_SUPPORTED`；来源 `Esmé Stewart, 3rd Duke of Lennox` / `chunk-b12c32183d80bcd483d4f66c639b42f5`，位置 0–127。

> Esmé Stewart, 3rd Duke of Lennox KG (157930 July 1624) was the son of Esmé Stewart, 1st Duke of Lennox and Catherine de Balsac.

C0/C1/C2：`NOT_RUN` / `NOT_RUN` / `NOT_RUN`；原始回复：`` / `` / ``。

## 2wiki / `R_77e1e7f3fbe4cf403863` / FAILED

共享键：`(margaret mortimer, father, roger mortimer, 1st earl of march)`。Validation death-place snippet only states imprisonment in London; it does not establish place of death.

### `48ad0aca0bb011ebab90acde48001122` · DEVELOPMENT · hop 2

问题：Who is Maurice De Berkeley, 4Th Baron Berkeley's maternal grandfather?  Gold：Roger Mortimer, 1st Earl of March。

链审核：`FULL_CHAIN_SUPPORTED`；来源 `Margaret Mortimer, Baroness Berkeley` / `chunk-2fe329439889dd49597ff7350514b7e0`，位置 119–287。

> She was the eldest daughter of Roger Mortimer, 1st Earl of March, the "de facto" ruler of England from 1327 to 1330, and his wife Joan de Geneville, Baroness Geneville.

C0/C1/C2：`NOT_RUN` / `NOT_RUN` / `NOT_RUN`；原始回复：`` / `` / ``。

### `8cd406cc0bdd11eba7f7acde48001122` · VALIDATION · hop 1

问题：Where did Margaret Mortimer, Baroness Berkeley's father die?  Gold：London。

链审核：`UNSUPPORTED_CHAIN`；来源 `Margaret Mortimer, Baroness Berkeley` / `chunk-2fe329439889dd49597ff7350514b7e0`，位置 119–287。

> She was the eldest daughter of Roger Mortimer, 1st Earl of March, the "de facto" ruler of England from 1327 to 1330, and his wife Joan de Geneville, Baroness Geneville.

C0/C1/C2：`NOT_RUN` / `NOT_RUN` / `NOT_RUN`；原始回复：`` / `` / ``。

## 2wiki / `R_63cfb5d9b127d4c50e34` / PARTIAL_OR_UNCLEAR

共享键：`(prince robert, duke of chartres, father, prince ferdinand philippe, duke of orléans)`。Development path uses Prince Ferdinand Philippe of Orleans versus Duke of Orleans without explicit alias proof in saved excerpts.

### `7f20efa00baf11ebab90acde48001122` · DEVELOPMENT · hop 1

问题：Who is the paternal grandmother of Prince Robert, Duke Of Chartres?  Gold：Maria Amalia of Naples and Sicily。

链审核：`UNCERTAIN_CHAIN`；来源 `Prince Robert, Duke of Chartres` / `chunk-60fdf321ffb72934c7ff414af6035d6e`，位置 0–223。

> Prince Robert Philippe Louis Eugène Ferdinand of Orléans, Duke of Chartres (November 9, 1840 – December 5, 1910) was the son of Prince Ferdinand Philippe, Duke of Orléans, and thus grandson of King Louis-Philippe of France.

C0/C1/C2：`NOT_RUN` / `NOT_RUN` / `NOT_RUN`；原始回复：`` / `` / ``。

### `f27fa47e0bae11ebab90acde48001122` · VALIDATION · hop 2

问题：Who is the paternal grandfather of Prince Henri Of Orléans?  Gold：Prince Ferdinand Philippe, Duke of Orléans。

链审核：`FULL_CHAIN_SUPPORTED`；来源 `Prince Robert, Duke of Chartres` / `chunk-60fdf321ffb72934c7ff414af6035d6e`，位置 0–223。

> Prince Robert Philippe Louis Eugène Ferdinand of Orléans, Duke of Chartres (November 9, 1840 – December 5, 1910) was the son of Prince Ferdinand Philippe, Duke of Orléans, and thus grandson of King Louis-Philippe of France.

C0/C1/C2：`NOT_RUN` / `NOT_RUN` / `NOT_RUN`；原始回复：`` / `` / ``。

## musique / `R_ba22883ea66dd50032f4` / FAILED

共享键：`(scion xd, manufacturer, toyota)`。Scion xD discontinuation and Toyota C-HR succession does not itself state Toyota manufactured Scion xD; downstream steps are partial.

### `3hop2__132957_379231_40768` · DEVELOPMENT · hop 2

问题：When did Nissan, the Acura Legend maker and the Scion xD manufacturer open US assembly plants?  Gold：1981。

链审核：`UNSUPPORTED_CHAIN`；来源 `Scion xD` / `chunk-0284b9850391574d188695979a20a12a`，位置 368–453。

>  The Scion xD was discontinued in 2014, and was succeeded by the Toyota C-HR in 2017.

C0/C1/C2：`NOT_RUN` / `NOT_RUN` / `NOT_RUN`；原始回复：`` / `` / ``。

### `3hop1__379231_40769_64047` · VALIDATION · hop 1

问题：When did the luxury division of the manufacturer change the body style of RX 350?  Gold：Sales began worldwide in April 2012。

链审核：`UNSUPPORTED_CHAIN`；来源 `Scion xD` / `chunk-0284b9850391574d188695979a20a12a`，位置 368–453。

>  The Scion xD was discontinued in 2014, and was succeeded by the Toyota C-HR in 2017.

C0/C1/C2：`NOT_RUN` / `NOT_RUN` / `NOT_RUN`；原始回复：`` / `` / ``。

