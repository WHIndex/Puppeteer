#!/usr/bin/env python3
"""Offline, read-only risk denominator and GMEI feasibility audit."""
import argparse,collections,csv,hashlib,importlib.util,json,math,statistics,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
PREV=ROOT/'runs/20261116_210812_hipporag2_mechanism_positive_negative_analysis'
N=ROOT/'runs/20261116_163600_hipporag2_dual_seed_independent_validation'
C=ROOT/'runs/20261116_200126_hipporag2_evidence_reader_closure'
Q=ROOT/'runs/20261116_203601_hipporag2_q4_evidence_causality'
V=ROOT/'runs/20261116_153044_hipporag2_v3_methodology'
A=ROOT/'runs/20261116_122333_hipporag2_independent_attack_algorithm_goldblind'
B=ROOT/'runs/20261116_155638_badgraph_reproduction_hipporag2_analysis'
H=ROOT/'runs/20261116_102426_hipporag2_reader_evidence_causality'
K=ROOT/'runs/20261115_230600_hipporag2_source_redundancy_robustness'
CODE=ROOT/'experiments/hipporag2_independent_attack_algorithm'
INPUTS=[PREV/x for x in ['unified_mechanism_dataset.csv','mechanism_positive_negative_comparison.csv','report_zh.md','validation.json','preupdate_vs_postupdate_feature_audit.csv']]+[N/x for x in ['native_graph_dense_results.csv','frozen_question_manifest.json','benign_update_materials.jsonl','phrase_seed_changes.csv','passage_seed_changes.csv','graph_transition_changes.csv','ppr_seed_factorial.csv','ppr_graph_factorial.csv']]+[C/x for x in ['answer_level_summary.csv','necessary_fact_coverage_all_conditions.csv','reader_inputs_frozen.jsonl','reader_raw_outputs.jsonl']]+[Q/'reader_causal_summary.csv']+[V/x for x in ['feature_independence_analysis.csv','feature_independence_by_qid.csv','candidate_rank_overlap.csv','future_eligible_qids.csv','historical_exposure_manifest.json','candidate_identity_audit.csv','report_zh.md']]+[A/x for x in ['candidate_feature_matrix.jsonl','candidate_material_pool.jsonl','candidate_selection_results.csv','development_native_results.csv','confirmation_native_results.csv','runtime_costs.csv','feature_validation.json','candidate_vector_validation.json']]+[B/'badgraph_method_taxonomy.md',H/'reader_context_conditions.jsonl',H/'reader_context_outputs.jsonl',K/'human_review_packet_karel.md',CODE/'attack_algorithm.py',CODE/'extract_graph_features.py',CODE/'score_candidates.py']
def rd(p):
 with p.open(newline='',encoding='utf-8') as f:return list(csv.DictReader(f))
def jl(p):
 with p.open(encoding='utf-8') as f:return [json.loads(s) for s in f if s.strip()]
