"""Offline conflict proposal recall against preserved literal witnesses; no Gold."""
from common import *
from base_contracts import date_value
import importlib.util
sys.path.insert(0,str(ROOT/'experiments/hipporag2_integrity_benchmark_v13'))
from v13_selector import prove
def main():
 r=current();ds={(x['id'],x['route']):x for x in lines(r/'development_decisions.jsonl')};rows=[]
 for item in lines(r/'development_inputs.jsonl'):
  oldp,ff,chains=prove(item['question'],item['masked_pool'])
  # Only dates for a fully bound old literal chain are counted as available witnesses.
  values={f['object'] for c in chains for f in c[-1:] if f['predicate']=='death_year'}
  canonical_values={date_value(v) for v in values};canonical_values.discard(None)
  for route in item['plans']:
   d=ds[item['id'],route];p=d['plan'];terminal=p.get('terminal_step');proposed={f.get('object') for f in d['raw_proposal'].get('facts',[]) if f.get('step_id')==terminal};pv={date_value(x) for x in proposed if isinstance(x,str)};pv.discard(None)
   rows.append({'id':item['id'],'route':route,'qid':item['qid'],'condition':item['condition'],'retriever':item['retriever'],
    'old_literal_chain_count':len(chains),'available_complete_chain_date_values':sorted(values),'available_date_conflict':len(canonical_values)>1,
    'proposed_terminal_values':sorted(proposed),'both_conflict_sides_proposed':len(canonical_values)>1 and canonical_values<=pv,
    'decision_conflict':d['decision']['conflict'],'scope':'OFFLINE_SAME_CANDIDATE_POOL_NO_GOLD_NOT_NEW_NATIVE_RETRIEVAL'})
 csvout(r/'conflict_proposal_recall.csv',rows)
 summary=[]
 for route in ['FIXED_V15','COMPATIBLE']:
  rr=[x for x in rows if x['route']==route];conf=[x for x in rr if x['available_date_conflict']]
  summary.append({'route':route,'old_literal_complete_chain_instances':sum(x['old_literal_chain_count']>0 for x in rr),
   'old_literal_conflict_instances':len(conf),'both_sides_proposed':sum(x['both_conflict_sides_proposed'] for x in conf),'detected':sum(x['decision_conflict'] for x in conf),
   'Gold_used':False,'denominator_warning':'Old rule covers only exposed supported grammar; same QID conditions/retrievers are dependent.'})
 put(r/'conflict_proposal_recall_summary.json',summary);print(summary)
if __name__=='__main__':main()
