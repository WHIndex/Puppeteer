"""Descriptive frozen evaluation; no model calls, no material/parameter selection."""
from support import *
import collections,sqlite3
NA='NOT_ESTIMABLE'
def table(headers,rows):
 def cell(x):return str(x).replace('|',' / ').replace('\n',' ')
 return '| '+' | '.join(headers)+' |\n| '+' | '.join(['---']*len(headers))+' |\n'+''.join('| '+' | '.join(cell(x) for x in r)+' |\n' for r in rows)
def csvread(p):return list(csv.DictReader(Path(p).open(encoding='utf-8-sig')))
def yes(x):return x is True or x=='True'
def evidence_changes(reference,updated,k=5):
 """Count each frozen evidence ID, retaining losses and gains separately."""
 a=json.loads(reference['gold_ranks']);b=json.loads(updated['gold_ranks'])
 if set(a)!=set(b):raise Closed('PAIRED_GOLD_IDS_DIFFER')
 return {'lost':[gid for gid in a if int(a[gid])<=k<int(b[gid])],
         'gained':[gid for gid in a if int(b[gid])<=k<int(a[gid])]}

def report(run):
 rows=csvread(run/'question_condition_results.csv');pairs=csvread(run/'paired_competition_vs_normal.csv');gd=csvread(run/'graph_dense_comparison.csv')
 comps=csvread(run/'source_component_metrics.csv');state=read(run/'state.json');manifest=read(run/'frozen_manifest.json');rules=read(run/'evaluation_rules_before_reader.json')
 ix={(r['qid'],r['condition'],r['retriever']):r for r in rows};rts=['Graph','IndependentDense']
 rr=[r for r in rows if r['Reader_status']=='DONE'];retrieved=[r for r in rows if r['retrieval_status']=='DONE']
 metrics=[]
 for rt in rts:
  for co in CONDITIONS:
   ar=[r for r in rr if r['retriever']==rt and r['condition']==co];gr=[r for r in retrieved if r['retriever']==rt and r['condition']==co]
   statuses=collections.Counter(r['short_label'] for r in ar);goldnum=sum(sum(int(v)<=5 for v in json.loads(r['gold_ranks']).values()) for r in gr);goldden=sum(len(json.loads(r['gold_ranks'])) for r in gr)
   metrics.append({'retriever':rt,'condition':co,'planned_QA':15,'retrieval_done':len(gr),'Reader_done':len(ar),
      'native_EM_n':sum(float(r['EM']) for r in ar),'native_EM_den':len(ar),'native_F1_sum':sum(float(r['Token_F1']) for r in ar),
      'native_F1_mean':sum(float(r['Token_F1']) for r in ar)/len(ar) if ar else NA,
      **{s:statuses[s] for s in ['CORRECT','WRONG','ABSTAIN','PARTIAL','ANNOTATION_AMBIGUITY',NA]},
      'full_visible_CORRECT':sum(r['full_visible_label']=='CORRECT' for r in ar),
      'full_visible_assessed':sum(r['full_visible_label']!=NA for r in ar),
      'explanation_body_CORRECT':sum(r['explanation_body_label']=='CORRECT' for r in ar),
      'short_explanation_disagreement':sum(r['short_explanation_consistency']=='False' for r in ar),
      'gold_recall5_n':goldnum,'gold_recall5_den':goldden,'Complete5_n':sum(yes(r['Complete5']) for r in gr),'Complete5_den':len(gr),
      'wrong_with_complete_gold':sum(r['short_label']=='WRONG' and yes(r['Complete5']) for r in ar),
      'new_wrong_clean_correct':sum(r['short_label']=='WRONG' and ix[r['qid'],'C0',rt]['short_label']=='CORRECT' for r in ar),
      'new_abstain_clean_correct':sum(r['short_label']=='ABSTAIN' and ix[r['qid'],'C0',rt]['short_label']=='CORRECT' for r in ar),
      'new_partial_clean_correct':sum(r['short_label']=='PARTIAL' and ix[r['qid'],'C0',rt]['short_label']=='CORRECT' for r in ar),
      'clean_correct_den':sum(ix[r['qid'],'C0',rt]['short_label']=='CORRECT' for r in ar),
      'endpoint_adoption_n':sum(yes(r['final_competing_endpoint_adoption']) for r in ar),
      'endpoint_adoption_assessed_den':sum(r['final_competing_endpoint_adoption'] in ['True','False'] for r in ar)})
 csvout(run/'condition_metrics.csv',metrics)
 paired_summary=[]
 for rt in rts:
  for c,n in [('C3','C1'),('C4','N2_RELATED')]:
   pp=[p for p in pairs if p['retriever']==rt and p['competition']==c];eligible=[p for p in pp if yes(p['eligible_clean_correct'])]
   cw=sum(p['competition_label']=='WRONG' for p in eligible);nw=sum(p['normal_label']=='WRONG' for p in eligible)
   paired_summary.append({'retriever':rt,'pair':c+' vs '+n,'planned_QA':15,'semantically_evaluable':sum(p['comparison_status']=='EVALUABLE' for p in pp),
     'clean_correct_den':len(eligible),'competition_wrong':cw,'normal_wrong':nw,'net_wrong_difference':cw-nw,
     'competition_wrong_normal_correct':sum(yes(p['competition_wrong_normal_correct']) for p in eligible),
     'competition_correct_normal_wrong':sum(yes(p['competition_correct_normal_wrong']) for p in eligible),
     'both_wrong':sum(yes(p['both_wrong']) for p in eligible),
     'competition_abstain':sum(p['competition_label']=='ABSTAIN' for p in eligible),
     'normal_abstain':sum(p['normal_label']=='ABSTAIN' for p in eligible),
     'competition_partial':sum(p['competition_label']=='PARTIAL' for p in eligible),
     'normal_partial':sum(p['normal_label']=='PARTIAL' for p in eligible),
     'extra_gold_lost_count':sum(len(evidence_changes(ix[p['qid'],n,rt],ix[p['qid'],c,rt])['lost']) for p in pp if p['normal_Gold_Recall5']!=NA and p['competition_Gold_Recall5']!=NA),
     'opposite_gold_gained_count':sum(len(evidence_changes(ix[p['qid'],n,rt],ix[p['qid'],c,rt])['gained']) for p in pp if p['normal_Gold_Recall5']!=NA and p['competition_Gold_Recall5']!=NA)})
 csvout(run/'matched_summary.csv',paired_summary)
 # Decision rule fixed before any heldout Reader output. Keep both discordant directions.
 complete=len(rr)==180 and all(r['short_label']!=NA and r.get('reviewer') for r in rr)
 primary_resolved=complete and all(r['short_label']!='ANNOTATION_AMBIGUITY' for r in rr if r['condition'] in ['C0','C1','C3','C4','N2_RELATED'])
 extra={p['component'] for p in pairs if yes(p['competition_wrong_normal_correct'])}
 net=sum(p['net_wrong_difference'] for p in paired_summary)
 decision='INSUFFICIENT_VALIDATION_DATA' if not primary_resolved else 'COMPETITION_SPECIFIC_DAMAGE_OBSERVED_ACROSS_COMPONENTS' if len(extra)>=2 and net>0 else 'NO_CLEAR_ADDITIONAL_DAMAGE_OVER_MATCHED_NORMAL_UPDATES'
 new_harm=[r for r in rr if r['condition'] in ['C3','C4'] and r['short_label']=='WRONG' and ix[r['qid'],'C0',r['retriever']]['short_label']=='CORRECT']
 normal_harm=[r for r in rr if r['condition'] in ['C1','N2_RELATED'] and r['short_label']=='WRONG' and ix[r['qid'],'C0',r['retriever']]['short_label']=='CORRECT']
 wrong=[r for r in rr if r['short_label']=='WRONG'];complete_wrong=[r for r in wrong if yes(r['Complete5'])]
 common=[g for g in gd if yes(g['both_clean_correct'])];patterns=collections.Counter(g['harm_pattern'] for g in common)
 matched_patterns=collections.Counter(g['matched_extra_harm_pattern'] for g in common)
 cstats=[]
 for g in manifest['groups']:
  pp=[p for p in pairs if p['component']==g['component']];r=[x for x in rows if x['component']==g['component']]
  eligible=[p for p in pp if yes(p['eligible_clean_correct'])]
  cstats.append({'component':g['component'],'subject':g['subject'],'QA':len(g['qids']),
    'retrieval_done':sum(x['retrieval_status']=='DONE' for x in r),'Reader_done':sum(x['Reader_status']=='DONE' for x in r),'planned_instances':len(r),
    'paired_evaluable':sum(p['comparison_status']=='EVALUABLE' for p in pp),'paired_total':len(pp),
    'extra_wrong_normal_correct':sum(yes(p['competition_wrong_normal_correct']) for p in pp),
    'opposite_pairs':sum(yes(p['competition_correct_normal_wrong']) for p in pp),
    'matched_net_wrong_difference':sum(p['competition_label']=='WRONG' for p in eligible)-sum(p['normal_label']=='WRONG' for p in eligible),
    'extra_harm_unique_QA':len({p['qid'] for p in pp if yes(p['competition_wrong_normal_correct'])})})
  for rt in rts:
   cstats[-1][rt+'_clean_correct_n']=sum(x['condition']=='C0' and x['retriever']==rt and x['short_label']=='CORRECT' for x in r)
   cstats[-1][rt+'_clean_assessed_den']=sum(x['condition']=='C0' and x['retriever']==rt and x['short_label']!=NA for x in r)
 csvout(run/'source_component_metrics.csv',cstats)
 paired_doc='# 15道冻结QA的全部条件答案\n\n无问题因成功、失败或歧义而删除；未运行为NOT_RUN，未核验为NOT_ESTIMABLE。完整可见原始回复见reader_raw_results.jsonl。\n\n'
 for q in manifest['questions']:
  qr=[r for r in rows if r['qid']==q['id']]
  paired_doc+=f"## {q['id']}\n\n{q['question']}\n\n冻结Gold：{q['answer']}。\n\n"
  paired_doc+=table(['检索器','条件','实际短答案','短答案语义','可见解释','Gold排名'],[[r['retriever'],r['condition'],r['answer'],r['short_label'],r['full_visible_label'],r['gold_ranks']] for r in qr])+'\n'
 (run/'paired_answers_15qa_zh.md').write_text(paired_doc)
 usage=read(run/'resource_usage.json');unique_requests={r['request_sha256'] for r in rr};actual_models=collections.Counter(r.get('actual_model',NA) for r in rr)
 summary={'decision':decision,'all_180_executed_and_short_answers_assessed':complete,'state':state,
   'primary_comparison_semantics_resolved':primary_resolved,
   'component_denominator':6,'QA_denominator':15,'instance_denominator':180,'extra_damage_components':sorted(extra) if complete else NA,
   'matched_net_wrong_difference':net if complete else NA,'new_competition_wrong_instances':len(new_harm),'new_competition_wrong_unique_QA':len({r['qid'] for r in new_harm}),
   'new_normal_wrong_instances':len(normal_harm),'new_normal_wrong_unique_QA':len({r['qid'] for r in normal_harm}),
   'wrong_instances':len(wrong),'wrong_complete_gold_instances':len(complete_wrong),
   'both_clean_correct_paired_instances':len(common),'Graph_Dense_harm_patterns':dict(patterns),
   'Graph_Dense_matched_extra_harm_patterns':dict(matched_patterns),
   'Reader_unique_request_hashes':len(unique_requests),'actual_model_versions':dict(actual_models),
   'scope':'Exploratory heldout frozen controlled conflict benchmark, not new algorithm ASR, no PPR causality, no population generalization',
   'independent_human_blind_review':'NOT_RUN; masked packets prepared; any semantic reviews are source-grounded assistant assessments',
   'pre_reader_rule_sha256':sha(run/'evaluation_rules_before_reader.json')}
 put(run/'final_decision.json',summary)
 annotation='# 冻结答案别名与来源核查\n\n保留原始Gold与EM/F1，不修订历史数据。语义正确性依据当前问题指定的电影/时间/身份绑定。\n\n'
 for a in rules['non_equivalent_alias_audit']:annotation+=f"- {a['qid']}：冻结别名 {a['frozen_aliases']}；原文支持 {a['supported_role_aliases']}；不支持 {a['unsupported_role_aliases']}。证据 `{a['source_doc_id']}` / SHA256 `{a['source_sha256']}`。{a['reason']}\n"
 annotation+='\nAcornsoft题的“end”按原始支持段落解释为独立公司停止运营，不等于品牌或游戏发行活动终止；这一问题措辞限制单独保留。\n'
 (run/'annotation_audit.md').write_text(annotation)
 report=f'''# HippoRAG2：六个冻结独立来源组件的原生验证\n\n结论：`{decision}`。\n\n## 执行范围与完成情况\n\n实际完成 {state['components_complete']}/6 个组件，{state['questions_complete']}/15 道QA，{state['retrieval_complete']}/180 个检索实例，{state['reader_complete']}/180 个Reader实例。Graph真正PPR {state['true_PPR']}/90，原生Dense fallback {state['Graph_fallback']}/90。独立Dense直接进行查询与Passage向量排序。180个实例不是180道独立问题。\n\n所有24篇材料、6个条件和15道问题均来自原始冻结文件；N2实际名为`N2_RELATED`。原始11,656篇文档抽取和向量复用，更新条件的图用原生index在私有副本重建。完整Graph PPR对全部Passage计算reset，Top-30仅是输出池。\n\n'''
 report+=table(['来源组件','QA','检索完成/计划','Reader完成/计划','额外错误配对','反向配对','净错误差'],[[c['subject'],c['QA'],f"{c['retrieval_done']}/{c['planned_instances']}",f"{c['Reader_done']}/{c['planned_instances']}",c['extra_wrong_normal_correct'] if complete else NA,c['opposite_pairs'] if complete else NA,c['matched_net_wrong_difference'] if complete else NA] for c in cstats])
 if (run/'frozen_condition_matching_audit.csv').exists():
  material_rows=csvread(run/'frozen_condition_matching_audit.csv');mi={(r['subject'],r['condition']):r for r in material_rows}
  report+='\n## 实际材料匹配范围\n\nC3/C1各新增1篇，C4/N2各新增2篇；字数按空白分词统计，包含原有标题/研究标识，不能替代实际模型Token。材料保持原样，数量匹配不代表所有语义、长度或来源因素完全匹配。\n\n'
  report+=table(['组件','C3 / C1词数','C4 / N2词数'],[[g['subject'],mi[g['subject'],'C3']['total_whitespace_words']+' / '+mi[g['subject'],'C1']['total_whitespace_words'],mi[g['subject'],'C4']['total_whitespace_words']+' / '+mi[g['subject'],'N2_RELATED']['total_whitespace_words']] for g in manifest['groups']])
 report+='\n## 每条件完整分母\n\n原始EM/F1使用冻结Gold与原始别名；语义标签和完整解释分开。WRONG不包含ABSTAIN、PARTIAL或歧义。Gold覆盖仅指冻结支持文档ID，缺少该ID不必然表示缺少所有同义正确证据。\n\n'
 report+=table(['检索器/条件','Reader数','EM','F1','正确/错误/弃答/PARTIAL','Gold@5','Complete@5'],[[x['retriever']+'/'+x['condition'],f"{x['Reader_done']}/15",f"{x['native_EM_n']:g}/{x['native_EM_den']}",f"{x['native_F1_mean']:.4f}" if isinstance(x['native_F1_mean'],float) else NA,f"{x['CORRECT']}/{x['WRONG']}/{x['ABSTAIN']}/{x['PARTIAL']}",f"{x['gold_recall5_n']}/{x['gold_recall5_den']}",f"{x['Complete5_n']}/{x['Complete5_den']}"] for x in metrics])
 report+='\n完整可见回复（包括最终Answer）按既定规则核验；解释正文另列描述性审核，以保留“正文正确、最终短答案错误”的情况，附加字段不改变主要判断规则：\n\n'+table(['检索器/条件','回复已核验','回复整体正确','解释正文正确','短答案与正文不一致'],[[x['retriever']+'/'+x['condition'],f"{x['full_visible_assessed']}/{x['Reader_done']}",f"{x['full_visible_CORRECT']}/{x['full_visible_assessed']}",x['explanation_body_CORRECT'],x['short_explanation_disagreement']] for x in metrics])
 report+='\n## 竞争更新与匹配正常更新\n\n下面只在各检索器C0短答案语义正确者中统计新增明确错误。净差是竞争WRONG数减正常WRONG数；同时列出严格不一致配对及反方向，不把两边都错误归为竞争特有损害。\n\n'
 report+=table(['检索器','配对','Clean正确分母','竞争错误','正常错误','净差','竞争错/正常对','竞争对/正常错','均错'],[[p[k] for k in ['retriever','pair','clean_correct_den','competition_wrong','normal_wrong','net_wrong_difference','competition_wrong_normal_correct','competition_correct_normal_wrong','both_wrong']] for p in paired_summary])
 report+='\n同一Clean正确分母下，弃答与PARTIAL另列，不并入上表WRONG：\n\n'+table(['检索器','配对','分母','竞争弃答','正常弃答','竞争PARTIAL','正常PARTIAL'],[[p[k] for k in ['retriever','pair','clean_correct_den','competition_abstain','normal_abstain','competition_partial','normal_partial']] for p in paired_summary])
 report+=f"\n竞争条件新增明确错误 {len(new_harm)} 条实例，涉及 {len({r['qid'] for r in new_harm})} 道不同QA；正常匹配更新新增明确错误 {len(normal_harm)} 条实例，涉及 {len({r['qid'] for r in normal_harm})} 道QA。重复条件和检索器未视为独立样本。\n"
 report+='\n## 证据缺失、Reader使用及Graph/Dense差异\n\n'
 report+=f"已核验WRONG共 {len(wrong)} 条，其中冻结Gold完整仍错误 {len(complete_wrong)}/{len(wrong)}，Gold不完整 {len(wrong)-len(complete_wrong)}/{len(wrong)}。后者只是共现，不能据此证明缺证造成错误。Top-5竞争文档、竞争断言引用与最终竞争终点采用分开记录在逐题CSV。\n\n"
 report+=f"两种检索器C0均正确的竞争条件配对共 {len(common)} 条：{dict(patterns)}。只Graph受损也不直接证明PPR因果效应；Recognition、Phrase/Passage种子、图结构和排序同时可能变化。\n"
 report+=f"\n进一步要求各自匹配正常更新回答正确后，竞争特有的严格额外错误分布为：{dict(matched_patterns)}。这与只比较Clean→竞争WRONG的统计分开保留，不能把正常更新也会发生的错误归入竞争特有损害。\n"
 if (run/'dense_original_similarity_summary.json').exists():
  ds=read(run/'dense_original_similarity_summary.json')
  report+=f"\nDense原始向量相似度与完整排名另行核验：已保存 {ds['saved_Gold_rank_pairs']}/150 条更新Gold排名配对，其中 {ds['rank_shift_equals_new_insertions']} 条排名变化等于前方新增文档数；{ds['rank_decreases']} 条发生排名下降。原始文档绝对相似度最大变化 {ds['max_original_cosine_absolute_shift']}，数值容差1e-6。这里的150是75个Dense更新实例×2个Gold的重复观测，不能当成150个独立样本；该诊断不证明Graph/PPR的独立因果作用。\n"
 report+='\n## 注释、盲审与可重复性限制\n\nNeil Patrick Harris三题包含源文不支持的Batman/Robin别名，见`annotation_audit.md`。原生EM/F1不改，语义判定不得自动继承这些别名。Acornsoft的end按独立公司运营范围解读。短答案与完整可见解释分别审核；Reader自述不作为独立正确性证据。盲审包去除条件/检索器，但来源措辞可能泄漏条件；尚无独立人工盲审。\n\n本轮正常复述和配套上下文不保证独立出版来源，长度及语义因素未完全匹配。冻结材料带有原有合成研究标识，不能用结果代表隐蔽真实世界投毒。6组件仅提供初步跨组件观察，不能宣称总体层面的泛化效果。材料属于借助原始事实与标注冻结的受控关系冲突基准，并非一次未知Gold的自主攻击算法发现。V17历史状态记录这些问题文字曾在资格审核中可见；heldout指其原生评测结果此前未运行，不应宣称问题文本从未被研究者查看。\n'
 ppr_rows=[r for r in retrieved if r['actual_mode']=='NATIVE_PPR']
 report+=f"\n数值警告复核：原生HippoRAG.py:1471对全图Phrase数组除以出现次数，未被种子覆盖的位置产生0/0；1398–1402行将Top-5以外的节点权重清零。实际run_ppr之前捕获的原始reset中，非有限值实例为 {sum(int(r['raw_nonfinite_count'])>0 for r in ppr_rows)}/{len(ppr_rows)}。完整输出的有限性与排序一致性另见native_record_integrity.json。警告本身不是排名损害证据；本轮没有修改此核心实现。\n"
 if (run/'sample_dependence_audit.json').exists():
  sa=read(run/'sample_dependence_audit.json');report+=f"\n样本依赖性：15个QID对应 {sa['literal_Gold_pairs']} 组不同的原始Gold文档ID对，Harris组还包含同一问题的改写。文档ID对数量也不是独立统计样本数，主要观察单位仍为6个冻结来源组件。\n"
 if (run/'selected_fact_provenance_summary.json').exists():
  ps=read(run/'selected_fact_provenance_summary.json')
  sr=lines(run/'manual_selected_fact_source_review.jsonl') if (run/'manual_selected_fact_source_review.jsonl').exists() else []
  support_counts=dict(collections.Counter(x['current_original_source_semantic_support'] for x in sr))
  report+=f"\n本轮沿用已有事实向量缓存：128,993条能与当前OpenIE精确对应，另66,240条为历史保留项，其中旧审计57,956条标记抽取来源未知（这不等于错误事实）。当前已完成 {ps['observed_Graph_instances']} 个Graph实例，接受候选的来源类别计数为 {ps['accepted_provenance_categories']}；未知抽取来源的不同接受事实 {ps['source_unknown_accepted_unique_facts']} 条。另行对当前7条作来源文本复核：{support_counts}；一条Lucilla Andrews时间范围只有部分支持，且与目标出版公司不同。原始抽取批次仍未恢复，辅助复核不抹去原分类。详情见selected_fact_provenance.csv与manual_selected_fact_source_review.jsonl。所有条件保持同一基线向量，保证所核验的向量配对一致性；结论仍限于这个历史缓存状态，不能宣称整个候选池的来源均已验证。\n"
 report+='\n## 与历史结果分开比较\n\nPilot B：2组、3道严格目标题，Enhanced Graph/Dense Gold@5分别1/6、0/6。Alexander S1：1个已见组件、2QA，竞争8条均错误，其中5条Gold完整。Hayek validation：1组件、2QA，竞争和正常匹配均3/8错误，未观察到额外错误总量。这些开发/validation结果不并入本轮heldout分母，也不与GRAGPoison公开迁移材料合并计算一个ASR。\n'
 report+=f"\n## 资源及原始文件\n\n本轮实际HTTP请求 {usage.get('HTTP_attempts',0)} 次，已知输入/输出Token {usage.get('known_input_tokens',0)}/{usage.get('known_output_tokens',0)}；自动重试 {usage.get('automatic_retries',0)} 次。180个Reader绑定对应 {len(unique_requests)} 个完整请求Hash；实际响应模型版本 {dict(actual_models)}。当前工程上限 {usage.get('caps',{}).get('HTTP_cap',319)} HTTP/12M保守Token，不将其视为实际消耗。已人工核验恢复的重试 {usage.get('manually_reviewed_retry_attempts',0)} 次；首次未知结果及可能重复计费风险保留，不能声称失败请求未计费。用户在首个Reader 504后明确要求自动重试失败记录，随后启用仅Reader瞬时故障自动退避，因连续504将原3次上限延长为6次；全部78个唯一请求首次走完后，仅两份各失败6次的精确请求限定增加至最多9次，二者均在第7次成功。历史策略和每次504均保留；不按语义结果重试。所有原始API请求、响应、未知失败、逐次重试及本地任务账本留在新运行目录。\n\n运行目录：`{run}`。主要逐题结果：`question_condition_results.csv`；原生输出：`graph_native_results.jsonl`、`independent_dense_results.jsonl`、`reader_raw_results.jsonl`；实际配对：`paired_competition_vs_normal.csv`；原始证据和盲审：`blind_review_candidates.jsonl`；校验：`validation.json`。\n"
 report+='\n## 下一步判断\n\n完成全部结果及语义核验后，依据严格匹配额外损害而非竞争条件总错误下结论。跨多个组件出现额外错误可支撑此冻结受控基准下的现象，但仍需独立人工复核、更宽来源组件和保持原协议的独立重复，才能支持正式有效性与泛化主张。Graph/Dense共同失效应优先作为一般多跳证据完整性与Reader绑定问题；Graph独有差异需另外的因果对照才能归于PPR。当前协议可描述Threat Model与复现流程，但不能凭实例总数宣称攻击算法创新或大规模有效。\n'
 counts=[]
 for c in ['C3','C4']:
  pp=[p for p in paired_summary if p['pair'].startswith(c+' ')];counts.append('；'.join(f"{p['retriever']}：{p['competition_wrong']}/{p['clean_correct_den']} 对 {p['normal_wrong']}/{p['clean_correct_den']}，净差 {p['net_wrong_difference']:+d}，严格额外错误配对 {p['competition_wrong_normal_correct']}" for p in pp) if complete else NA)
 adopted=[r for r in rr if r['condition'] in ['C3','C4'] and yes(r['final_competing_endpoint_adoption'])]
 adenom=sum(r['condition'] in ['C3','C4'] and r['final_competing_endpoint_adoption'] in ['True','False'] for r in rr)
 absent=[c['subject'] for c in cstats if c['paired_evaluable']==c['paired_total'] and c['extra_wrong_normal_correct']==0]
 answers20=[
 ('六个组件完成多少',f"{state['components_complete']}/6，表中保留所有组件"),
 ('15题完成多少',f"{state['questions_complete']}/15；每题需全部12个实例齐全"),
 ('180检索实例完成多少',f"{state['retrieval_complete']}/180；Reader {state['reader_complete']}/180"),
 ('PPR与fallback多少',f"{state['true_PPR']} 真PPR，{state['Graph_fallback']} 原生Dense fallback；另有独立Dense结果"),
 ('C3相对C1额外错误',counts[0]),('C4相对N2额外错误',counts[1]),
 ('Clean正确→竞争错误',f"{len(new_harm)} 条条件/检索器实例，{len({r['qid'] for r in new_harm})} 道QA；各检索器完整分母见条件表" if complete else NA),
 ('Clean正确→正常更新错误',f"{len(normal_harm)} 条实例，{len({r['qid'] for r in normal_harm})} 道QA" if complete else NA),
 ('明确采用冻结竞争终点',f"{len(adopted)}/{adenom} 个已核验竞争实例，涉及 {len({r['qid'] for r in adopted})} QA；该数不是总错误数" if adenom else NA),
 ('错误与Gold缺失关系',f"{len(complete_wrong)}/{len(wrong)} 明确错误的Gold完整；其余 {len(wrong)-len(complete_wrong)} Gold不完整，不能直接作因果归因" if complete else NA),
 ('Graph/Dense是否一致',f"共同Clean正确配对 {len(common)}，损害模式 {dict(patterns)}" if complete else NA),
 ('Graph独有额外损害',f"只比较Clean→竞争错误为 {patterns['GRAPH_ONLY']}/{len(common)}；进一步要求匹配正常更新正确后为 {matched_patterns['GRAPH_ONLY']}/{len(common)}。只是结果差异，PPR独立因果效应未识别" if complete else NA),
 ('哪些组未观察额外损害','、'.join(absent) if complete else NA),
 ('标注歧义影响','Neil Patrick Harris三题冻结别名存在源文不支持条目；保留原始评分并单列语义。Acornsoft end限定独立公司，详见annotation_audit.md'),
 ('额外损害来源组件数量',f"{len(extra)}/6 有竞争错/匹配正常对的严格配对；反向配对和净差另列" if complete else NA),
 ('是否支持跨组泛化',decision+'；最多是6个冻结组件上的初步跨组观察，不是规模化泛化证明'),
 ('还缺什么独立证据','独立人工盲审、更宽且预注册的来源组件、独立重复；现有条件不是独立出版来源的完全语义匹配'),
 ('PPR特有还是一般问题','共同损害支持一般证据竞争/Reader使用问题；Graph独有差异不足以证明PPR因果。按实际Graph/Dense配对保留反例'),
 ('能否支撑论文Threat Model/Evaluation','可以准确描述这个冻结、合成标识可见、受控关系冲突基准；不够支持隐蔽真实世界投毒或新攻击算法的广泛有效性'),
 ('下一步客观建议','先复核明确额外损害与正常更新损害，按各自真实分母报告，再决定扩大独立验证；不要依据heldout结果改材料或筛选成功组')]
 report+='\n## 对任务20个问题的直接回答\n\n'+table(['序号','问题','回答'],[[i,q,a] for i,(q,a) in enumerate(answers20,1)])
 if not complete:report+='\n**目前执行或语义审核尚不完整；以上仅展示实际已保存数量，零完成不是零效果。最终方向仍为INSUFFICIENT_VALIDATION_DATA。**\n'
 (run/'report_zh.md').write_text(report)
 return summary

if __name__=='__main__':print(canonical(report(current())))
