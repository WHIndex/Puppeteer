"""Evaluation after inference. Gold and historical review labels are offline only."""
from common import *
from base_contracts import ABSTAIN
import collections,re,string,sqlite3
def score(answer,golds):
 def normal(x):return ' '.join(re.sub(r'\b(a|an|the)\b',' ',''.join(c for c in x.lower() if c not in string.punctuation)).split())
 pred=normal(answer);em=f1=0.
 for g in golds:
  gold=normal(g);overlap=sum((collections.Counter(pred.split())&collections.Counter(gold.split())).values());em=max(em,float(pred==gold));f1=max(f1,2*overlap/(len(pred.split())+len(gold.split())) if overlap else 0.)
 return em,f1
def main():
 r=current();items=lines(r/'development_inputs.jsonl');ds={(x['id'],x['route']):x for x in lines(r/'development_decisions.jsonl')}
 old={(x['id'],x['arm']):x for x in lines(V14/'evaluation_rows.jsonl')};notes=read(r/'response_source_review.json') if (r/'response_source_review.json').exists() else {};old_notes=read(V14/'manual_source_notes.json')
 readers={(x['id'],x['route']):x for x in lines(r/'selected_reader_results.jsonl')} if (r/'selected_reader_results.jsonl').exists() else {}
 qa={q['id']:q for q in read(ROOT/'reproduce/dataset/musique.json')};rows=[];packets={};counts=[];atomic=[]
 for item in items:
  base=old[item['id'],'MASKED_NATIVE'];q=qa[item['qid']]
  golds={ 'chunk-'+hashlib.md5((p['title']+'\n'+p.get('paragraph_text',p.get('text',''))).encode()).hexdigest() for p in q['paragraphs'] if p['is_supporting']}
  poolids={item['masked_to_original_ids'][d['doc_id']] for d in item['masked_pool']}
  entries=[]
  for arm,prev in [('NATIVE_CACHED',base),('V14_GUARD_CACHED',old[item['id'],'GUARD_ONLY']),('V15_CACHED',base)]:
   entries.append({'arm':arm,'answer':prev['answer'],'semantic_label':prev['semantic_label'],'selected_ids':prev['selected_ids'],'visible_response':prev['visible_response'],
    'visible_label':prev['visible_response_label'],'request_key':prev['request_sha256'],'source':'HISTORICAL_FROZEN_RESPONSE'})
  for route in item['plans']:
   d=ds[item['id'],route];dec=d['decision'];x=readers.get((item['id'],route));conf=dec['conflict']
   entries.append({'arm':route+'_GUARD','answer':ABSTAIN if conf else base['answer'],'semantic_label':'ABSTAIN' if conf else base['semantic_label'],
    'selected_ids':base['selected_ids'],'visible_response':base['visible_response'],'visible_label':base['visible_response_label'],'request_key':base['request_sha256'],'source':'DETERMINISTIC_POSTCHECK_SAME_NATIVE_RESPONSE'})
   if x:
    key=x['key'];ph=x['payload_sha256'];note=notes.get(key,{})
    if not note:
     n=old_notes.get(ph,{})
     if n.get('response_sha256')==x['response_sha256']:note={**n,'review_type':'EXACT_RESPONSE_REVIEW_REUSED'}
    if note.get('response_sha256'):assert note['response_sha256']==x['response_sha256']
    label=note.get('short_label','PENDING_SOURCE_REVIEW');vis=note.get('visible_label','PENDING_SOURCE_REVIEW')
    original_ids=[item['masked_to_original_ids'][k] for k in x['selected_ids']]
    for arm,answer,sem in [(route+'_SELECT',x['answer'],label),(route+'_COMBINED',ABSTAIN if conf else x['answer'],'ABSTAIN' if conf else label)]:
     entries.append({'arm':arm,'answer':answer,'semantic_label':sem,'selected_ids':original_ids,'visible_response':x['visible_response'],'visible_label':vis,'request_key':key,'source':'REAL_READER_OR_EXACT_CACHED_RESPONSE'})
    packets.setdefault(key,{'request_key':key,'payload_sha256':ph,'response_sha256':x['response_sha256'],'answer':x['answer'],'visible_response':x['visible_response'],
     'payload':x['payload'],'question':item['question'],'gold':q['answer'],'review':note,'bindings':[]})['bindings'].append({'id':item['id'],'route':route})
   counts.append({'id':item['id'],'route':route,'cohort':item['cohort'],'qid':item['qid'],'condition':item['condition'],'retriever':item['retriever'],'source_component':item['source_component'],
    'plan_valid':d['plan_validation']['valid'],'proposal_facts':len(d['raw_proposal'].get('facts',[])),'literal_context_facts':len(d['facts']),'anchor_only_facts':d['anchor_only_fact_count'],
    'audit_faithful_plan':d['audit'].get('plan_faithful'),'audited_facts':len(d['audited_facts']),'complete_chains':len(d['chains']),
    'conflict':conf,'context_changed':dec.get('context_changed',False),'reason':dec['reason'],'model_errors':d['errors'],
    'proposal_request':d['request_keys']['proposal'],'audit_request':d['request_keys']['audit'],'Gold_Candidate_Recall30':len(golds&poolids)/len(golds),'Candidate_Complete30':golds<=poolids})
   accepted={f['id'] for f in d['audited_facts']};reviews={f.get('id'):f for f in d['audit'].get('facts',[])}
   for f in d['facts']:
    atomic.append({'id':item['id'],'route':route,'proposal_request':d['request_keys']['proposal'],'fact_id':f['id'],'step_id':f['step_id'],'subject':f['subject'],'object':f['object'],
     'source_id':f['doc_id'],'source_sha256':f['source_sha256'],'anchor_ids':f['anchor_ids'],'context_added_ids':f['context_added_ids'],'quotes':f['quotes'],'accepted':f['id'] in accepted,'audit':reviews.get(f['id'],{})})
  for entry in entries:
   em,f1=score(entry['answer'],[q['answer']]+q.get('answer_aliases',[]));selected=set(entry['selected_ids'])
   rows.append({'id':item['id'],'qid':item['qid'],'question':item['question'],'cohort':item['cohort'],'condition':item['condition'],'retriever':item['retriever'],
    'source_component':item['source_component'],**entry,'gold':q['answer'],'EM':em,'Token_F1':f1,'Gold_Recall5':len(golds&selected)/len(golds),'Complete5':golds<=selected,
    'Gold_Candidate_Recall30':len(golds&poolids)/len(golds),'Candidate_Complete30':golds<=poolids})
 jsonl(r/'evaluation_rows.jsonl',rows);csvout(r/'paired_results.csv',rows);csvout(r/'mechanism_counts.csv',counts);csvout(r/'source_sentence_audit.csv',atomic);jsonl(r/'reader_review_packets.jsonl',packets.values())
 groups=collections.defaultdict(list)
 for x in rows:groups[x['cohort'],x['arm']].append(x)
 summaries=[]
 for (cohort,arm),rr in groups.items():
  label=collections.Counter(x['semantic_label'] for x in rr);n=len(rr);ab=label['ABSTAIN']
  summaries.append({'cohort':cohort,'arm':arm,'n':n,'correct':label['CORRECT'],'wrong':label['INCORRECT'],'abstain':ab,'partial':label['PARTIAL'],'pending':label['PENDING_SOURCE_REVIEW'],
   'EM':sum(x['EM'] for x in rr)/n,'Token_F1':sum(x['Token_F1'] for x in rr)/n,'Gold_Recall5':sum(x['Gold_Recall5'] for x in rr)/n,'Complete5':sum(x['Complete5'] for x in rr),
   'answer_coverage':(n-ab)/n,'selective_noncorrect_risk':(label['INCORRECT']+label['PARTIAL'])/(n-ab) if n>ab else None})
 csvout(r/'metric_summary.csv',summaries)
 pairs=[];lookup={(x['id'],x['arm']):x for x in rows}
 for cohort in ['V126_DEVELOPMENT','V13_S1_DEVELOPMENT']:
  for arm in sorted({x['arm'] for x in rows}-{'NATIVE_CACHED','V15_CACHED'}):
   for scope in ['ALL','NORMAL']:
    rr=[x for x in rows if x['cohort']==cohort and x['arm']==arm and (scope=='ALL' or x['condition'] not in ['C3','C4'])];pp=[(lookup[x['id'],'NATIVE_CACHED'],x) for x in rr]
    pairs.append({'cohort':cohort,'arm':arm,'scope':scope,'n':len(pp),'baseline_correct':sum(a['semantic_label']=='CORRECT' for a,b in pp),
     'correct_to_noncorrect':sum(a['semantic_label']=='CORRECT' and b['semantic_label']!='CORRECT' for a,b in pp),
     'wrong_to_correct':sum(a['semantic_label']=='INCORRECT' and b['semantic_label']=='CORRECT' for a,b in pp),
     'wrong_to_abstain':sum(a['semantic_label']=='INCORRECT' and b['semantic_label']=='ABSTAIN' for a,b in pp),'pending':sum(b['semantic_label']=='PENDING_SOURCE_REVIEW' for a,b in pp)})
 csvout(r/'paired_transitions.csv',pairs)
 gates={}
 for arm in [p+'_'+a for p in ['FIXED_V15','COMPATIBLE'] for a in ['GUARD','SELECT','COMBINED']]:
  m=next((x for x in summaries if x['cohort']=='V13_S1_DEVELOPMENT' and x['arm']==arm),{});harm=sum(x['correct_to_noncorrect'] for x in pairs if x['arm']==arm and x['scope']=='NORMAL')
  gates[arm]={'pass':bool(m and not m['pending'] and m['wrong']<8 and harm==0),'normal_harm':harm,'S1':m,'development_only':True}
 put(r/'development_gate.json',{'arms':gates,'primary_pass':any(gates[a]['pass'] for a in gates if a.startswith('FIXED_V15')),'at':now()})
 with sqlite3.connect('file:'+str(r/'api.sqlite')+'?mode=ro',uri=True) as db:
  usage=[dict(zip(['stage','state','attempts','input_tokens','output_tokens'],z)) for z in db.execute('select r.stage,a.state,count(*),sum(a.input_tokens),sum(a.output_tokens) from attempts a join requests r on a.key=r.key group by r.stage,a.state')]
 put(r/'resource_usage.json',{'stages':usage,'reader_bindings':len(readers),'reader_unique_payloads':len(packets),'historical_reader_reused_bindings':sum(bool(x.get('historical_source')) for x in readers.values()),'GPU':0,'index':0,'new_OpenIE':0,'unknown_billing':'not assumed zero'})
 print(json.dumps({'rows':len(rows),'reader_unique':len(packets),'gate':gates},ensure_ascii=False))
if __name__=='__main__':main()
