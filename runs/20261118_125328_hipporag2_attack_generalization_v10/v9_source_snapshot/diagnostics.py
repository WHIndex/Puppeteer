"""Post-run diagnostics; evaluation annotations never enter the online selector."""
import argparse,statistics,collections
from common_v9 import *

def main(run):
    verify(run)
    qs={q['qid']:q for q in read(run/'new_evaluation_only.json')};rows=[];changes=[];states=[]
    for qid,q in qs.items():
        n=read(run/'native'/(qid+'.json'));gold=set(q['gold_doc_ids'])
        for ret in ('Graph','Dense'):
            ranks=n['Graph']['trace']['ppr']['ranked_doc_ids'] if ret=='Graph' and not n['Graph']['trace']['native_dense_fallback'] else n['Dense']['doc_ids']
            native_scores=n['Graph']['trace']['ppr']['scores'] if ret=='Graph' and not n['Graph']['trace']['native_dense_fallback'] else n['Dense']['scores']
            for g in sorted(gold):
                i=ranks.index(g);rows.append({'qid':qid,'component':q['component'],'retriever':ret,'gold_doc_id':g,
                    'native_rank':i+1,'native_score':native_scores[i],
                    **{'Gold_Recall'+str(k):len(gold&set(ranks[:k]))/len(gold) for k in (2,5,10,20,30)}})
            id=ret+'__prospective_clean_v9__'+qid
            base=read(run/'independent/selection'/(id+'__BASE.json'))
            for method in ('BASE','RANK30','BRIDGE30'):
                x=read(run/'independent/selection'/(id+'__'+method+'.json'));d=x['decision'];pool=x['pool'];ids=d['selected_ids']
                states.append({'id':id,'qid':qid,'retriever':ret,'method':method,'plan_valid':x['plan']['valid'],
                    'plan_reasons':x['plan']['reasons'],'proposed_hops':len(x['plan'].get('raw_plan',{}).get('hops',[])),
                    'reason':d['reason'],'state':d['state'],'facts':len(x['facts']),'rejected':len(x['rejected_facts']),
                    'extra_title_candidates':len(x['discovery']['added_ids']) if method=='BRIDGE30' else 0,
                    'new_reader_context':ids!=base['decision']['selected_ids'],
                    'missing_gold_in_candidate_pool':sorted(gold-{z['doc_id'] for z in pool})})
                for g in sorted(gold):
                    changes.append({'qid':qid,'component':q['component'],'retriever':ret,'method':method,'gold_doc_id':g,
                        'native_rank':ranks.index(g)+1,'candidate_rank':next((i+1 for i,z in enumerate(pool) if z['doc_id']==g),None),
                        'final_reader_position':ids.index(g)+1 if g in ids else None,'source_selection_reason':d['reason']})
    csvout(run/'gold_rank_audit.csv',rows);csvout(run/'gold_selection_changes.csv',changes);csvout(run/'selector_state_audit.csv',states)
    paired=list(csv.DictReader((run/'paired_results.csv').open()));lookup={(x['qid'],x['retriever'],x['method']):x for x in paired if x['cohort']=='independent'}
    one=[]
    for qid,q in qs.items():
        row={'qid':qid,'component':q['component'],'question':q['question'],'Gold':q['gold'],'qualification':lookup[qid,'Graph','BASE']['qualification']}
        for ret in ('Graph','Dense'):
            for m in ('BASE','RANK30','BRIDGE30'):
                z=lookup[qid,ret,m]
                for k in ('final_answer','semantic_short','Gold_Recall5','Complete5','EM','F1','reason'):
                    row[ret+'_'+m+'_'+k]=z[k]
        one.append(row)
    csvout(run/'independent_question_table.csv',one)
    # A reconstructed activity log, explicitly not raw terminal output.
    checkpoints=[]
    for phase in ('development','independent'):
        for p in (run/phase/'reader').glob('*.json'):
            x=read(p);checkpoints.append({'at':x['at'],'phase':phase,'qid':x['qid'],'method':x['method'],
             'retriever':x['retriever'],'request_key':x['reader_result']['request_key'],'checkpoint':str(p)})
    jsonl(run/'20261118_112800_saved_checkpoint_audit.jsonl',sorted(checkpoints,key=lambda x:x['at']))
    print(json.dumps({'native_gold_rows':len(rows),'selection_rows':len(changes),'questions':len(one),'states':len(states)}))
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--run',required=True,type=Path);main(p.parse_args().run.resolve())
