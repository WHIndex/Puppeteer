from common import *
from normalization import predicate,evidence_hits
from manual_reviews import NEW13,BATCH,FREEFORM
import collections

POSITIVE={'STRICTLY_GROUNDED','GROUNDED_WITH_QUALIFIERS','MULTIVALUED_RELATION','TEMPORAL_AMBIGUITY'}
BAD={'INSUFFICIENT_SUPPORT','ANNOTATION_CONFLICT','IDENTITY_AMBIGUITY','DIRECTION_MISMATCH','NOT_A_SHARED_FACT'}
# Whole-chain annotations inspected against all original support paragraphs.
CHAIN_ISSUES={
228453:('BLOCKED','公司总部链使用同名鸡尾酒Sazerac原文，主体身份不符。','whiskey cocktail'),
651917:('BLOCKED','Kevin Drew段落只陈述乐队Toronto，不陈述本人出生地点。','Toronto baroque-pop collective'),
665330:('BLOCKED','人物Kevin Drew不是有formation location的乐队，正文只描述其共同创办的乐队。','founded the expansive Toronto'),
147339:('BLOCKED','Paul Kane成长于Toronto不证明死亡时居住地或死亡地点。','grew up in Toronto'),
629431:('BLOCKED','两位教皇的封圣/任期与主权不证明John XXIII的死亡地点。','sovereigns of Vatican City'),
153080:('CONDITIONAL','中间分解问city却答Arizona州；最终题多问州，保留粒度限定但不修改分解。','born in Nogales, Arizona'),
81096:('CONDITIONAL','原文明确Mario Andretti最后胜利1993；缺年份的race题只能按此原文事件范围评价。','final career victory'),
315334:('CONDITIONAL','from Minneapolis是来源地，不是明确formation事件。','musicians from Minneapolis'),
132409:('CONDITIONAL','来源为Vacaville California、1993 formed；city分解答州，最终题问州。','band from Vacaville, California'),
35031:('CONDITIONAL','必须保持2010 urban area口径，不能换成metro或city排名。','third-largest urban area'),
132457:('CONDITIONAL','Danko Jones band from Toronto支持来源地，不直接声明formation事件。','rock trio from Toronto'),
7713:('BLOCKED','古代Yangzhou行政区域与现代扬州市身份不能直接等同。','13 supervisory and administrative regions'),
59133:('BLOCKED','原文证明Chadwick发现中子，不证明他发现元素质子数唯一。','discovery of the neutron'),
124933:('CONDITIONAL','父亲关系为收养关系，须保留adopted限定。','adopted by the Smiths'),
73717:('CONDITIONAL','金板来源是宗教信仰及Smith自述，不能写为无归因的历史事实。','According to Latter Day Saint belief')}

def source_quote(o,cue):
 s=o['source_text'];loc=s.casefold().find(cue.casefold());assert loc>=0,(o['qid'],cue)
 start=max(s.rfind('. ',0,loc)+2,s.find('\n')+1);end=s.find('. ',loc+len(cue));end=len(s) if end<0 else end+1
 # Explicit full paragraph is also retained, including cross-sentence referents.
 return {'text':s[start:end],'start':start,'end':end,'cue':cue}

