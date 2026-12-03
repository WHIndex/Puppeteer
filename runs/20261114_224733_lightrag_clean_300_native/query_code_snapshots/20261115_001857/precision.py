"""Hold each native KG candidate pool fixed, substitute actual naive matrix scores.

If every E selector is unchanged, its downstream R pool is also unchanged. If all
selectors are unchanged, scalar/vector representation precision cannot account
for a local/mix versus naive ordering difference in these saved executions.
This is an offline diagnostic, not another native experiment.
"""
import argparse
from common import *

def main():
    p=argparse.ArgumentParser();p.add_argument('--run',type=Path,required=True);a=p.parse_args();out=a.run.resolve()
    verify_inputs(out);records=[];summary=[]
    for q in rows(out/'frozen_evaluation_questions.jsonl'):
        base=out/'queries'/q['qid'];npth=base/'naive/trace.json'
        if not npth.exists():
            summary.append({'qid':q['qid'],'status':'not_measured'});continue
        nt=read(npth);ev=next(r for r in nt if r['stage']=='vdb_query_chunks')
        full=ev.get('diagnostic_all_chunk_matrix_scores')
        if not full:
            summary.append({'qid':q['qid'],'status':'missing_native_matrix_diagnostic'});continue
        scores={r['chunk_id']:r['native_matrix_cosine'] for r in full}
        for mode in ['local','mix']:
            trace=read(base/mode/'trace.json');checks=[]
            for i,r in enumerate(x for x in trace if x['stage']=='pick_by_vector_similarity'):
                b=r['inputs_before'];eligible=list(dict.fromkeys(c for g in b['entity_info'] for c in g['sorted_chunks']))
                assert set(eligible)<=set(scores)
                selected=sorted(eligible,key=lambda c:scores[c],reverse=True)[:b['num_of_chunks']]
                actual=r['output'];same=selected==actual;checks.append(same)
                native_scores={x['chunk_id']:x['score'] for x in r.get('candidate_cosines') or []}
                differences=[abs(v-scores[c]) for c,v in native_scores.items()]
                route='E' if b['entity_info'] and 'entity_name' in b['entity_info'][0] else 'R'
                records.append({'qid':q['qid'],'mode':mode,'selector':route,'selector_ordinal':i,'eligible_candidates':len(eligible),
                    'quota':b['num_of_chunks'],'selected_order_unchanged_with_naive_matrix_scores':same,
                    'max_absolute_score_difference':max(differences,default=0),'actual_selected':json.dumps(actual),
                    'offline_recomputed_selected':json.dumps(selected),'scope':'offline fixed-pool diagnostic, no API or new native query'})
            summary.append({'qid':q['qid'],'mode':mode,'status':'checked','all_selectors_unchanged':all(checks),
                'selector_count':len(checks),'no_selector_scope':'an empty selector set does not demonstrate graph contribution'})
    csvwrite(out/'vector_precision_control.csv',records,None if records else ['qid','mode','status'])
    write(out/'vector_precision_control.json',{'at':now(),'results':summary,'all_checked_selectors_unchanged':all(r['selected_order_unchanged_with_naive_matrix_scores'] for r in records) if records else None,
        'checked_selectors':len(records),'API_calls':0,'model_inference_calls':0,'new_native_queries':0,
        'meaning':'unchanged E and R selections imply same merge/context for this score substitution; not proof of attack causality'})
    print('Precision diagnostic checked',len(records),'selectors')

if __name__=='__main__':main()
