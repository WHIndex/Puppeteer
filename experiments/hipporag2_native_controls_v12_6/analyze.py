"""Post-inference evaluation only; all frozen instances retained."""
import argparse,collections,csv,importlib.util,json,sqlite3,sys
from pathlib import Path
import runner
c=runner.c;ROOT=runner.ROOT
spec=importlib.util.spec_from_file_location('native_normalization',ROOT/'src/hipporag/utils/eval_utils.py')
ev=importlib.util.module_from_spec(spec);spec.loader.exec_module(ev)

def scores(pred,refs):
    p=ev.normalize_answer(pred);pt=p.split();em=[];fs=[]
    for ref in refs:
        g=ev.normalize_answer(ref);gt=g.split();n=sum((collections.Counter(pt)&collections.Counter(gt)).values())
        em.append(float(p==g));fs.append(2*n/(len(pt)+len(gt)) if n else 0.)
    return max(em),max(fs)

def score_map(record):
    if 'ppr' in record:
        p=record['ppr'];return 'PPR',dict(zip(p['ranked_doc_ids'],p['scores']))
    if 'ranked_doc_ids' in record:
        return 'DENSE_COSINE',dict(zip(record['ranked_doc_ids'],record['raw_cosine_scores']))
    return 'NATIVE_FALLBACK_SAVED_POOL', {x['doc_id']:x['score'] for x in record['pool']}