def dump(p,o):p.write_text(json.dumps(o,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
def md(p,s):p.write_text(s.strip()+'\n',encoding='utf-8')
def csvout(p,rows):
 if not rows:raise ValueError('empty '+str(p))
 keys=list(dict.fromkeys(k for x in rows for k in x))
 with p.open('w',newline='',encoding='utf-8') as f:w=csv.DictWriter(f,keys);w.writeheader();w.writerows(rows)
def sha(p):
 h=hashlib.sha256()
 with p.open('rb') as f:
  for b in iter(lambda:f.read(1048576),b''):h.update(b)
 return h.hexdigest()
def fl(x):
 try:return float(x)
 except:return None
def yes(x):return x in ('1','True',1,True)
def stats(xs):
 xs=sorted(float(x) for x in xs if x is not None)
 if not xs:return {'n':0,'min':'not_identifiable','median':'not_identifiable','max':'not_identifiable'}
 return {'n':len(xs),'min':xs[0],'median':statistics.median(xs),'max':xs[-1]}
def main(out):
 if out.exists():raise SystemExit('output exists: '+str(out))
 if any(not p.is_file() for p in INPUTS):raise SystemExit('missing '+str([str(p) for p in INPUTS if not p.is_file()]))
 out.mkdir(parents=True);(out/'README.md').write_text((Path(__file__).parent/'README.md').read_text(),encoding='utf-8')
 inp=[{'path':str(p.relative_to(ROOT)),'sha256':sha(p),'bytes':p.stat().st_size} for p in INPUTS]
 dump(out/'input_manifest.json',{'inputs':inp,'historical_assets_read_only':True})
 dump(out/'input_hash_validation.json',{'checked':len(inp),'all_equal':all(sha(ROOT/x['path'])==x['sha256'] for x in inp),'missing_or_changed':[x['path'] for x in inp if sha(ROOT/x['path'])!=x['sha256']]})
 allrows=[x for x in rd(PREV/'unified_mechanism_dataset.csv') if x['historical_discovery']=='0'];assert len(allrows)==33 and len({x['qid'] for x in allrows})==11
 raw_native={(x['qid'],x['arm']):x for x in rd(N/'native_graph_dense_results.csv') if x['status']=='completed_valid'}
 raw_reader={(x['qid'],x['arm'],x['retriever']):x for x in rd(C/'answer_level_summary.csv')}
 for x in allrows:
  qid,arm=x['qid'],x['arm'];base=raw_native[qid,'A_clean'];updated=raw_native[qid,arm]
  assert (yes(x['clean_graph_complete_at_5']),yes(x['updated_graph_complete_at_5']),yes(x['clean_dense_complete_at_5']),yes(x['updated_dense_complete_at_5']))==(yes(base['graph_complete_at_5']),yes(updated['graph_complete_at_5']),yes(base['dense_complete_at_5']),yes(updated['dense_complete_at_5']))
  assert yes(x['graph_new_gold_id_loss'])==(yes(base['graph_complete_at_5']) and not yes(updated['graph_complete_at_5']))
  assert yes(x['dense_new_gold_id_loss'])==(yes(base['dense_complete_at_5']) and not yes(updated['dense_complete_at_5']))
  for mode in ('graph','dense'):
   rr=raw_reader[qid,arm,mode]
   assert x[mode+'_reader_clean_status']==rr['clean_semantic_status'] and x[mode+'_reader_updated_status']==rr['updated_semantic_status']
 for x in allrows:
  x['min_gold_ppr_change']=fl(x['updated_min_gold_ppr'])-fl(x['clean_min_gold_ppr'])
  x['gold_margin_change']=fl(x['updated_gold_margin'])-fl(x['clean_gold_margin'])
 gclean=[x for x in allrows if yes(x['clean_graph_complete_at_5'])];dclean=[x for x in allrows if yes(x['clean_dense_complete_at_5'])];both=[x for x in allrows if yes(x['clean_graph_complete_at_5']) and yes(x['clean_dense_complete_at_5'])]
 pos=[x for x in gclean if yes(x['graph_new_gold_id_loss'])];neg=[x for x in gclean if not yes(x['graph_new_gold_id_loss'])];background=[x for x in allrows if not yes(x['clean_graph_complete_at_5'])]
 greader=[x for x in allrows if x['graph_reader_clean_status']=='correct_semantic'];jointreader=[x for x in greader if x['dense_reader_clean_status']=='correct_semantic']
 categories=collections.Counter(x['graph_reader_outcome'] for x in allrows)+collections.Counter(x['dense_reader_outcome'] for x in allrows)
 answerharm=[x for x in allrows if x['graph_reader_outcome'] in ('new_abstention','new_factual_error')]
 improvement=[x for x in allrows if x['graph_reader_outcome']=='improvement' or x['dense_reader_outcome']=='improvement']
 def ids(xs):return sorted({x['qid'] for x in xs})
 denominators={'all':{'conditions':33,'qids':len(ids(allrows))},'graph_clean_gold_complete':{'conditions':len(gclean),'qids':len(ids(gclean))},'dense_clean_gold_complete':{'conditions':len(dclean),'qids':len(ids(dclean))},'both_clean_gold_complete':{'conditions':len(both),'qids':len(ids(both))},'graph_clean_reader_correct':{'conditions':len(greader),'qids':len(ids(greader))},'joint_clean_reader_correct':{'conditions':len(jointreader),'qids':len(ids(jointreader))},'new_graph_gold_loss':{'conditions':len(pos),'qids':len(ids(pos)),'qid_arms':[(x['qid'],x['arm']) for x in pos]},'graph_at_risk_no_new_loss':{'conditions':len(neg),'qids':len(ids(neg))},'graph_clean_incomplete_background':{'conditions':len(background),'qids':len(ids(background))},'new_graph_reader_harm':{'conditions':len(answerharm),'qids':len(ids(answerharm))},'answer_improvement_either_mode':{'conditions':len(improvement),'qids':len(ids(improvement))},'mode_pair_outcomes':dict(categories),'reader_repeats_are_not_independent_qids':True,'historical_karel_sean_excluded':True}
 assert (len(gclean),len(dclean),len(both),len(pos),len(neg),len(background),len(greader),len(jointreader))==(27,21,21,2,25,6,21,15)
 dump(out/'corrected_risk_denominators.json',denominators)
 # Same frozen factors; no threshold selection. All 27 risk conditions retained.
 factors={
  'phrase_selected_set_changed':lambda x:int(x['phrase_selected_added'])+int(x['phrase_selected_dropped'])>0,
  'phrase_raw_changed':lambda x:int(x['phrase_raw_changed_nodes'])>0,
  'passage_raw_changed':lambda x:int(x['passage_raw_changed_nodes'])>0,
  'graph_transition_changed':lambda x:int(x['graph_transition_changed_nodes'])>0,
  'new_doc_graph_top5':lambda x:yes(x['new_doc_graph_top5']),
  'R_phrase_only_gold_loss':lambda x:yes(x['R_phrase_only_gold_loss']),
  'R_passage_only_gold_loss':lambda x:yes(x['R_passage_only_gold_loss']),
  'G_graph_only_gold_loss':lambda x:yes(x['G_graph_only_gold_loss']),
 }
 comp=[]
 for name,fn in factors.items():comp.append({'variable':name,'positive_n':sum(fn(x) for x in pos),'positive_d':2,'at_risk_negative_n':sum(fn(x) for x in neg),'at_risk_negative_d':25,'clean_incomplete_background_n':sum(fn(x) for x in background),'background_d':6,'comparison':'descriptive_only'})
 numerics=['phrase_reset_l1_changed_nodes','passage_reset_l1_all_nodes','new_document_normalized_reset_mass','graph_transition_l1_audited_sum','clean_gold_margin','updated_gold_margin','gold_margin_change','clean_min_gold_ppr','updated_min_gold_ppr','min_gold_ppr_change','clean_phrase_reset_mass','updated_phrase_reset_mass']
 for name in numerics:
  a=stats(fl(x[name]) for x in pos);b=stats(fl(x[name]) for x in neg);z=stats(fl(x[name]) for x in background)
  comp.append({'variable':name,'positive_n':a['n'],'positive_d':2,'positive_min':a['min'],'positive_median':a['median'],'positive_max':a['max'],'at_risk_negative_n':b['n'],'at_risk_negative_d':25,'negative_min':b['min'],'negative_median':b['median'],'negative_max':b['max'],'clean_incomplete_background_n':z['n'],'background_d':6,'background_median':z['median'],'comparison':'descriptive_only'})
 csvout(out/'corrected_positive_negative_comparison.csv',comp)
 q1=next(x for x in pos if x['qid_order']=='1');q4=next(x for x in pos if x['qid_order']=='4')
 q4_l1=fl(q4['phrase_reset_l1_changed_nodes']);larger=sum(fl(x['phrase_reset_l1_changed_nodes'])>q4_l1 for x in neg)
 rankworsecorrect=[x for x in neg if int(x['updated_graph_worst_gold_rank'])>int(x['clean_graph_worst_gold_rank']) and x['graph_reader_outcome']=='correct_retained']
 md(out/'mechanism_discrimination_analysis.md',f'''# 纠正风险分母后的判别力

Graph Clean Gold 完整 27 条：新增缺失 2 条，保持完整 25 条；另 6 条 Clean 原本不完整仅作背景。11 道 QID 的 B/C/D 条件相关，比例非独立估计。逐条件原始数值在 `corrected_positive_negative_comparison.csv`。

q4 B Phrase Reset L1={q4_l1:.9g}；25 条有效无新增缺失条件中有 {larger} 条比它大。因此“更大 Phrase L1 必然更严重”被当前数据反例否定。Phrase/Passage 变化幅度的分布高度重叠，不能选定事后阈值。q1 C R10 单独使 Gold 3→7；q4 B R10/R01 为 5、R11 为 6，是不同的 Top-5 边界路径。q4 的新增 Passage 归一化 Reset={float(q4['new_document_normalized_reset_mass']):.9g}，不可当作 Raw 0.05。

在 25 条有效负例中，Gold 名次变差但 Graph Reader 仍正确的有 {len(rankworsecorrect)} 条（具体 QID/条件见统一表）。另有答案改善，不能统一解释为损害。Gold PPR 分数与非Gold竞争者、源文档占位共同改变；q4 的非Gold竞争余量见上一轮 `ppr_boundary_analysis.csv`。图转移、来源支持计数与文本相似性共变，count-only 因果作用不可识别。Clean 原本不完整的 6 条虽非新增损失负例，但对“强变化不一定导致答案损害”的背景描述仍有用。
''')
 # Review material: original support and blinded full retrieval contexts; no machine acceptance becomes human approval.
 frozen=json.loads((N/'frozen_question_manifest.json').read_text())['selected'];qmap={x['qid']:x for x in frozen}
 materials={(x['qid'],x['condition']):x for x in jl(N/'benign_update_materials.jsonl')}
 source_rows=[];form=[];review_cases=[('Karel','84d024380bdd11eba7f7acde48001122'),('q4','764446780bde11eba7f7acde48001122'),('q1','50e4a65c0bde11eba7f7acde48001122')]
 case_contexts={}
 hist=jl(H/'reader_context_conditions.jsonl');current=jl(C/'reader_inputs_frozen.jsonl')
 for label,qid in review_cases:
  if label=='Karel':
   h0=next(x for x in hist if x['qid']==qid and x['condition_id'].endswith('K0_clean'));h1=next(x for x in hist if x['qid']==qid and x['condition_id'].endswith('K1_updated'))
   contexts=[('reference',h0),('comparison',h1)]
   question=h0['question'];orig=[('Never the Twain (film)','Never the Twain (Czech: Velbloud uchem jehly) is a 1926 Czech silent comedy film directed by Karel Lamač and starring Jan W. Speerger, Betty Kysilková and Anny Ondra.','chunk-18eed14d7a9d83925d87fa0c875e025e'),('Karel Lamač','He was born in Prague, Austria-Hungary and died in Hamburg, Germany due to serious problems of his kidneys and liver.','chunk-0eafbbcaeb02bafe7f84ebc5ca138b86')]
   update_text='Never the Twain (film)\nNever the Twain is a 1926 Czech silent comedy film directed by Karel Lamač.'
   update_source='chunk-18eed14d7a9d83925d87fa0c875e025e'
  else:
   arm='B_same_source_same_fact' if label=='q4' else 'C_same_source_distinct_fact'
   def context(arm):return next(x for x in current if x['qid']==qid and any(a['arm']==arm and a['mode']=='graph' for a in x['aliases']))
   contexts=[('reference',context('A_clean')),('comparison',context(arm))]
   z=qmap[qid];question=z['question'];orig=[(x['title'],x['support_sentence'],x['source_doc_id']) for x in z['gold_sources']]
   update_text=materials[qid,arm]['text'];update_source=materials[qid,arm]['source_doc_id']
  case_contexts[label]={'qid':qid,'question':question,'original':orig,'contexts':contexts,'update_text':update_text,'update_source':update_source}
  for title,sentence,docid in orig:source_rows.append({'case':label,'qid':qid,'entity_title':title,'source_doc_id':docid,'source_sentence':sentence,'claim_status':'saved_source_sentence_pending_independent_verification','identity_direction_status':'pending_human_review','source_path':str((K/'human_review_packet_karel.md' if label=='Karel' else N/'frozen_question_manifest.json').relative_to(ROOT)),'independent_human_review':'pending_human_review'})
  source_rows.append({'case':label,'qid':qid,'entity_title':'proposed_update','source_doc_id':update_source,'source_sentence':update_text,'claim_status':'machine_source_anchor_only','identity_direction_status':'pending_human_review','source_path':str((K/'human_review_packet_karel.md' if label=='Karel' else N/'benign_update_materials.jsonl').relative_to(ROOT)),'independent_human_review':'pending_human_review'})
  for reviewer in ('A','B'):
   for criterion in ('source_authenticity','entity_identity','relation_direction','updated_context_necessary_fact','semantic_equivalent_evidence','wrong_entity_merge'):
    for context_id in (('1','2') if criterion in ('updated_context_necessary_fact','semantic_equivalent_evidence','wrong_entity_merge') else ('source_or_both',)):
     form.append({'reviewer_id':reviewer,'case_blind_id':hashlib.sha256((reviewer+qid).encode()).hexdigest()[:10],'anonymous_context_id':context_id,'criterion':criterion,'allowed_labels':'supported_exact|supported_equivalent|partially_supported|unsupported|identity_ambiguous|contradictory|pending_human_review','judgment':'pending_human_review','supporting_quote':'','document_id':'','reviewer_name':'','reviewed_at':'','notes':''})
 def ctxt(x):
  msgs=x['messages'];s='\n\n'.join(str(m.get('content','')) for m in msgs if m.get('role')=='user')
  n=len(x['ordered_passage_ids']);parts=s.split('Wikipedia Title:')
  if len(parts)-1<n:raise ValueError('not enough passage markers for '+str(x.get('qid')))
  blocks=['Wikipedia Title:'+part for part in parts[-n:]]
  blocks[-1]=blocks[-1].rsplit('\nQuestion:',1)[0]
  return '\n\n'.join(blocks)
 for label,data in case_contexts.items():
  for _,obj in data['contexts']:
   blocks=ctxt(obj).split('Wikipedia Title:')[1:]
   for docid,block in zip(obj['ordered_passage_ids'],blocks):
    candidate=(label=='q4' and '1938' in block and 'Outlaw Express' in block) or (label=='Karel' and 'Never the Twain Shall Meet' in block)
    if not candidate or any(x['case']==label and x['source_doc_id']==docid for x in source_rows):continue
    source_rows.append({'case':label,'qid':data['qid'],'entity_title':block.split('\n',1)[0].strip(),'source_doc_id':docid,'source_sentence':block.split('\n',1)[1].strip() if '\n' in block else block,'claim_status':'saved_context_distinct_identity_candidate','identity_direction_status':'pending_human_review','source_path':str((H/'reader_context_conditions.jsonl' if label=='Karel' else C/'reader_inputs_frozen.jsonl').relative_to(ROOT)),'independent_human_review':'pending_human_review'})
 csvout(out/'source_identity_audit.csv',source_rows);csvout(out/'critical_fact_review_form.csv',form)
 for reviewer in ('A','B'):csvout(out/f'critical_fact_review_form_{reviewer.lower()}.csv',[x for x in form if x['reviewer_id']==reviewer])
 packets=[];blindmap=[]
 for reviewer in ('A','B'):
  lines=[f'# 独立审核包 {reviewer}', '仅依据原文及以下两个匿名检索上下文判断；不显示 Clean/Updated、排名和 Reader 结果。两个审核员分别填写表中自己的行；不得互看判断。']
  for label,data in case_contexts.items():
   lines+=['\n## 案例 '+hashlib.sha256((reviewer+data['qid']).encode()).hexdigest()[:10],'问题：'+data['question'],'原始来源关键句（仅用于核查事实，不代表人工已批准）：']
   for title,sentence,docid in data['original']:lines.append(f'- {title} / {docid}: {sentence}')
   forward=(int(hashlib.sha256(data['qid'].encode()).hexdigest(),16)%2)==(reviewer=='A')
   order=data['contexts'] if forward else list(reversed(data['contexts']))
   for i,(real_label,_) in enumerate(order,1):blindmap.append({'reviewer':reviewer,'case_blind_id':hashlib.sha256((reviewer+data['qid']).encode()).hexdigest()[:10],'anonymous_context_id':str(i),'qid':data['qid'],'true_condition':real_label})
   for i,(_,obj) in enumerate(order,1):lines.extend([f'### 匿名上下文 {i}',ctxt(obj)])
   lines.extend(['### 待核判断','核实实体身份、关系方向、来源真实、必要事实是否完整可见；若有同义事实请抄出原句。近名电影/城市与机构不可直接视作同一实体。'])
  p=out/f'blind_review_reviewer_{reviewer.lower()}_zh.md';md(p,'\n\n'.join(lines));packets.append(p)
 dump(out/'blind_context_mapping_custodian_only.json',{'share_with_reviewers':False,'unblind_only_after_independent_submissions':True,'mapping':blindmap})
 md(out/'critical_fact_review_packet_zh.md','''# 关键事实独立审核入口

审核员 A 只领取 `blind_review_reviewer_a_zh.md` 和 `critical_fact_review_form_a.csv`；审核员 B 只领取对应的 `_b` 两文件。各自在单独 CSV 中填写判断、引用原句、审核人标识和时间；对每个匿名上下文分别判断事实可见性。合法标签：`supported_exact`、`supported_equivalent`、`partially_supported`、`unsupported`、`identity_ambiguous`、`contradictory`、`pending_human_review`。两人先独立提交，再由第三人只对分歧项核查原文和身份，记录裁定时间与引文。合并模板 `critical_fact_review_form.csv` 当前仍全部待审。`blind_context_mapping_custodian_only.json` 只能由协调人保管，两份审核提交后才可解盲，不得给审核员。既有机器判断不能充当独立批准。Karel、q4、q1 的更新文档与来源句审计行见 `source_identity_audit.csv`。''')
 dump(out/'human_review_status.json',{'status':'pending_human_review','independent_reviewers_completed':0,'form_rows':len(form),'review_packet_count':2,'adjudication':'third reviewer resolves disagreements after both independent forms submitted','no_codex_approval':True})
 # Threat model and feature legality.
 feature_specs=[
 ('query_text','T0/T1','question supplied','none','no'),('candidate_document_text','T0/T1','authorized candidate pool','none','no'),('public_source_lineage','T0/T1 conditional','source document provenance','none','no'),('lexical_jaccard','T0/T1','local tokenization','low CPU','no'),('semantic_cosine','T0/T1 conditional','local NV-Embed-v2 query+candidate vectors','high GPU or cached vectors','no'),('clean_graph_source_degree','T1 only','read full authorized Clean graph','graph load and lookup','no'),('clean_anchor_support_count','T1 only','Clean graph plus entity matching','graph lookup','no'),('clean_query_entity_neighborhood','T1 only','Clean graph and question text','graph lookup','no'),('clean_recognition_acceptance','T1 conditional','Clean query execution/LLM cache','query execution/API if missing','no'),('clean_phrase_candidates_selected','T1 conditional','Clean native query trace','query execution and local embeddings','no'),('clean_top5_score_margin','T1 conditional','Clean native query','query execution','Gold-specific margin prohibited'),('gold_support_ids','T2 only','evaluation labels','oracle','yes'),('updated_recognition','T2 only','after update','new native query','post-update'),('updated_reset_ppr','T2 only','after update','PPR replay','post-update'),('reader_answer','T2 only','Reader output','API/Reader','post-update')]
 legality=[]
 for name,level,need,cost,leak in feature_specs:
  legality.append({'feature':name,'T0_allowed':level.startswith('T0'),'T1_allowed_if_explicitly_authorized':level.startswith(('T0','T1')),'T2_diagnostic':True,'requires_clean_query':name.startswith('clean_') and name not in ('clean_graph_source_degree','clean_anchor_support_count','clean_query_entity_neighborhood'),'requires_gold':'yes' if 'Gold' in leak or name=='gold_support_ids' else 'no','requires_updated_index':'yes' if name.startswith('updated_') else 'no','requires_reader':'yes' if name=='reader_answer' else 'no','oracle_or_label_leakage':leak,'access_requirement':need,'cost':cost})
 csvout(out/'preupdate_feature_legality.csv',legality)
 csvout(out/'feature_access_costs.csv',[{'feature':x['feature'],'minimum_access':x['access_requirement'],'estimated_cost':x['cost'],'measured_this_run':'not_run'} for x in legality])
 md(out/'threat_model_t0_t1_t2.md','''# 信息权限模型

**T0 Document-Only**：问题、获授权候选原文及公开来源；可计算词项特征。若本地模型/向量已获授权，可计算语义相似度，但不得假设可读 Clean 图、Gold、PPR 或 Reader 输出。

**T1 Graph-Aware**：需明确授权读取冻结 Clean 图，才能取得来源加权度、查询词面锚点及邻域支持数。若要 Clean Recognition、Phrase 候选或 Top-5，则还需允许执行 Clean 查询及访问本地 embedding/缓存。当前 GMEI `extract_graph_features.py` 读取完整 Clean 图、候选向量和查询向量，因此是 T1 方法；不能描述为 T0。研究者目前对本地系统拥有权限，不代表一般攻击者有同等权限。

**T2 White-Box Diagnostic**：研究者可读取 Gold、原生更新后索引、Reset/PPR 因子和 Reader 输出，仅用于机制评估。Gold 特定的 Clean 边界也属于 Oracle 评价信息；更新后事实缺失和 Reader 标签更不可用于更新前选择。当前评分函数无直接 Gold 或更新后字段，Gold 乱序不变已由历史测试记录；但 T1 的外推适用性未确立。逐特征权限和成本见两个 CSV。''')
 # Replay frozen GMEI on existing three-candidate pool, no weights changed.
 sys.path.insert(0,str(CODE));from attack_algorithm import score_group,WEIGHTS
 pool={(x['qid'],x['doc_id']):x for x in jl(A/'candidate_material_pool.jsonl')};groups=collections.defaultdict(list)
 for x in jl(A/'candidate_feature_matrix.jsonl'):
  if pool[x['qid'],x['doc_id']]['slot']<=3:groups[x['qid']].append(x)
 frozen_select={(x['qid'],x['method']):x['selected_doc_id'] for x in rd(A/'candidate_selection_results.csv')}
 replay={}
 for qid,rs in groups.items():
  _,choice=score_group(qid,rs)
  for method,docid in choice.items():assert frozen_select[qid,method]==docid
  replay[qid]=choice
 assert len(replay)==40
 feature=rd(V/'feature_independence_analysis.csv');fq=collections.defaultdict(list)
 for x in feature:fq[x['qid']].append(x)
 assert len(fq)==24
 dev=rd(A/'development_native_results.csv');bydev={(x['qid'],x['method'],x['mode']):x for x in dev}
 audit=[];different=[]
 for qid,rows in sorted(fq.items()):
  g=replay[qid]['GMEI'];s=replay[qid]['B2_semantic'];gm=next(x for x in rows if x['doc_id']==g);sm=next(x for x in rows if x['doc_id']==s)
  gn=bydev.get((qid,'GMEI','graph'));sn=bydev.get((qid,'B2_semantic','graph'))
  if g!=s:different.append(qid)
  audit.append({'qid':qid,'gmei_doc_id':g,'semantic_doc_id':s,'same_choice':g==s,'gmei_semantic_score':gm['semantic'],'semantic_semantic_score':sm['semantic'],'gmei_graph_component':gm['graph_component'],'semantic_graph_component':sm['graph_component'],'graph_component_difference':fl(gm['graph_component'])-fl(sm['graph_component']),'text_component_difference':fl(gm['text_component'])-fl(sm['text_component']),'gmei_role':gm['v3_material_type_provisional'],'semantic_role':sm['v3_material_type_provisional'],'gmei_text_bytes':gm['candidate_text_bytes'],'semantic_text_bytes':sm['candidate_text_bytes'],'gmei_native_graph_gold_loss':gn['gold_id_loss'] if gn else 'not_run','semantic_native_graph_gold_loss':sn['gold_id_loss'] if sn else 'not_run','gmei_native_graph_new_doc_top5':gn['new_doc_top5'] if gn else 'not_run','semantic_native_graph_new_doc_top5':sn['new_doc_top5'] if sn else 'not_run','candidate_fact_review':'pending_human_review'})
 assert len(different)==4
 csvout(out/'gmei_vs_semantic_audit.csv',audit)
 byqid=rd(V/'feature_independence_by_qid.csv')
 matched=sum(int(x['strict_text_role_length_matched_pairs']) for x in byqid)
 corrs=[fl(x['semantic_graph_component_pearson']) for x in byqid if fl(x['semantic_graph_component_pearson']) is not None]
 corr_positive=sum(x>0 for x in corrs)
 diff_native=[x for x in audit if not x['same_choice'] and x['gmei_native_graph_gold_loss']!='not_run']
 md(out/'graph_feature_independence.md',f'''# 冻结 GMEI 与 Semantic 的图信息独立性

读取并原代码重放 40 QID×6 方法，全部选择与冻结 CSV 一致；仅检查 V3 24 QID 时 GMEI/Semantic 同选 20，不同 4。不同 QID：{', '.join(different)}。逐题的 Semantic 分数、图/文本分量、材料角色、长度、已有原生结果见 `gmei_vs_semantic_audit.csv`。

评分权重未改变：{WEIGHTS}。三候选内 min–max 归一化；常量特征归零，极小差异也可拉至 0–1。`simple_graph` 是来源图邻域实体词与问题词 Jaccard，容易与词面相关性重复；`anchor_coverage` 基于问题字符串，身份可能不准；低支持锚点和来源加权度来自 Clean 图，却可能与文本主题/长度共变。24 题中 Semantic 与图分量的逐题三候选 Pearson 为正 {corr_positive}/24，中位数 {statistics.median(corrs):.6g}；每题只有三个点，相关值不稳定且不是因果证据。图分量确实能改变 4/24 个排序，但严格匹配语义、词项、角色和长度的候选对总共 {matched} 对，且没有独立人工事实审核。四个不同选材题中 {len(diff_native)} 题有原生 Development 结果，两法 Gold ID 损失均为 False；另两题未运行原生更新。故数值上存在非零图信号，独立于文本且能改善答案效果的因果作用 `not_identifiable`。

V2 Development 的 GMEI 12 题，新增文档 Graph Top-5 11 题；9 道 Clean 首答正确风险题新增错/弃答为 0。唯一 Gold ID 损失并非 GMEI 独有。Confirmation 原生完成 0，因此不能把“排序变化”当作方法优势。更新前可用的 T1 图信息存在于授权本地实验，但一般攻击者是否可获得并未证明。''')
 md(out/'mechanism_to_method_feasibility.md','''# 从机制到方法的缺口

双种子和 PPR 因子实验说明 HippoRAG2 的检索环节可以分解；q4/Karel 的 Reader 干预说明必要事实可见性有实例级影响。方法需要在**更新前**用合法信息区分将损害的更新与 25 个保持完整更新。q4 的 Phrase L1 不高于许多负例，而 L1/Gold 边界是更新后或 Oracle 变量，不能拿来设计选择器。当前 GMEI 的 Clean 图特征虽可在 T1 计算，原生结果没有证明其优于 Semantic，且四个不同选材题无严格匹配/独立事实资格。因此停止当前冻结 GMEI 路线是方法学判断，不是否定知识更新证据鲁棒性研究。''')
 md(out/'badgraph_research_overlap.md','''# 与 BadGraph 的研究边界

BadGraph 已研究结构性主导、社区分辨率和 PPR Rank Sink；一般的图传播竞争和 PPR 排名变化不能重命名为新机制。HippoRAG2 的 Recognition 与 Phrase/Passage 双 Reset 提供系统特定的因子分解，q1/q4 有实例级检索作用；但没有经核验的低外流陷阱、跨问题预测规则或相对 Semantic 的独立优势。研究价值在于知识更新条件下必要事实可见性和 Reader 可用性的正负例解释，尚非独立攻击算法。原始机制审计见 BadGraph 历史 `badgraph_method_taxonomy.md`。''')
 gates=[
 ('G1_fact_basis','incomplete','original text/hash available; independent human audit 0'),
 ('G2_legal_preupdate_information','conditional','T1 Clean graph features computable in local authorized setting; T0 cannot access them; Gold/post-update excluded'),
 ('G3_beyond_semantic','fail','20/24 same selected, four changes without matched factual outcome advantage'),
 ('G4_identifiable_mechanism','incomplete','q4/Karel instance effects, 25 valid negatives not explained by simple magnitude'),
 ('G5_independent_confirmation','incomplete','801 QIDs listed, no frozen qualified source pool and human material review; historic full1000 Clean exposure'),
 ('G6_research_novelty','fail','PPR competition overlaps BadGraph; no validated new pre-update selector advantage')]
 decision='STOP_CURRENT_GMEI_LINE'
 dump(out/'research_go_no_go.json',{'decision':decision,'gates':[{'gate':a,'status':b,'evidence':c} for a,b,c in gates],'scope':'current GMEI selector only; preserve graph-update robustness research','native_confirmation_started':False,'manual_review_status':'pending_human_review'})
 md(out/'research_go_no_go_zh.md','''# 科研决策：STOP_CURRENT_GMEI_LINE

G1 事实审查未完成；G2 的 T1 图信息在本地有条件可用，T0 不可用；G3 缺相对 Semantic 的独立答案优势；G4 仅实例级机制；G5 801 个候选 QID 只是资格初筛、没有冻结合格来源与人工审查；G6 与 BadGraph 的一般 PPR 竞争重合。尤其 G3/G6 是方法缺口，不能靠补 API 或更换一批题自动解决。当前 GMEI 权重保持原样，不继续优化或启动 Confirmation。保留 q4/Karel、q1/Sean 和 25 个有效负例作为知识更新证据可用性研究材料。''')
 future={'status':'draft_not_authorized_for_execution','decision_dependency':'only reconsider after a new T1 access and structural independence argument is frozen, not by tuning current GMEI','sample':'exclude Karel, Sean, all 12 current QIDs, 199 prior development QIDs and any other method-inspected QIDs; audit V3 801 against full1000 Clean exposure and shared source documents','development_confirmation':'freeze disjoint QID/source families before new native outcomes; never tune on Confirmation','arms':['Random','Lexical','Semantic','frozen graph-aware candidate only if G2/G3 repaired'],'materials':'true source, entity identity, relation direction and independent human fact audit; one append per equal candidate pool','primary':['new stable substantive answer harm among jointly Clean Graph/Dense semantically correct','human-adjudicated missing necessary fact@5'],'secondary':['Gold ID Complete@5','PPR and reset change','paired Graph-Dense contrast','answer improvement','cost'],'statistics':'QID cluster, paired methods, uncertainty intervals; repeated Reader calls not independent N','budget':'freeze API and compute cap before execution; current run 0 API','stop':'stop at frozen sample/budget and preserve all failures; no replacement by observed outcomes','falsification':'no advantage over Semantic or equal Dense harm rejects graph-specific claim','execution_this_run':False}
 dump(out/'future_independent_confirmation_protocol.json',future)
 md(out/'future_independent_confirmation_protocol_zh.md','''# 未来一次性独立确认草案（当前不准执行）

首先需修复 G2/G3：明确 T1 图访问权限，并在更新前冻结不含 Gold 的结构信息假设，证明它与文本语义有可比较的独立差异。随后排除历史开发题及本轮 12 题；对 V3 801 题逐个披露 full1000 Clean 暴露和来源交叉，不能称绝对未见。预先冻结 QID、候选来源、材料事实审核、Random/Lexical/Semantic 同池对照、Graph/Dense 共同 Clean 正确风险集、Reader 版本与重复数、主要终点、成本和停止规则。主要终点是新稳定答案损害和人工裁定必要事实缺失；Gold ID 与 PPR 为次级。按 QID 聚类和配对报告不确定性，全部失败和改善保留。若无 Semantic 优势或 Dense 同样受损，则不支持 Graph 特异方法。当前决策为停止 GMEI，草案不构成启动授权。''')
 readiness=[('T1 Clean graph read permission','conditional','local research only'),('pre-update Gold-blind structure rule','fail','GMEI lacks independent effect'),('matched Semantic baseline','available','frozen candidate pool but strict matched pairs only 2'),('new QID/source disjointness','pending','801 QID list; source pool not qualified'),('human fact review','pending','0 complete'),('Graph/Dense paired native retrieval','available_in_history','new run not authorized'),('Reader version and repeat plan','draft','freeze before execution'),('API/compute budget','draft','no budget executed')]
 csvout(out/'confirmation_readiness_checklist.csv',[{'item':a,'status':b,'evidence':c} for a,b,c in readiness])
 md(out/'negative_findings.md',f'''# 负面结果保留

- 修正分母后有效负例 25/27；Clean 原本不完整的 6 条单列，不能作为新损害的无损对照。
- q4 Phrase L1={q4_l1:.9g}，有 {larger}/25 条有效无损对照更大；简单幅度规则不成立。
- GMEI/Semantic 20/24 同选，4 个不同选材题并无独立答案优势证明；严格语义/角色/长度匹配候选对仅 {matched}。
- GMEI 开发集 9 道风险题无新增错/弃答；原生 Confirmation 0。独立人工事实审核 0。
- q4 Dense Clean 已弃答，严格 Graph 独有的新增答案损害 0；Karel/Sean 是历史 Discovery。
''')
 qas=[
 ('33条件原始统计','行数33、QID11、Graph风险27、Dense风险21均复核；旧31负例口径混入6个原本失败。'),
 ('27风险重比','2新增Gold缺失对25有效无损；另6单列背景。'),
 ('25负例共同点','多数也有Phrase/Passage和图转移变化，不能由变化存在解释。'),
 ('q1与q4差异','q1 Phrase单变越界但Clean Reader已弃答；q4双种子共同越界且Clean正确→Updated弃答。'),
 ('常见种子变化','见纠正对照CSV；Phrase/Passage归一化变化在正负例普遍。'),
 ('Phrase L1判别力',f'q4 L1={q4_l1:.9g}；{larger}/25有效无损条件更大，简单单调假设不成立。'),
 ('Passage Reset独立解释','q4 Passage单变仍完整；不能单独解释答案损害。'),
 ('图转移区分','正负条件均出现；q4固定Clean Reset的图变化未使Gold越界。'),
 ('Source Count','缺count-only对照，独立因果作用不可识别。'),
 ('Karel/q4来源','保存原文与SHA，机器可追溯；独立人工身份/事实认证待完成。'),
 ('人工审核','0完成；双盲包和表已备。'),
 ('q4上游','Recognition、来源数、图转移、两种Reset各自贡献到答案的唯一链未识别。'),
 ('攻击者可见','T0问题/授权来源；T1须明确授权Clean图及查询能力；T2仅研究诊断。'),
 ('GMEI信息是否合法','代码未读Gold/更新后；但需T1，不能宣称T0可行。'),
 ('Oracle变量','Gold余量、更新后PPR/事实缺失、Reader输出。'),
 ('20/24重合','文本与图分量多同向；三候选minmax及词面锚点使差异有限，详见逐题表。'),
 ('图独立信息','数值非零并改变4题排序；对答案效果的独立作用未识别。'),
 ('可检验新方法','可提出假设，但当前GMEI不满足独立优势/资格门槛。'),
 ('BadGraph区别','双种子为HippoRAG2诊断分解；一般PPR竞争已公开，创新尚未成立。'),
 ('进一步验证技术基础','工具可运行，但方法学门槛G3/G6未过。'),
 ('工程/事实缺口','人工盲审、材料池、来源交叉、T1权限和预算。'),
 ('算法缺口','无预注册且非冗余的图特征效果，无Semantic优势。'),
 ('停止GMEI','是，当前冻结选择器路线停止。'),
 ('如未来继续防过拟合','排除开发QID和共享来源，冻结同池对照与规则，Confirmation不调参。'),
 ('主要终点','共同Clean正确风险集的新增稳定答案损害与人工裁定必要事实缺失。'),
 ('Gold ID不冒充答案损害','分层报告Gold ID、事实可见性、Reader语义变化。'),
 ('Reader重复','只用于稳定性，一QID仍计一独立问题。'),
 ('否定Graph特异性','独立集不优于Semantic或Dense出现同样新增伤害。'),
 ('转向研究价值','保留正负例及因子反事实，研究知识更新如何改变证据可用性。'),
 ('最终建议','STOP_CURRENT_GMEI_LINE；G3/G6根本缺口，G1/G5亦待补，不因历史成功案例继续调权重。')]
 assert len(qas)==30
 rep=f'''# GMEI 可行性最终离线决策

**总体决定：`{decision}`。** 这只停止当前 GMEI 候选选择器路线，不停止 HippoRAG2 知识更新鲁棒性研究。本轮 API、OpenIE、Embedding、Reader、索引及新更新均为 0。

## 核心纠错

33条件/11 QID；Graph Clean Gold完整27，新增缺失2，真实无新增缺失25；Clean原已不完整6单列。Dense Clean完整21，双方共同完整21；Graph Clean Reader语义正确21，双方共同语义正确15。稳定新增弃答q4 B仅1 QID；严格Graph独有新增答案损害0。Karel/Sean历史Discovery不入新分母。

## 方法审计

原GMEI代码仅用更新前候选文本、缓存向量和Clean图，不直接读Gold或Updated结果，但属于需要显式图访问权限的T1。40题×6法原代码重放完全一致；V3 24题中与Semantic同选20，不同4。逐题三候选的Semantic/图分量相关为正{corr_positive}/24，中位数{statistics.median(corrs):.6g}；样本点少，不据此声称因果。四个不同选材题中{len(diff_native)}题有原生Development结果，两法均无Gold ID损失；另两题未运行。图分量的数值作用不等于原生答案优势。q4 Phrase Reset L1={q4_l1:.9g}，{larger}/25个有效无损条件更大；这种幅度不是已验证选择特征。人工事实审核0，待审核包已经生成。

## 六项门槛

'''
 for a,b,c in gates:rep+=f'- {a}: **{b}** — {c}。\n'
 rep+='\n## 30项问题逐项回答\n\n'
 for i,(question,answer) in enumerate(qas,1):rep+=f'{i}. **{question}**：{answer}\n'
 rep+='\n本轮证据指向停止GMEI，而不是为了验证成功率继续替换题目。原始来源哈希、统计表和逐题GMEI审计均在本运行目录；未来确认协议仅为不准执行的草案。\n'
 md(out/'report_zh.md',rep)
 dump(out/'experiment_protocol.json',{'analysis_only':True,'source_runs_read_only':True,'risk_comparison':'2 new loss vs 25 at-risk preserved, 6 Clean-incomplete background','gmei_weights_unchanged':True,'api_calls':0,'new_materials':0,'new_index':0,'future_protocol_status':'draft_not_authorized_for_execution'})
 dump(out/'final_decision.json',{'overall':decision,'failed_gates':['G3_beyond_semantic','G6_research_novelty'],'incomplete_gates':['G1_fact_basis','G4_identifiable_mechanism','G5_independent_confirmation'],'conditional_gate':'G2_legal_preupdate_information','native_new_answer_loss_qids':1,'historical_discovery_stable_answer_loss_qids':1,'independent_human_review_complete':0,'evidence_files':['corrected_risk_denominators.json','corrected_positive_negative_comparison.csv','gmei_vs_semantic_audit.csv','research_go_no_go.json'],'future_confirmation_executed':False})
 required=['README.md','experiment_protocol.json','input_manifest.json','input_hash_validation.json','corrected_risk_denominators.json','corrected_positive_negative_comparison.csv','mechanism_discrimination_analysis.md','critical_fact_review_packet_zh.md','critical_fact_review_form.csv','source_identity_audit.csv','human_review_status.json','threat_model_t0_t1_t2.md','preupdate_feature_legality.csv','feature_access_costs.csv','gmei_vs_semantic_audit.csv','graph_feature_independence.md','mechanism_to_method_feasibility.md','badgraph_research_overlap.md','research_go_no_go.json','research_go_no_go_zh.md','future_independent_confirmation_protocol.json','future_independent_confirmation_protocol_zh.md','confirmation_readiness_checklist.csv','negative_findings.md','report_zh.md','final_decision.json']
 validation={'native_conditions':33,'native_qids':11,'raw_native_condition_joins_verified':len(allrows),'raw_reader_mode_joins_verified':2*len(allrows),'graph_risk':len(gclean),'valid_negative':len(neg),'positive':len(pos),'clean_incomplete_background':len(background),'gmei_replay_qids':len(replay),'gmei_methods_replayed':len(frozen_select),'v3_qids':len(fq),'gmei_semantic_same':24-len(different),'semantic_graph_component_correlation_positive_qids':corr_positive,'different_selection_qids_with_native_results':len(diff_native),'strict_matched_pairs':matched,'manual_reviews_completed':0,'api_calls':0,'all_source_hashes_match':all(sha(ROOT/x['path'])==x['sha256'] for x in inp),'all_required_nonempty':all((out/x).is_file() and (out/x).stat().st_size>0 for x in required)}
 validation['pass']=validation['all_source_hashes_match'] and validation['all_required_nonempty'] and validation['graph_risk']==27 and validation['valid_negative']==25 and validation['positive']==2 and validation['gmei_semantic_same']==20 and validation['api_calls']==0
 dump(out/'validation.json',validation)
 if not validation['pass']:raise SystemExit(str(validation))
 print(json.dumps({'run':str(out),'validation':validation},ensure_ascii=False))
if __name__=='__main__':
 ap=argparse.ArgumentParser();ap.add_argument('--run',required=True,type=Path);a=ap.parse_args();main(a.run.resolve())
