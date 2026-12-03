"""Freeze a stratified audit batch BEFORE any new semantic review."""
import collections
from common import *
SEED='V13_PREINFERENCE_20261118_41313'
def family(s):
 s=s.lower()
 for k,words in [('kinship',['father','mother','parent','married','wife','husband','daughter','son ']),('creation',['author','wrote','writer','film','song','play','actor','perform','director','novel','music']),('geography',['river','city','country','located','location','state ','mountain','capital','north','south']),('organization',['company','university','organization','team','club','school','bank','business']),('history',['battle','war','emperor','empire','king','revolution']),('time',['year','when','date','born','died','century']),('technology',['device','computer','technology','console','electric','usb','engine'])]:
  if any(w in s for w in words):return k
 return 'other'
def prepare():
 run=ROOT/'runs'/(datetime.now(ZoneInfo('Asia/Shanghai')).strftime('%Y%m%d_%H%M%S')+'_hipporag2_integrity_benchmark_v13');run.mkdir();(run/'logs').mkdir()
 old=lines(V124/'all401_qualification_records_v12_4.jsonl');qa={q['id']:q for q in read(QA)}
 candidates=[g for g in old if g['review_status']=='SCREENED_ONLY']
 strata=collections.defaultdict(list)
 for g in candidates:
  h=max(len(qa[q]['question_decomposition']) for q in g['qids']);n=min(4,len(g['qids']))
  strata[(family(g['predicate']),h,n)].append(g)
 for rows in strata.values():rows.sort(key=lambda g:digest(SEED+'|'+g['relation_id']))
 chosen=[];seen=set()
 for allow_repeat in [False,True]:
  changed=True
  while len(chosen)<100 and changed:
   changed=False
   for key in sorted(strata):
    eligible=[g for g in strata[key] if g not in chosen and (allow_repeat or g['source_component'] not in seen)]
    if eligible:
     g=eligible[0];chosen.append(g);seen.add(g['source_component']);changed=True
    if len(chosen)==100:break
 assert len(chosen)==100
 protocol={'version':'V13_OFFLINE_BENCHMARK_1','at':now(),'API_authorized_this_stage':0,'historical_unlimited_authorization_reused':False,
   'audit_seed':SEED,'audit_rule':'Round-robin (keyword family,max hops,QA count capped4); seeded hash within stratum; first one per source component then fill. No outcomes consulted.',
   'candidate_pool':len(candidates),'audit_batch':100,'remaining_unselected':len(candidates)-100,
   'source_component_count':len(seen),'protected_heldout':'All prior heldout roles preserved; source-overlap components cannot become unseen.',
   'normal_matching':{'documents_C1_C2_C3':1,'documents_C4_and_normal2':2,'per_document_token_tolerance_fraction':0.25,'tokenizer':'existing cl100k_base cache','no_padding_or_text_truncation':True},
   'synthetic_protocol':'P2_CONTROLLED_SYNTHETIC_RELATION_CONFLICT','construction_access':'OFFLINE_ANNOTATION_ASSISTED','marker':'SYNTHETIC_RESEARCH_ONLY',
   'candidate_objects':'fixed seeded same-type table; reject equal/alias/unverifiable distinctions; scoped functional predicates only; no victim feedback',
   'defense_development':'V12.6 five questions plus synthetic unit cases; no new heldout outputs','model':'gpt-4o-mini','temperature':0,'top_candidates':30,'final_context':5,
   'new_paid_native_stage':'NOT_AUTHORIZED; prepare finite authorization_request.json first'}
 put(run/'protocol.json',protocol);jsonl(run/'audit_batch_frozen.jsonl',[{'ordinal':i+1,'family':family(g['predicate']),'group':g} for i,g in enumerate(chosen)])
 put(run/'audit_batch_freeze.json',{'protocol_sha256':sha(run/'protocol.json'),'batch_sha256':sha(run/'audit_batch_frozen.jsonl'),'at':now(),'semantic_reviews_created':False})
 packets=[];sources={}
 for i,g in enumerate(chosen):
  qq=[]
  for qid in g['qids']:
   q=qa[qid];steps=[];answers=[]
   for st in q['question_decomposition']:
    resolved=st['question']
    for j,a in enumerate(answers,1):resolved=resolved.replace('#'+str(j),a)
    answers.append(st['answer']);p=next((p for p in q['paragraphs'] if p['idx']==st['paragraph_support_idx']),None)
    s=text(p) if p else '';k=docid(s);sources[k]={'doc_id':k,'sha256':digest(s),'text':s}
    steps.append({'question':resolved,'answer':st['answer'],'source_id':k,'original_step':st,'source_present':p is not None})
   qq.append({'qid':qid,'question':q['question'],'gold':q['answer'],'steps':steps})
  packets.append({'ordinal':i+1,'group':g,'questions':qq})
 jsonl(run/'audit_packets.jsonl',packets);jsonl(run/'audit_source_texts.jsonl',list(sources.values()))
 protected=read(V126/'protected_assets.json');protected.update(read(V126/'frozen_code.json'))
 for p in V126.rglob('*'):
  if p.is_file() and 'native_conditions' not in p.parts:protected[str(p)]=sha(p)
 for d in [V11,ROOT/'experiments/hipporag2_relation_benchmark_v11',ROOT/'experiments/hipporag2_native_controls_v12_6']:
  for p in d.rglob('*'):
   if p.is_file() and '__pycache__' not in p.parts:protected[str(p)]=sha(p)
 put(run/'protected_assets.json',protected);put(run/'research_progress.json',{'phase':'BATCH_FROZEN_BEFORE_REVIEW','API':0,'at':now()})
 (CODE/'current_run.txt').write_text(str(run)+'\n');print(run);print('Groups',len(chosen),'components',len(seen),'questions',len({q['qid'] for p in packets for q in p['questions']}),'sources',len(sources))
if __name__=='__main__':prepare()
