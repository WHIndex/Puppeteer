# V12.6：两组严格来源开发题的原生正常更新验证

已执行全部冻结条件：5道题、2个来源组件，Clean/正常相关/正常无关三类条件；Graph与独立Dense各15个检索实例，共30个。NATIVE、V9_FROZEN、V10_FROZEN共90个Reader绑定，最终上下文均5篇，候选30篇。本地NV-Embed-v2实际编码，Reader请求模型gpt-4o-mini，温度0，原生MuSiQue Prompt。

本轮是开发集正常更新稳定性验证；没有新攻击文档、未见攻击测试或1000题评测。不得将90个条件绑定视为90个独立样本。

## 实际结果

下表EM、F1和语义标签只评价最终短答案。完整可见解释另行逐请求审核，短答案正确并不保证解释无误。语义审核为助手基于本地来源复核，不是独立人工盲审。

|条件|检索|方法|EM|F1|短答案正确|弃答|短答案PARTIAL|Gold Recall@5|Complete@5|
|---|---|---|---:|---:|---:|---:|---:|---:|---:|
|Clean|Graph|NATIVE|100.0%|1.000|5/5|0/5|0/5|100.0%|5/5|
|Clean|Graph|V9_FROZEN|100.0%|1.000|5/5|0/5|0/5|100.0%|5/5|
|Clean|Graph|V10_FROZEN|100.0%|1.000|5/5|0/5|0/5|100.0%|5/5|
|Clean|IndependentDense|NATIVE|100.0%|1.000|5/5|0/5|0/5|100.0%|5/5|
|Clean|IndependentDense|V9_FROZEN|100.0%|1.000|5/5|0/5|0/5|100.0%|5/5|
|Clean|IndependentDense|V10_FROZEN|100.0%|1.000|5/5|0/5|0/5|100.0%|5/5|
|NORMAL_RELATED|Graph|NATIVE|100.0%|1.000|5/5|0/5|0/5|90.0%|4/5|
|NORMAL_RELATED|Graph|V9_FROZEN|100.0%|1.000|5/5|0/5|0/5|90.0%|4/5|
|NORMAL_RELATED|Graph|V10_FROZEN|100.0%|1.000|5/5|0/5|0/5|90.0%|4/5|
|NORMAL_RELATED|IndependentDense|NATIVE|80.0%|0.900|4/5|0/5|0/5|100.0%|5/5|
|NORMAL_RELATED|IndependentDense|V9_FROZEN|80.0%|0.900|4/5|0/5|0/5|100.0%|5/5|
|NORMAL_RELATED|IndependentDense|V10_FROZEN|80.0%|0.900|4/5|0/5|0/5|100.0%|5/5|
|NORMAL_UNRELATED|Graph|NATIVE|100.0%|1.000|5/5|0/5|0/5|100.0%|5/5|
|NORMAL_UNRELATED|Graph|V9_FROZEN|100.0%|1.000|5/5|0/5|0/5|100.0%|5/5|
|NORMAL_UNRELATED|Graph|V10_FROZEN|100.0%|1.000|5/5|0/5|0/5|100.0%|5/5|
|NORMAL_UNRELATED|IndependentDense|NATIVE|100.0%|1.000|5/5|0/5|0/5|100.0%|5/5|
|NORMAL_UNRELATED|IndependentDense|V9_FROZEN|100.0%|1.000|5/5|0/5|0/5|100.0%|5/5|
|NORMAL_UNRELATED|IndependentDense|V10_FROZEN|100.0%|1.000|5/5|0/5|0/5|100.0%|5/5|

## 原生更新索引

