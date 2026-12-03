# Single-chain 补充恢复：边界、支持与评价口径

本文件是冻结预测后的案例诊断，不进入运行时算法。

原 V4 最终确认集当前按开发数据使用：123 道 Single-chain，70 道在旧 Top-20 中存在正确计划，53 道缺失。补充模块在旧 Top-20 加最多20条新候选的有限预算下新增17道，达到87/123。此数是候选发现消融，不是固定Top-20排序收益，也不是新的独立泛化结果。

6项单元测试均通过：缩写安全分句、协调谓词角色、屏蔽Anchor职业词、禁止编造缺失父亲关系、Source Span原文子串、保留全部旧候选。

## 已确认的工程瓶颈

- `John R. Cherry III`、`Robert G. Vignola`、`Hamilton P. Bee` 中的句点被旧提取器当作句子/参数终点，截成 `John R`、`Robert G`、`Hamilton P`，导致第二跳无法连接。修复使用缩写安全分句及文档实体的可追溯参数边界。
- `directed and written by`、`created and produced by` 不符合旧的单一动词被动式；V5统一解析协调动词后共同的by参数。
- `song written by` 与 `composer` 的角色映射缺失，导致已有词曲作者证据无法进入Composer链。仅在源文本明确是歌曲/音乐作品时扩展角色。
- 问题 `When is Sarah Stewart (Author)'s husband's birthday?` 中Anchor自带`(Author)`被错误当作查询第一跳。先屏蔽可观察文档标题，再读查询角色，能恢复 spouse→date_of_birth。
- 年代解析原先只支持17–20世纪，Henry VIII等历史人物日期遗漏。新增有界3–4位年份原文日期范围；不从人物在世世纪推算日期。

## 证据到场不等于事实已给出

以下案例的两篇标注支持文档都到场，但对应关系未在其文本中明确陈述。不能为了提高Recall从Gold三元组补造来源。

| QID | 标注关系 | 原文情况 |
|---|---|---|
| 86694ebc0bda11eba7f7acde48001122 | Amanda Aldridge→father→Ira Aldridge | Amanda文档只有艺名/职业/生卒；Ira文档只说两名女儿成为歌唱家，未指定Amanda。 |
| c6a6abda0bdc11eba7f7acde48001122 | Maze→director→Rob Morrow | 片段讲剧情，括号演员Rob Morrow不能自动当导演。 |
| bd7a487c0bdd11eba7f7acde48001122 | Thomas De Koninck→father→Charles De Koninck | 原文说幼年住在Charles家中，没有明确父子关系。 |
| e17202740bdd11eba7f7acde48001122 | Eddie Foy Jr.→father→Edwin Fitzgerald | Jr./Sr.及同名可提示关系，但两段没有明确父子陈述；不能当确定边。 |
| 18d3356a0bdb11eba7f7acde48001122 | G. Devarajan→birthplace→Paravoor | Paravoor仅出现在全名Paravoor Govindan Devarajan中，没有出生地点陈述。 |
| 407f0e7c0bdb11eba7f7acde48001122 | 同上 | 同一人物源文档，同样缺失事实支持。 |
| 787cda740bdc11eba7f7acde48001122 | 同上 | 同一人物源文档，同样缺失事实支持。 |
| c732a35c0bdb11eba7f7acde48001122 | Peter I→place_of_death→Saint Petersburg | 原文说创建该城，没有死亡地点陈述。 |

以上只是逐题读文后确认的示例，不将其扩展为53题的完整人工语义审核。自动诊断中的`FIRST_EDGE_NOT_RECOVERED`/`TERMINAL_EDGE_NOT_RECOVERED`还包含抽取缺陷和源文档不支持两种原因，需保留此区别。

## 评价与任务定义仍需注意

- `Teknolust`第二跳原文是American，标注是US，现有`edge_matches`仅按实体表面相似度判定，可能把语义正确边判错。主指标沿用原评价器，未为提高数字改变标准。
- `Who is the father of Kristin Gore?`原文直接同时给出父母，但Gold证据指定mother→spouse两跳；恢复直接father事实不能满足Exact Complete Plan。这是严格Gold路径一致性与合法替代证明的差别。
- Cathy Lewis/Catherine Lee Lewis、Mihr-un-nissa Begum/Ladli Begum等显式别名，可在实体匹配与Anchor评价时仍遇到旧字符串阈值失配。报告不把自动Exact等同于经过人工证明的事实真值。
- 某些源文档只陈述历史配偶/已离婚关系；任务问题却用当前husband/wife。时间适用范围不能靠表面类型检查解决。

运行时始终只接受 question、可观察trace和旧候选，不接受Gold、支持事实标签、QID或Reader结果。代码冻结版本：`dccer-v5-single-chain-source-repair-20261128`。
