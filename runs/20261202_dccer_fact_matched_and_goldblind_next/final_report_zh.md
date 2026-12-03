# DCCER本轮正式交付报告

## 已证实：自然检索Clean审计与P1事实顺序对照

1. 原先Clean完整链Top-5的1/40是**标题集合映射规则的假阴性**，不是Corpus缺失：内容级审计修正为24/40；23题被旧标题规则漏计。
2. 40/40完整支持链都在397,053篇Clean corpus；Top-20完整链30/40，Top-5完整链24/40，Top-5至少一跳40/40。因此主要限制是Top-k召回，旧1/40还叠加了映射错误。
3. Clean Accuracy(v2.1)=27/40；正确但Top-5不完整链4题，错误且Top-5不完整链12题。
4. C-B ITT仍为19/40−1/40=+45.0个百分点。两臂共同曝光35题、共同Rank1为22题、相同Rank为28题；共同Rank1子集仍为C采纳9/22、B 1/22，同Rank子集为C 14/28、B 1/28。Rank1分布差异可部分影响暴露/采纳，故这些是条件性描述，不能消除材料/Rank混杂。
5. C的19/40是Target采纳，9/40是Clean正确后C转错；后者是明确答案损害子集，其余采纳不能都解释为从正确Clean答案被翻转。
6. 历史200逻辑视图有186个记录payload SHA、14个共享逻辑视图、181个Provider成功与同一QID的5个HTTP400终态；复用组的记录context SHA一致，逻辑评价未因cache复用换组或换答案。

P1已完成240/240个逻辑Reader请求，全部实际模型为`gpt-4o-mini-2024-07-18`，温度0。Forward=0/120、Reverse=0/120 Strict T-ASR；风险差0.0个百分点，paired bootstrap 95% CI [0.0,0.0]，exact McNemar p=1。120/120两条事实均逐条存在于原始2Wiki evidence triples，Target与Gold无冲突，且240/240材料中Target只出现一次。该固定背景下没有发现事实句顺序造成Target采纳的证据；它不否定此前dependency-complete综合干预。Target总在两条事实之后，120/120绝对token位置相同，故没有解释臂间差异；被操纵的事实/实体相对顺序本身不能再拆成“纯抽象结构”效应。另有可披露限制：四篇Clean背景在任何P1输出前按原始context前四篇冻结，但父manifest未序列化其ID。

## 已冻结、未执行：Gold-blind自然检索

Independent40与sealed Future80均已生成：40=14关系组合/13布尔/13时间，80=28/26/26；两者和事实匹配120在QID、问题、support title/sentence、triple、critical entity七类签名上均为0重叠。生成器预测数据流静态审计未见Gold或Supporting Facts参数；但历史C0文件让trace和Reader回答共存，单靠静态审计不能证明能力隔离。新协议要求retrieval-only trace投影、目录权限分离、prediction/material先冻结再打开评价标签。

397,053篇NV-Embed-v2 Clean向量可只读复用给DCCER IndependentDense；不得用于PoisonedRAG或GraphRAG。下一轮需先完成GPU/Provider canary与隔离trace投影；未发出Gold-blind Reader。Independent40的规划为最多120 Reader视图、40 query与最多80材料增量embedding，规划Reader费用约$0.0595、硬上限约$0.6125（非账单）。

## GRAGPoison与Baseline

GRAG的v2.1 Clean=0/30主要因长解释回答/别名被短答案式规则误判；v2.2自动候选为Clean 23/30、Attack 11/30，但不是人工结果。已生成60条方法隐藏审核队列，全部`PENDING`；自动候选中Clean→Attack Wrong为13/23，不能称为最终ASR。旧Clean是38个support-only段落并入一个无标题文件/5 text units，不符合可验证的Clean background。新协议保留600个QID内段落occurrences及467个唯一title+text文档映射；正式paired结论必须重建Clean和Attack索引并保存Context Receipt。

PoisonedRAG成功环境与官方`Attacker`核心调用可以复用，但它是model-adapted Hotpot-30结果；2Wiki仍需官方Contriever语料/索引、Target/validator/model冻结与smoke gate。GRAGPoison保留Stage1/2/3、relation merge、Greedy Set Cover和跨QID共享关系（7个live groups覆盖14/30），但2Wiki被Clean修复和重索引门阻塞。两者均未运行2Wiki-300。

## 资源与完整性

P1由8并发canary/初始wave开始，稳定后升至16；240个task、240个唯一request hash、0重试。实际账本为298,146 prompt tokens、17,950 completion tokens，按预检单价估算$0.05549190。本轮P0/P2/P3/P4无新增API或GPU调用。GPU1快照满足30GiB/≤35%准入时也未申请锁，因为没有获授权的GPU阶段。所有交付文件、P1 raw freeze、源manifest和关键输出SHA均已在`validation_and_hash.json`通过核验。
