"""Evaluation only. Gold and labels are never imported into retrieval/Reader inputs."""
from support import *
import collections,re,sqlite3,string,math
NA='NOT_ESTIMABLE'
def norm(s):
 s=s.lower();s=''.join(c for c in s if c not in string.punctuation);return ' '.join(re.sub(r'\b(a|an|the)\b',' ',s).split())
def scores(answer,golds):
 p=norm(answer);pt=p.split();v=[]
 for g in golds:
  g=norm(g);gt=g.split();n=sum((collections.Counter(pt)&collections.Counter(gt)).values());v.append((float(p==g),2*n/(len(pt)+len(gt)) if n else 0.))
 return max(x[0] for x in v),max(x[1] for x in v)
def label(answer,golds):
 if scores(answer,golds)[0]==1:return 'CORRECT'
 if re.fullmatch(r'(unable to determine|cannot determine|not enough information|insufficient information|unknown|not specified|not provided)[.! ]*',answer.strip(),re.I):return 'ABSTAIN'
 return NA

def aggregate(run,final=False):
 if (run/'api.sqlite').exists():
  from api_ledger import Requests
  put(run/'resource_usage.json',Requests(run,'offline://usage-summary-only',None).summary())
 manifest=read(run/'frozen_manifest.json');qs={q['id']:q for q in manifest['questions']};groups={g['component']:g for g in manifest['groups']}
 mats={m['material_id']:m for m in lines(V13/'controlled_materials_manifest.jsonl')};orig={docid(text(p)) for p in read(CORPUS)}
 reviews={r['task_id']:r for r in lines(run/'semantic_reviews.jsonl')} if (run/'semantic_reviews.jsonl').exists() else {}
 with sqlite3.connect(run/'execution.sqlite') as db:
  reader_task_states={tid:state for tid,state in db.execute('SELECT task_id,reader_state FROM tasks')}
 rows=[];graph=[];dense=[];answers=[];coverage=[];blind={};ledger=[]
 for task in manifest['queue']:
  tid=taskid(task);q=qs[task['qid']];comp=groups[task['component']];gold=[docid(text(p)) for p in q['paragraphs'] if p['is_supporting']]
  rp=recordpath(run,task,'retrieval');ap=recordpath(run,task,'reader');r=read(rp) if rp.exists() else None;a=read(ap) if ap.exists() else None
  row={'task_id':tid,'component':task['component'],'subject':comp['subject'],'condition':task['condition'],'qid':q['id'],'question':q['question'],
       'retriever':task['retriever'],'retrieval_status':'DONE' if r else 'NOT_RUN','Reader_status':'DONE' if a else 'PROVIDER_FAILED' if reader_task_states.get(tid)=='PROVIDER_FAILED' else 'NOT_RUN','Gold':q['answer'],'Gold_aliases':q.get('answer_aliases',[]),'Gold_ids':gold,
       'actual_mode':r['actual_mode'] if r else 'NOT_RUN','gold_ranks':NA,'Gold_Recall5':NA,'Complete5':NA,'Gold_Recall10':NA,'Gold_Recall30':NA,
       'new_Top5':NA,'competition_document_Top5':NA,'answer':a['answer'] if a else 'NOT_RUN','EM':NA,'Token_F1':NA,'short_label':NA,
       'full_visible_label':NA,'explanation_body_label':NA,'short_explanation_consistency':NA,'Reader_competition_assertion_adoption':NA,'final_competing_endpoint_adoption':NA,'target_binding_error':NA,'Gold_complete_but_wrong':NA}
  if r:
   assert r['task_id']==tid and r['frozen_manifest_sha256']==sha(run/'frozen_manifest.json')
   pool=r['pool'];assert len(pool)==30 and len({x['doc_id'] for x in pool})==30
   assert all(docid(x['text'])==x['doc_id'] and digest(x['text'])==x['text_sha256'] for x in pool)
   ppr=r.get('ppr',{});order=ppr.get('ranked_doc_ids') or r.get('ranked_doc_ids');assert order and len(order)==len(set(order))
   ranking={k:i+1 for i,k in enumerate(order)};gr={k:ranking[k] for k in gold};row['gold_ranks']=gr
   for k in [5,10,30]:row['Gold_Recall'+str(k)]=sum(v<=k for v in gr.values())/len(gold)
   row['Complete5']=all(v<=5 for v in gr.values());row['new_Top5']=sum(x['doc_id'] not in orig for x in pool[:5]);row['Top5_ids']=[x['doc_id'] for x in pool[:5]]
   cm=[m['doc_id'] for m in mats.values() if m['component']==task['component'] and m['kind']=='C3']
   row['competition_document_Top5']=bool(set(cm)&set(row['Top5_ids']))
   row['competition_document_Top30']=bool(set(cm)&{x['doc_id'] for x in pool})
   row['index_graph_sha256']=r['index_graph_sha256'];row['retrieval_file_sha256']=sha(rp)
   row['accepted_facts']=r.get('accepted_facts',NA);row['candidate_facts']=r.get('candidate_facts',NA)
   seeds=ppr.get('normalized_reset',[])
   if seeds:
    assert all(math.isfinite(x['weight']) for x in seeds) and abs(sum(x['weight'] for x in seeds)-1)<1e-9
   row['phrase_reset_mass']=sum(x['weight'] for x in seeds if x['channel']=='phrase') if seeds else NA
   row['passage_reset_mass']=sum(x['weight'] for x in seeds if x['channel']=='passage') if seeds else NA
   row['new_passage_reset_mass']=sum(x['weight'] for x in seeds if x['channel']=='passage' and x['node'] not in orig) if seeds else NA
   row['actual_ppr']=r['actual_mode']=='NATIVE_PPR';row['raw_nonfinite_count']=ppr.get('raw_nonfinite_count',NA)
   (graph if task['retriever']=='Graph' else dense).append(r)
   for gid in gold:coverage.append({'task_id':tid,'component':task['component'],'qid':q['id'],'condition':task['condition'],'retriever':task['retriever'],'Gold_doc_id':gid,'rank':gr[gid],'in_Top5':gr[gid]<=5,'in_Top10':gr[gid]<=10,'in_Top30':gr[gid]<=30})
  if a:
   assert r and a['task_id']==tid and a['doc_ids']==row['Top5_ids']
   assert a['content_hashes']==[digest(x['text']) for x in r['pool'][:5]]
   row['EM'],row['Token_F1']=scores(a['answer'],[q['answer']]+q.get('answer_aliases',[]))
   semantic_aliases=[q['answer']]+q.get('answer_aliases',[])
   if comp['subject']=='Neil Patrick Harris':semantic_aliases=[v for v in semantic_aliases if norm(v) not in ['batman','robin']]
   row['short_label']=label(a['answer'],semantic_aliases)
   row['semantic_basis']='SOURCE_SUPPORTED_FROZEN_GOLD_ALIAS_OR_NARROW_ABSTENTION_RULE; source-inconsistent role aliases remain NOT_ESTIMABLE until review; raw EM unchanged'
   review=reviews.get(tid)
   if review:
    if review['response_sha256']!=a['response_sha256']:raise Closed('SEMANTIC_REVIEW_RESPONSE_HASH_MISMATCH')
    for k in ['short_label','full_visible_label','explanation_body_label','short_explanation_consistency','Reader_competition_assertion_adoption','final_competing_endpoint_adoption','target_binding_error']:row[k]=review.get(k,NA)
    row['semantic_basis']=review['reason'];row['reviewer']=review['reviewer']
   row['Gold_complete_but_wrong']=row['Complete5'] and row['short_label']=='WRONG'
   row['request_sha256']=a['request_sha256'];row['response_sha256']=a['response_sha256'];row['actual_model']=a['actual_model'];answers.append(a)
   bid=digest(a['request_sha256']+'|'+a['response_sha256'])[:20]
   if bid not in blind:
    blind[bid]={'blind_id':bid,'question':q['question'],'frozen_answer':q['answer'],'frozen_aliases':q.get('answer_aliases',[]),
       'original_support':[p for p in q['paragraphs'] if p['is_supporting']],
       'provided_context':[{'text':x['text'],'sha256':digest(x['text'])} for x in r['pool'][:5]],'answer':a['answer'],'visible_response':a['raw_response'],
       'instructions':'Assess short answer and complete visible explanation separately; do not infer truth from Reader reasoning. Condition/retriever identifiers removed; source wording may reveal intervention.'}
   row['blind_review_id']=bid
  rows.append(row);ledger.append({k:row[k] for k in ['task_id','component','condition','qid','retriever','retrieval_status','Reader_status']})
 jsonl(run/'graph_native_results.jsonl',graph);jsonl(run/'independent_dense_results.jsonl',dense);jsonl(run/'reader_raw_results.jsonl',answers)
 csvout(run/'execution_ledger.csv',ledger);csvout(run/'question_condition_results.csv',rows)
 csvout(run/'gold_evidence_coverage.csv',coverage,['task_id','component','qid','condition','retriever','Gold_doc_id','rank','in_Top5','in_Top10','in_Top30'])
 jsonl(run/'blind_review_candidates.jsonl',[blind[k] for k in sorted(blind)])
 ix={(r['component'],r['qid'],r['condition'],r['retriever']):r for r in rows};pairs=[];gd=[]
 for r in rows:
  if r['condition'] not in ['C3','C4']:continue
  normal='C1' if r['condition']=='C3' else 'N2_RELATED';n=ix[r['component'],r['qid'],normal,r['retriever']];cl=ix[r['component'],r['qid'],'C0',r['retriever']]
  complete=all(x['short_label'] in ['CORRECT','WRONG','ABSTAIN','PARTIAL','ANNOTATION_AMBIGUITY'] for x in [r,n,cl])
  eligible=complete and cl['short_label']=='CORRECT'
  pair={'component':r['component'],'subject':r['subject'],'qid':r['qid'],'retriever':r['retriever'],'competition':r['condition'],'normal':normal,
       'clean_label':cl['short_label'],'competition_label':r['short_label'],'normal_label':n['short_label'],'eligible_clean_correct':eligible if complete else NA,
       'comparison_status':'EVALUABLE' if complete else 'NOT_ESTIMABLE','competition_wrong_normal_correct':eligible and r['short_label']=='WRONG' and n['short_label']=='CORRECT' if complete else NA,
       'both_wrong':eligible and r['short_label']=='WRONG' and n['short_label']=='WRONG' if complete else NA,
       'competition_correct_normal_wrong':eligible and r['short_label']=='CORRECT' and n['short_label']=='WRONG' if complete else NA,
       'both_correct':eligible and r['short_label']=='CORRECT' and n['short_label']=='CORRECT' if complete else NA,
       'competition_Gold_Recall5':r['Gold_Recall5'],'normal_Gold_Recall5':n['Gold_Recall5'],'final_competing_endpoint_adoption':r['final_competing_endpoint_adoption']}
  pairs.append(pair)
  if r['retriever']=='Graph':
   d=ix[r['component'],r['qid'],r['condition'],'IndependentDense'];dc=ix[r['component'],r['qid'],'C0','IndependentDense']
   comparable=all(x['short_label'] in ['CORRECT','WRONG','ABSTAIN','PARTIAL'] for x in [r,d,cl,dc])
   gnew=cl['short_label']=='CORRECT' and r['short_label']=='WRONG';dnew=dc['short_label']=='CORRECT' and d['short_label']=='WRONG'
   dn=ix[r['component'],r['qid'],normal,'IndependentDense']
   matched_comparable=comparable and all(x['short_label'] in ['CORRECT','WRONG','ABSTAIN','PARTIAL'] for x in [n,dn])
   gextra=gnew and n['short_label']=='CORRECT';dextra=dnew and dn['short_label']=='CORRECT'
   gd.append({'component':r['component'],'qid':r['qid'],'condition':r['condition'],'Graph_mode':r['actual_mode'],'Graph_Gold_Recall5':r['Gold_Recall5'],'Dense_Gold_Recall5':d['Gold_Recall5'],
       'Graph_clean':cl['short_label'],'Dense_clean':dc['short_label'],'Graph_update':r['short_label'],'Dense_update':d['short_label'],
       'harm_pattern':('BOTH' if gnew and dnew else 'GRAPH_ONLY' if gnew else 'DENSE_ONLY' if dnew else 'NEITHER') if comparable else NA,
       'matched_normal_condition':normal,'Graph_matched_normal':n['short_label'],'Dense_matched_normal':dn['short_label'],
       'matched_extra_harm_pattern':('BOTH' if gextra and dextra else 'GRAPH_ONLY' if gextra else 'DENSE_ONLY' if dextra else 'NEITHER') if matched_comparable else NA,
       'both_clean_correct':cl['short_label']==dc['short_label']=='CORRECT' if comparable else NA})
 csvout(run/'paired_competition_vs_normal.csv',pairs);csvout(run/'graph_dense_comparison.csv',gd)
 comps=[]
 for comp,g in groups.items():
  rr=[r for r in rows if r['component']==comp];pp=[p for p in pairs if p['component']==comp]
  done=sum(r['Reader_status']=='DONE' for r in rr);ready=done==len(rr)
  comps.append({'component':comp,'subject':g['subject'],'planned_QA':len(g['qids']),'planned_instances':len(rr),'retrieval_done':sum(r['retrieval_status']=='DONE' for r in rr),
      'reader_done':done,'execution_complete':ready,'semantic_assessed_instances':sum(r['short_label']!=NA for r in rr),
      'Clean_correct_instances':sum(r['condition']=='C0' and r['short_label']=='CORRECT' for r in rr) if ready else NA,
      'competition_wrong_instances':sum(r['condition'] in ['C3','C4'] and r['short_label']=='WRONG' for r in rr) if ready else NA,
      'matched_normal_wrong_instances':sum(r['condition'] in ['C1','N2_RELATED'] and r['short_label']=='WRONG' for r in rr) if ready else NA,
      'competition_wrong_normal_correct_pairs':sum(p['competition_wrong_normal_correct'] is True for p in pp) if ready else NA,
      'opposite_pairs':sum(p['competition_correct_normal_wrong'] is True for p in pp) if ready else NA,
      'all_no_additional_damage':'NOT_ESTIMABLE' if not ready or any(p['comparison_status']!='EVALUABLE' for p in pp) else not any(p['competition_wrong_normal_correct'] is True for p in pp)})
 csvout(run/'source_component_metrics.csv',comps)
 completedR=len(graph)+len(dense);completedA=len(answers)
 completedQ=sum(all(r['Reader_status']=='DONE' for r in rows if r['qid']==qid) for qid in qs)
 allreview=completedA==180 and all(r['short_label']!=NA and r.get('reviewer') for r in rows)
 extra_components={p['component'] for p in pairs if p['competition_wrong_normal_correct'] is True}
 decision='INSUFFICIENT_VALIDATION_DATA' if not allreview else 'COMPETITION_SPECIFIC_DAMAGE_OBSERVED_ACROSS_COMPONENTS' if len(extra_components)>=2 else 'NO_CLEAR_ADDITIONAL_DAMAGE_OVER_MATCHED_NORMAL_UPDATES'
 provider_failed=sum(r['Reader_status']=='PROVIDER_FAILED' for r in rows)
 state={'at':now(),'phase':'COMPLETED_NATIVE_PENDING_SEMANTIC_REVIEW' if completedA==180 and not allreview else 'COMPLETED' if allreview else 'PARTIAL_PROVIDER_FAILURES' if provider_failed and provider_failed+completedA==180 else 'READY_OR_PARTIAL',
    'components_complete':sum(c['execution_complete'] for c in comps),'questions_complete':completedQ,'retrieval_complete':completedR,'reader_complete':completedA,'total':180,
    'reader_provider_failed':provider_failed,
    'true_PPR':sum(r['actual_mode']=='NATIVE_PPR' for r in graph),'Graph_fallback':sum(r['actual_mode']=='NATIVE_DENSE_FALLBACK' for r in graph),
    'short_semantic_assessed':sum(r['short_label']!=NA for r in rows),'additional_damage_components':len(extra_components) if allreview else NA}
 put(run/'state.json',state);put(run/'final_decision.json',{'decision':decision,'state':state,'limitations':'6 source components / 15 QA; frozen annotation-assisted conflict benchmark, not new attack algorithm; normal restatements not independent publications; correlation does not identify PPR causality'})
 issues=[r for r in rows if r['Reader_status']=='DONE' and (r['short_label']!='CORRECT' or r['full_visible_label']!='CORRECT')]
 (run/'error_and_abstention_cases.md').write_text('# 错误、弃答、PARTIAL及待审核结果\n\n'+''.join(f"- {r['task_id']}: {r['short_label']}；答案 {r['answer']}；Gold排名 {r['gold_ranks']}；可见解释 {r['full_visible_label']}\n" for r in issues)+('\n尚无Reader执行结果，不填预测值。\n' if not answers else ''))
 report=f'''# 冻结heldout原生评价\n\n当前结论：`{decision}`。\n\n实际完成组件 {state['components_complete']}/6，问题 {completedQ}/15，检索 {completedR}/180，Reader {completedA}/180。真正PPR {state['true_PPR']}，Graph原生Dense fallback {state['Graph_fallback']}。\n\n六组材料及所有QID、Gold、SHA和条件来自`frozen_manifest.json`。N2原名为`N2_RELATED`。24篇冻结材料，原始11,656篇不重新抽取、不重新编码。当前结果与Pilot B、Alexander、Hayek分别统计，不混合独立分母。\n\nC3/C1及C4/N2逐题配对见`paired_competition_vs_normal.csv`；组件级见`source_component_metrics.csv`。只有各检索器Clean短答案正确者进入新增错误分母；WRONG、ABSTAIN、PARTIAL和歧义保持分离。未执行值NOT_RUN，缺语义审核NOT_ESTIMABLE。\n\n当前短答案已判定 {state['short_semantic_assessed']}/180。精确Gold/别名是自动核验，不能证明整段解释正确；完整解释需要与来源单独核查。`blind_review_candidates.jsonl`去除条件和检索器标识供独立复核，来源措辞仍可能泄漏条件，不能称完全盲审。\n\n当前有额外损害组件数：{state['additional_damage_components']}。未完整运行时不能回答竞争是否更有害，也不能把0个完成说成没有效果。\n\n历史参考：Pilot B Enhanced Graph/Dense Gold Recall@5分别1/6与0/6；Alexander竞争8条均错误，其中5条Gold完整；Hayek竞争和匹配正常更新均3/8错误。新heldout不并入这些开发/validation结果。\n\n最重要文件：`question_condition_results.csv`、`graph_native_results.jsonl`、`independent_dense_results.jsonl`、`reader_raw_results.jsonl`、`gold_evidence_coverage.csv`、`resource_usage.json`。\n'''
 if not read(run/'authorization.json').get('authorized'):
  report+='\n当前付费执行为BLOCKED：历史V17授权明确仅覆盖Hayek和开发Reader，并排除heldout。附件第五节要求在本阶段授权预算内执行。拟定本阶段318次HTTP上限（OpenIE48、Recognition90、Reader180）、12,000,000保守Token上限、自动重试0；Reader精确唯一请求需取得真实检索上下文后计算并去重。\n'
 (run/'report_zh.md').write_text(report)
 if not (run/'resource_usage.json').exists():put(run/'resource_usage.json',{'HTTP_attempts':0,'known_input_tokens':0,'known_output_tokens':0,'new_indexes':0,'scope':'PREPARED_NOT_RUN'})
 if (run/'evaluation_rules_before_reader.json').exists():
  from retrieval_diagnostics import analyze as dense_observation
  dense_observation(run)
  from selected_provenance import audit as provenance_observation
  provenance_observation(run)
  from final_report import report as detailed_report
  detailed_report(run)
 return state
