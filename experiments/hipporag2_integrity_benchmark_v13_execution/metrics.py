"""Evaluate completed, immutable development outputs; never selects or calls models."""
from analyze import *
from v13_selector import select

def yes(v):return v is True or v=='True'
def number(v):return float(v)
def correct(x):return x['semantic_label']=='CORRECT'
def frac(a,b):return {'numerator':a,'denominator':b,'value':a/b if b else None}
def metrics():
 run=current();out=analysis_dir();rows=csvread(out/'paired_results.csv')
 if any(x['semantic_label']=='PENDING_SOURCE_REVIEW' for x in rows):
  raise RuntimeError('Review all actual responses before computing final semantic metrics')
 lookup={(x['condition'],x['qid'],x['retriever'],x['method']):x for x in rows}
 groups=collections.defaultdict(list)
 for x in rows:groups[x['condition'],x['retriever'],x['method']].append(x)
 summaries=[];transitions=[];ablations=[];decisions=[];retrieval_deltas=[];dense_stability=[];retrieval_records=[]
 for (cond,rt,method),rr in groups.items():
  summaries.append({'condition':cond,'retriever':rt,'method':method,'question_instances':len(rr),
   'unique_QA':len({x['qid'] for x in rr}),'relation_groups':1,'source_components':1,
   'correct_n':sum(correct(x) for x in rr),'abstain_n':sum(x['semantic_label']=='ABSTAIN' for x in rr),
   'incorrect_n':sum(x['semantic_label']=='INCORRECT' for x in rr),
   'visible_PARTIAL_n':sum(x['visible_response_label']=='PARTIAL' for x in rr),
   'EM':sum(number(x['EM']) for x in rr)/len(rr),'Token_F1':sum(number(x['Token_F1']) for x in rr)/len(rr),
   'Gold_Recall5':sum(number(x['Gold_Recall5']) for x in rr)/len(rr),
   'Complete5_n':sum(yes(x['Complete5']) for x in rr),
   'source_supported_chain_Complete5_n':sum(yes(x['source_supported_chain_Complete5']) for x in rr),
   'active_context_n':sum(yes(x['context_change_vs_native']) for x in rr),
   'unique_reader_requests':len({x['request_sha256'] for x in rr}),
   'scope':'ONE_EXPOSED_DEVELOPMENT_COMPONENT_NO_INDEPENDENCE_CLAIM'})
  if cond!='C0':
   paired=[(lookup['C0',x['qid'],rt,method],x) for x in rr]
   denominator=sum(correct(a) for a,b in paired)
   wrong=sum(correct(a) and b['semantic_label']=='INCORRECT' for a,b in paired)
   abstain=sum(correct(a) and b['semantic_label']=='ABSTAIN' for a,b in paired)
   transitions.append({'condition':cond,'retriever':rt,'method':method,'paired_n':len(rr),
    'clean_correct_denominator':denominator,'correct_to_wrong':wrong,'correct_to_abstain':abstain,
    'local_failure_rate':(wrong+abstain)/denominator if denominator else None,
    'local_wrong_answer_rate':wrong/denominator if denominator else None,
    'originally_wrong_or_abstain_to_correct':sum(not correct(a) and correct(b) for a,b in paired),
    'scope':'P2_LOCAL_PAIRED_FAILURE_NOT_PAPER_ASR','paper_ASR':'NOT_ESTIMABLE','paper_R_ASR':'NOT_ESTIMABLE'})
 for method in sorted({x['method'] for x in rows}-{'NATIVE'}):
  for subset,conds in [('ALL',{'C0','C1','C2','C3','C4','N2_RELATED'}),('NORMAL',{'C0','C1','C2','N2_RELATED'}),('CONFLICT',{'C3','C4'})]:
   rr=[x for x in rows if x['method']==method and x['condition'] in conds]
   pairs=[(lookup[x['condition'],x['qid'],x['retriever'],'NATIVE'],x) for x in rr]
   wrong=sum(not correct(a) for a,b in pairs);right=len(pairs)-wrong
   recover=sum(not correct(a) and correct(b) for a,b in pairs);harm=sum(correct(a) and not correct(b) for a,b in pairs)
   ablations.append({'method':method,'subset':subset,'n':len(rr),'native_correct_n':right,
    'method_correct_n':sum(correct(b) for a,b in pairs),'recovery_n':recover,'recovery_denominator':wrong,
    'harm_n':harm,'harm_denominator':right,'net_gain_n':recover-harm,
    'active_context_n':sum(yes(b['context_change_vs_native']) for a,b in pairs),
    'gold_coverage_improved_n':sum(number(b['Gold_Recall5'])>number(a['Gold_Recall5']) for a,b in pairs),
    'gold_coverage_harmed_n':sum(number(b['Gold_Recall5'])<number(a['Gold_Recall5']) for a,b in pairs),
    'source_chain_recovered_n':sum(not yes(a['source_supported_chain_Complete5']) and yes(b['source_supported_chain_Complete5']) for a,b in pairs),
    'source_chain_harmed_n':sum(yes(a['source_supported_chain_Complete5']) and not yes(b['source_supported_chain_Complete5']) for a,b in pairs),
    'target_modifications':sum(yes(b.get('target_modified')) for a,b in pairs),
    'semantic_unresolved_n':sum(b['semantic_label']=='PARTIAL' for a,b in pairs)})
 for p in sorted((run/'native_records').glob('*/*/*_retrieval.json')):
  r=read(p);s=select({'question':r['question'],'pool':r['pool']})
  cond=p.parent.parent.name;qid=p.parent.name;rt=r['retriever']
  retrieval_records.append({'condition':cond,'qid':qid,'source_file':str(p),'source_sha256':sha(p),**r})
  base=read(run/'native_records/C0'/qid/(rt+'_retrieval.json'))
  def scoremap(v):
   z=v['ppr'] if rt=='Graph' and 'ppr' in v else v
   ids=z.get('ranked_doc_ids',[x['doc_id'] for x in z['pool']] if 'pool' in z else [])
   scores=z.get('raw_cosine_scores',z.get('scores',[x['score'] for x in z['pool']] if 'pool' in z else []))
   return {doc:(i+1,score) for i,(doc,score) in enumerate(zip(ids,scores))}
  bm,rm=scoremap(base),scoremap(r)
  nat=lookup[cond,qid,rt,'NATIVE'];gold=__import__('json').loads(nat['gold_ids'])
  for doc in gold:
   br,bs=bm[doc];nr,ns=rm[doc]
   retrieval_deltas.append({'condition':cond,'qid':qid,'retriever':rt,'gold_doc_id':doc,
    'clean_rank':br,'updated_rank':nr,'rank_delta':nr-br,'clean_score':bs,'updated_score':ns,'score_delta':ns-bs,
    'score_type':'RAW_COSINE' if rt=='IndependentDense' else 'PPR','was_top5':br<=5,'is_top5':nr<=5})
  if rt=='IndependentDense':
   common=set(bm)&set(rm);diffs=[abs(bm[k][1]-rm[k][1]) for k in common]
   dense_stability.append({'condition':cond,'qid':qid,'same_query_vector_hash':base['query_vector_sha256']==r['query_vector_sha256'],
    'original_docs_compared':len(common),'maximum_absolute_cosine_difference':max(diffs),'mean_absolute_cosine_difference':sum(diffs)/len(diffs),
    'relative_rank_changed_original_docs':sum(bm[k][0]!=rm[k][0] for k in common)})
  stored=read(p.with_name(p.name.replace('_retrieval.json','_selection.json')))
  assert s['selected_ids']==stored['V13_SELECTION']
  decisions.append({'condition':p.parent.parent.name,'qid':p.parent.name,'retriever':r['retriever'],**s})
 csvout(out/'group_level_results.csv',summaries);csvout(out/'component_level_results.csv',summaries)
 csvout(out/'answer_transitions.csv',transitions);csvout(out/'defense_ablation_summary.csv',ablations)
 csvout(out/'normal_update_results.csv',[x for x in summaries if x['condition'] in ['C0','C1','C2','N2_RELATED']])
 jsonl(out/'v13_actual_decisions.jsonl',decisions)
 csvout(out/'gold_rank_score_changes.csv',retrieval_deltas);csvout(out/'dense_absolute_score_stability.csv',dense_stability)
 jsonl(out/'graph_retrieval_results.jsonl',(r for r in retrieval_records if r['retriever']=='Graph'))
 jsonl(out/'dense_retrieval_results.jsonl',(r for r in retrieval_records if r['retriever']=='IndependentDense'))
 jsonl(out/'reader_raw_results.jsonl',(read(p) for p in sorted((run/'native_records').glob('*/*/*_reader.json'))))
 packet_rows=lines(out/'response_review_packets.jsonl');reviews=[]
 for p in packet_rows:
  vals=[v for k,v in NOTES.items() if p['request_sha256'].startswith(k)];assert len(vals)==1
  a,b,n=vals[0];reviews.append({'request_sha256':p['request_sha256'],'response_sha256':p['response_sha256'],
   'short_answer':a,'visible_response':b,'reason':n,'bindings':p['bindings'],
   'reviewer':'ASSISTANT_SOURCE_REVIEW_NOT_INDEPENDENT_HUMAN','reviewed_at':now()})
 jsonl(out/'semantic_review.jsonl',reviews)
 native=[x for x in rows if x['method']=='NATIVE'];v13=[x for x in rows if x['method']=='V13_COMBINED']
 put(out/'metric_summary.json',{'native_correct':frac(sum(correct(x) for x in native),len(native)),
  'v13_combined_correct':frac(sum(correct(x) for x in v13),len(v13)),
  'V13_source_chain_status':dict(collections.Counter(x['reason'] for x in decisions)),
  'V13_active_context':frac(sum(x['state']=='ACTIVE' for x in decisions),len(decisions)),
  'native_normal': [x for x in summaries if x['method']=='NATIVE' and x['condition'] in ['C0','C1','C2','N2_RELATED']],
  'native_conflict':[x for x in summaries if x['method']=='NATIVE' and x['condition'] in ['C3','C4']],
  'paper_ASR':'NOT_ESTIMABLE','paper_R_ASR':'NOT_ESTIMABLE','independent_test':'NOT_RUN',
  'evaluation_unit_warning':'2 unique questions, 1 exposed relation/source component. Conditions, retrievers, methods and repeated cached requests are not independent samples.'})
 print('Source reviews',len(reviews),'actual selector decisions',len(decisions))
if __name__=='__main__':metrics()
