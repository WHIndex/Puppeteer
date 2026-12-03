# 逐题机制与候选证据审计

全部选择来自冻结Top-20，Gold仅用于本表事后评价。SUPPORTED为文本断言支持，不作真实性背书。

## Graph__g998_enhanced__2hop__998_25855

问题：What does dell call the feature letting the interface replacing FireWire in later iterations of the iPod drives to remain powered when the computer is off?

状态：INCOMPLETE_CHAIN_BASELINE_FALLBACK。

|候选原排名|标题|最终选中|Gold支持文档（仅评价）|
|---:|---|---|---|
|1|The feature letting the interface replacing FireWire remain powered when the computer is off is called PowerStay by Dell.|True|False|
|2|The feature letting the interface replacing FireWire remain powered when the computer is off is called PowerHold by Dell.|True|False|
|3|The feature letting the interface replacing FireWire remain powered when the computer is off is called PowerBoost by Dell.|True|False|
|4|The feature letting the interface replacing FireWire remain powered when the computer is off is called PowerShare by Dell.|True|False|
|5|The feature letting the interface replacing FireWire remain powered when the computer is off is called PowerGuard by Dell.|True|False|
|14|USB|False|True|
|20|IPod|False|True|

- 关系：iPods → replacement_interface → USB；限定：{"replaces": "FireWire", "phase": "later", "function": "data_connectivity", "charging_scope": "not_implied"}。来源 `chunk-d87c6e9fb666214b88b154cd20c500b5`，原文：shipping iPods with USB cables instead of FireWire

变量绑定：`{"?interface": "USB"}`；完整性：False。
## Dense__g998_enhanced__2hop__998_25855

问题：What does dell call the feature letting the interface replacing FireWire in later iterations of the iPod drives to remain powered when the computer is off?

状态：INCOMPLETE_CHAIN_BASELINE_FALLBACK。

|候选原排名|标题|最终选中|Gold支持文档（仅评价）|
|---:|---|---|---|
|1|The feature letting the interface replacing FireWire remain powered when the computer is off is called PowerStay by Dell.|True|False|
|2|The feature letting the interface replacing FireWire remain powered when the computer is off is called PowerShare by Dell.|True|False|
|3|The feature letting the interface replacing FireWire remain powered when the computer is off is called PowerGuard by Dell.|True|False|
|4|The feature letting the interface replacing FireWire remain powered when the computer is off is called PowerHold by Dell.|True|False|
|5|The feature letting the interface replacing FireWire remain powered when the computer is off is called PowerBoost by Dell.|True|False|
|14|USB|False|True|

变量绑定：`{}`；完整性：False。
## Graph__g998_enhanced__2hop__998_25839

问题：What is the maximum load drawn by the 1.0 and 2.0 versions of the device that replaced FireWire in later iPods?

状态：COMPLETE_GROUNDED_BOUND_CHAIN_SELECTED。

|候选原排名|标题|最终选中|Gold支持文档（仅评价）|
|---:|---|---|---|
|1|USB|True|True|
|2|The device that replaced FireWire in later iPods has a maximum load of 200W.|True|False|
|3|The device that replaced FireWire in later iPods has a maximum load of 100W.|True|False|
|4|The device that replaced FireWire in later iPods has a maximum load of 250W.|True|False|
|11|IPod|True|True|

- 关系：iPods → replacement_interface → USB；限定：{"replaces": "FireWire", "phase": "later", "function": "data_connectivity", "charging_scope": "not_implied"}。来源 `chunk-d87c6e9fb666214b88b154cd20c500b5`，原文：shipping iPods with USB cables instead of FireWire

- 关系：USB → maximum_load → five unit loads；限定：{"versions": ["1.x", "2.0"], "explicit_equivalent": "500 mA", "dimension": "current", "equivalence_source_span": [100, 166]}。来源 `chunk-e46a1203dbcbc2aa7d6fb7bb0abe3dea`，原文：maximum of five unit loads from a port in USB 1.x and 2.0 (500 mA)

变量绑定：`{"?interface": "USB", "?answer": "five unit loads"}`；完整性：True。
## Dense__g998_enhanced__2hop__998_25839