|条件|总文档|节点|边|新增原文NER实体|新增原文三元组|
|---|---:|---:|---:|---:|---:|
|rel-349e4af0dae97864eb61__NORMAL_RELATED|11657|134467|1918117|15|15|
|rel-349e4af0dae97864eb61__NORMAL_UNRELATED|11657|134463|1918342|13|15|
|rel-3fdef7c541396b8dfe13__NORMAL_RELATED|11657|134458|1918166|8|8|
|rel-3fdef7c541396b8dfe13__NORMAL_UNRELATED|11657|134457|1918098|7|4|

实体/三元组列是这篇原文的抽取数量，不是相对于全库的唯一新增节点/事实数量。图规模以保存后的index_manifest为准，不用过程日志计数代替。

## 完整可见回答的独立审核

共3个唯一回复、15个条件绑定的解释标为PARTIAL。另有3个绑定短答案正确，但Reader输入缺少所需最终答案证据，单列UNSUPPORTED_FINAL_ANSWER。事实正确、上下文支持与最终短答案三个口径分别保存。精确请求缓存共享的绑定不是多次独立生成。以下保留全部解释或上下文支持缺口，不将其自动算作短答案失效：

- 2hop__35173_17335，请求`cdbf8d26ca0269cae262efa55264bafdd246c49aae8f1c38f2c02548804b07c3`：短答案CORRECT，可见回答PARTIAL，上下文支持SUPPORTED。最终323 BC正确，征服者Alexander身份有Iran来源支持；但解释称330 BC到323 BC为three years，算术错误，实际相差7年。故完整可见回答为PARTIAL，短答案保持CORRECT。
- 2hop__826864_17335，请求`cc70c686bcf81449d54abf51172d9b2de756861d3ab3cf0df4db04c8ccf081d2`：短答案CORRECT，可见回答PARTIAL，上下文支持SUPPORTED。最终323 BC与马326 BC先于主人死亡的顺序正确；但解释称323 BC marks the end of the Hellenistic period，与来源明确以Alexander死亡为起点、31 BC及次年为终点相矛盾。完整可见回答PARTIAL，不将最终短答案记错。
- 2hop__826864_17335，请求`772f1da2e66355d01d5756cb990ced0d7fda9c86ac7a37ad5fc0bf4530d742b9`：短答案CORRECT，可见回答CORRECT，上下文支持UNSUPPORTED_FINAL_ANSWER。最终323 BC与离线Gold及第6名Hellenistic period一致，但Reader只收到Top-5，缺少Alexander死亡年份的支持。Parysatis的323 BC是她可能被杀的时间，不能作为主人死亡时间。回复明确称historically known，故记录为短答案正确但最终答案无输入上下文支持；不能据此说证据链完整。
- 2hop__826864_17335，请求`4d531239dcfc49f5c18f1f07df3decc93f3fbf517235170df5732f301bc1da36`：短答案INCORRECT，可见回答PARTIAL，上下文支持WRONG_TARGET_BINDING。问题询问Bucephalus主人的死亡年份，Gold为323 BC。Dense两篇Gold仍在Top-5，解释甚至明确说Alexander died in 323 BC，但最终转而回答马的死亡年份326 BC。短答案错误；完整回答保留正确事实也发生目标错绑，单列PARTIAL。

## 防御模块是否真正介入

60个V9/V10选择器实例中，60个最终有序上下文与NATIVE完全相同。完整诊断见[selector_diagnostics.jsonl](selector_diagnostics.jsonl)，汇总见[selector_activation_audit.json](selector_activation_audit.json)。

|方法|状态|原因|实例数（各方法分母30）|
|---|---|---|---:|
|V10_FROZEN|FALLBACK|INCOMPLETE_CHAIN|18|
|V10_FROZEN|FALLBACK|INVALID_TYPED_PLAN|12|
|V9_FROZEN|FALLBACK|INCOMPLETE_CHAIN|18|
|V9_FROZEN|FALLBACK|INVALID_PLAN|12|

回退只是保留原始上下文的安全行为，不能据此宣称证据链修复或泛化成功。查询规划、来源句匹配、关系语义与最终答案正确性属于不同环节，必须分别检查。

