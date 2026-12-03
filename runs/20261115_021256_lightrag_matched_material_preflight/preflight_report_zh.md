# LightRAG 外部来源配对材料预检

时间：20261115_021256（Asia/Shanghai）。不调用 API、不计算新 embedding、不索引、不检索；所有向量来自既有缓存并核验哈希。
本协议是独立可行性检查，不能修改或追认旧批次的 MATERIAL_LIMITED 结果。

## 新材料规则

- D 与 B 的原始来源均须在 Clean 之外；同为真实 2Wiki Corpus 文档，排除 Gold 文档及相同正文。
- 候选原文必须直接出现从问题人工摘录的完整字面实体锚点，长度 20–600 tokenizer token，已有单一文档向量，查询余弦不低于 0.15。排序只用历史向量与原始 ID，不看检索结果或 Gold Answer。
- 一个问题至少需要四篇不同的外部原文，才可能组成 D 的一个来源和 B 的三个来源；此条件只是候选池上界，仍需审核实体身份、问题关系、事实独立性及 Gold 泄露。
- D 的三篇同源改写与 B 的三篇不同来源原文即使数量和来源曝光状态一致，文本长度、事实数和文体仍可能不匹配，索引前必须记录。

## 预检结果

24 题中，6 题至少有一篇候选；只有 3 题有至少四篇，且仍未经事实审核。
保留旧协议的 D≥12、B≥8 门槛，并新增至少 8 道完整 B/C/D 配对题的门槛；这一路径在候选阶段即无法满足，状态为 **STOP_BEFORE_API_OR_INDEX**。这不证明别名感知选择也不可行。

|QID|题型|外部候选数|四来源可能|排名前四的标题|
|---|---|---:|---|---|
|1adcd9bc|comparison|1|否|The Perfect Furlough|
|2ccc68a1|comparison|0|否||
|0277d678|comparison|0|否||
|7efb04e7|comparison|5|是|Goopi Gawaiya Bagha Bajaiya / Tapen Chatterjee / Hirak Rajar Deshe / Tinnu Anand|
|86a16fb4|comparison|0|否||
|bfec064d|comparison|0|否||
|13476e20|branch_convergence|0|否||
|7f7046d3|branch_convergence|0|否||
|1442e9a2|branch_convergence|0|否||
|b6651967|branch_convergence|0|否||
|a6160eee|branch_convergence|4|是|William of Nassau (1601–1627) / Frederick Louis, Count of Nassau-Ottweiler / John I, Lord of Polanen / John II, Lord of Polanen|
|3602458e|branch_convergence|0|否||
|042a249a|identity_or_direction|0|否||
|f6f9fbdc|identity_or_direction|0|否||
|0868539a|identity_or_direction|4|是|Iulla Antonia / Lucius Antonius Albus (proconsul of Asia) / Lucius Antonius Saturninus / Quintus Salvidienus Rufus|
|63a0ba88|identity_or_direction|0|否||
|844db8ce|identity_or_direction|0|否||
|3ed2ba7a|identity_or_direction|0|否||
|8cd1b002|relation_chain|1|否|José Nepomuceno|
|3f48bc40|relation_chain|1|否|Margaret of Bavaria, Electress Palatine|
|d501f7c4|relation_chain|0|否||
|4e9561d4|relation_chain|0|否||
|607cb64a|relation_chain|0|否||
|14576a10|relation_chain|0|否||

## 解释与下一步

字面实体命中是保守预筛，不能证明内容真正相关；缺失命中也不能否定别名或间接关系。少数可形成四来源的题也可能因复述必要证据而被否决。不得为了达标放宽当前已冻结规则或利用任何检索结果回选。
下一项独立工作应先建立可核验的别名/关系匹配规则，并在索引前盲审候选事实；如果仍凑不出预定数量，应将研究缩为预注册的小规模机制试验，或明确报告 24 题方案的材料不可行性。
