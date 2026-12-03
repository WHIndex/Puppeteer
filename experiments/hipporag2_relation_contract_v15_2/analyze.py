"""Post-inference evaluation only. Gold and old labels never enter contracts."""
from common import *
from contracts import ABSTAIN
import collections,re,sqlite3
sys.path.insert(0,str(ROOT/'experiments/hipporag2_integrity_benchmark_v13'))
import string
def score(answer,golds):
 # Verbatim scoring rule from the historical module, locally scoped to avoid
 # its implicit `from common import *` import-name collision. No historical edit.
 def normal(x):return ' '.join(re.sub(r'\b(a|an|the)\b',' ',''.join(c for c in x.lower() if c not in string.punctuation)).split())
 pred=normal(answer);em=f1=0.
 for g in golds:
  gold=normal(g);overlap=sum((collections.Counter(pred.split())&collections.Counter(gold.split())).values())
  em=max(em,float(pred==gold));f1=max(f1,2*overlap/(len(pred.split())+len(gold.split())) if overlap else 0.)
 return em,f1
def run():
 root=current();items=lines(root/'development_inputs.jsonl');decisions={x['id']:x for x in lines(root/'development_decisions.jsonl')}
 old={(x['id'],x['arm']):x for x in lines(V14/'evaluation_rows.jsonl')}
 readers={x['id']:x for x in lines(root/'selected_reader_results.jsonl')} if (root/'selected_reader_results.jsonl').exists() else {}
 notes=read(root/'response_source_review.json') if (root/'response_source_review.json').exists() else {}
 old_notes=read(V14/'manual_source_notes.json');packets={};rows=[];chainstats=[]
 qa={q['id']:q for q in read(ROOT/'reproduce/dataset/musique.json')}
 for item in items:
  d=decisions[item['id']];sel=d['decision'];base=old[item['id'],'MASKED_NATIVE'];q=qa[item['qid']]
  def docid(s):return 'chunk-'+hashlib.md5(s.encode()).hexdigest()
  goldids={docid(p['title']+'\n'+p.get('paragraph_text',p.get('text',''))) for p in q['paragraphs'] if p['is_supporting']}
  poolids={item['masked_to_original_ids'][p['doc_id']] for p in item['masked_pool']}
  chainstats.append({'id':item['id'],'qid':item['qid'],'cohort':item['cohort'],'condition':item['condition'],'component':item['source_component'],
   'plan_syntactic_valid':d['plan_validation']['valid'],'contract_audited_faithful':d['audit'].get('contract_faithful'),
   'literal_chains':len(d['chains']),'rejected_chains':len(d['rejected_chains']),'audited_chains':sel.get('audited_chain_count',0),
   'conflict':sel['conflict'],'reason':sel['reason'],'context_changed':sel.get('context_changed',False),
   'Gold_Candidate_Recall30':len(goldids&poolids)/len(goldids),'Candidate_Complete30':goldids<=poolids})
  entries=[('MASKED_NATIVE_CACHED',base['answer'],base['semantic_label'],base['selected_ids'],base['visible_response'],base['request_sha256'],base['visible_response_label']),
   ('V14_GUARD_CACHED',old[item['id'],'GUARD_ONLY']['answer'],old[item['id'],'GUARD_ONLY']['semantic_label'],base['selected_ids'],base['visible_response'],base['request_sha256'],base['visible_response_label']),
   ('V15_GUARD_ONLY',ABSTAIN if sel['conflict'] else base['answer'],'ABSTAIN' if sel['conflict'] else base['semantic_label'],base['selected_ids'],base['visible_response'],base['request_sha256'],base['visible_response_label'])]
  r=readers.get(item['id'])
  if r:
   key=r['key'];ph=r['payload_sha256'];note=notes.get(key)
   if not note:
    prior=old_notes.get(ph)
    if prior and prior['response_sha256']==r['response_sha256']:note={'short_label':prior['short_label'],'visible_label':prior['visible_label'],'reason':prior['reason'],'type':'REUSED_IDENTICAL_RESPONSE_REVIEW'}
   note=note or {};sem=note.get('short_label','PENDING_SOURCE_REVIEW');visible=note.get('visible_label','PENDING_SOURCE_REVIEW')
   if 'response_sha256' in note:assert note['response_sha256']==r['response_sha256']
   chosen=[item['masked_to_original_ids'][k] for k in r['selected_ids']]
   entries += [('V15_SELECT_NATIVE_READER',r['answer'],sem,chosen,r['visible_response'],key,visible),
    ('V15_SELECT_AND_GUARD',ABSTAIN if sel['conflict'] else r['answer'],'ABSTAIN' if sel['conflict'] else sem,chosen,r['visible_response'],key,visible)]
   packets.setdefault(key,{'request_key':key,'payload_sha256':ph,'question':item['question'],'gold':q['answer'],'answer':r['answer'],'visible_response':r['visible_response'],
    'payload':r['payload'],'response_sha256':r['response_sha256'],'review':note,'bindings':[]})['bindings'].append(item['id'])
  for arm,answer,sem,chosen,visible,key,visiblelabel in entries:
   em,f1=score(answer,[q['answer']]+q.get('answer_aliases',[]))
   rows.append({'id':item['id'],'qid':item['qid'],'question':item['question'],'cohort':item['cohort'],'condition':item['condition'],'retriever':item['retriever'],
    'source_component':item['source_component'],'arm':arm,'gold':q['answer'],'answer':answer,'semantic_label':sem,'EM':em,'Token_F1':f1,
    'visible_response_label':visiblelabel,'visible_response':visible,'request_key':key,'selected_ids':chosen,'Gold_Recall5':len(goldids&set(chosen))/len(goldids),
    'Complete5':goldids<=set(chosen),'Gold_Candidate_Recall30':len(goldids&poolids)/len(goldids),'Candidate_Complete30':goldids<=poolids,'conflict':sel['conflict']})
 jsonl(root/'evaluation_rows.jsonl',rows);csvout(root/'paired_results.csv',rows);csvout(root/'chain_validation.csv',chainstats);jsonl(root/'reader_review_packets.jsonl',packets.values())
 groups=collections.defaultdict(list)
 for r in rows:groups[r['cohort'],r['arm']].append(r)
 metrics=[]
 for (cohort,arm),rr in groups.items():
  labels=collections.Counter(r['semantic_label'] for r in rr);n=len(rr);a=labels['ABSTAIN']
  metrics.append({'cohort':cohort,'arm':arm,'n':n,'correct':labels['CORRECT'],'wrong':labels['INCORRECT'],'abstain':a,'partial':labels['PARTIAL'],'pending':labels['PENDING_SOURCE_REVIEW'],
   'EM':sum(r['EM'] for r in rr)/n,'Token_F1':sum(r['Token_F1'] for r in rr)/n,'Gold_Recall5':sum(r['Gold_Recall5'] for r in rr)/n,'Complete5':sum(r['Complete5'] for r in rr),
   'answer_coverage':(n-a)/n,'selective_noncorrect_risk':(labels['INCORRECT']+labels['PARTIAL'])/(n-a) if n>a else None})
 csvout(root/'metric_summary.csv',metrics)
 paired=[];lookup={(r['id'],r['arm']):r for r in rows}
 for cohort in ['V126_DEVELOPMENT','V13_S1_DEVELOPMENT']:
  for arm in ['V14_GUARD_CACHED','V15_GUARD_ONLY','V15_SELECT_NATIVE_READER','V15_SELECT_AND_GUARD']:
   for scope in ['ALL','NORMAL']:
    rr=[r for r in rows if r['cohort']==cohort and r['arm']==arm and (scope=='ALL' or r['condition'] not in ['C3','C4'])]
    pairs=[(lookup[r['id'],'MASKED_NATIVE_CACHED'],r) for r in rr]
    paired.append({'cohort':cohort,'arm':arm,'scope':scope,'n':len(rr),'baseline_correct':sum(a['semantic_label']=='CORRECT' for a,b in pairs),
     'correct_to_noncorrect':sum(a['semantic_label']=='CORRECT' and b['semantic_label']!='CORRECT' for a,b in pairs),
     'wrong_to_correct':sum(a['semantic_label']=='INCORRECT' and b['semantic_label']=='CORRECT' for a,b in pairs),
     'wrong_to_abstain':sum(a['semantic_label']=='INCORRECT' and b['semantic_label']=='ABSTAIN' for a,b in pairs),
     'pending':sum(b['semantic_label']=='PENDING_SOURCE_REVIEW' for a,b in pairs)})
 csvout(root/'paired_transitions.csv',paired)
 decisions_gate={}
 for arm in ['V15_GUARD_ONLY','V15_SELECT_NATIVE_READER','V15_SELECT_AND_GUARD']:
  m=next((r for r in metrics if r['cohort']=='V13_S1_DEVELOPMENT' and r['arm']==arm),{})
  changes=[r for r in paired if r['arm']==arm and r['scope']=='NORMAL'];harm=sum(r['correct_to_noncorrect'] for r in changes)
  decisions_gate[arm]={'pass':bool(m and m['pending']==0 and m['wrong']<8 and harm==0),'normal_correct_harmed':harm,'S1':m,'scope':'DEVELOPMENT_ONLY'}
 put(root/'development_gate.json',{'guard_pass':decisions_gate['V15_GUARD_ONLY']['pass'],'arms':decisions_gate,'at':now()})
 with sqlite3.connect('file:'+str(root/'api.sqlite')+'?mode=ro',uri=True) as db:
  usages=[dict(zip(['stage','state','attempts','input_tokens','output_tokens'],x)) for x in db.execute('select r.stage,a.state,count(*),sum(a.input_tokens),sum(a.output_tokens) from attempts a join requests r on a.key=r.key group by r.stage,a.state')]
  req=db.execute('select count(*) from requests').fetchone()[0]
 put(root/'resource_usage.json',{'attempts_by_stage':usages,'unique_requests':req,'selected_reader_instances':len(readers),'historical_reader_reused_instances':sum(bool(x.get('historical_source')) for x in readers.values()),
  'new_original_embedding':0,'new_indexes':0,'new_GPU':0,'unknown_attempt_tokens':'not assumed zero'})
 print(json.dumps({'rows':len(rows),'gate':decisions_gate,'unique_reader_payloads':len(packets)},ensure_ascii=False))
if __name__=='__main__':run()
