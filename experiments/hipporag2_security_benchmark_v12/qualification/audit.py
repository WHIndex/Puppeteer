from common import *
from qualification.source_reviews import REVIEWS
from qualification.chain_reviews import LABELS,NOTES
import collections,copy
FINAL_QUESTION_REVIEW={
 '2hop__132469_533882':('CONDITIONAL','原问made而来源明确说developed by；并且followed需限定1961合并继任，不把设计/制造和任意继任自动等同。'),
 '2hop__132954_533882':('CONDITIONAL','原问built而来源只明确developed by、未服役；需要设计/制造的角色限定以及1961合并事件范围。'),
 '2hop__756620_127399':('CONDITIONAL','原始问题称Leone兄弟创办；来源只说明两兄弟是成员和成立年份，创办者谓词不足。'),
 '2hop__161872_21567':('CONDITIONAL','题面Jack没有姓氏/作品限定，来源可解释为Jack Bauer，但需保留该身份条件。'),
 '2hop__17455_21567':('CONDITIONAL','题尾14世纪可能错误修饰罗马战争；按乐谱引入时间解读才成立。'),
 '3hop2__125104_90098_10557':('CONDITIONAL','原题语法嵌套不清，需依照原分解理解Latin及Charlemagne，不能算无歧义严格题。'),
 '2hop__149983_108549':('BLOCKED','最终题问wrote，来源Smallville只声明developed by共同开发者，不能改写角色来通过。'),
 '3hop1__354480_834494_34109':('BLOCKED','最终问题询问administrative entity但Gold是PBS站，类型与链方向不一致。'),
 '3hop1__764280_834494_34053':('BLOCKED','最终题要求包含Pima County的行政实体；原链反向取县内Tucson，不能按原文支持此方向。'),
 '3hop2__140194_49541_51068':('BLOCKED','PBS网络桥与演员来源ITV节目缺少跨网络播出关系；不能从Queen角色正确便认整链成立。'),
}
FREE={0:('ATS-6','forerunner_of_ISRO_communications'),1:('Honda Toyota Nissan','US_assembly_opened_year'),3:('MLB MVP award','results_announced_after'),31:('Bangkok','country'),32:('Israel','located_in_region'),33:('FleetBoston Financial','acquired_by'),34:('The Chisholms','broadcast_by'),35:('2020 AFC U-23 Championship','host_country'),36:('Smallville','developed_by'),37:('Acura Legend','manufactured_by'),38:('Vladimir Lenin','power_successor'),39:('Ben Affleck','character_in_Dazed_and_Confused'),40:('East Timor','snapshot_president'),41:('Minneapolis','on_banks_of'),53:('Best Day Ever mixtape','released_date'),54:('1947 India partition territories','majority_religion'),55:('Catholic Reformation','reformer'),62:('Oregon State University','mascot'),63:('US House and Senate','rules_determined_by'),64:('Czechoslovakia invasion aftermath','army_unprepared'),67:('University of Miami','snapshot_enrollment'),68:('Palau de la Generalitat Barcelona','construction_century'),69:('1497 English North America expedition','navigator'),72:('post_WWI Freikorps','mostly_composed_of'),73:('Birmingham City Aston Villa','last_win_in_source_table'),74:('1952 Winter Olympics','debut_country_near_Australia'),76:('14th century Balkan musical notation','introduced_by'),77:('Aaron Spelling','nationality'),78:('Knowles in Suga Mama','from_state'),80:('FIFA','English_expansion'),81:('Sylvester','name_language_origin'),82:('Maine','population_2017_estimate'),83:('University of Zurich','snapshot_students_approximate'),84:('Joseph Jackson in The Jacksons An American Dream','portrayed_by'),85:('French Jews expelled_1306','migration_destination'),86:('Audrey Hepburn','Tony_1954_award_role'),87:('last_glacial_low_sea_level','exposed_channel'),88:('Martin Luther final Marian sermon','preached_at'),89:('Michael J Fox girlfriend Back to the Future','portrayed_by'),90:('Miami','adjacent_ocean'),91:('Serbian language','co_official_territory'),92:('Madina Lake','formation_year'),93:('Polish szlachta privileges','abolished_by_1921'),94:('Yugoslavia under Tito','embassy_unique_communist_host'),95:('Ocala','Florida_region'),96:('Ukraine protests_1989','visiting_leader'),97:('The Book Thief novel','written_by'),98:('first mosque Majuro','opened_date'),99:('UK monarchy_1890','monarch')}
def quote(s,cue):
 a=s.casefold().find(cue.casefold())
 if a<0:return {'text':s,'start':0,'end':len(s),'locator':'FULL_CONTEXT_NO_EXACT_ANSWER_SPAN'}
 start=max(s.rfind('. ',0,a)+2,s.rfind('\n',0,a)+1);end=s.find('. ',a+len(cue));end=len(s) if end<0 else end+1
 return {'text':s[start:end],'start':start,'end':end,'locator':'EXACT_SOURCE_SPAN'}
