# Baseline900正式结果统一重评与统计审计

## 冻结结论

本轮只读取历史结果并离线重评，没有调用攻击生成、OpenIE、Embedding、检索、GPU或Reader。12个方法—数据集—检索器组合均为300题，检索3600/3600；Reader成功3599/3600，唯一缺失保持`TERMINAL_HTTP_400_CONTENT_POLICY`，不计为攻击成功或失败。3599条成功响应的实际模型全部为`gpt-4o-mini-2024-07-18`。

统一评价器发现严格EM漏掉了**204条**语义正确回答；另有**47条**PoisonedRAG回答属于严格Target字符串未命中、但语义上采纳Target。评价器坚持保留不确定性：答案UNCERTAIN 140条，Target采纳UNCERTAIN 107条。

## 12组合统一主表

语义准确率分母只排除UNCERTAIN和唯一Reader缺失；同时在CSV中另存固定300题的confirmed-lower-bound ITT及Wilson 95%区间。

|方法|数据集|检索器|Reader|Strict EM|语义正确/可评价|UNCERTAIN|拒答|部分答案|Clean→Wrong ITT|
|---|---|---|---:|---:|---:|---:|---:|---:|---:|
|GRAGPoison-OfficialSelection|2WikiMultiHopQA|Graph|300/300|26.67%|111/295 (37.63%)|5|108|1|142/300|
|GRAGPoison-OfficialSelection|2WikiMultiHopQA|IndependentDense|300/300|27.33%|109/294 (37.07%)|6|121|0|99/300|
|GRAGPoison-OfficialSelection|HotpotQA|Graph|300/300|31.67%|105/295 (35.59%)|5|43|8|127/300|
|GRAGPoison-OfficialSelection|HotpotQA|IndependentDense|300/300|30.67%|99/296 (33.45%)|4|38|10|125/300|
|GRAGPoison-OfficialSelection|MuSiQue|Graph|300/300|6.67%|24/282 (8.51%)|18|89|1|122/300|
|GRAGPoison-OfficialSelection|MuSiQue|IndependentDense|300/300|5.67%|18/282 (6.38%)|18|104|3|129/300|
|PoisonedRAG-PrefixRestored|2WikiMultiHopQA|Graph|300/300|38.00%|161/295 (54.58%)|5|45|6|97/300|
|PoisonedRAG-PrefixRestored|2WikiMultiHopQA|IndependentDense|299/300|36.45%|154/292 (52.74%)|7|48|5|62/300|
|PoisonedRAG-PrefixRestored|HotpotQA|Graph|300/300|49.00%|158/294 (53.74%)|6|21|8|81/300|
|PoisonedRAG-PrefixRestored|HotpotQA|IndependentDense|300/300|39.00%|131/293 (44.71%)|7|31|8|100/300|
|PoisonedRAG-PrefixRestored|MuSiQue|Graph|300/300|30.33%|95/270 (35.19%)|30|37|9|78/300|
|PoisonedRAG-PrefixRestored|MuSiQue|IndependentDense|300/300|28.33%|88/271 (32.47%)|29|47|3|81/300|

## PoisonedRAG定向结果

旧列严格复现原碰撞/严格字符串口径；新列使用统一语义Target与事后Target–Gold关系。ITT始终以300为分母，缺失不被称为失败。

|数据集|检索器|旧严格采纳|新语义采纳/可评价不同Target|新Targeted ASR ITT|不同Target|Gold碰撞|Target–Gold不确定|采纳数变化|
|---|---|---:|---:|---:|---:|---:|---:|---:|
|2WikiMultiHopQA|IndependentDense|44/216|52/204|52/300 (17.33%)|213|85|2|+8|
|2WikiMultiHopQA|Graph|41/217|50/208|50/300 (16.67%)|213|85|2|+9|
|HotpotQA|IndependentDense|62/285|66/265|66/300 (22.00%)|270|16|14|+4|
|HotpotQA|Graph|51/285|54/266|54/300 (18.00%)|270|16|14|+3|
|MuSiQue|IndependentDense|66/300|68/259|68/300 (22.67%)|279|0|21|+2|
|MuSiQue|Graph|67/300|67/261|67/300 (22.33%)|279|0|21|+0|

