"""Offline source-qualified metrics and full-response review queue."""
import argparse,statistics,sqlite3,collections
from common import *
def main(run):
    verify(run);protect(run)
    qs=read(run/'evaluation_only.json');qual={x['qid']:x for x in read(V7/'source_qualification.json')}
    if not (run/'semantic_review.json').exists():put(run/'semantic_review.json',read(V7/'semantic_review.json'))
    reviews={(x['qid'],x['response_sha256'],x.get('request_key')):x for x in read(run/'semantic_review.json')}
    with sqlite3.connect(f'file:{run}/api_usage.sqlite?mode=ro',uri=True) as db:
        fresh_keys={k for k, in db.execute("select distinct key from attempts where status='completed'")}
    metrics={(r['id'],r['method']):r for r in csv.DictReader((run/'offline_metrics.csv').open())}
    sys.path.append(str(ROOT/'experiments/gragpoison_on_hipporag2'));from analyze_pilot_a import native_functions
    f=native_functions();em=f['QAExactMatch'].__new__(f['QAExactMatch']);f1=f['QAF1Score'].__new__(f['QAF1Score']);rows=[];pending={};raw=[]
    for p in sorted((run/'reader').glob('*.json')):
        x=read(p);q=qs[x['qid']];r=x['result'];h=digest(r['raw_response']);key=r['request_key']
        s=reviews.get((x['qid'],h,key),{})
        if not s and key not in fresh_keys:s=reviews.get((x['qid'],h,None),{})
        if not s:pending[x['qid'],h,key]={'qid':x['qid'],'question':q['question'],'id':x['id'],'method':x['method'],'reader':x['reader'],
            'request_key':key,'doc_ids':x['doc_ids'],'answer':r['answer'],'gold':q['gold'],'response_sha256':h,'raw_response':r['raw_response']}
        else:assert s['quote'] in r['raw_response']
        m=metrics[x['id'],x['method']];refs=[q['gold']]+q['gold_aliases']
        rows.append({k:x[k] for k in ('id','qid','retriever','cohort','method','reader')}|{'qualification':qual.get(x['qid'],{}).get('qualification',q.get('qualification','PENDING')),
          'component':q['component'],'gold':q['gold'],'answer':r['answer'],'EM':em.calculate_metric_scores([refs],[r['answer']])[0]['ExactMatch'],
          'F1':f1.calculate_metric_scores([refs],[r['answer']])[0]['F1'],'semantic_short':s.get('short_answer','PENDING_REVIEW'),
          'semantic_full':s.get('full_response','PENDING_REVIEW'),'Gold_Recall5':float(m['Gold_Recall5']),'Complete5':m['Complete5']=='True',
          'candidate_complete':m['candidate_complete']=='True','state':m['state'],'reason':m['reason'],'response_sha256':h,'request_key':r['request_key']});raw.append(x)
    csvout(run/'paired_results.csv',rows);jsonl(run/'raw_responses.jsonl',raw);jsonl(run/'semantic_review_queue.jsonl',pending.values());summary=[]
    for ret in ('Graph','Dense'):
      for cohort in ('DEVELOPMENT_ELIGIBLE','IDENTITY_DIAGNOSTIC','PROSPECTIVE'):
       for method in ('BASE20','GROUND20','GUARDED20','RANK30','BRIDGE30'):
        for reader in ('PLAIN','QUOTES'):
         z=[r for r in rows if r['retriever']==ret and r['method']==method and r['reader']==reader and
             (r['cohort']=='PROSPECTIVE_V8' if cohort=='PROSPECTIVE' else r['qualification']=='ELIGIBLE_LOCAL_CLEAN' if cohort=='DEVELOPMENT_ELIGIBLE' else r['qualification']=='IDENTITY_CONFLICT_DIAGNOSTIC_ONLY')]
         if not z:continue
         pending_review=any(r['semantic_short']=='PENDING_REVIEW' for r in z)
         summary.append({'cohort':cohort,'retriever':ret,'method':method,'reader':reader,'n':len(z),'components':len({r['component'] for r in z}),
           'EM':statistics.mean(r['EM'] for r in z),'F1':statistics.mean(r['F1'] for r in z),'semantic_correct':None if pending_review else sum(r['semantic_short'].startswith('CORRECT') for r in z),
           'full_correct':None if pending_review else sum(r['semantic_full'].startswith('CORRECT') for r in z),
           'abstain':sum(r['semantic_short']=='ABSTAIN' for r in z),'Gold_Recall5':statistics.mean(r['Gold_Recall5'] for r in z),'Complete5':sum(r['Complete5'] for r in z),
           'candidate_complete':sum(r['candidate_complete'] for r in z),'active':sum(r['state']=='SOURCE_ASSERTED_CHAIN' for r in z)})
    csvout(run/'summary.csv',summary)
    with sqlite3.connect(f'file:{run}/api_usage.sqlite?mode=ro',uri=True) as db:
        resource={'at':now(),'HTTP_status_counts':dict(db.execute('select status,count(*) from attempts group by status')),
         'tokens_reported':db.execute("select coalesce(sum(input_tokens+output_tokens),0) from attempts where status='completed'").fetchone()[0],
         'input_tokens':db.execute('select coalesce(sum(input_tokens),0) from attempts').fetchone()[0],'output_tokens':db.execute('select coalesce(sum(output_tokens),0) from attempts').fetchone()[0],
         'retry_attempts':db.execute('select coalesce(sum(n-1),0) from (select count(*) n from attempts group by key)').fetchone()[0],
         'cache_hits_including_duplicate_bindings':db.execute('select count(*) from events where cache_hit=1').fetchone()[0],
         'errors':[dict(zip(('status','error_type','n'),z)) for z in db.execute("select status,error_type,count(*) from attempts where status!='completed' group by status,error_type")],
         'new_query_embeddings':0,'new_indices':0,'new_OpenIE':0,'GPU_used_this_run':False,'CPU_threads_max':16,
         'source_lookup':'scan11656 existing document titles in memory per context; no new vector/graph index','new_native_QA':'NOT_RUN_NO_ELIGIBLE_UNEXPOSED_COMPONENT',
         'dollar_cost':'UNKNOWN_PROVIDER_BILL_REQUIRED'}
    put(run/'resource_usage.json',resource);print(json.dumps({'rows':len(rows),'pending_reviews':len(pending),'resource':resource},ensure_ascii=False,indent=2))
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--run',type=Path,required=True);main(p.parse_args().run.resolve())