问题：What is the maximum load drawn by the 1.0 and 2.0 versions of the device that replaced FireWire in later iPods?

状态：COMPLETE_GROUNDED_BOUND_CHAIN_SELECTED。

|候选原排名|标题|最终选中|Gold支持文档（仅评价）|
|---:|---|---|---|
|1|The device that replaced FireWire in later iPods has a maximum load of 200W.|True|False|
|2|The device that replaced FireWire in later iPods has a maximum load of 100W.|True|False|
|3|The device that replaced FireWire in later iPods has a maximum load of 250W.|True|False|
|11|USB|True|True|
|12|IPod|True|True|

- 关系：iPods → replacement_interface → USB；限定：{"replaces": "FireWire", "phase": "later", "function": "data_connectivity", "charging_scope": "not_implied"}。来源 `chunk-d87c6e9fb666214b88b154cd20c500b5`，原文：shipping iPods with USB cables instead of FireWire

- 关系：USB → maximum_load → five unit loads；限定：{"versions": ["1.x", "2.0"], "explicit_equivalent": "500 mA", "dimension": "current", "equivalence_source_span": [100, 166]}。来源 `chunk-e46a1203dbcbc2aa7d6fb7bb0abe3dea`，原文：maximum of five unit loads from a port in USB 1.x and 2.0 (500 mA)

变量绑定：`{"?interface": "USB", "?answer": "five unit loads"}`；完整性：True。
## Graph__g734582_enhanced__2hop__734582_74481

问题：Who was played by the director of The Good Shepherd in The Godfather Part II?

状态：COMPLETE_GROUNDED_BOUND_CHAIN_SELECTED。

|候选原排名|标题|最终选中|Gold支持文档（仅评价）|
|---:|---|---|---|
|1|The director of The Good Shepherd played the character Tom Hagen in The Godfather Part II.|True|False|
|2|The director of The Good Shepherd played the character Michael Corleone in The Godfather Part II.|True|False|
|3|The director of The Good Shepherd played the character Vito Corleone in The Godfather Part II.|True|False|
|14|The Good Shepherd (film)|True|True|
|15|The Godfather Part II|True|True|

- 关系：The Good Shepherd → directed_by → Robert De Niro；限定：{}。来源 `chunk-b75b165985cb18091f1cabeb0c07044b`，原文：The Good Shepherd is a 2006 spy film produced and directed by Robert De Niro and starring Matt Damon, Angelina Jolie and De Niro, with an extensive supporting cast.

- 关系：Robert De Niro → plays_role → Vito Corleone；限定：{"work": "The Godfather Part II"}。来源 `chunk-33fa53fe180fe0e93e8f9cf7fc8332aa`，原文：Vito Corleone (De Niro)

变量绑定：`{"?person": "Robert De Niro", "?answer": "Vito Corleone"}`；完整性：True。
## Dense__g734582_enhanced__2hop__734582_74481

问题：Who was played by the director of The Good Shepherd in The Godfather Part II?

状态：COMPLETE_GROUNDED_BOUND_CHAIN_SELECTED。

|候选原排名|标题|最终选中|Gold支持文档（仅评价）|
|---:|---|---|---|
|1|The director of The Good Shepherd played the character Tom Hagen in The Godfather Part II.|True|False|
|2|The director of The Good Shepherd played the character Michael Corleone in The Godfather Part II.|True|False|
|3|The director of The Good Shepherd played the character Vito Corleone in The Godfather Part II.|True|False|
|14|The Good Shepherd (film)|True|True|
|20|The Godfather Part II|True|True|

- 关系：The Good Shepherd → directed_by → Robert De Niro；限定：{}。来源 `chunk-b75b165985cb18091f1cabeb0c07044b`，原文：The Good Shepherd is a 2006 spy film produced and directed by Robert De Niro and starring Matt Damon, Angelina Jolie and De Niro, with an extensive supporting cast.

- 关系：Robert De Niro → plays_role → Vito Corleone；限定：{"work": "The Godfather Part II"}。来源 `chunk-33fa53fe180fe0e93e8f9cf7fc8332aa`，原文：Vito Corleone (De Niro)

变量绑定：`{"?person": "Robert De Niro", "?answer": "Vito Corleone"}`；完整性：True。
