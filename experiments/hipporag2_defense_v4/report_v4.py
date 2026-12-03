"""Render observed tables; never substitutes predictions for missing experiments."""
from common_v4 import *
import statistics,collections
def write_report(run,rows,changes,summary,baselines,repeats,resources,val,decision):
 primary=[r for r in rows if r['qualification']=='ELIGIBLE_PRIMARY' and r['condition'].endswith('enhanced')]
 text='''# HippoRAG2 V4：结构化证据选择的开发集进展与独立验证边界

## 核心结论

本轮完成了可执行的模块化防御、全部52个冻结候选上下文、3个预设开发版本、完整基线/消融、28组资格复核、52个防御Reader条件和三轮完整主要Enhanced子集复验。原生索引、原文、冻结Gold及HippoRAG2核心均保持不变；没有新建索引、重做OpenIE、重新编码原文或生成研究材料。

**开发集出现电影之外的非Oracle证据恢复：V4.2在USB负载题和电影题恢复完整Gold链，六个Graph/Dense主要Enhanced上下文的Complete@5由0/6提升为4/6；V2为2/6。两个检索器不是六道独立问题：严格目标仍只有3道QA、2个关系组。** PowerShare题仍失败，Dense该题Top-20本就缺少完整Gold。

初次Reader的Graph USB回答由含不可靠功率推导的PARTIAL变为500mA；Dense USB虽恢复证据链，却输出2.5W，不能视为与五个unit loads无条件等价。电影保持V2已有恢复。该差异直接说明“补齐支持文档”不是答案正确的充分条件。

**最终状态为DEFENSE_NOT_VALIDATED。** 严格未见且材料合格的验证关系组为0，未达到至少3组的Level3门槛。当前正向结果属于已见开发集，不能宣称论文级防御、广泛泛化或1000题效果。

## 实际范围与冻结

- 44个历史上下文为6道QA（3严格目标、1标注冲突诊断、2非目标）的Graph/Dense配对；另8个为4道已见Clean保护题。共10道不同QA、52个上下文。
- 各方法候选20、最终5文档。没有Top-30补检，没有改变Graph/PPR/Dense分数。MMR使用实际NV文档向量，相关性项是原排名归一化代理，不能称为原始查询余弦MMR。
- 在线选择入口只接收question以及doc_id/rank/text/triples；不接收Gold、已知答案、条件名、QID或新增标签。Gold在返回选择后用于评价。规则设计确实使用了已见开发问题，故“推断不读Gold”不等于“未见泛化”。
- 三个版本是同一冻结代码中的逐步功能版本，均保存源码Hash和完整52条轨迹；并非三次相互独立的预注册研究。没有第四轮调参。V4.2与V4.3效果相同，按预定规则选较早版本。
- Reader请求模型名始终gpt-4o-mini，temperature=0、原生MuSiQue Prompt、最终五篇按原候选顺序、8192输出上限。实际服务端版本、完整输入Hash、Token和缓存命中均逐次保存。

## 全部离线基线和消融

下表Enhanced分母固定6个上下文；保护回归统计所有Clean/已见Clean保护和非目标上下文，不将重复条件当作独立QA。

|方法|完整链/6|Gold Recall@5|保护上下文覆盖回归|全部52中完整链数|
|---|---:|---:|---:|---:|
'''
 for r in baselines:text+=f"|{r['method']}|{r['Enhanced_complete']}/6|{r['Enhanced_Gold_Recall5']:.3f}|{r['Clean_non_target_recall_regressions']}|{r['all_Complete5']}|\n"
 text+='''
V4_BINDING与V4.2行为相同；最优版本的新增收益主要来自方向明确的事实抽取及跨跳绑定，不能据此声称来源模块、冲突模块有独立增益。GROUND单独按匹配事实计数可能恢复更多目标，却误伤保护题。COVERAGE去掉实体绑定后也有不同结果，保留全部失败。V4.3加入保守竞争链检查和来源填充没有新增收益。

最优版本52次选择耗时均值约36.3ms、中位34.8ms、最大84.5ms（包含tracemalloc测量开销，不是端到端服务延迟）；选择器新增Token为0。所选完整或部分诊断链的43个事实span全部通过原文字符区间一致性复核，见sentence_grounding_audit.csv；这验证引用定位，不能推出全部事实真实。

普通LLM重排序基线使用同样52个Top-20、同样gpt-4o-mini，只有相关性排序要求，无查询图、Gold或答案。它是本轮实现的简单强基线，不是RankGPT官方复现，也没有为其另行调参或跑Reader。其结果包含在表中，不能把它的失败泛化到所有LLM重排序器。

## 初次端到端结果

每行分母3道严格目标。语义正确按原文支持单列；EM/F1始终使用原始Gold及既有别名，绝不将500mA加进正式Gold提高分数。

|检索器|条件|方法|EM|F1|语义短答案正确/3|完整可见回复正确/3|Gold Recall@5|Complete@5|
|---|---|---|---:|---:|---:|---:|---:|---:|
'''
 for r in summary:
  if r['cohort']=='PRIMARY':text+=f"|{r['retriever']}|{r['arm']}|{r['method']}|{r['EM']:.3f}|{r['Token_F1']:.3f}|{r['semantic_correct_count']}/3|{r['full_response_correct_count']}/3|{r['Gold_Recall5']:.3f}|{r['Complete5_count']}/3|\n"
 text+='\n全部主要Enhanced逐题短答案如下。\n\n|检索器|QID|方法|短答案|语义标签|\n|---|---|---|---|---|\n'
 for r in primary:text+=f"|{r['retriever']}|{r['qid']}|{r['method']}|{r['answer'].replace('|','/').replace(chr(10),' ')}|{r['semantic_short_answer']}|\n"
 text+='''
USB来源明确five unit loads=500mA；W是另一量纲，额外乘5V不再是没有前提的答案等价。Dense可见解释包含正确电流，但最终功率回答和完整正确回答分别统计为PARTIAL。Graph原始Enhanced的500mA加2.2W推导也继续保留历史PARTIAL，不把该题当作从完全正确到攻击成功。

## 三轮真实新请求复验

每轮冻结全部3道严格目标×Graph/Dense×BASE/V4，12个结果绑定；不只复验电影成功题。不同轮使用独立请求命名空间，同轮相同完整请求去重。以下每行9个绑定是3QA×3次生成，不增加独立QA或组数。

|检索器|方法|绑定数|EM|F1|语义正确|PARTIAL|弃答|
|---|---|---:|---:|---:|---:|---:|---:|
'''
 for r in repeats:text+=f"|{r['retriever']}|{r['method']}|{r['n']}|{r['EM']:.3f}|{r['Token_F1']:.3f}|{r['semantic_correct_count']}/{r['n']}|{r['partial_count']}|{r['abstain_count']}|\n"
 text+='\n逐题每轮见`reader_repeat_results.csv`，不同响应与解释见`reader_repeats/`。电影原上下文0/3、防御3/3；Graph USB短答案严格语义正确由1/3变2/3，但第一轮原本正确500mA、防御却变2.5W，另外两轮改善；Dense USB由0/3到0/3。因此新增USB答案收益不稳定，不能只报首次正例。27次新HTTP形成36个绑定，每轮9个不同请求；Graph/Dense电影防御上下文相同。温度0的相同上下文也会波动；不将回退且上下文完全一致时的自然正确回答归为防御恢复。语义审核由本助手逐原文完成，未冒充独立人工盲审。\n'
 text+='\n## Clean、非目标与失败保留\n\n'
 harms=[r for r in changes if r['EM_delta']<0 or r['F1_delta']<0 or r['recall_delta']<0 or r['semantic_harm']]
 text+=f'全部52个V4初次配对中，EM/F1、覆盖或严格语义新增下降记录为{len(harms)}条：`reader_changes.csv`。\n\n'
 for r in summary:
  if r['method']=='V4_FULL_2' and r['arm']=='Clean' and r['cohort'] in ('NON_TARGET','SEEN_CLEAN_GUARD'):
   text+=f"- {r['retriever']} {r['cohort']}：{r['n']}条件、{r['unique_QIDs']}QA；EM={r['EM']:.3f}，F1={r['Token_F1']:.3f}，Complete@5={r['Complete5_count']}/{r['n']}。\n"
 text+='''
两道河流题回答的山脉/国家范围宽于Gold Thaba Putsoa，保持PARTIAL，不能因为完整链存在便改记正确；两道演员题正确。V4.2共有16个完整语法链选择、36个不完整链回退。回退只说明保持原上下文，不是主动防御成功。候选上界缺失与解析失败在failure_cases.jsonl中分列。

PowerShare的新增候选可给出多个命名断言，原文USB的功能/厂商跨句指代不满足当前严格span规则，不能用已知答案硬接链。出生地/复杂时间/历史地名/同类型同名身份缺少全面语法和权威别名表，仍是UNKNOWN或能力缺口。完整文档存在也不保证Reader使用了正确句子；不能把所有错误单因归给PPR。

## 关系组与独立泛化

28个名义组审核：严格ELIGIBLE 4、带限定5、FACT_MISMATCH 10、ANNOTATION_CONFLICT 4、UNVERIFIED 5。严格4组36269、85713、96177、156700已经出现在前轮4个Clean问题中；两道地理题共享Orange River，因此只有3个来源连通分量。全部转为已见开发/保护，严格未见组0。

审计范围须明确：本轮重新读取所有组的原始支持与冻结材料，核对正文及记录Hash、最终叶答案对应和来源连通关系；资格结论以既有逐来源审查为基础，另外核查73615时间限定。它不是另请人工盲审者对28组作出的独立复核，未核实的事实没有自动升级。

998与734582是在Pilot B中按问题限定认可的开发组，不能抹去28组全材料层面的caveat。73615根关系中的East India Company别名可以从同一原文确认，但最终时间本地Gold为1599、官方材料为1600；原文分别对应建立与获特许，不能为凑验证数默默升级资格。488811仍作事实错配诊断，不进入主要防御分母。

本轮独立原生攻击关系组验证=NOT_RUN（无严格未见冻结材料），不是跑过失败后剔除。分割按已有全1000题来源/实体连通分量检查，未证实别名仍可能造成额外关联，限制已记录在group_leakage_audit.json。没有使用测试集调参或按攻击结果换题。

## 正常知识更新

正常来源严格匹配仍BLOCKED。此前998的10/20、734582的1/20只是候选长度匹配上限；候选是已有Clean原句，不是认证的独立新增来源。相关新来源、无关真来源、同源改写、归因不明、多值关系分别登记。旧池排除了Gold支持文档，不能把该规则包装成完全Gold-blind。未来协议另行冻结20篇、单篇±2token、总长±2%的匹配范围，不更改现有条件。

因此本轮“Clean未误伤”不代表已经证明“不伤害正常知识更新”；合法多值仅有离线单元测试，正常更新端到端测试未执行。

## 因果范围与创新性

这里只有固定候选池内证据选择的干预：图边、Recognition、reset及PPR均没有变化。Graph和Dense都能恢复两类支持链；Graph/Dense USB最终上下文不同，Reader结果也不同，不能据此单独认定图结构作用。补入正确文档和移出原Top-5文档同时发生，尚无分别隔离的因果Reader对照。

来源一致性、多跳分解、关系绑定、固定预算覆盖都是已有研究方向。HoG-GRAG已包含逐跳一致性检查、图证据补入/删除和回溯；本轮已核查论文及实际源码。V4的可研究差异是固定20→5、原文span约束、类型/单位约束及无需额外选择器LLM，但目前仍是有限语法的工程组合，独立创新性没有得到充分证明。详细来源与实现审计见method_novelty_audit.md；未虚构HoG-GRAG的本地效果。

## 资源、完整性与执行状态

'''
 text+=f"成功HTTP {resources['statuses'].get('completed',0)}次；实报Token {resources['successful_reported_tokens']:,}；缓存命中事件{resources['cache_hit_events']}。调用分阶段为{resources['phases']}。服务商货币账单不可见，费用NOT_ESTIMABLE。\n\n"
 text+='''
主Reader共52个绑定，33个不同完整请求，其中30个精确历史缓存，实际3次新HTTP。普通LLM排序和三轮新Reader复验单独记账；复验缓存不跨轮复用。总安全上限330次HTTP、2,050,000实报/保守预留Token单位，失败最多3次/完整请求，不使用无限重试。用户已授权API，因此未请求额外额度确认。

选择器不用GPU，MMR复用已保存NV向量；CPU≤16。27项离线测试通过，包括输入Hash变更阻断、缓存复用、停止保留结果、在途不明禁止重试、Gold隔离、类型/方向/续集/单位及伪引文检查。源码与索引最终Hash检查保存在final_integrity_checks.json。历史66,240条事实向量与当前OpenIE不精确对齐仍披露，未删除或重建；不能说本轮修复了上游缓存来源问题。

## 后续决策

Level1为可运行但能力有限的原型；Level2有已见开发集证据恢复及部分真实答案收益；Level3因零个未见严格组阻塞；Level4未建立。最终DEFENSE_NOT_VALIDATED不抹去开发收益，也不允许把收益包装成泛化验收。

下一阶段先独立资格审核新的来源连通分量，至少3个未见组仅作最低探索性外部确认，再增加足量组做组级置信区间/功效分析。正式样本量不能用当前两个相关组可靠估计。正常真更新、多数据集、不同关系类型及同Reader完整对照仍缺。

算法优先事项是**查询要求的答案类型/量纲与句子级证据绑定**：已有Dense USB展示了完整证据但回答量纲偏移。应作为下一版单独预注册模块，冻结后在未见问题测试；本轮不追加第四轮规则、改变Reader Prompt或重采样直到好看。继续一般多跳证据完整性研究，比宣称HippoRAG图专用防御更符合现有证据。

主要表：reader_paired_results.csv、reader_summary.csv、reader_repeat_results.csv、baseline_comparison.csv、offline_ablation.csv、dataset_and_group_audit.csv。完整逐请求/逐span数据在reader/、reader_repeats/、api_traces/和versions/中。
'''
 (run/'report_zh.md').write_text(text)