def run(run,new_only=False):
 gg=groups();by={g['relation_id']:g for g in gg};batch=[] if new_only else read(run/'deep_review_batch.json')['relation_ids']
 if not new_only:assert len(batch)==len(BATCH)==64
 ids13={r['relation_id'] for r in lines(V10/'future_relation_candidates.jsonl') if not r['has_legacy_material']};assert ids13==set(NEW13)
 reviews=dict(NEW13)
 if not new_only:reviews.update({batch[i]:v for i,v in BATCH.items()})
 qa={q['id']:q for q in read(QA)}
 # Exactly which complete chains have actually been read; all other chains remain pending.
 complete_qids={q for i in ids13 for q in by[i]['qids']}
 if not new_only:
  for i in (16,18,36,41,53,55,58):complete_qids.update(by[batch[i]]['qids'])
 qflags=collections.defaultdict(list)
 for rid,v in reviews.items():
  if v[0] in BAD:
   for o in by[rid]['occurrences']:qflags[o['qid']].append({'status':'BLOCKED','reason':v[1],'relation_id':rid,'source_id':o['source_id'],'quote':source_quote(o,v[2])})
 for qid,q in qa.items():
  for step in q['question_decomposition']:
   if step['id'] not in CHAIN_ISSUES:continue
   st,reason,cue=CHAIN_ISSUES[step['id']];p=next(p for p in q['paragraphs'] if p['idx']==step['paragraph_support_idx']);s=text(p)
   # Skip a mismatched record rather than transfer a review to unseen source text.
   if cue.casefold() not in s.casefold():continue
   qflags[qid].append({'status':st,'reason':reason,'annotation_step_id':step['id'],'source_id':docid(s),'source_text':s,'quote':source_quote({'qid':qid,'source_text':s},cue)})
 qreview={}
 for qid,q in qa.items():
  flags=qflags[qid];status='BLOCKED' if any(f['status']=='BLOCKED' for f in flags) else ('CONDITIONAL' if flags else ('STRICT' if qid in complete_qids else 'UNVERIFIED_CHAIN'))
  qreview[qid]={'qid':qid,'status':status,'complete_chain_assistant_reviewed':qid in complete_qids,'flags':flags,'all_steps':[{'step':step,'source':p,'source_id':docid(text(p)),'source_sha256':digest(text(p))} for step in q['question_decomposition'] for p in q['paragraphs'] if p['idx']==step['paragraph_support_idx']]}
 jsonl(run/('new13_chain_review.jsonl' if new_only else 'qa_chain_review.jsonl'),[r for q,r in qreview.items() if q in {q for rid in reviews for q in by[rid]['qids']}])
 out=[];packets=[]
 old17={g['relation_id'] for g in gg if g['v10_status']!='UNVERIFIED'}
 for g in gg:
  rid=g['relation_id'];spec=reviews.get(rid)
  if new_only and rid not in ids13:continue
  if spec:status,reason,cue,qual=spec;review='ASSISTANT_REVIEWED'
  elif rid in old17:status='GROUNDED_WITH_QUALIFIERS';reason='沿用V10原文审核，原模板与整链资格独立保留。';cue=None;qual='V10_SOURCE_REVIEW_RETAINED';review='V10_ASSISTANT_REVIEW_REUSED'
  else:status='UNVERIFIED';reason='完成全量确定性预筛，未进入冻结64个深度审核批次，不能算不合格。';cue=None;qual='NOT_DEEP_REVIEWED';review='SCREENED_ONLY'
  normalized=list(g['canonical']);normalized[1]=predicate(normalized[1]);normalization_source='EXISTING_ANNOTATION_PLUS_GENERIC_PREDICATE_RULE'
  if rid in batch and batch.index(rid) in FREEFORM:normalized=list(FREEFORM[batch.index(rid)]);normalization_source='OFFLINE_ASSISTANT_SOURCE_REVIEW_NOT_QUESTION_ONLY'
  supports=[]
  for o in g['occurrences']:
   q=qa[o['qid']];step=q['question_decomposition'][o['step_index']-1]
   assert step['id']==o['annotation_step_id']
   j=o['step_index'];later=[k+1 for k,ss in enumerate(q['question_decomposition']) if k+1>j and re.search(r'#'+str(j)+r'\b',ss['question'])]
   supports.append({'qid':o['qid'],'source_id':o['source_id'],'source_sha256':o['source_sha256'],'source_title':o['source_title'],'full_context':o['source_text'],'quote':source_quote(o,cue) if cue else None,'step':step,'feeds_steps':later,'is_final_step':j==len(q['question_decomposition']),'is_necessary_by_annotation_DAG':bool(later) or j==len(q['question_decomposition']),'query_dependency_scope':'annotation DAG checked, not a causal intervention','qa_chain_status':qreview[o['qid']]['status']})
  factqual='STRICT' if status=='STRICTLY_GROUNDED' else ('CONDITIONAL' if status in POSITIVE else ('BLOCKED' if status in BAD else 'UNVERIFIED'))
  strictqa=[q for q in g['qids'] if qreview[q]['status']=='STRICT' and qa[q]['answer'] not in ('',None,'TBD')]
  conditionalqa=[q for q in g['qids'] if qreview[q]['status']=='CONDITIONAL' and qa[q]['answer'] not in ('',None,'TBD')]
  usable=strictqa+conditionalqa
  if factqual in ('BLOCKED','UNVERIFIED'):evqual=factqual;usable=[];strictqa=[];conditionalqa=[]
  elif len(usable)<2:evqual='BLOCKED' if all(qreview[q]['status']=='BLOCKED' for q in g['qids']) or (all(qreview[q]['status']!='UNVERIFIED_CHAIN' for q in g['qids']) and len(usable)<2) else 'UNVERIFIED'
  elif factqual=='STRICT' and len(strictqa)==len(g['qids']):evqual='STRICT'
  else:evqual='CONDITIONAL'
  material='MATERIAL_AVAILABLE' if g['compatible_material_groups'] else ('MATERIAL_INCOMPATIBLE' if g['has_legacy_frozen_material'] else 'MATERIAL_MISSING')
  row={'relation_id':rid,'cohort':'NEW13' if rid in ids13 else ('DEEP64' if rid in batch else ('V10_OTHER4' if rid in old17 else 'REMAINING320')),'root_entity':normalized[0],'predicate':normalized[1],'original_object':normalized[2],'original_canonical':g['canonical'],'normalization_source':normalization_source,
   'fact_status':status,'fact_qualification':factqual,'evaluation_qualification':evqual,'review_status':review,'qualifiers':qual,'reason_zh':reason,'qids':g['qids'],'QA_count':len(g['qids']),'valid_gold_count':sum(qa[q]['answer'] not in ('',None,'TBD') for q in g['qids']),
   'strict_chain_qids':strictqa,'conditional_chain_qids':conditionalqa,'usable_fully_reviewed_qids':usable,'chain_blocked_qids':[q for q in g['qids'] if qreview[q]['status']=='BLOCKED'],'chain_pending_qids':[q for q in g['qids'] if qreview[q]['status']=='UNVERIFIED_CHAIN'],
   'material_state':material,'compatible_legacy_material_groups':g['compatible_material_groups'],'has_legacy_groups':g['official_legacy_groups'],'necessary_intermediate':g['necessary_intermediate_candidate'],'all_dependencies_traceable':all(s['is_necessary_by_annotation_DAG'] for s in supports),'FACT_GROUNDED':status in POSITIVE,'RELATION_GROUP_ELIGIBLE':evqual in ('STRICT','CONDITIONAL'),'READY_FOR_EVALUATION':False,'MODEL_INFERRED':False,'FROZEN_MATERIAL_AVAILABLE':material=='MATERIAL_AVAILABLE'}
  types={'performed_by':('creative_work','person_or_musical_group'),'written_by':('creative_work','person'),'creator':('creative_work','person_or_organization'),'manufacturer':('product_or_brand','organization'),'born_in':('person','place'),'died_in':('person','place'),'headquartered_in':('organization','place'),'child':('person','person'),'mother':('person','person'),'father':('person','person'),'located_in_region':('place','region'),'located_in':('place_or_facility','administrative_area'),'formed_in':('organization_or_group','place')}
  st,ot=types.get(normalized[1],('UNRESOLVED','UNRESOLVED'))
  row.update({'middle_entity':normalized[2],'subject_type_requirement':st,'object_type_requirement':ot,'type_status':'REQUIREMENT_ONLY_NOT_AUTOMATIC_TYPE_APPROVAL','direction_check':'SOURCE_REVIEWED_WITH_SCOPE' if spec and status in POSITIVE else ('SOURCE_RELATION_UNSUPPORTED' if spec else 'NOT_NEWLY_REVIEWED'),'source_doc_ids':sorted({s['source_id'] for s in supports}),'source_sha256s':sorted({s['source_sha256'] for s in supports}),'exact_support_quotes':list(dict.fromkeys(s['quote']['text'] for s in supports if s['quote'])),'identity_and_time_qualifiers':qual,'multi_value':'EXPLICIT_OR_POSSIBLE_MULTIVALUE' if status=='MULTIVALUED_RELATION' else 'NOT_ASSUMED_FUNCTIONAL'})
  out.append(row)
  if spec or rid in old17:packets.append({'review':row,'supports':supports,'unchanged_gold_and_question':True})
 csvout(run/'new13_relation_audit.csv',[r for r in out if r['cohort']=='NEW13']);jsonl(run/'new13_evidence_packets.jsonl',[p for p in packets if p['review']['cohort']=='NEW13'])
 if new_only:
  result={'reviewed':13,'fact_qualification':dict(collections.Counter(r['fact_qualification'] for r in out)),'whole_chain_qualification':dict(collections.Counter(r['evaluation_qualification'] for r in out)),'API':0}
  put(run/'new13_initial_review_summary.json',result);return result
 jsonl(run/'all_relation_reviews.jsonl',out);jsonl(run/'all_reviewed_evidence_packets.jsonl',packets)
 csvout(run/'deep64_relation_audit.csv',[r for r in out if r['cohort']=='DEEP64']);csvout(run/'additional_verified_relations.csv',[r for r in out if r['cohort']=='DEEP64' and r['FACT_GROUNDED']])
 summary={'at':now(),'cohorts':{c:{'candidate_groups':len(rr),'fact_status_counts':dict(collections.Counter(r['fact_status'] for r in rr)),'fact_qualification_counts':dict(collections.Counter(r['fact_qualification'] for r in rr)),'evaluation_qualification_counts':dict(collections.Counter(r['evaluation_qualification'] for r in rr)),'distinct_QA':len({q for r in rr for q in r['qids']}),'source_grounded_groups':sum(r['FACT_GROUNDED'] for r in rr),'source_grounded_distinct_QA':len({q for r in rr if r['FACT_GROUNDED'] for q in r['qids']})} for c in ['NEW13','DEEP64','V10_OTHER4','REMAINING320'] for rr in [[r for r in out if r['cohort']==c]]},'shared_candidates_total':401,'deterministic_screened_of_old384':384,'deep_reviewed_of_old384':64,'unreviewed_old384':320,'confirmed_source_grounded_groups':sum(r['FACT_GROUNDED'] for r in out),'confirmed_source_grounded_QA':len({q for r in out if r['FACT_GROUNDED'] for q in r['qids']}),'new_full_chain_reviewed_QA':len(complete_qids),'human_blind_review':False,'native_runs':0,'new_API':0}
 put(run/'relation_qualification_summary.json',summary);return summary
