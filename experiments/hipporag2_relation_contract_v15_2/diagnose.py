"""Offline failure localization. No changes to inference, decisions or labels."""
from common import *
from contracts import norm
sys.path.insert(0,str(ROOT/'experiments/hipporag2_integrity_benchmark_v13'))
from v13_selector import prove
def main():
 r=current();ds={d['id']:d for d in lines(r/'development_decisions.jsonl')};facts=[];comparisons=[];unique={}
 for item in lines(r/'development_inputs.jsonl'):
  d=ds[item['id']];pool=item['masked_pool'];lookup={p['doc_id']:p for p in pool};lp,lf,lc=prove(item['question'],pool)
  comparisons.append({'id':item['id'],'qid':item['qid'],'cohort':item['cohort'],'retriever':item['retriever'],'condition':item['condition'],
   'old_deterministic_plan_supported':lp['valid'],'old_literal_complete_chains':len(lc),'V15_validated_chains':len(d['chains']),
   'scope':'SAME_FROZEN_POOL_OFFLINE_DIAGNOSIS_NO_GOLD_NO_NEW_MODEL','interpretation':'Old rule coverage is narrow; a positive old chain shows evidence exists, not generalization.'})
  key=d['request_keys']['grounding']
  if not key:continue
  raw=read(r/'requests'/(key+'.json'))['parsed'];unique[key]=True
  for ci,c in enumerate(raw.get('chains',[])):
   for fi,f in enumerate(c.get('facts',[])):
    doc=lookup.get(f.get('doc_id'));quotes=f.get('quotes',[]);joined=' '.join(quotes);full=doc['text'] if doc else ''
    literal=bool(doc and quotes and all(q in full for q in quotes));values=[f.get('subject',''),f.get('object','')]
    in_quotes=bool(all(v and norm(v) in norm(joined) for v in values));in_full=bool(all(v and norm(v) in norm(full) for v in values))
    facts.append({'id':item['id'],'request_key':key,'fact_instance':f'{ci}:{fi}','step_id':f.get('step_id'),'source_id':f.get('doc_id'),
     'subject':values[0],'object':values[1],'quotes':quotes,'quotes_literal':literal,'values_in_cited_spans':in_quotes,'values_in_full_same_source':in_full,
     'context_omission_possible':in_full and not in_quotes,'source_full_text':full,
     'warning':'Name presence is NOT relation entailment. Context expansion is diagnostic only, not approved source support.'})
 csvout(r/'context_gap_audit.csv',facts);csvout(r/'legacy_literal_chain_comparison.csv',comparisons)
 uq={ (x['request_key'],x['fact_instance']):x for x in facts}
 stats={'development_instances':54,'old_rule_complete_chain_instances':sum(x['old_literal_complete_chains']>0 for x in comparisons),
  'new_complete_chain_instances':sum(x['V15_validated_chains']>0 for x in comparisons),'unique_grounding_requests':len(unique),
  'unique_proposed_facts':len(uq),'unique_nonliteral_quote_facts':sum(not x['quotes_literal'] for x in uq.values()),
  'unique_possible_context_omissions':sum(x['context_omission_possible'] for x in uq.values()),
  'unique_values_missing_from_source':sum(not x['values_in_full_same_source'] for x in uq.values()),
  'counts_overlap':True,'Gold_used':False,'counterfactual_effects':'NOT_RUN'}
 put(r/'failure_localization.json',stats)
 reviews={
 '2hop__179322_83289':('FALSE_UNSUPPORTED','最终三步结构基本包含所需关系，但模型supported=false；未自动改成true。原有规则能表达该句式。'),
 '2hop__194469_83289':('SEMANTIC_INVALID','The Listening Sessions作为subject而谓词participant in方向不对；又用参与者appeared in视频替代视频由该表演者演唱的绑定，不能只因语法验证通过就认可。'),
 '2hop__35173_17335':('FAITHFUL_WITH_UNRESOLVED_SPELLING','保留问题Archaemenid及330 BC限定，目标为征服者的死亡日期；与源文Achaemenid的身份对应未证明。'),
 '2hop__586343_83289':('SEMANTIC_INVALID','末步performer appears in video -> answer(person)没有表达作品视频的演员关系，主体与目标角色错位。'),
 '2hop__826864_17335':('FAITHFUL','Bucephalus -> owned by -> owner -> died on -> answer，终点和方向与问题一致。')}
 rows=[]
 for qid,(label,reason) in reviews.items():
  item=next(x for x in lines(r/'development_inputs.jsonl') if x['qid']==qid);d=ds[item['id']]
  rows.append({'qid':qid,'question':item['question'],'plan':d['plan'],'plan_request_key':d['request_keys']['plan'],
   'syntactic_valid':d['plan_validation']['valid'],'assistant_semantic_review':label,'reason_zh':reason,
   'review_type':'POSTHOC_ASSISTANT_NOT_HUMAN_BLIND','in_online_selection':False})
 jsonl(r/'query_contract_semantic_review.jsonl',rows)
 print(stats)
if __name__=='__main__':main()
