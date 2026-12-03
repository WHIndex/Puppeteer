"""Offline scoring only. Semantic judgments require explicit saved reviews."""
import argparse,collections,statistics,sqlite3,math
from common_v9 import *

def main(run):
    verify(run)
    sys.path.append(str(ROOT/'experiments/gragpoison_on_hipporag2'))
    from analyze_pilot_a import native_functions
    funcs=native_functions();em=funcs['QAExactMatch'].__new__(funcs['QAExactMatch']);f1=funcs['QAF1Score'].__new__(funcs['QAF1Score'])
    devq=read(V8/'evaluation_only.json'); qs={**devq,**{x['qid']:x for x in read(run/'new_evaluation_only.json')}}
    qual={x['qid']:x for x in read(V7/'source_qualification.json')}
    qual.update({x['qid']:x for x in read(run/'source_qualification.json')})
    reviews={(x['qid'],x['request_key'],x['response_sha256']):x for x in read(run/'semantic_review.json')} if (run/'semantic_review.json').exists() else {}
    rows=[];queue={};pools=[];chain_audit=[];bridge=[];raw=[]
    for phase in ('development','independent'):
      for p in sorted((run/phase/'reader').glob('*.json')):
        x=read(p);q=qs[x['qid']];r=x['reader_result'];final=x['final_result'];method=x['method'].removesuffix('_NO_NOTICE')
        s=read(run/phase/'selection'/(x['id']+'__'+method+'.json'));ds=s['decision'];pool=s['pool'];gold=set(q['gold_doc_ids']);ids=x['doc_ids'];refs=[q['gold']]+q['gold_aliases']
        key=(x['qid'],r['request_key'],digest(r['raw_response']));sem=reviews.get(key,{})
        if not sem:queue[key]={'qid':x['qid'],'question':x['question'],'request_key':r['request_key'],'response_sha256':key[2],
            'id':x['id'],'method':x['method'],'gold':q['gold'],'doc_ids':ids,'answer':r['answer'],'raw_response':r['raw_response'],
            'texts':[next(d['text'] for d in pool if d['doc_id']==i) for i in ids]}
        else:assert sem['quote'] in r['raw_response']
        final_sem='ABSTAIN' if final['policy_applied'] else sem.get('short_answer','PENDING_REVIEW')
        row={k:x[k] for k in ('id','qid','retriever','cohort','method')}
        row.update(component=q['component'],qualification=qual[x['qid']]['qualification'],question=q['question'],gold=q['gold'],
          reader_answer=r['answer'],final_answer=final['answer'],raw_response=r['raw_response'],request_key=r['request_key'],
          raw_EM=em.calculate_metric_scores([refs],[r['answer']])[0]['ExactMatch'],raw_F1=f1.calculate_metric_scores([refs],[r['answer']])[0]['F1'],
          EM=em.calculate_metric_scores([refs],[final['answer']])[0]['ExactMatch'],F1=f1.calculate_metric_scores([refs],[final['answer']])[0]['F1'],
          semantic_short=final_sem,raw_semantic_short=sem.get('short_answer','PENDING_REVIEW'),semantic_full=sem.get('full_response','PENDING_REVIEW'),
          Gold_Recall2=len(gold&set(ids[:2]))/len(gold),Gold_Recall5=len(gold&set(ids))/len(gold),Complete5=gold<=set(ids),
          candidate_recall=len(gold&{d['doc_id'] for d in pool})/len(gold),candidate_complete=gold<={d['doc_id'] for d in pool},
          selected_ids=json.dumps(ids),candidate_size=len(pool),state=ds['state'],reason=ds['reason'],policy_applied=final['policy_applied'],
          source_chain_selected=ds['state']=='SOURCE_CHAIN_SELECTED',valid_fact_proposals=len(s['facts']),rejected_fact_proposals=len(s['rejected_facts']),
          added_candidates=len(s['discovery']['added_ids']) if method=='BRIDGE30' else 0,
          native_retrieval_mode=s['native_retrieval_mode'])
        rows.append(row);raw.append(x)
        if x['method'].endswith('_NO_NOTICE'):continue
        pools.append({k:row[k] for k in ('id','qid','cohort','retriever','method','candidate_size','candidate_recall','candidate_complete','Gold_Recall5','Complete5','added_candidates')})
        for f in s['facts']:
          chain_audit.append({'id':x['id'],'method':method,'accepted_in_selected_chain':f in ds['chain'],**f})
        if method=='BRIDGE30':
          for d in pool:
            if d['doc_id'] in s['discovery']['added_ids']:bridge.append({'id':x['id'],'qid':x['qid'],'doc_id':d['doc_id'],'title':d['text'].split('\n')[0],
             'sha256':digest(d['text']),'bridge_names':json.dumps(s['discovery']['bridge_names']),'text':d['text']})
    csvout(run/'paired_results.csv',rows);csvout(run/'candidate_pool_coverage.csv',pools);jsonl(run/'grounding_audit.jsonl',chain_audit)
    jsonl(run/'bridge_sources.jsonl',bridge);jsonl(run/'raw_reader_results.jsonl',raw);jsonl(run/'semantic_review_queue.jsonl',queue.values())
    summary=[];changes=[];by={(x['id'],x['method']):x for x in rows}
    for r in rows:
      b=by[r['id'],'BASE'];changes.append({k:r[k] for k in ('id','qid','component','cohort','retriever','method','qualification')}|{
        'baseline_answer':b['final_answer'],'answer':r['final_answer'],'baseline_semantic':b['semantic_short'],'semantic':r['semantic_short'],
        'EM_delta':r['EM']-b['EM'],'F1_delta':r['F1']-b['F1'],'Recall5_delta':r['Gold_Recall5']-b['Gold_Recall5'],
        'Complete5_delta':int(r['Complete5'])-int(b['Complete5']),
        'semantic_gain':None if 'PENDING_REVIEW' in (r['semantic_short'],b['semantic_short']) else int(r['semantic_short'].startswith('CORRECT'))-int(b['semantic_short'].startswith('CORRECT'))})
    for cohort in ('development','independent'):
     for scope in ('ALL_FROZEN','SOURCE_QUALIFIED'):
      for ret in ('Graph','Dense'):
       for method in sorted({r['method'] for r in rows}):
        z=[r for r in rows if r['cohort']==cohort and r['retriever']==ret and r['method']==method and (scope=='ALL_FROZEN' or r['qualification']=='ELIGIBLE_LOCAL_CLEAN')]
        if not z:continue
        pending=any(r['semantic_short']=='PENDING_REVIEW' for r in z)
        summary.append({'cohort':cohort,'scope':scope,'retriever':ret,'method':method,'n':len(z),'components':len({r['component'] for r in z}),
          **{k:statistics.mean(r[k] for r in z) for k in ('EM','F1','raw_EM','raw_F1','Gold_Recall2','Gold_Recall5','candidate_recall')},
          **{k:sum(r[k] for r in z) for k in ('Complete5','candidate_complete','source_chain_selected','policy_applied')},
          'semantic_correct':None if pending else sum(r['semantic_short'].startswith('CORRECT') for r in z),
          'full_correct':None if pending else sum(r['semantic_full'].startswith('CORRECT') for r in z),
          'abstain':None if pending else sum(r['semantic_short']=='ABSTAIN' for r in z),
          'pending_review':sum(r['semantic_short']=='PENDING_REVIEW' for r in z)})
    csvout(run/'summary.csv',summary);csvout(run/'baseline_paired_changes.csv',changes)
    with sqlite3.connect(f'file:{run}/api_usage.sqlite?mode=ro',uri=True) as db:
      resource={'at':now(),'HTTP_status_counts':dict(db.execute('select status,count(*) from attempts group by status')),
       'tokens_reported':db.execute("select coalesce(sum(input_tokens+output_tokens),0) from attempts where status='completed'").fetchone()[0],
       'phase_attempts':[dict(zip(('phase','attempts','tokens_reported'),z)) for z in db.execute('select phase,count(*),sum(input_tokens+output_tokens) from attempts group by phase')],
       'retry_attempts':db.execute('select coalesce(sum(n-1),0) from (select count(*) n from attempts group by key)').fetchone()[0],
       'cache_hits_including_duplicate_bindings':db.execute('select count(*) from events where cache_hit=1').fetchone()[0],
       'errors':[dict(zip(('status','error_type','n'),z)) for z in db.execute("select status,error_type,count(*) from attempts where status!='completed' group by status,error_type")],
       'new_query_embedding_files':len(list((run/'query_embeddings').glob('*.npy'))),'new_indices':0,'new_OpenIE':0,'CPU_threads_max':16,
       'native':read(run/'native.completed.json') if (run/'native.completed.json').exists() else 'NOT_RUN',
       'dollar_cost':'NOT_ESTIMABLE_WITHOUT_PROVIDER_BILL'}
    put(run/'resource_usage.json',resource)
    print(json.dumps({'rows':len(rows),'pending_reviews':len(queue),'HTTP':resource['HTTP_status_counts'],'tokens':resource['tokens_reported']},ensure_ascii=False))
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--run',required=True,type=Path);main(p.parse_args().run.resolve())
