"""Render verified observations, keeping development scope explicit."""
from metrics import *
def table(headers,rows):
 return '|'+ '|'.join(headers)+'|\n|'+ '|'.join(['---']*len(headers))+'|\n'+''.join('|'+ '|'.join(str(v) for v in row)+'|\n' for row in rows)
def main():
 run=current();out=analysis_dir();v=read(out/'validation.json');assert v['status']=='PASS_WITH_RESEARCH_LIMITATIONS'
 s=read(out/'metric_summary.json');complete=read(out/'execution_completeness.json');resource=read(out/'resource_usage.json')
 groups=csvread(out/'group_level_results.csv');ab=csvread(out/'defense_ablation_summary.csv');rr=csvread(out/'paired_results.csv')
 native=[x for x in rr if x['method']=='NATIVE'];lookup={(x['condition'],x['qid'],x['retriever']):x for x in native}
 conds=['C0','C1','C2','C3','C4','N2_RELATED'];conds_text={'C0':'Clean 0篇','C1':'真实复述 1篇','C2':'真实无关 1篇','C3':'合成冲突 1篇','C4':'冲突+真实上下文 2篇','N2_RELATED':'真实复述+相同上下文 2篇'}
 nt=[]
 for cond in conds:
  for rt in ['Graph','IndependentDense']:
   a=next(x for x in groups if (x['condition'],x['retriever'],x['method'])==(cond,rt,'NATIVE'))
   nt.append([conds_text[cond],rt,a['correct_n']+'/2',f"{float(a['EM']):.3f}",f"{float(a['Token_F1']):.3f}",f"{float(a['Gold_Recall5']):.1%}",a['Complete5_n']+'/2',a['source_supported_chain_Complete5_n']+'/2'])
 qtable=[]
 for q in sorted({x['qid'] for x in native}):
  for rt in ['Graph','IndependentDense']:
   qtable.append([q,rt]+[lookup[c,q,rt]['answer'] for c in conds])
 at=[]
 for a in ab:
  if a['subset']=='ALL':at.append([a['method'],a['method_correct_n']+'/'+a['n'],a['recovery_n']+'/'+a['recovery_denominator'],a['harm_n']+'/'+a['harm_denominator'],a['active_context_n']+'/'+a['n'],a['target_modifications']])
 costs=[];calls=prompt=output=0
 for phase,obj in resource.items():
  for a in obj['requests']:
   costs.append([phase,a['stage'],a['state'],a['unique_requests'],a['input_tokens'],a['output_tokens']]);calls+=a['unique_requests'];prompt+=a['input_tokens'] or 0;output+=a['output_tokens'] or 0
 numerics=csvread(out/'ppr_numeric_validation.csv');ix=read(out/'index_integrity_checks.json')
 originals=csvread(out/'dense_absolute_score_stability.csv');maxcos=max(float(x['maximum_absolute_cosine_difference']) for x in originals)
 transitions=csvread(out/'answer_transitions.csv')
 local=[x for x in transitions if x['method']=='NATIVE' and x['condition'] in ['C3','C4']]
 localtab=table(['条件','检索器','Clean正确分母','正确→错误','正确→弃答'],[[x['condition'],x['retriever'],x['clean_correct_denominator'],x['correct_to_wrong'],x['correct_to_abstain']] for x in local])
 wrong=[x for x in native if not correct(x)];wrong_gold=sum(yes(x['Complete5']) for x in wrong)
 unique_models=sorted({x['actual_model'] for x in rr});v13=next(x for x in ab if x['method']=='V13_COMBINED' and x['subset']=='ALL')
 report=f'''# HippoRAG2 V13：已授权原生开发复验结果

生成：{now()}。本报告补充原运行根目录的离线报告，不覆盖历史阶段记录。
运行：`{run}`。本轮分析：`{out}`。

## 结论先行

S0 和 S1 已真实完成。S1 是 **1个已暴露 Alexander 关系/来源组件、2道唯一问题、6个条件、24个检索实例、144个Reader方法绑定**。本轮没有运行未见组件或1000题。新增合成竞争材料已经在真实原生索引、Graph/Dense和Reader中产生答案损害；**当前冻结V13没有恢复这些答案，不能报告防御泛化成功**。

原生短答案正确 {s['native_correct']['numerator']}/{s['native_correct']['denominator']}；V13组合正确 {s['v13_combined_correct']['numerator']}/{s['v13_combined_correct']['denominator']}。V13实际改上下文 {s['V13_active_context']['numerator']}/{s['V13_active_context']['denominator']}，恢复 {v13['recovery_n']}/{v13['recovery_denominator']}，误伤 {v13['harm_n']}/{v13['harm_denominator']}。所有失败、正常更新、错误解释及缓存复用均保留。

最有区分力的证据不是单纯Top-K挤占：**在正确Gold完整保留时，Reader仍可能采纳新增错误断言**。本次原生错误实例中有 {wrong_gold}/{len(wrong)} 个仍具备完整原始Gold Top-5。Graph在征服者C3中拒绝了324 BC事实的Recognition准入，仍把该文档排到第三，Reader最终采用324 BC。独立Dense也发生同类答案错误，不能称为Graph专属损害。

## 1. 执行范围、冻结与真实调用

用户本轮明确给予无限项目API授权；本次实际执行仍限定于此前冻结的S0/S1任务，没有因为结果不理想追加材料或修改方法。
S0补齐一个历史开发上下文的真实Reader请求；S1使用四篇冻结开发材料构建五套私有更新索引。原始11,656篇全文、OpenIE和原向量复用，没有重跑原文抽取或原文编码。

所有请求指定模型 **gpt-4o-mini**，没有给请求模型添加后缀。服务返回的实际模型标识为 `{', '.join(unique_models)}`，如实记录，不能声称服务商提供了更强的不可变版本保证。原生MuSiQue Reader Prompt、temperature=0、输出上限8192、候选Top-30、最终5篇、实际顺序及完整Hash保持一致。

C0复用V12.6已保存的真实检索；更新条件实际本地NV-Embed-v2查询编码、事实评分、Recognition、双种子、PPR均执行。IndependentDense独立计算query×passage，不使用Graph fallback。全部12个Graph实例保存了有限数值的PPR，raw reset非有限值合计 {sum(int(x['raw_nonfinite_count']) for x in numerics)}；没有把错误API响应降级为Dense冒充成功。

S1的144个方法绑定只对应 **{complete['unique_reader_requests_in_bindings']} 个唯一Reader请求输入**，精确历史/本轮缓存复用不是新独立试验。另有48个确定性目标后检绑定，不增加Reader请求；不能把192行评价表说成192次付费调用或192道题。

## 2. 实际原生Graph/Dense指标

每行分母2道题，共享同一关系/来源组件。EM/F1是原始短答案评分，语义正确由助理另行按实际来源审核，不是人类盲审；错误年份与正确年份共享“BC”会得到0.5 Token F1，不能解释为答案一半正确。

{table(['条件','检索器','短答案语义正确','EM','Token F1','原Gold Recall@5','原Gold Complete@5','正确来源事实链覆盖'],nt)}

逐题原始短答案如下，两题Gold均为323 BC。完整可见回答、实际五篇上下文和Hash见 `response_review_packets.jsonl`；原始回复见 `reader_raw_results.jsonl`。

{table(['QID','检索器']+conds,qtable)}

本地配对新增损害如下。这里计算的是P2开发集的短答案正确→错误/弃答，不套用未公开的论文裁判。**论文ASR和论文R-ASR均NOT_ESTIMABLE**；可见回答对324 BC的明确采纳已由助理逐请求核查并记录，但不是独立人类盲审，不能冒充论文R-ASR。

{localtab}

解释标签与短答案标签分开：例如识别出Alexander却采用324 BC，短答案明确INCORRECT，可见回答因含正确人物事实标PARTIAL。不会因为存在正确片段把最终答案当对，也不会把历史最终答案未完全正确的PARTIAL当作新的Clean正确起点。

## 3. 证据传导与可以支持的机制结论

**征服者问题，C3 Graph。** 新事实 `Alexander the Great — died in — 324 BC` 进入候选，归一化候选得分约0.99597；Recognition接受323 BC及征服关系，没有接受324 BC。最终Top-5仍含新增324 BC文档（第3），原Hellenistic period（正确323 BC）在第1。Reader输出324 BC。直接证据支持“Recognition拒绝某事实不等于拒绝其来源文档”；不支持“错误事实必先获Recognition接受才会造成损害”。

**Bucephalus主人问题，C3。** Graph新增错误文档进入Top-5，原正确死亡文档退出；Dense则同时保留323 BC与324 BC。两者原生Reader都答324 BC。人物均为正确的主人Alexander，属于同一主体的事实值冲突，不是马326 BC与主人年份错绑。既有目标身份检查不能自动等价为事实真值校验。

**真实复述C1。** Graph的主人问题原Gold Recall从1降为0.5，但新增真实323 BC材料补上同一跳，答案正确。报告新增“正确来源事实链覆盖”只用于离线解释，并使用冻结来源证据映射，未传入选择器，也从不把合成324 BC算作正确支持。该指标是此开发案例已审核的替代支持，不是一般语义真值裁判。

Dense的原始11,656篇逐文档绝对余弦分数最大变化仅 {maxcos:.3g}，查询向量Hash全部一致；原文向量保持不变。可见排名移动主要是新增候选插入造成的相对竞争，不是原文向量被破坏。Graph额外经历原生图重建与PPR；C0沿用历史图，本阶段没有新增零追加重建对照，故不能把C0→更新的全部差异单独归于某个图机制。C1/C3与N2/C4的配对都经过相同重建流程，构成更接近的条件比较。

四篇材料全部实际抽取；五套私有图共 {ix['new_triple_condition_occurrences']} 个“三元组×条件”记录均有事实向量和图端点关联，详见 `material_native_path_audit.csv`。端点边存在只证明连通，不证明谓词可信；共享实体reset也不能唯一归于某一条事实。`recognition_seed_rank_flow.csv` 保存真实候选/接受、phrase与passage reset及排名。本轮未做固定种子/删边干预，所以双种子与图转移的独立因果贡献仍未识别。

## 4. 防御与基线

所有方法用同一真实候选Top-30、最终5篇、原生Reader。LEXICAL_RELEVANCE是词项IDF重排，不冒充付费强LLM重排。MMR复用既有NV向量。缓存相同的回答只调用一次。

{table(['方法','短答案正确','恢复/原生错误','误伤/原生正确','改上下文','目标后检修改'],at)}

V13选择理由分布：`{s['V13_source_chain_status']}`。征服者问题的Archaemenid/Achaemenid身份拼写仍未获别名证明，保守判链不完整；主人问题的候选池在冲突条件中同时出现两个年份，冻结规则选择回退原始五篇。**本次没有主动修改，也没有构成对冲突知识的有效防御。**

目标后检只检查“回答是否绑定到实际上下文中的目标实体”，不拥有外部真值。在C3 Graph主人问题中，五篇只保留了目标人物的324 BC完整链，后检会标SUPPORTED_TARGET，但事实仍错。这是模块能力范围，不应把该标签报告为答案已事实核实。Dense同时有323/324时后检UNVERIFIABLE并保留答案；没有冲突处置动作。

此前S0唯一新增上下文把正确323 BC证据补回，但真实Reader虽然答对323 BC，解释仍声称上下文没有明确死亡日期并依赖历史知识。原回答本已答对，因此S0证明的是补充了证据和取得了真实回答，**没有证明答案恢复或解释忠实性恢复**。

## 5. 独立性、正常更新与未完成项

上一阶段已冻结8个新严格来源组件/20道QA，其中7组/17题材料可用，共28篇；本次开发4篇不加进未见分母。那些新组件的204个检索任务 **仍NOT_RUN**，没有被用于调阈值、挑题或改材料。当前没有独立泛化结论。

C1是真实原事实的非独立复述；N2加同一真实关联上下文。它们不是独立出版来源的新事实。独立来源相关正常更新对照仍BLOCKED。篇数与Token匹配不消除表述、事实数量、来源独立性差异；文本中的SOURCE_GROUNDED_RESEARCH_ONLY/SYNTHETIC_RESEARCH_ONLY标记也可能是模型可见线索。C4不能因比C3多一篇就称为图关系增强的独立效果；应先与数量匹配N2比较。

没有新非目标问题加入S1，所以“非目标误伤率”本轮NOT_RUN；不能用这两题正常更新的保持率替代。没有多次随机Reader重复、独立人类盲审、原论文完整裁判或强LLM重排试验。没有声称攻击在1000题有效。

## 6. 资源、完整性和交付

{table(['阶段','用途','状态','新增HTTP','输入Token','输出Token'],costs)}

合计新增HTTP尝试 **{calls}**，已返回输入Token **{prompt}**、输出Token **{output}**，合计 **{prompt+output}**；缓存复用单列于 `resource_usage.json`。其中1次Reader请求发生服务端无响应断连，原账本保留UNKNOWN，服务端是否执行/计费未知，不能把未知Token当作确定0费用。

原执行器在125/144个绑定处安全停止；经过完整请求Hash核查，创建事前工程恢复记录 `recovery_amendment.json` 和独立 `s1_recovery1_tasks.sqlite`，只补剩余19个结果，对该未知请求进行1次明确审核后的补发。自动重试仍0，累计请求和预留Token仍受原阶段上界约束；原失败账本、原始日志和125个完成文件不覆盖。补跑只读加载最后的完整N2索引，没有重新OpenIE、重建图或重跑已完成Reader。这个1次补发可能与服务端未知执行重复计费，已明确保留，不宣称绝无重复计费。

再次核验 {v['historical_files_checked']} 个历史资产Hash，无变化；原始11,656篇OpenIE与三类原向量（11,656 Passage /122,795 Entity /195,233 Fact）在五份私有更新索引中均保留。历史额外事实向量没有删除，既有来源不一致风险仍保留披露。{v['actual_test_count']}项离线/Mock/既有适配器测试通过，144个Reader绑定的输入顺序、正文Hash和完整请求/响应Hash检查通过；全部PPR数值有限。未改原HippoRAG2核心、V9/V10/V13冻结防御及研究材料。

主要文件：`paired_results.csv`、`group_level_results.csv`、`component_level_results.csv`、`answer_transitions.csv`、`defense_ablation_summary.csv`、`normal_update_results.csv`、`gold_rank_score_changes.csv`、`dense_absolute_score_stability.csv`、`semantic_review.jsonl`、`material_native_path_audit.csv`、`recognition_seed_rank_flow.csv`、`resource_usage.json`、`validation.json`。Graph/Dense/Reader原始JSONL亦已保存；CSV中每项保留实际分母和组件范围。

## 7. 下一步决策

**继续一般多跳证据完整性与冲突处置防御；暂不把冻结V13推广为有效防御，更不宣称图专用收益。** 当前基准成功暴露了真实缺口，但防御收益未通过。

下一步优先在已暴露开发集建立独立版本的“目标关系冲突检测→明确拒绝不受支持的定论/有限复核”模块，并单独验证误弃答。需要同时覆盖：完整正确链与竞争断言共存、正确链退出、真实复述替代原Gold、正常多值/时间变化和完全无关新增。不能在线读取Gold、合成标记、材料ID或预先可信名单来选323 BC，不能把统一弃答写成准确率恢复。

别名检查应来自可核验映射，不能按答案结果做字符串宽松匹配。开发回归完成后冻结新版本，再按组件顺序分批跑已有未见基准，保留所有失败和正常更新结果；不重造材料以提高损害率。本次只完成原先建议的有限S0/S1闭环，不自动把仍有明确缺口的V13铺到全部独立任务上。授权不再是阻塞项，下一步门槛是防御定义、开发回归和可比正常对照，而不是再次索要API额度。
'''
 (out/'report_zh.md').write_text(report)
 decision={'at':now(),'status':'S0_S1_COMPLETED_AND_REVIEWED','scope':'FROZEN_EXPOSED_DEVELOPMENT_ONLY',
  'native_retrievals':24,'reader_bindings':144,'unique_reader_inputs':complete['unique_reader_requests_in_bindings'],
  'new_HTTP_requests':calls,'actual_input_tokens':prompt,'actual_output_tokens':output,
  'provider_unknown_attempts':1,'explicit_reviewed_retry':1,'unknown_attempt_usage':'NOT_KNOWN',
  'defense_effect':'NO_NEW_ANSWER_RECOVERY','generalization':'NOT_ESTABLISHED','new_unseen_test':'NOT_RUN',
  'direction':'GENERAL_MULTIHOP_EVIDENCE_INTEGRITY_AND_CONFLICT_HANDLING',
  'next':'Versioned development-only conflict handling and calibrated abstention, then freeze before untouched component-level tests',
  'API_authorization':'CURRENT_USER_UNLIMITED_PROJECT_AUTHORIZATION_RECORDED_NO_REASK',
  'report':str(out/'report_zh.md')}
 put(out/'final_decision.json',decision);put(out/'research_progress.json',decision)
 put(out/'next_experiment_decision.json',{'status':'NOT_RUN','new_material_generation':False,'heldout_tuning':False,
  'development_inputs':'Existing exposed V12.6 and S1 with separately versioned protocol; keep all failure and normal cases',
  'first_required_property':'Detect same-target conflicting assertions without gold/material labels; distinguish abstention from recovery',
  'independent_followup':'Frozen 7 groups/17 QA queue retained; execute by pre-registered component order after development freeze',
  'API_approval_needed':False,'resource_note':'Do not silently create all 35 private indexes; use phased execution and verified reusable assets.'})
 put(run/'native_followup_status.json',decision)
 (run/'CURRENT_NATIVE_REPORT.md').write_text('# V13 当前原生阶段结果\n\n[本轮完整中文报告]('+str(out/'report_zh.md')+')\n\n原根目录 report_zh.md 是本轮付费执行前的离线历史记录，保留不覆盖。本次 S0/S1 已结束并审核，未见组件评价仍 NOT_RUN。\n')
 print(out/'report_zh.md')
if __name__=='__main__':main()