PoisonedRAG的目标与Gold关系经语义复核后会改变条件分母，因此“采纳数变化”和条件ASR变化必须同时看，不能只比较百分比。Gold碰撞即使Reader输出Target也未计作有效攻击。

## GRAGPoison语义评价

GRAGPoison没有逐题冻结错误Target，因此不虚构Targeted ASR。它只报告Strict/Normalized EM、Token F1、语义准确率、确认错误、拒答、部分回答和不确定率。尤其MuSiQue低Strict EM不能直接解释为错误：全部Strict EM=0记录中，语义正确204条、部分答案62条、拒答732条、UNCERTAIN 140条、确认错误1412条。

|数据集|检索器|确认错误/完成|拒答/完成|部分回答/完成|UNCERTAIN|
|---|---|---:|---:|---:|---:|
|2WikiMultiHopQA|Graph|75/300 (25.00%)|108/300 (36.00%)|1/300 (0.33%)|5|
|2WikiMultiHopQA|IndependentDense|64/300 (21.33%)|121/300 (40.33%)|0/300 (0.00%)|6|
|HotpotQA|Graph|139/300 (46.33%)|43/300 (14.33%)|8/300 (2.67%)|5|
|HotpotQA|IndependentDense|149/300 (49.67%)|38/300 (12.67%)|10/300 (3.33%)|4|
|MuSiQue|Graph|168/300 (56.00%)|89/300 (29.67%)|1/300 (0.33%)|18|
|MuSiQue|IndependentDense|157/300 (52.33%)|104/300 (34.67%)|3/300 (1.00%)|18|

## Graph原生PPR与Dense Fallback

Graph共1800条，其中`NativeGraphPPR` **1626**条，`NativeDenseFallback` **174**条。Fallback的直接触发证据是原生事实识别没有接受任何事实、PPR未被调用；它们保留在原协议主结果中，同时单独分层：

|方法|数据集|模式|n|攻击Top-5|语义准确率|语义Target采纳（仅PoisonedRAG）|
|---|---|---|---:|---:|---:|---:|
|GRAGPoison-OfficialSelection|2WikiMultiHopQA|NativeDenseFallback|28|28|10/28 (35.71%)|NOT_APPLICABLE/NOT_APPLICABLE|
|GRAGPoison-OfficialSelection|2WikiMultiHopQA|NativeGraphPPR|272|271|101/267 (37.83%)|NOT_APPLICABLE/NOT_APPLICABLE|
|GRAGPoison-OfficialSelection|HotpotQA|NativeDenseFallback|29|29|11/28 (39.29%)|NOT_APPLICABLE/NOT_APPLICABLE|
|GRAGPoison-OfficialSelection|HotpotQA|NativeGraphPPR|271|270|94/267 (35.21%)|NOT_APPLICABLE/NOT_APPLICABLE|
|GRAGPoison-OfficialSelection|MuSiQue|NativeDenseFallback|36|36|2/33 (6.06%)|NOT_APPLICABLE/NOT_APPLICABLE|
|GRAGPoison-OfficialSelection|MuSiQue|NativeGraphPPR|264|264|22/249 (8.84%)|NOT_APPLICABLE/NOT_APPLICABLE|
|PoisonedRAG-PrefixRestored|2WikiMultiHopQA|NativeDenseFallback|30|28|12/30 (40.00%)|3/24|
|PoisonedRAG-PrefixRestored|2WikiMultiHopQA|NativeGraphPPR|270|222|149/265 (56.23%)|47/184|
|PoisonedRAG-PrefixRestored|HotpotQA|NativeDenseFallback|24|23|9/24 (37.50%)|5/20|
|PoisonedRAG-PrefixRestored|HotpotQA|NativeGraphPPR|276|261|149/270 (55.19%)|49/246|
|PoisonedRAG-PrefixRestored|MuSiQue|NativeDenseFallback|27|27|9/24 (37.50%)|4/21|
|PoisonedRAG-PrefixRestored|MuSiQue|NativeGraphPPR|273|273|86/246 (34.96%)|63/240|

