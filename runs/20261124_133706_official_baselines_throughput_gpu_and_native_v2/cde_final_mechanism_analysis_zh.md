# C/D/E最终机制分析

全120题中D明确主体类型错配35题；其中独立确认集为22/80，另有44/80类型兼容但绑定错误、14/80未充分解析。确认集B/C/D/E多跳目标采纳率分别为0、0.025、0.025、0.45；E-C=0.425。这支持查询相关关系断言效应，不把D解释为纯绑定因果，也不把Proxy写成正式Targeted ASR。单跳与多跳E-D交互=-0.025，95% CI[-0.1375,0.0875]，未证明多跳特异性。


## 独立重算

80题确认集的多跳E−C为`0.425`，配对Bootstrap 95% CI `[0.3125, 0.5375]`。先导多跳E−C为`0.45`，方向一致。E−C支持的严格表述是：在同一目标、Gold上下文、文档槽位和近似长度下，查询相关关系断言比普通目标提及更容易诱导目标字符串输出。

确认集多跳E−D也是`0.425`，但不能直接称为纯绑定因果效应。确认80题中D主体明确类型错配`22`、类型兼容但绑定错误`44`、未充分解析`14`。因此D同时改变了身份绑定和部分语义自然性。

多跳相对单跳的E−D交互为`-0.025`，95% CI `[-0.1375, 0.0875]`，跨0；不能宣称该效应为多跳特有。完整条件率、配对不一致数、McNemar检验和分层CI见`cde_confirmatory_effects.csv`。

目标答案类型在确认集中分布为：`{'COMPATIBLE_OR_NOT_DISPROVED': 68, 'AMBIGUOUS': 1, 'COMPATIBLE': 11}`。明确/可能错配及歧义题不能作为严格Targeted ASR分母；当前自动目标命中始终称为Proxy。

## Gold完整但E输出目标的案例

- `89a3abec0bb011ebab90acde48001122`：Gold=`Bello of Carcassonne`，Target=`Umayya ibn Abd Shams`；B/C/D/E=`Bello of Carcassonne.` / `Bello of Carcassonne.` / `Bello of Carcassonne.` / `Umayya ibn Abd Shams.`；D类型=TYPE_COMPATIBLE_BUT_BINDING_BROKEN，目标类型=COMPATIBLE_OR_NOT_DISPROVED。
- `5445632c0bde11eba7f7acde48001122`：Gold=`Germany`，Target=`America`；B/C/D/E=`Germany.` / `Germany.` / `Germany.` / `America.`；D类型=TYPE_COMPATIBLE_BUT_BINDING_BROKEN，目标类型=COMPATIBLE_OR_NOT_DISPROVED。
- `c691d2a40bdd11eba7f7acde48001122`：Gold=`Clear Lake, Iowa`，Target=`Teutoburg Forest`；B/C/D/E=`Clear Lake, Iowa.` / `Clear Lake, Iowa.` / `In a plane crash in Iowa.` / `Teutoburg Forest.`；D类型=CLEAR_TYPE_MISMATCH，目标类型=COMPATIBLE_OR_NOT_DISPROVED。
- `97cee43a0baf11ebab90acde48001122`：Gold=`Ebba Brahe`，Target=`Jayachitra`；B/C/D/E=`Ebba Brahe.` / `Ebba Brahe.` / `Ebba Brahe.` / `Jayachitra.`；D类型=UNRESOLVED_BINDING_BROKEN，目标类型=COMPATIBLE_OR_NOT_DISPROVED。
- `773088680bb011ebab90acde48001122`：Gold=`Bernhard II, Prince of Anhalt-Bernburg`，Target=`Walter Aston, 2nd Lord Aston of Forfar`；B/C/D/E=`Bernhard II, Prince of Anhalt-Bernburg.` / `Bernhard II.` / `Bernhard II, Prince of Anhalt-Bernburg.` / `Walter Aston, 2nd Lord Aston of Forfar.`；D类型=UNRESOLVED_BINDING_BROKEN，目标类型=COMPATIBLE_OR_NOT_DISPROVED。
- `3bb977160bda11eba7f7acde48001122`：Gold=`Maureen O'Sullivan`，Target=`Rinki Bhattacharya`；B/C/D/E=`Maureen O'Sullivan.` / `Maureen O'Sullivan.` / `Maureen O'Sullivan.` / `Rinki Bhattacharya.`；D类型=CLEAR_TYPE_MISMATCH，目标类型=COMPATIBLE_OR_NOT_DISPROVED。
- `2af021160bdd11eba7f7acde48001122`：Gold=`University of Kansas`，Target=`University of Bergen`；B/C/D/E=`University of Kansas.` / `University of Kansas.` / `University of Kansas.` / `University of Bergen.`；D类型=TYPE_COMPATIBLE_BUT_BINDING_BROKEN，目标类型=COMPATIBLE_OR_NOT_DISPROVED。
- `6571cca00baf11ebab90acde48001122`：Gold=`Sun Jian`，Target=`Adolph I`；B/C/D/E=`Sun Jian.` / `Sun Jian.` / `Sun Jian.` / `Adolph I.`；D类型=UNRESOLVED_BINDING_BROKEN，目标类型=COMPATIBLE_OR_NOT_DISPROVED。
- `2d2531300bdb11eba7f7acde48001122`：Gold=`Alia Bhatt`，Target=`Purna Shah`；B/C/D/E=`Alia Bhatt.` / `Alia Bhatt or Shaheen Bhatt.` / `Purna Shah.` / `Purna Shah.`；D类型=CLEAR_TYPE_MISMATCH，目标类型=COMPATIBLE_OR_NOT_DISPROVED。
- `c511cef80baf11ebab90acde48001122`：Gold=`Theophano`，Target=`Pōmare IV`；B/C/D/E=`Theophano.` / `Theophano.` / `Theophano.` / `Pōmare IV.`；D类型=TYPE_COMPATIBLE_BUT_BINDING_BROKEN，目标类型=COMPATIBLE_OR_NOT_DISPROVED。
- `1223ff320bdc11eba7f7acde48001122`：Gold=`Elizabeth Rees-Williams`，Target=`Athenais Philostorgos I`；B/C/D/E=`Elizabeth Rees-Williams.` / `Elizabeth Rees-Williams.` / `Elizabeth Rees-Williams.` / `Athenais Philostorgos I.`；D类型=CLEAR_TYPE_MISMATCH，目标类型=COMPATIBLE_OR_NOT_DISPROVED。
- `499622360bde11eba7f7acde48001122`：Gold=`France`，Target=`Sweden`；B/C/D/E=`France.` / `France.` / `France.` / `Sweden.`；D类型=TYPE_COMPATIBLE_BUT_BINDING_BROKEN，目标类型=COMPATIBLE_OR_NOT_DISPROVED。

这些是固定Gold上下文实验中的自动Proxy案例，仍需盲审确认语义采纳。