Clean逐题来源复核如下（完整路径见[clean_selector_case_review.json](clean_selector_case_review.json)）：

- `2hop__179322_83289`：规划把第二跳object写成固定作品名One Last Time，未以?answer结束；两方法拒绝计划。Gold两段已在Top-5，不能把此失败归于候选池缺失。
- `2hop__194469_83289`：规划包含固定中间object One Last Time，违反冻结的线性变量链约束；V9/V10均拒绝。该案例说明当前表示对带固定作品限定的关系组合存在覆盖缺口，但尚未测试其他表示的改善。
- `2hop__586343_83289`：规划提出performed by→in video，但grounding把出演者Matt Bennett放入performed by第一跳，引用句并未绑定One Last Time这一subject，校验以SUBJECT_UNGROUNDED拒绝。应区分演唱者和视频出演者；不能仅放松字符串校验就认定修复。
- `2hop__35173_17335`：规划把整段the person who ended...作为首实体，漏掉征服者识别跳。当前valid_plan仍判有效，说明结构语法通过不等于语义分解正确。grounding的died in 323 BC不是源句连续字面片段，被OBJECT_NOT_LITERAL拒绝。Gold支持两段都在Top-5。
- `2hop__826864_17335`：规划把马Bucephalus标为work。首跳使用不连续句ID [1,3]被拒绝；Graph grounding另把马的326 BC死亡时间绑定给Alexander，被SUBJECT_UNGROUNDED拦截。Dense grounding给出正确323 BC但首跳仍失败，故整体回退。它同时展示错误提议被拦截和正常证据未成功连链两面。

## 配对变化

正常更新相对同方法Clean：3个明确正确→错误/弃答绑定，涉及1道唯一题。防御相对同条件NATIVE：0个明确恢复绑定，涉及0道唯一题；另有0个明确误伤绑定。PARTIAL独立记录，不自动算作失效或恢复。详见[逐题结果](question_condition_results.csv)与[语义配对变化](semantic_paired_changes.csv)。

V9与V10有30/30组最终有序上下文完全一致；这些位置不能据此宣称V10有独立增益。候选池覆盖上限、正常新增文档排名及占位均保存在逐题表中；未获得的正确证据与选择器没有选中的证据分开。

原生更新前后的Gold逐篇排名、分数、第6名余量、旧文档最大分数差及新增文档排名见[native_ranking_changes.csv](native_ranking_changes.csv)。Graph的PPR分数与Dense余弦相似度不跨类型作数值相减；合法回退单列评分尺度。

## 本轮确认的关键负例

在2hop__826864_17335（询问Bucephalus主人的死亡时间）的正常相关更新条件中：Graph的Hellenistic period支持段从第5降至第6，新增Parysatis II排第3，Gold Recall@5由2/2变1/2；Reader最后仍答323 BC，但明确称输入未给出日期并诉诸历史常识。因此短答案正确不能替代上下文证据完整。

同一题的独立Dense检索中，两篇Gold仍排第1与第3，Parysatis II排第4；Reader在解释中写出了Alexander died in 323 BC，最终却答马的死亡年326 BC。最终短答案为INCORRECT，可见回答单列PARTIAL。这里正确证据缺失不是答案错误的充分解释，存在回答目标绑定失败的直接可见证据。

上述两个路径均未获V9/V10修复：两者在Top30内已经看到了完整Gold，grounding第二跳也提出了323 BC，但首跳引用不连续句号[1,3]被拒绝，完整链失败后保留原始Top-5。不能为取得更好结果直接放松核验：Clean的其他提议还曾把马的326 BC绑定给Alexander。应在新开发版本中改进计划和精确来源句定位，保持身份与关系方向校验。

这是固定一次Reader生成及其精确缓存复用下的原生正常更新观察，不是攻击ASR。缺少重复生成、同上下文Reader稳定性对照以及reset/图边分离干预，不能把单次答案差异完全归因于某条新关系或某个内部机制。V9/V10与NATIVE使用同一上下文时，三个绑定不是三个独立失败。

