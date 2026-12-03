# 全局397,053篇Clean上的Dense只读离线评价

状态：`COMPLETED`。Dense轨迹和恢复预测均先冻结，随后才打开Gold；Reader调用为0，Graph等待链未修改。

## 检索结果

|指标|Top-5|Top-10|Top-20|
|---|---:|---:|---:|
|Gold Document Recall|70.5%|72.4%|74.1%|
|Gold Document Complete|39.5%|42.0%|45.0%|
|GoldFact Recall|70.5%|72.4%|74.1%|
|GoldFact Complete|39.5%|42.0%|45.0%|

## Gold-blind恢复

|版本|Anchor Recall|Bridge Recall@5|Binding Accuracy|Evidence Validity|Strict Legal Coverage|Abstention|
|---|---:|---:|---:|---:|---:|---:|
|V1_ORIGINAL_GOLDBLIND|99.5%|80.5%|73.0%|78.0%|32.0%|15.0%|
|V2_TYPE_GUIDED_REGEX|54.0%|49.0%|37.5%|55.5%|20.0%|44.5%|
|V3_STANDALONE_DIAGNOSTIC|99.5%|78.0%|40.5%|54.0%|12.5%|46.0%|
|V3_CONSERVATIVE_UNION_FORMAL|99.5%|81.0%|73.0%|78.0%|32.0%|15.0%|

## 相比旧索引

- 同一历史TEST200上，旧Dense索引的GoldFactComplete@5/@10均为2/200（1.0%）；全局397,053篇Clean提高到79/200（39.5%）和84/200（42.0%），分别增加38.5和41.0个百分点。
- Top-5中200/200题至少召回一条Gold支持事实：79题完整、121题部分完整。Top-10只新增5个完整QID，Top-20再新增6个，仍有110题在Top-20不完整。因此语料缺失瓶颈被显著修复，但剩余主要是Dense排序/查询表示问题，不能把Corpus Presence 200/200等同于检索完整。
- 正式V3保守联合把Bridge Recall@5从V1的161/200提高到162/200，只新增1题（`eed33c160bd911eba7f7acde48001122`）；Binding Accuracy仍为146/200，Strict Legal仍为64/200，没有选择层收益。
- V3单独选择器的Binding为81/200、Strict Legal为25/200，明显弱于V1。因此Standalone只保留作失败诊断，论文主结果必须使用预先约定的保守联合合同。
- V2正则恢复的Anchor、Bridge和Strict Legal均低于V1，不能作为全局Dense上的改进方法。

## 研究判断

全局Clean确实解决了此前最严重的语料覆盖混杂，并产生79个Top-5完整证据机会；但新证据不支持“Recovery V3提供显著独立算法增益”。当前真正瓶颈转为：110/200题Top-20仍无法完整召回、冻结目标类型合法率仅39.5%，以及V3新增候选没有转化为更好的Top-1绑定。

这批TEST200已经暴露，只适合作为回顾性机制审计。若启动Reader，应使用另行冻结的开发QID做小规模C0/C1/C2门控验证，不能把本轮200题重新称为独立测试，也不应直接启动200题大规模Reader。

## 解释边界

该集合是已经暴露的历史TEST200，只能用于回顾性只读评价，不能重新称为未见测试。Dense结果来自完整397,053篇全局Clean，不应与尚未完成的局部Graph或全局Graph结果混为同语料配对结论。V2是旧的类型引导正则Bridge恢复。V3正式合同是保留V1排序、只向未占满的Top-5补候选，并仅在V1弃权时使用V3选择；Standalone行只用于诊断V3自身选择器，不能冒充正式V3。Strict Legal同时要求绑定正确、来源证据有效、冻结目标类型合法且不与Gold答案碰撞。
