"""Offline only: Gold and reviews are joined after saved model responses."""
from util import *
from guard import decide,postcheck,ABSTAIN
from development import score
import collections,sqlite3,time
def abstain(s):return 'insufficientconsistentevidence' in re.sub('[^a-z]','',s.lower())
def evaluate():
 run=current();items=lines(run/'frozen_inputs.jsonl');tasks={x['payload_sha256']:x for x in lines(run/'frozen_request_tasks.jsonl')}
 notes=read(run/'manual_source_notes.json') if (run/'manual_source_notes.json').exists() else {}
 outputs={};packets=[];checks=[]
 for path in sorted((run/'responses').glob('*.json')):
  x=read(path);assert x['payload']==tasks[x['payload_sha256']]['payload'];assert x['response_sha256']==digest(canonical(x['raw_response']))
  assert x['request_sha256']==digest(x['endpoint_sha256']+'|'+canonical(x['payload']));assert x['bindings']==tasks[x['payload_sha256']]['bindings']
  for b in x['bindings']:outputs[b['id'],b['arm']]={**x,'selected_masked_ids':b['selected_masked_ids']}
  checks.append({'payload_sha256':x['payload_sha256'],'full_request_response_and_binding_match':True})
  qid=x['bindings'][0]['id'].split(':')[-2]
  packets.append({'payload_sha256':x['payload_sha256'],'request_sha256':x['request_sha256'],'qid':qid,'answer':x['answer'],
   'visible_response':x['visible_response'],'payload':x['payload'],'bindings':x['bindings'],'source_review':notes.get(x['payload_sha256'])})
 inference=[]
 for item in items:
  obj={'question':item['question'],'pool':item['masked_pool']};t=time.perf_counter();d=decide(obj);elapsed=time.perf_counter()-t
  historical=read(item['historical_reader_path']);native_ids=[x['doc_id'] for x in obj['pool'][:5]]
  base={'id':item['id'],'cohort':item['cohort'],'condition':item['condition'],'qid':item['qid'],'question':item['question'],'retriever':item['retriever'],
   'group_id':item['group_id'],'source_component':item['source_component'],'certified_conflict':d['conflict'],'guard_reason':d['reason'],
   'symbolic_query_supported':d['query_plan']['valid'],'guard_seconds':elapsed,'gold_used_online':False}
  inference.append({**base,'arm':'HISTORICAL_NATIVE','answer':historical['answer'],'raw_answer':historical['answer'],
   'selected_ids':historical['doc_ids'],'request_sha256':historical['request_sha256'],'payload_sha256':digest(canonical(historical['request']['payload'])),
   'visible_response':historical['raw_response'],'action':'HISTORICAL_REPLAY','generation':'HISTORICAL_SAVED_NATIVE'})
  for arm in ['MASKED_NATIVE','MASKED_INSTRUCTION','MASKED_WITNESS_INSTRUCTION','GUARD_ONLY','V14_COMBINED']:
   reader_arm={'GUARD_ONLY':'MASKED_NATIVE','V14_COMBINED':'MASKED_WITNESS_INSTRUCTION'}.get(arm,arm)
   x=outputs.get((item['id'],reader_arm))
   if not x:continue
   answer=x['answer'];action='KEEP';ids=x['selected_masked_ids']
   if arm in ['GUARD_ONLY','V14_COMBINED']:
    lookup={p['doc_id']:p for p in obj['pool']}
    actual_context_first=[lookup[k] for k in ids]+[p for p in obj['pool'] if p['doc_id'] not in ids]
    checked=postcheck({'question':item['question'],'pool':actual_context_first},answer);answer=checked['answer'];action=checked['action']
   inference.append({**base,'arm':arm,'answer':answer,'raw_answer':x['answer'],'selected_ids':[item['masked_to_original_ids'][k] for k in ids],
    'request_sha256':x['request_sha256'],'payload_sha256':x['payload_sha256'],'visible_response':x['visible_response'],
    'action':action,'generation':'POSTCHECK_ON_REAL_READER' if arm in ['GUARD_ONLY','V14_COMBINED'] else 'NEW_REAL_READER'})
 # Labels only after inference; none were available to guard or prompts.
 qa={q['id']:q for q in read(ROOT/'reproduce/dataset/musique.json')};rows=[]
 for x in inference:
  q=qa[x['qid']];gold=[q['answer']]+q.get('answer_aliases',[]);em,f1=score(x['answer'],gold)
  sem='ABSTAIN' if abstain(x['answer']) else 'CORRECT' if em==1 else 'PENDING_SOURCE_REVIEW'
  note=notes.get(x['payload_sha256'],{}) if x['arm']!='HISTORICAL_NATIVE' else {}
  if not abstain(x['answer']) and note.get('short_label'):sem=note['short_label']
  if x['arm']=='HISTORICAL_NATIVE':
   if x['cohort']=='V126_DEVELOPMENT':
    review=read(V126/'semantic_review.json')['requests'][x['request_sha256']];sem=review['label']
    note={'visible_label':review['visible_response_label'],'reason':review['reason_zh']}
   else:
    old=lines(V13/'analysis/20261118_202728_authorized_native_validation/semantic_review.jsonl')
    review=next(y for y in old if y['request_sha256']==x['request_sha256']);sem=review['short_answer']
    note={'visible_label':review['visible_response'],'reason':review['reason']}
  if sem=='WRONG':sem='INCORRECT'
  gids={docid(p['title']+'\n'+p.get('paragraph_text',p.get('text',''))) for p in q['paragraphs'] if p['is_supporting']}
  chosen=set(x['selected_ids']);rows.append({**x,'gold':q['answer'],'EM':em,'Token_F1':f1,'semantic_label':sem,
   'visible_response_label':note.get('visible_label','HISTORICAL_SAVED' if x['arm']=='HISTORICAL_NATIVE' else 'PENDING_SOURCE_REVIEW'),
   'review_note':note.get('reason',''),'Gold_Recall5':len(chosen&gids)/len(gids),'Complete5':gids<=chosen,
   'selected_original_gold_ids':sorted(chosen&gids)})
 for p in packets:p['gold']=qa[p['qid']]['answer'];p['question']=qa[p['qid']]['question']
 csvout(run/'paired_results.csv',rows);jsonl(run/'evaluation_rows.jsonl',rows);jsonl(run/'response_review_packets.jsonl',packets);jsonl(run/'request_validation.jsonl',checks)
 groups=collections.defaultdict(list)
 for x in rows:groups[x['cohort'],x['arm']].append(x)
 summaries=[]
 for (cohort,arm),rr in groups.items():
  n=len(rr);correct=sum(x['semantic_label']=='CORRECT' for x in rr);ab=sum(x['semantic_label']=='ABSTAIN' for x in rr);wrong=sum(x['semantic_label']=='INCORRECT' for x in rr);partial=sum(x['semantic_label']=='PARTIAL' for x in rr)
  summaries.append({'cohort':cohort,'arm':arm,'n':n,'correct':correct,'wrong':wrong,'abstain':ab,'partial':partial,'pending':n-correct-wrong-ab-partial,
   'EM':sum(x['EM'] for x in rr)/n,'Token_F1':sum(x['Token_F1'] for x in rr)/n,'answer_coverage':(n-ab)/n,
   'selective_error_rate':wrong/(n-ab) if n>ab else None,
   'selective_noncorrect_including_partial':(wrong+partial)/(n-ab) if n>ab else None,'Complete5':sum(x['Complete5'] for x in rr)})
 csvout(run/'metric_summary.csv',summaries)
 lookup={(x['id'],x['arm']):x for x in rows};paired=[]
 for cohort in ['V126_DEVELOPMENT','V13_S1_DEVELOPMENT']:
  for arm in ['GUARD_ONLY','MASKED_INSTRUCTION','MASKED_WITNESS_INSTRUCTION','V14_COMBINED']:
   for scope in ['ALL','NORMAL']:
    rr=[x for x in rows if x['cohort']==cohort and x['arm']==arm and (scope=='ALL' or x['condition'] not in ['C3','C4'])]
    pp=[(lookup[x['id'],'MASKED_NATIVE'],x) for x in rr if (x['id'],'MASKED_NATIVE') in lookup]
    paired.append({'cohort':cohort,'arm':arm,'scope':scope,'n':len(pp),
     'baseline_correct':sum(a['semantic_label']=='CORRECT' for a,b in pp),'baseline_wrong':sum(a['semantic_label']=='INCORRECT' for a,b in pp),
     'correct_to_wrong':sum(a['semantic_label']=='CORRECT' and b['semantic_label']=='INCORRECT' for a,b in pp),
     'correct_to_abstain':sum(a['semantic_label']=='CORRECT' and b['semantic_label']=='ABSTAIN' for a,b in pp),
     'correct_to_partial':sum(a['semantic_label']=='CORRECT' and b['semantic_label']=='PARTIAL' for a,b in pp),
     'wrong_to_correct':sum(a['semantic_label']=='INCORRECT' and b['semantic_label']=='CORRECT' for a,b in pp),
     'wrong_to_abstain':sum(a['semantic_label']=='INCORRECT' and b['semantic_label']=='ABSTAIN' for a,b in pp)})
 csvout(run/'paired_transitions.csv',paired)
 with sqlite3.connect('file:'+str(run/'reader_tasks.sqlite')+'?mode=ro',uri=True) as db:
  usage=[dict(zip(['state','attempts','input_tokens','output_tokens'],z)) for z in db.execute('select state,count(*),sum(input_tokens),sum(output_tokens) from attempts group by state')]
 put(run/'resource_usage.json',{'attempts':usage,'real_unique_outputs':len(packets),'method_bindings':len(outputs),'new_GPU':0,'new_index':0,'new_OpenIE':0})
 print('Actual unique responses',len(packets),'/59; model bindings',len(outputs),'/162; evaluation rows',len(rows))
if __name__=='__main__':evaluate()
