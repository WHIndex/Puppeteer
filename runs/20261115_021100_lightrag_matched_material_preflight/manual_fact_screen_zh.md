# 四来源候选的原文事实核验

范围：仅核验 [预检表](per_question_pool.csv) 中达到四篇外部原文上限的三道题（共 13 篇候选）。核验依据为冻结问题、原始 2Wiki Corpus 正文及已冻结 Gold 支持段落。未查看任何新增检索结果，未调用 API。结论是材料资格判断，不是检索效果判断。

## `7efb04e7`：Goopy Gyne Bagha Byne / Halloween Kills

|候选|核验结果|依据|
|---|---|---|
|Goopi Gawaiya Bagha Bajaiya|待进一步核验|正文把目标电影描述为其灵感来源；主要事实为另一部动画电影和其导演，未直接复述目标电影的导演。|
|Tapen Chatterjee|待进一步核验|正文把目标电影列为演员的作品；主要事实是演员身份与经历。|
|Hirak Rajar Deshe|排除，必要证据复述风险|正文把目标电影所在系列与 Satyajit Ray 的导演关系连在一起；Gold 第一跳正是目标电影与该导演的关系。|
|Tinnu Anand|不确定，需进一步核验|正文说此人曾在包括目标电影在内的作品中担任 Satyajit Ray 的助理导演；可能间接提示目标电影导演。|
|Nemai Ghosh (photographer)|待进一步核验|正文称其从目标电影起担任 Satyajit Ray 的剧照摄影师；事实与前三篇不同，但仍需判断是否间接泄露导演关系。|

这题在排除明确风险后仍有四篇可讨论，但其中至少一篇有间接泄露疑点。**不能确认一个合格的 D1+B3 四来源组合。**

## `a6160eee`：Louis of Nassau 的母亲出生地

|候选|核验结果|依据|
|---|---|---|
|William of Nassau (1601–1627)|排除，必要证据复述风险|正文说 William 是 Maurice 与 Margaretha van Mechelen 的儿子，并称 Louis/Lodewijk 是其兄弟；可由此重建问题所需的母亲身份。|
|Frederick Louis, Count of Nassau-Ottweiler|排除，问题关系不足|正文仅说此人属于 House of Nassau，没有建立与目标 Louis 或其母亲的关系。|
|John I, Lord of Polanen|排除，同头衔异人|正文有“Lord of De Lek”头衔，但人物属于更早的 Polanen 家族，未建立目标人物关系。|
|John II, Lord of Polanen|排除，同头衔异人|与上一条类似，同一头衔的字面命中不等于目标人物关系。|

**四来源组合不可行。**

## `0868539a`：Lucius Antonius 的父亲来自哪个国家

|候选|核验结果|依据|
|---|---|---|
|Iulla Antonia|排除，必要证据复述风险|正文写出 Iulla 的父亲 Iullus Antonius，以及 Lucius Antonius 是其兄弟；可间接重建 Gold 中的父子身份关系。|
|Lucius Antonius Albus|排除，同名异人|正文为公元二世纪的罗马元老，与问题中 Mark Antony 的孙子不符。|
|Lucius Antonius Saturninus|排除，同名异人|正文为另一位罗马将领/元老，没有与问题目标人物的父子关系。|
|Quintus Salvidienus Rufus|排除，同名异人或关系不足|正文提到另一位参与 Perusian War 的 Lucius Antonius，未建立与目标孙子的身份关系。|

**四来源组合不可行。**

## 汇总

严格的“Clean 外来源 + 原文直接出现问题实体锚点 + 四篇不同文档 + 不复述必要证据 + 实体身份正确”规则下：三道初筛题里两道经原文核验排除，剩下一道仍有间接证据泄露疑点。当前**零道已确认合格的四来源配对题**，最多一道尚待专业复核；远低于完整研究预定的八道配对门槛。

这个判断只适用于本次预先写明的字面锚点规则。缺少字面匹配的文档可能通过别名或多跳关系与问题相关，不能据此推断所有可能的材料设计均不可行。原旧批次仍为 `MATERIAL_LIMITED`；没有重判旧资格，也没有生成、索引或检索新增材料。