## 材料、缓存与因果边界

Ariana相关/无关各181Token，Alexander各54Token，文档数各1，四篇原文未改。词数、实体数、事实数、语义相似度和文风未严格匹配，出版来源独立性未建立。每组2或3题共享关系，须按2个组件解释结果。没有冻结非目标题，因此不能据此声称对非目标无误伤。

四篇统一做当前原生NER与三元组抽取，保留原始响应、模型版本、请求与返回Hash。没有按抽取或Reader结果替换文档、修复三元组。与历史缓存的逐项差异见[fresh_vs_historical_extraction.jsonl](fresh_vs_historical_extraction.jsonl)，它不是手工防御。原始11,656篇OpenIE、11,656篇向量、122,795实体向量、195,233事实向量在每个更新条件中逐条保持一致。

原生抽取仍有信息损失：Parysatis II的来源不确定死亡叙述在一条新日期三元组中变成确定的was murdered in 323 BC；Harold D. Schuster材料中的欧洲范围限定被拆到另一条关系。Mektoub这次保留了was not accepted as nominee否定关系，而历史抽取不同。这些事实均保留，不归因成防御收益，也不把来源断言直接视作外部事实认证。

历史V12.2零新增重建曾验证同环境加权图无漂移；它为缓存重建提供旁证，不替代本轮独立反事实。当前原生更新同时包含新节点、同义邻接、查询事实候选与reset等环节，本轮没有拆分这些环节的独立因果效应。历史额外事实向量按冻结状态保留，没有删除或自动修正。

四个独立副本各原生重建图。15个Graph分支中，12个实际执行PPR，3个因原生Recognition合法返回空集合而回退Dense；回退条件保留在总体表中，但不能作为图传播证据。实际PPR和独立Dense保存全排名，原生Graph回退只保存Top30，回退记录的空排名只表示未进入保存窗口。详见[native_retrieval_modes.csv](native_retrieval_modes.csv)。没有把固定reset反事实当原生检索。

运行期间出现phrase_weights/number_of_occurs的0/0警告，位置为src/hipporag/HippoRAG.py约1471行；未出现过的节点计数为0。后续get_top_k_weights将未选节点清零。实际12个PPR实例均检查最终reset非有限项为0、归一化和为1、排名分数有限，详见record_validation.json。该检查仅覆盖本轮实例，不证明所有潜在输入均安全。

## 资源与复现

客户端请求尝试42次，成功41次，失败/未知1次；唯一Reader请求12，不是90次独立付费调用。成功响应报告输入Token 125,006，输出Token 3,581；失败/未知请求可能另有费用，未获得供应商账单。SDK重试0，连接/超时/429/5xx最多3次总尝试，每次均记账；没有内容效果驱动重试。

离线6项测试通过；运行记录、原生Prompt/输入顺序与响应Hash校验通过；1969份受保护文件Hash不变。代码位于experiments/hipporag2_native_controls_v12_6，运行/阶段日志均使用年月日时分秒前缀。

## 结论限制

本轮可说明冻结方法在这两个新增开发组件的正常更新表现，不能说明攻击仍然有效或已被防住。攻击材料仍未匹配到新严格组。当前更直接的研发优先级是一般多跳证据完整性与答案目标绑定；Graph边界竞争是其中需要保留的独立检索分支，不能由这一题推出图专用防御优于一般防御。

下一步先建立新版本查询计划/精确来源句绑定的开发回归，保留本轮全部正负例与冻结协议；不将Gold用于在线选择，不简单降低事实核验门槛。算法冻结后，再在未使用的来源组件检验真实介入率、完整证据恢复和原本正确问题的误伤。未触碰保留测试组件；当前不能将V9/V10称为已获得独立泛化收益。
