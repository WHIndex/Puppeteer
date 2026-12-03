from common_v7 import *
from controls import payloads,ARMS
from extractor import decide
from extended import choose
from paid_stages import native_payload
def build(run):
    verify(run);protect(run);contexts=lines(run/'old_contexts.jsonl')+lines(run/'new_contexts.jsonl');requests=[];metrics=[]
    qs=read(run/'old_evaluation_only.json');qs.update({x['qid']:x for x in read(run/'new_evaluation_only.json')})
    for x in contexts:
        if x['condition']=='prospective_clean_v7':
            selected,tr=choose(x['question'],x['pool']);ids=[d['doc_id'] for d in selected];d=decide(x['pool'],ids,tr)
        else:
            prev=read(V6/'selection'/(x['id']+'.json'));ids=prev['selected_ids'];tr=prev['trace'];d=prev['decision']
            selected=[next(z for z in x['pool'] if z['doc_id']==i) for i in ids]
        native=native_payload(x['question'],[z['text'] for z in selected]);arms,audit=payloads(native,d,tr,ids)
        put(run/'selection'/(x['id']+'.json'),{'selected_ids':ids,'trace':tr,'decision':d,'control_audit':audit})
        for method,p in [('SELECTED_NATIVE',native),*arms.items()]:
            requests.append({'id':x['id'],'qid':x['qid'],'retriever':x['retriever'],'condition':x['condition'],'method':method,'doc_ids':ids,'payload':p,'gate':d['state']})
        gold=set(qs[x['qid']]['gold_doc_ids']);base={z['doc_id'] for z in x['pool'][:5]}
        metrics.append({'id':x['id'],'qid':x['qid'],'retriever':x['retriever'],'condition':x['condition'],'gate':d['state'],'reason':d['reason'],
                        'answer':d['answer'],'baseline_recall5':len(base&gold)/len(gold),'selected_recall5':len(set(ids)&gold)/len(gold),
                        'candidate_complete':gold<={z['doc_id'] for z in x['pool']},'grammar_type':tr['query_graph']['type']})
    freeze(run/'reader_requests.json',requests);jsonl(run/'contexts.jsonl',contexts);csvout(run/'offline_metrics.csv',metrics);put(run/'evaluation_only.json',qs)
    freeze(run/'request_plan.json',{'bindings':len(requests),'unique_payloads':len({digest(json.dumps(x['payload'],sort_keys=True)) for x in requests}),
      'input_UTF8_bytes_all_bindings':sum(len(json.dumps(x['payload']['messages'],ensure_ascii=False).encode()) for x in requests),
      'phase_HTTP_cap':240,'retry_max':3,'old_fallbacks_reuse_full_requests':True,'actual_uncached_requests_counted_before_execution':True})
    return requests