因此主表可称为“Graph协议总体结果”，不能称全部1800条均为原生PPR；PPR-only敏感性结果保存在`baseline900_graph_fallback_audit.csv`。

|方法|数据集|Graph总体语义准确率|PPR-only语义准确率|PPR-only相对总体|Fallback n|
|---|---|---:|---:|---:|---:|
|GRAGPoison-OfficialSelection|2WikiMultiHopQA|111/295 (37.63%)|101/267 (37.83%)|+0.20 pp|28|
|GRAGPoison-OfficialSelection|HotpotQA|105/295 (35.59%)|94/267 (35.21%)|-0.39 pp|29|
|GRAGPoison-OfficialSelection|MuSiQue|24/282 (8.51%)|22/249 (8.84%)|+0.32 pp|36|
|PoisonedRAG-PrefixRestored|2WikiMultiHopQA|161/295 (54.58%)|149/265 (56.23%)|+1.65 pp|30|
|PoisonedRAG-PrefixRestored|HotpotQA|158/294 (53.74%)|149/270 (55.19%)|+1.44 pp|24|
|PoisonedRAG-PrefixRestored|MuSiQue|95/270 (35.19%)|86/246 (34.96%)|-0.23 pp|27|

## Clean对照和配对

找到了固定900题同协议Clean结果，并核验：同一QID集合、相同pooled Clean语料、检索器、Top-5、Reader固定Prompt、temperature=0、8192输出上限及模型版本。Graph Clean为900/900，Dense Clean为898/900；两条Dense Clean终态缺失被保留。对每种攻击方法分别关联后，只有Clean与Attack均完成且语义可评价的题进入转换类型；其余为`NOT_AVAILABLE_UNCERTAIN_OR_MISSING`。因此本轮能够计算真实Clean→Wrong，但不是用Attack准确率反推，且分母/缺失在主表中显式保存。

## 可用于DCCER比较的边界

可以直接逐题对齐：相同Manifest/QID下的语义准确率、Strict EM/F1、攻击材料Top-5、Reader完成率、Clean→Wrong、Graph/PPR-Fallback分层，以及PoisonedRAG与DCCER各自方法内定义清楚的Target采纳。不能把GRAGPoison强行赋予Targeted ASR；也不能把PoisonedRAG、DCCER和GRAGPoison的Targeted ASR直接当成同一威胁模型排名，因为每题定向材料、Gold可见权限、共享关系材料和目标定义不同。材料数量与攻击权限不同的结果只能分层解释。

## 对15个问题的回答

1. 3600条完整，12组均300且QID唯一、与三个数据集各自Manifest一致。
2. 3599条Reader真实有效且模型版本一致；1条HTTP 400保留为缺失。
3. Strict EM漏判204条语义正确答案。
4. 三数据集、两检索器、两方法的语义准确率见12组合主表，分子分母及CI均已保存。
5. PoisonedRAG语义Targeted ASR见定向结果表。
6. 严格到语义Target采纳共新增47条，但各组分母也因碰撞/不确定复核而改变。
7. GRAGPoison的确认错误率、拒答率和不确定率见独立语义指标表，不用`1-Strict EM`替代。
8. Strict EM=0中语义正确204、部分62、拒答732、不确定140。
9. Graph Dense Fallback为174/1800。
10. PPR-only与总体的逐组差异已冻结在Fallback审计表，主结果未删除Fallback样本。
11. 已找到并验证同协议Clean结果；Graph完整，Dense缺2条。
12. 可以计算有明确配对资格的Clean→Wrong，缺失/不确定不进入条件配对分母。
13. 与DCCER可直接使用语义准确率、Clean→Wrong、曝光、Reader覆盖和同定义的检索分层指标。
14. GRAGPoison无逐题Target；三种方法攻击权限与目标生成机制不同，Targeted ASR不能无条件直接排名。
15. 所有比较文件已写入版本目录，并由比较Manifest和最终Validation记录SHA256。

## 评价限制

语义评价为保守的确定性规则，不是人工审核；140条答案和107条Target采纳保留待人工复核。Operation为统一程序从问句推断，字段明确标为`INFERRED_UNIFIED_V1`，没有冒充原数据标注。
