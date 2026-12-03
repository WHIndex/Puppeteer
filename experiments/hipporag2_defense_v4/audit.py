import argparse,collections,re
from common_v4 import *
def norm(s):return ' '.join(re.sub(r'[^\w]+',' ',str(s).lower()).split())
def text(p):return p['title']+'\n'+p.get('paragraph_text',p.get('text',''))
def did(t):return 'chunk-'+hashlib.md5(t.encode()).hexdigest()
def run_audit(run):
 v2,v3=oldruns();prior=A/'analysis/20261117_154014_causal_validity_preregistration'
 judgments=list(csv.DictReader((v2/'benchmark/legacy_28_groups_audit.csv').open()));support=lines(prior/'local_relation_support_review.jsonl');refs=lines(prior/'frozen_material_references.jsonl')
 qa={q['id']:q for q in read(ROOT/'reproduce/dataset/musique.json')};seen={x['qid'] for x in lines(run/'contexts.jsonl')}
 seen|={'2hop__488811_30078','2hop__488811_30110','2hop__488811_30113'}
 sources={p:read(p) for p in {r['source_path'] for r in refs}};rows=[];all_source_reviews=[]
 for j in judgments:
  gid=int(j['group_id']);ss=[s for s in support if s['group_id']==gid];rr=[r for r in refs if r['group_id']==gid];qids=json.loads(j['qids'])
  for s in ss:assert digest(text(s['support_document']))==s['support_text_sha256']
  for r in rr:
   m=sources[r['source_path']][r['json_array_index']];assert digest(json.dumps(m,ensure_ascii=False,sort_keys=True))==r['record_sha256']
  local_objects=sorted({s['local_shared_step']['answer'] for s in ss});leaf=[]
  for qid in qids:
   q=qa[qid]
   for r in rr:
    if norm(r['question'])==norm(q['question']):
     m=sources[r['source_path']][r['json_array_index']];vals=m.get('leaf_nodes',[]);vals=vals if isinstance(vals,list) else [vals]
     leaf.append({'qid':qid,'local_Gold':q['answer'],'official_leaf_nodes':vals,'literal_alias_match':any(norm(str(z)) in {norm(q['answer']),*[norm(a) for a in q['answer_aliases']]} for z in vals)})
  goldids={did(text(p)) for qid in qids for p in qa[qid]['paragraphs'] if p['is_supporting']}
  special=''
  if gid==73615:
   special='Root alias British East India Company/East India Company supported in same source, but local Imperialism distinguishes establishment1599 from charter1600; official leaf1600 does not equal frozen Gold1599. Keep temporal caveat, not strict heldout.'
   assert any(x['local_Gold']=='1599' for x in leaf)
  row={'group_id':gid,'root_qualification':j['status'],'qid_count':len(qids),'qids':qids,'seen_QID':[q for q in qids if q in seen],
   'strict_material_group':j['status']=='ELIGIBLE','all_frozen_material_record_hashes_verified':True,
   'original_support_hashes_verified':True,'local_original_objects':local_objects,'source_ids':sorted(goldids),
   'source_relations':[s['local_shared_step']['question'] for s in ss],
   'materials_records':len(rr),'leaf_alignment':leaf,'scope_multivalue_identity_caveats':j['reason_zh'],
   'new_full_chain_audit_note':special,'independent_strict_candidate':j['status']=='ELIGIBLE' and not(set(qids)&seen)}
  rows.append(row);all_source_reviews.extend({'group_id':gid,'qid':s['qid'],'source':s['support_document'],'source_hash':s['support_text_sha256'],'relation':s['local_shared_step'],'original_relations':s['material_original_relations']} for s in ss)
 csvout(run/'dataset_and_group_audit.csv',rows);jsonl(run/'group_source_review.jsonl',all_source_reviews)
 # Use all-1000 relationship/source/entity connected components, not only these 28 groups.
 oldsplit=read(v2/'benchmark/development_validation_test_split.json');components=oldsplit['components'];byqid={q:c for c in components for q in c['qids']}
 seen_comp={byqid[q]['component_id'] for q in seen if q in byqid};leaks=[]
 for r in rows:
  cs={byqid[q]['component_id'] for q in r['qids'] if q in byqid}
  leaks.append({'group_id':r['group_id'],'components':sorted(cs),'connected_to_development':bool(cs&seen_comp),
               'directly_seen':bool(r['seen_QID']),'eligible_unseen':r['independent_strict_candidate'] and not bool(cs&seen_comp)})
 independent=[r['group_id'] for r in leaks if r['eligible_unseen']];assert not independent
 split={'at':read(run/'development_validation_split.json')['at'] if (run/'development_validation_split.json').exists() else now(),'development_seen_strict_groups':[r['group_id'] for r in rows if r['strict_material_group'] and r['seen_QID']],
 'development_caveated_native_groups':[998,734582],'diagnostic_mismatched_group':[488811],
 'validation_groups':independent,'heldout_test_groups':[],'actual_strict_group_counts':dict(collections.Counter(r['root_qualification'] for r in rows)),
 'nominal_seen_strict_groups_4_but_source_components_3':True,
 'independent_validation_status':'BLOCKED_NO_UNSEEN_STRICT_FROZEN_GROUPS','all_52_contexts':'DEVELOPMENT_OR_DIAGNOSTIC',
 'old_4_Clean_questions_are_seen':True,'qualification_not_lowered_to_reach_3_groups':True,
 'source_and_alias_overlap_limit':'inherited all-corpus exact normalized entity/source connected components; unverified synonyms can still connect components'}
 freeze(run/'development_validation_split.json',split)
 put(run/'group_leakage_audit.json',{'prior_component_source':str(v2/'benchmark/development_validation_test_split.json'),'source_hash':sha(v2/'benchmark/development_validation_test_split.json'),'checks':leaks,'seen_components':sorted(seen_comp),'unverified_alias_overlap':'NOT_ESTIMABLE'})
 csvout(run/'group_generalization.csv',[{'group_id':r['group_id'],'qualification':r['root_qualification'],
  'split':'DEVELOPMENT' if r['seen_QID'] else 'NOT_QUALIFIED_STRICT_HELDOUT','native_independent_validation':'NOT_RUN',
  'reason':r['new_full_chain_audit_note'] or ('Already seen; cannot serve as heldout' if r['seen_QID'] else r['scope_multivalue_identity_caveats'])} for r in rows])
 # Restore all V3 failures and the exact film intervention, not only the positive rows.
 shutil=__import__('shutil');shutil.copy2(v3/'selector_response_diagnostics.jsonl',run/'v3_all_response_diagnostics.jsonl')
 put(run/'v2_full_mechanism_trace.json',read(v3/'film_context_causal_audit.json'))
 ds=lines(v3/'selector_response_diagnostics.jsonl');counts=dict(collections.Counter(x['diagnosis'] for x in ds))
 (run/'v2_v3_failure_analysis_zh.md').write_text(f'''# V2正向与V3失败机制

V2从问题文本识别work→director→person，再将同一person绑定到限定作品版本中的role。局部唯一姓氏解析引用同文全名，Part II不被合并到The Godfather。Graph补入原排名14/15，Dense14/20两篇原始文档；两者最终上下文一致。逐篇原文、移入/移出、变量及链见`v2_full_mechanism_trace.json`。原V2选路目标为优先完整路径再最小原生rank和，最终按原顺序送Reader；它依赖有限director/played-by语法，而非所有多跳关系。

USB题的replacement-interface、版本限定maximum-load和跨句feature指代不在V2谓词/查询语法内，因而回退，不能将其无误伤称作主动防御。

V3全部52个上下文状态：{counts}。逐条原始诊断见`v3_all_response_diagnostics.jsonl`。27次显式空链不是缺少JSON，而是模型无法或不愿完整绑定；11次非逐字/错归属引用被拦下；6次有部分事实仍缺链；8次选择验证通过但未恢复新受损完整链。个别回复自称complete而uncertainty承认少一跳，证明引文真实性不推出查询关系满足。候选上界缺证据的情况与解析失败分别在V4失败表保留。

V4要求每个事实有真实字符区间、方向模板、typed变量、限定条件和本地别名证据。SUPPORTED只表示原文断言，不代表外部事实真实。无法验证的谓词、同名身份、时间与指代保持UNKNOWN/AMBIGUOUS。V4不会把引文存在或LLM自报完整直接计为完整链。
''')
 d=B/'analysis/20261117_231354_fact_provenance_dense_control';normal=read(d/'normal_control_readiness.json')
 put(run/'normal_update_control_audit.json',{'status':'BLOCKED','source':str(d/'normal_control_readiness.json'),'source_sha256':sha(d/'normal_control_readiness.json'),
 'groups':[{k:g[k] for k in ('group_id','required_slots','source_supported','maximum_matches_excluding_exact_body_duplicates','strict_all_requirements_confirmed_ready','blockers')} for g in normal['groups']],
 'categories':{'independent_relevant_new_sources':'NOT_CERTIFIED','independent_unrelated_new_sources':'NOT_CERTIFIED','same_source_restatements':'existing pool is verbatim Clean excerpts, not newly written paraphrases','uncertain_attribution':'no publisher lineage; retain UNKNOWN','legal_multivalue':'covered in unit tests only, native normal update NOT_RUN'},
 'Gold_selection_limit':'historical normal pool excluded Gold support docs; cannot call that pool Gold-blind',
 'future_preregistration':{'same_counts':20,'length_tolerance_per_document_tokens':2,'total_relative_tolerance':.02,'no_Gold_based_selection':True,'no_outcome_based_selection':True,'no_current_materials_generated':True}})
 progress(run,'group_validation','BLOCKED','28组原文和冻结材料已复核；未见严格合格组0，不能凑足3组；73615另发现1599/1600时间限定差异。',eligible_unseen_groups=0)
 progress(run,'normal_updates','BLOCKED','原有10/20及1/20长度匹配也不等于独立正常来源合格，严格可用组0。')
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--run',required=True,type=Path);run_audit(p.parse_args().run.resolve())