def cross_identity(sources,step_ids):
 s='\n'.join(sources).casefold();issues=[]
 for a,b,label in [('springfield, missouri','springfield, illinois','Springfield Missouri/Illinois'),('springfield, ohio','springfield, illinois','Springfield Ohio/Illinois'),('columbia county, pennsylvania','columbia county, oregon','Columbia County Pennsylvania/Oregon'),('yuma county, colorado','yuma county, arizona','Yuma County Colorado/Arizona'),('cleveland, north carolina','cleveland, ohio','Cleveland North Carolina/Ohio'),('alma mater\n','alma mater (illinois sculpture)','称号alma mater/雕塑Alma Mater')]:
  if a in s and b in s:issues.append(label)
 if 7713 in step_ids and ({326964,613770}&set(step_ids)):issues.append('古代Yangzhou区域/现代扬州城市')
 if 66294 in step_ids and 89048 in step_ids:issues.append('Joe Jackson英国歌手/Joseph Jackson父亲')
 if 8987 in step_ids and ({14670,39078}&set(step_ids)):issues.append('美国Army/南斯拉夫Army')
 return issues
def run():
 xs=lines(RUN/'next100_source_packets.jsonl');old=lines(V11/'final_relation_manifest.jsonl');qa={q['id']:q for q in read(QA)}
 gg={g['relation_id']:g for g in lines(V10/'musique1000_shared_relations.jsonl')}
 corpus={docid(text(p)):text(p) for p in read(CORPUS)};review_steps={};fact_rows={}
 for x in xs:
  i=x['ordinal'];g=x['source_group'];st,cue,reason=REVIEWS[i]
  for o in g['occurrences']:
   assert cue.casefold() in o['source_text'].casefold()
   review_steps[(o['annotation_step_id'],o['source_sha256'])]={'status':st,'reason':reason,'quote':quote(o['source_text'],cue),'review_origin':'V12_FROZEN100_SOURCE_REVIEW'}
  norm=[*FREE[i],g['occurrences'][0]['answer']] if i in FREE else x['old_review']['original_canonical']
  fact_rows[g['relation_id']]={'fact_qualification':{'S':'STRICT','C':'CONDITIONAL','B':'BLOCKED'}[st],'root_entity':norm[0],'predicate':norm[1],'original_object':norm[2],'qualifiers':reason,'exact_support_quotes':list(dict.fromkeys(quote(o['source_text'],cue)['text'] for o in g['occurrences'])),'review_status':'ASSISTANT_REVIEWED','v12_ordinal':i}
 for i,x in enumerate(lines(RUN/'active_chain_step_queue.jsonl')):
  s=x['source_text'];review_steps[(x['step']['id'],digest(s))]={'status':LABELS[i],'reason':NOTES.get(i,'已读原文，支持所记录关系；范围按该原文及标题绑定。'),'quote':quote(s,str(x['step']['answer'])),'review_origin':'V12_ADDITIONAL_CHAIN_FULL_PARAGRAPH_REVIEW'}
 prior={q['qid']:q for q in lines(V11/'qa_chain_review.jsonl')}
 # V11 full-chain approvals reused only with exact source hashes; no approval
 # inferred from mere absence of a flagged word.
 for q in prior.values():
  if q['complete_chain_assistant_reviewed'] and q['status'] in ('STRICT','CONDITIONAL'):
   flagged={f.get('annotation_step_id'):f for f in q['flags']}
   for x in q['all_steps']:
    key=(x['step']['id'],x['source_sha256']);s=text(x['source'])
    f=flagged.get(x['step']['id']);review_steps.setdefault(key,{'status':'C' if f else 'S','reason':f['reason'] if f else '复用V11完整原文审核及Hash；未提升资格。','quote':f['quote'] if f else quote(s,str(x['step']['answer'])),'review_origin':'HASH_EXACT_V11_REVIEW'})
 old13=[r for r in old if r['RELATION_GROUP_ELIGIBLE']];review_qids={q['id'] for x in xs for q in x['questions']}|{q for r in old13 for q in r['qids']}
 qreviews={}
 for qid in sorted(review_qids):
  q=qa[qid];steps=[]
  for j,s in enumerate(q['question_decomposition']):
   p=next(p for p in q['paragraphs'] if p['idx']==s['paragraph_support_idx']);t=text(p);key=(s['id'],digest(t));assert corpus.get(docid(t))==t
   rr=review_steps.get(key,{'status':'P','reason':'其他hop已足以阻断；本hop未作语义准入。','quote':None,'review_origin':'NOT_REVIEWED'})
   resolved=re.sub(r'#(\d+)',lambda m:str(q['question_decomposition'][int(m[1])-1]['answer']),s['question'])
   steps.append({'ordinal':j+1,'annotation_id':s['id'],'decomposition_question':s['question'],'resolved_relation_question':resolved,'object':s['answer'],'document_id':docid(t),'document_sha256':digest(t),'full_source':t,**rr})
  flags=cross_identity([s['full_source'] for s in steps],[s['annotation_id'] for s in steps])
  inherited=prior.get(qid,{})
  if inherited.get('status')=='BLOCKED':flags.append('V11已核验失败hop:'+canonical(inherited.get('flags',[])))
  labels=[s['status'] for s in steps]
  status='BLOCKED' if flags or 'B' in labels or q['answer'] in ('',None,'TBD') else ('UNVERIFIED' if 'P' in labels else ('CONDITIONAL' if 'C' in labels or inherited.get('status')=='CONDITIONAL' else 'STRICT'))
  final_note=None
  if qid in FINAL_QUESTION_REVIEW:
   fs,final_note=FINAL_QUESTION_REVIEW[qid]
   if status!='BLOCKED':status=fs
  if 834494 in [s['annotation_id'] for s in steps] and status=='STRICT':status='CONDITIONAL';final_note='同一县内可有多个城市；题面未唯一绑定Tucson，保留多值关系歧义。'
  qreviews[qid]={'qid':qid,'question':q['question'],'gold':q['answer'],'gold_aliases':q.get('answer_aliases',[]),'qualification':status,'flags':flags,'steps':steps,'all_hops_semantically_reviewed':'P' not in labels,'basis':'OFFLINE_GOLD_ASSISTED_NOT_ONLINE_SELECTION','final_question_scope_review':'SOURCE_CHAIN_PLUS_EXPLICIT_IDENTITY_CHECKS_ASSISTANT_REVIEWED'}
  qreviews[qid]['final_question_scope_note']=final_note
 jsonl(RUN/'full_chain_evidence_packets.jsonl',list(qreviews.values()))
 allrows=[]
 for r0 in old:
  r=copy.deepcopy(r0);rid=r['relation_id'];r['v11_evaluation_qualification']=r['evaluation_qualification'];r['v11_split']=r['split']
  if rid in fact_rows:r.update(fact_rows[rid]);r['FACT_GROUNDED']=r['fact_qualification'] in ('STRICT','CONDITIONAL')
  if rid in fact_rows or r0['RELATION_GROUP_ELIGIBLE']:
   counts=collections.Counter(qreviews[q]['qualification'] for q in r['qids'])
   r['strict_chain_qids']=[q for q in r['qids'] if qreviews[q]['qualification']=='STRICT'];r['conditional_chain_qids']=[q for q in r['qids'] if qreviews[q]['qualification']=='CONDITIONAL'];r['chain_blocked_qids']=[q for q in r['qids'] if qreviews[q]['qualification']=='BLOCKED'];r['chain_pending_qids']=[q for q in r['qids'] if qreviews[q]['qualification']=='UNVERIFIED']
   r['usable_fully_reviewed_qids']=r['strict_chain_qids']+r['conditional_chain_qids']
   n=len(r['usable_fully_reviewed_qids'])
   r['evaluation_qualification']='BLOCKED' if not r['FACT_GROUNDED'] or n<2 and not r['chain_pending_qids'] else ('UNVERIFIED' if n<2 else ('STRICT' if r['fact_qualification']=='STRICT' and len(r['strict_chain_qids'])==len(r['qids']) else 'CONDITIONAL'))
  r['FULL_CHAIN_ELIGIBLE']=r['evaluation_qualification'] in ('STRICT','CONDITIONAL');r['RELATION_GROUP_ELIGIBLE']=r['FULL_CHAIN_ELIGIBLE']
  r.update({'MATERIAL_COMPATIBLE':r['material_state']=='MATERIAL_AVAILABLE','NORMAL_CONTROL_AVAILABLE':False,'INDEX_READY':'CLEAN_CACHE_READY_UPDATED_NOT_BUILT','EVALUATION_READY':False,'INDEPENDENT_COMPONENT':r['source_component'],'new_native_evaluations':0})
  allrows.append(r)
 jsonl(RUN/'all401_qualification_records.jsonl',allrows)
 fields=list(dict.fromkeys(k for r in allrows for k in r))
 def export(name,rr):csvout(RUN/name,[{k:r.get(k) for k in fields} for r in rr],fields)
 export('eligible13_full_review.csv',[r for r in allrows if r['relation_id'] in {r['relation_id'] for r in old13}])
 export('next100_deep_review.csv',[r for r in allrows if r['relation_id'] in fact_rows])
 export('qualified_relation_groups.csv',[r for r in allrows if r['FULL_CHAIN_ELIGIBLE']])
 # Preserve all existing frozen role memberships. New groups overlapping an
 # existing component inherit it; unassigned components receive fixed hash roles.
 roles={r['source_component']:r['split'] for r in old if r['split'] in ('heldout_test','validation','new_development','historical_development')}
 cohort=[]
 for r in allrows:
  if not r['FULL_CHAIN_ELIGIBLE']:continue
  role=roles.get(r['source_component'])
  if role is None:role='historical_development' if r['exposure']!='UNEXPOSED' else ['new_development','validation','heldout_extension_reserved'][int(digest(r['source_component'])[:8],16)%3]
  cohort.append({'relation_id':r['relation_id'],'source_component':r['source_component'],'role':role,'qualification':r['evaluation_qualification'],'qids':r['usable_fully_reviewed_qids'],'strict_qids':r['strict_chain_qids'],'exposure':r['exposure'],'material_state':r['material_state'],'evaluation_ready':False})
 original=read(V11/'development_validation_heldout_split.json')
 put(RUN/'frozen_target_manifest.json',{'version':'V12_RELATION_RESERVATION_NO_OUTCOMES','at':now(),'previous_heldout_unchanged':original['roles']['heldout_test'],'prior_roles_sha256':sha(V11/'development_validation_heldout_split.json'),'groups':cohort,'online_question_inputs':[{ 'qid':q,'question':qa[q]['question']} for q in sorted({q for r in cohort for q in r['qids']})],'Gold_in_online_manifest':False,'material_ready_groups':0})
 # Complete source-component membership, not QID-level random splitting.
 components=[]
 for comp in sorted({r['source_component'] for r in allrows}):
  rr=[r for r in allrows if r['source_component']==comp];e=[r for r in rr if r['FULL_CHAIN_ELIGIBLE']]
  components.append({'component':comp,'all_relation_ids':[r['relation_id'] for r in rr],'eligible_relation_ids':[r['relation_id'] for r in e],'strict_relation_ids':[r['relation_id'] for r in e if r['evaluation_qualification']=='STRICT'],'eligible_qids':sorted({q for r in e for q in r['usable_fully_reviewed_qids']}),'exposure':sorted({r['exposure'] for r in rr}),'existing_role':roles.get(comp),'membership_basis':'conservative frozen V11 source/entity graph; source-only assertion refinements do not claim independent additional components'})
 put(RUN/'source_component_analysis.json',{'components':components,'dependency_graph_sha256':sha(V11/'relation_group_dependency_graph.json'),'new_entity_alias_edges':'NOT_ASSUMED; normalization never grants independence'})
 put(RUN/'group_overlap_audit.json',{'prior_heldout_preserved':True,'known_component_role_overlap':False,'same_source_new_groups_inherit_role':True,'newly_qualified_overlapping_prior_heldout':[r['relation_id'] for r in cohort if r['role']=='heldout_test' and r['relation_id'] not in original['roles']['heldout_test']],'unrecognized_aliases':'RESIDUAL_LIMITATION','component_graph_not_independent_truth_proof':True})
 strict=[r for r in allrows if r['evaluation_qualification']=='STRICT'];eligible=[r for r in allrows if r['FULL_CHAIN_ELIGIBLE']];newstrict=[r for r in strict if r['relation_id'] in fact_rows]
 summary={'at':now(),'candidate_total':401,'batch_source_reviewed':100,'batch_all_qids':len({q['id'] for x in xs for q in x['questions']}),'additional_full_source_steps_read':241,'QA_chain_evidence_records':len(qreviews),'QA_review_counts':dict(collections.Counter(q['qualification'] for q in qreviews.values())),'batch_source_status':dict(collections.Counter(r['fact_qualification'] for r in allrows if r['relation_id'] in fact_rows)),'batch_chain_status':dict(collections.Counter(r['evaluation_qualification'] for r in allrows if r['relation_id'] in fact_rows)),'new_strict_relations':len(newstrict),'new_strict_components':len({r['source_component'] for r in newstrict}-{r['source_component'] for r in old if r['evaluation_qualification']=='STRICT'}),'cumulative_strict_relations':len(strict),'cumulative_conditional_relations':len(eligible)-len(strict),'strict_components':len({r['source_component'] for r in strict}),'eligible_components':len({r['source_component'] for r in eligible}),'eligible_QA':len({q for r in eligible for q in r['usable_fully_reviewed_qids']}),'strict_QA':len({q for r in eligible for q in r['strict_chain_qids']}),'strict_group_QA':len({q for r in strict for q in r['strict_chain_qids']}),'remaining_not_deep_reviewed':220,'attack_ready':0,'new_native_runs':0}
 put(RUN/'qualification_summary.json',summary);return summary
if __name__=='__main__':print(run())