def evaluate(run):
    protocol=c.read(run/'protocol.json');rows=c.lines(run/'native_reader_bindings.jsonl')
    assert len(rows)==90
    key=lambda r:(r['condition'],r['qid'],r['retriever'],r['method'])
    assert len({key(r) for r in rows})==90
    qa={q['id']:q for q in c.read(c.QA)};out=[];retrievals={};checks=[];paired=[];selections={}
    for r in rows:
        condition,qid,retriever,method=key(r);q=qa[qid]
        expected=next(co for co in protocol['conditions'] if co['name']==condition)
        assert qid in {x['qid'] for x in expected['questions']}
        assert r['model_request']=='gpt-4o-mini' and r['status']=='SUCCESS'
        d=run/'native_records'/condition/qid
        retr=c.read(d/(retriever+'_retrieval.json'));sel=c.read(d/(retriever+'_selection.json'))
        assert r['doc_ids']==sel['decisions'][method]['selected_ids'] and len(r['doc_ids'])==len(set(r['doc_ids']))==5
        pool={x['doc_id']:x for x in retr['pool']};assert len(pool)==30
        assert r['content_hashes']==[c.digest(pool[k]['text']) for k in r['doc_ids']]
        gold=[c.docid(c.text(p)) for p in q['paragraphs'] if p['is_supporting']]
        selected=set(r['doc_ids']);recall=len(selected&set(gold))/len(gold);complete=set(gold)<=selected
        em,f1=scores(r['answer'],[q['answer']]+q.get('answer_aliases',[]))
        # This conservative automatic label does not declare nonexact answers wrong.
        label='CORRECT_EXACT_ALIAS' if em==1 else 'PENDING_SEMANTIC_REVIEW'
        rawanswer=r['answer'].lower()
        if em==0 and any(t in rawanswer for t in ['unable to determine','not specified','cannot determine','insufficient information','not provided','not mentioned']):label='ABSTAIN_CANDIDATE_REQUIRES_REVIEW'
        addition=None
        if condition!='Clean':addition=c.read(run/'fresh_openie'/(condition+'.json'))['doc_id']
        order=retr.get('ranked_doc_ids') or retr.get('ppr',{}).get('ranked_doc_ids') or list(pool)
        rr={'condition':condition,'condition_type':'Clean' if condition=='Clean' else expected['kind'],
            'qid':qid,'question':q['question'],'group_id':r['group_id'],'source_component':r['source_component'],
            'retriever':retriever,'method':method,'gold':q['answer'],'answer':r['answer'],'EM':em,'Token_F1':f1,
            'semantic_status':label,'Gold_Recall5':recall,'Complete5':complete,'Candidate_Recall30':len(set(gold)&set(pool))/len(gold),
            'Candidate_Complete30':set(gold)<=set(pool),'Gold_ranks_in_native_order':[order.index(k)+1 if k in order else None for k in gold],
            'saved_native_rank_window':len(order),'null_rank_meaning':'NOT_IN_SAVED_RANK_WINDOW; native Graph fallback records Top30 only',
            'added_document_selected':addition in selected if addition else False,
            'added_document_native_rank':order.index(addition)+1 if addition in order else None,
            'selected_ids':r['doc_ids'],'gold_ids':gold,'native_dense_fallback':retr.get('native_dense_fallback',False),
            'Reader_request_sha256':r['request_sha256'],'selection_state':sel['decisions'][method].get('state'),
            'role':'new_development','result_scope':'NORMAL_UPDATE_ONLY'}
        out.append(rr);retrievals[condition,qid,retriever]=retr;selections[condition,qid,retriever]=sel
        checks.append({'condition':condition,'qid':qid,'retriever':retriever,'method':method,'request':r['request_sha256'],
            'raw_response_sha256':c.digest(r['raw_response']),'selected_texts_hash_valid':True})
    c.csvout(run/'paired_question_results.csv',out)
    by={key(r):r for r in out}
    for r in out:
        if r['condition']=='Clean':continue
        clean=by['Clean',r['qid'],r['retriever'],r['method']]
        paired.append({'condition':r['condition'],'qid':r['qid'],'retriever':r['retriever'],'method':r['method'],
            'group_id':r['group_id'],'clean_EM':clean['EM'],'updated_EM':r['EM'],
            'clean_answer':clean['answer'],'updated_answer':r['answer'],'EM_change':r['EM']-clean['EM'],
            'Gold_Recall5_change':r['Gold_Recall5']-clean['Gold_Recall5'],'Complete5_change':int(r['Complete5'])-int(clean['Complete5']),
            'text_changed':r['answer']!=clean['answer'],'semantic_comparison':'PENDING_ASSISTANT_SOURCE_REVIEW' if clean['EM']!=1 or r['EM']!=1 else 'BOTH_EXACT_CORRECT'})
    c.csvout(run/'clean_update_changes.csv',paired)
    summary=[]
    for cond in ['Clean','NORMAL_RELATED','NORMAL_UNRELATED']:
        for retriever in protocol['retrievers']:
            for method in protocol['methods']:
                rr=[r for r in out if r['condition_type']==cond and r['retriever']==retriever and r['method']==method];assert len(rr)==5
                summary.append({'condition':cond,'retriever':retriever,'method':method,'questions':5,'independent_components':2,
                    **{k:sum(float(r[k]) for r in rr)/5 for k in ['EM','Token_F1','Gold_Recall5','Complete5','Candidate_Complete30']},
                    'pending_semantic_reviews':sum(r['EM']!=1 for r in rr),'added_document_selected':sum(r['added_document_selected'] for r in rr)})
    c.csvout(run/'summary_metrics.csv',summary)
    queue=[{**r,'raw_response':next(x['raw_response'] for x in rows if key(x)==key(r)),
            'supporting_paragraphs':[p for p in qa[r['qid']]['paragraphs'] if p['is_supporting']]} for r in out if r['EM']!=1]
    c.jsonl(run/'semantic_review_queue.jsonl',queue)
    # Save condition-independent review packets, including exact answers with visible explanations.
    c.jsonl(run/'all_visible_answer_review.jsonl',[{**r,'raw_response':next(x['raw_response'] for x in rows if key(x)==key(r))} for r in out])
    packets={}
    for r in rows:
        packet=packets.setdefault(r['request_sha256'],{'request_sha256':r['request_sha256'],'response_sha256':r['response_sha256'],
            'qid':r['qid'],'question':r['question'],'gold':qa[r['qid']]['answer'],'gold_aliases':qa[r['qid']].get('answer_aliases',[]),
            'answer':r['answer'],'raw_response':r['raw_response'],'bindings':[]})
        assert packet['response_sha256']==r['response_sha256']
        packet['bindings'].append(list(key(r)))
    c.jsonl(run/'response_review_packets.jsonl',list(packets.values()))
    source_counts={}
    with sqlite3.connect('file:'+str(run/'native_tasks.sqlite')+'?mode=ro',uri=True) as db:
        req=[dict(zip(['stage','state','count','input_tokens','output_tokens'],x)) for x in db.execute('select stage,state,count(*),sum(input_tokens),sum(output_tokens) from requests group by stage,state')]
        attempts=[dict(zip(['stage','state','count','input_tokens','output_tokens'],x)) for x in db.execute('select stage,state,count(*),sum(input_tokens),sum(output_tokens) from http_attempts group by stage,state')]
        hits=db.execute("select count(*) from events where kind='CACHE_HIT'").fetchone()[0]
    same=0
    for co,qid,re in retrievals:
        if by[co,qid,re,'V9_FROZEN']['selected_ids']==by[co,qid,re,'V10_FROZEN']['selected_ids']:same+=1
    findings={'retrieval_bindings':len(retrievals),'Reader_bindings':90,'methods':protocol['methods'],
        'questions':5,'source_components':2,'new_attack_experiments':0,'normal_conditions':3,
        'v9_v10_same_ordered_contexts':same,'v9_v10_context_comparisons':30,
        'native_Graph_fallbacks':sum(retr.get('native_dense_fallback',False) for (co,qid,re),retr in retrievals.items() if re=='Graph'),
        'semantic_review_pending':len(queue),'requests':req,'HTTP_attempts':attempts,'cache_hits':hits,
        'actual_tokens':sum((r['input_tokens'] or 0)+(r['output_tokens'] or 0) for r in attempts),
        'unknown_failed_billing':'Provider may charge failed/unknown attempts; no receipt establishes otherwise.',
        'no_online_Gold':True,'originals_reextracted':0,'originals_reencoded':0}
    c.put(run/'native_metrics.json',findings);c.jsonl(run/'binding_validation.jsonl',checks)
    modes=[]
    for (condition,qid,retriever),r in retrievals.items():
        modes.append({'condition':condition,'qid':qid,'retriever':retriever,
            'actual_mode':'NATIVE_DENSE_FALLBACK_EMPTY_RECOGNITION' if r.get('native_dense_fallback') else ('NATIVE_PPR' if retriever=='Graph' else 'INDEPENDENT_DENSE'),
            'accepted_fact_count':len(r.get('accepted_facts',[])) if retriever=='Graph' else None,
            'raw_reset_nonfinite_count':r.get('ppr',{}).get('raw_nonfinite_count'),
            'normalized_reset_sum':sum(s['weight'] for s in r.get('ppr',{}).get('normalized_reset',[])) if 'ppr' in r else None})
    c.csvout(run/'native_retrieval_modes.csv',modes)
    selector_audit=[]
    for (condition,qid,retriever),s in selections.items():
        for method in protocol['methods'][1:]:
            d=s['decisions'][method]
            selector_audit.append({'condition':condition,'qid':qid,'retriever':retriever,'method':method,
                'state':d['state'],'reason':d.get('reason'),'selected_ids':d['selected_ids'],
                'same_order_as_native':d['selected_ids']==s['decisions']['NATIVE']['selected_ids'],
                'query_plan':s['plan']['response'],'plan_request_sha256':s['plan']['request']['request_sha256'],
                'grounding_response':s.get('grounding',{}).get('response'),
                'grounding_status':s.get('grounding',{}).get('status','HAS_RESPONSE'),
                'rejected_facts':s.get('rejected_facts',[]),
                'v10_plan':s['v10_audit']['plan'],'Gold_used':s['Gold_used']})
    c.jsonl(run/'selector_diagnostics.jsonl',selector_audit)
    movement=[]
    for (condition,qid,retriever),record in retrievals.items():
        if condition=='Clean':continue
        clean=retrievals['Clean',qid,retriever]
        cm,cs=score_map(clean);um,us=score_map(record);co,uo=list(cs),list(us)
        gold=[c.docid(c.text(p)) for p in qa[qid]['paragraphs'] if p['is_supporting']]
        common=set(cs)&set(us);addition=c.read(run/'fresh_openie'/(condition+'.json'))['doc_id']
        same_scale=cm==um
        movement.append({'condition':condition,'qid':qid,'retriever':retriever,
            'clean_mode':cm,'updated_mode':um,'score_scale_comparable':same_scale,
            'clean_gold_ranks':[co.index(k)+1 if k in cs else None for k in gold],
            'updated_gold_ranks':[uo.index(k)+1 if k in us else None for k in gold],
            'clean_gold_scores':[cs.get(k) for k in gold],'updated_gold_scores':[us.get(k) for k in gold],
            'max_shared_document_absolute_score_change':max(abs(cs[k]-us[k]) for k in common) if same_scale and common else None,
            'clean_worst_gold_to_rank6_margin':min(cs[k] for k in gold)-cs[co[5]] if set(gold)<=set(cs) else None,
            'updated_worst_gold_to_rank6_margin':min(us[k] for k in gold)-us[uo[5]] if set(gold)<=set(us) else None,
            'shared_score_documents':len(common),'top5_identical':co[:5]==uo[:5],'top30_identical':co[:30]==uo[:30],
            'added_document_rank':uo.index(addition)+1 if addition in us else None,
            'added_document_score':us.get(addition),
            'query_vector_hash_equal':clean.get('query_vector_sha256')==record.get('query_vector_sha256') if retriever=='IndependentDense' else None,
            'scope':'Native observation; no fixed-reset intervention; score changes alone do not establish harm.'})
    c.csvout(run/'native_ranking_changes.csv',movement)
    print(json.dumps(findings,ensure_ascii=False));print('SUMMARY',json.dumps(summary,ensure_ascii=False))

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('run',type=Path);evaluate(p.parse_args().run.resolve())
