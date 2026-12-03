import time
from common import *
from selector import choose,parse,expand,quote_payload
from paid_stages import native_payload
METHODS=('BASE20','GROUND20','GUARDED20','RANK30','BRIDGE30')
def build(run):
    verify(run);protect(run)
    for p,h in read(run/'evaluation_freeze.json').items():assert sha(p)==h
    oe=read(B/'conditions/clean/index/openie_results_ner_gpt-4o-mini.json')['docs']
    docs={d['idx']:{'doc_id':d['idx'],'text':d['passage'],'triples':d['extracted_triples']} for d in oe}
    contexts=lines(V7/'new_contexts.jsonl')+lines(run/'new_contexts.jsonl');requests=[];metrics=[];outputs=[]
    evaluation={x['qid']:x for x in read(V7/'new_evaluation_only.json')+read(run/'new_evaluation_only.json')}
    for x in contexts:
        development=x['condition']=='prospective_clean_v7';raw=read((V7 if development else run)/'native'/(x['qid']+'.json'))
        ranks=raw['Graph']['trace']['ppr']['ranked_doc_ids'] if x['retriever']=='Graph' else raw['Dense']['doc_ids']
        native30=[{**docs[d],'rank':i+1} for i,d in enumerate(ranks[:30])]
        assert [d['doc_id'] for d in native30[:20]]==[d['doc_id'] for d in x['pool']]
        start=time.perf_counter();expanded,audit=expand(parse(x['question']),x['pool'],docs.values());extra_ids={d['doc_id'] for d in expanded}
        for d in native30:
            if len(expanded)==30:break
            if d['doc_id'] not in extra_ids:expanded.append({**d,'rank':len(expanded)+1});extra_ids.add(d['doc_id'])
        assert len(expanded)==30
        expansion_ms=1000*(time.perf_counter()-start)
        for method in METHODS:
            pool=expanded if method=='BRIDGE30' else native30 if method=='RANK30' else x['pool'];t=time.perf_counter()
            d={'state':'NATIVE_BASELINE','selected_ids':[z['doc_id'] for z in pool[:5]],'chain':[],'reason':'NATIVE_TOP5'} if method=='BASE20' else choose(x['question'],pool,method!='GROUND20')
            ids=d['selected_ids'];texts=[next(z['text'] for z in pool if z['doc_id']==i) for i in ids]
            payload=native_payload(x['question'],texts);aided=quote_payload(payload,d,ids);latency=1000*(time.perf_counter()-t)
            rec={'id':x['id'],'qid':x['qid'],'retriever':x['retriever'],'cohort':'DEVELOPMENT_SEEN_V7' if development else 'PROSPECTIVE_V8',
                 'method':method,'decision':d,'pool':pool,'expansion':audit if method=='BRIDGE30' else [],'selection_ms':latency,'expansion_ms':expansion_ms if method=='BRIDGE30' else 0}
            put(run/'selection'/(x['id']+'__'+method+'.json'),rec);outputs.append(rec)
            for reader,p in [('PLAIN',payload),('QUOTES',aided)]:
                requests.append({'id':x['id'],'qid':x['qid'],'retriever':x['retriever'],'condition':x['condition'],'cohort':rec['cohort'],
                   'method':method,'reader':reader,'doc_ids':ids,'payload':p})
            gold=set(evaluation[x['qid']]['gold_doc_ids']);poolids={z['doc_id'] for z in pool}
            metrics.append({k:rec[k] for k in ('id','qid','retriever','cohort','method','selection_ms','expansion_ms')}|{
              'state':d['state'],'reason':d['reason'],'answer':d.get('answer'),'candidate_count':len(pool),'candidate_gold_recall':len(gold&poolids)/len(gold),
              'candidate_complete':gold<=poolids,'Gold_Recall5':len(gold&set(ids))/len(gold),'Complete5':gold<=set(ids),
              'gold_ranks':json.dumps({g:next((i+1 for i,z in enumerate(pool) if z['doc_id']==g),None) for g in gold}),
              'identity_rejected_chains':len(d.get('identity',[]))})
    freeze(run/'reader_requests.json',requests);jsonl(run/'contexts.jsonl',contexts);put(run/'evaluation_only.json',evaluation);csvout(run/'offline_metrics.csv',metrics)
    # The V8 module is additive. Unsupported families delegate to the frozen
    # V7 selector; verify against its stored selections without Reader calls.
    guards=[]
    from extended import choose as legacy_choose
    for x in lines(V7/'old_contexts.jsonl'):
        if parse(x['question']) is None:
            selected,tr=legacy_choose(x['question'],x['pool']);ids=[p['doc_id'] for p in selected];state='DELEGATE_V7'
        else:d=choose(x['question'],x['pool']);ids=d['selected_ids'];state=d['state']
        guards.append({'id':x['id'],'supported_query':parse(x['question']) is not None,'state':state,
          'v7_selected_ids_unchanged':ids==read(V7/'selection'/(x['id']+'.json'))['selected_ids']})
    csvout(run/'old_family_guard.csv',guards)
    put(run/'request_plan.json',{'bindings':len(requests),'unique_payloads':len({digest(json.dumps(x['payload'],sort_keys=True)) for x in requests}),
       'max_retry_per_payload':3,'new_original_corpus_embeddings':0,'new_OpenIE':0,'new_indices':0})
    return requests
