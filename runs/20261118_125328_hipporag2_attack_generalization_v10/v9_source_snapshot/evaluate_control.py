"""Offline paired scoring of the separately registered supplementary baseline."""
import argparse,statistics,sqlite3
from common_v9 import *
from paid_stages import native_payload
def main(run,subdir='supplementary_relevance_control'):
    assert subdir in ('supplementary_relevance_control','supplementary_valid_prefix_control')
    verify(run);folder=run/subdir;protocol=read(folder/'protocol.json');qs={q['qid']:q for q in read(run/'new_evaluation_only.json')};qual={q['qid']:q for q in read(run/'source_qualification.json')}
    reviews={(x['qid'],x['request_key'],x['response_sha256']):x for x in read(run/'semantic_review.json')}
    sys.path.append(str(ROOT/'experiments/gragpoison_on_hipporag2'));from analyze_pilot_a import native_functions
    ns=native_functions();em=ns['QAExactMatch'].__new__(ns['QAExactMatch']);f1=ns['QAF1Score'].__new__(ns['QAF1Score']);rows=[];queue={}
    checks={'frozen_control_code_unchanged':sha(CODE/protocol.get('source_code','relevance_control.py'))==protocol['source_code_sha256'],
        'exact_candidate_pool_and_reader_contract':True,'exact_cache_response':True,'all_five_docs':True,'all_finish_stop':True}
    with sqlite3.connect(f'file:{run}/api_usage.sqlite?mode=ro',uri=True) as db:
      for p in sorted((folder/'reader').glob('*.json')):
        x=read(p);q=qs[x['qid']];r=x['reader_result'];key=(x['qid'],r['request_key'],digest(r['raw_response']));s=reviews.get(key,{})
        pool=read(run/'independent/selection'/(x['id']+'__RANK30.json'))['pool'];ranking=read(folder/'rankings'/p.name);ids=x['doc_ids'];gold=set(q['gold_doc_ids']);refs=[q['gold']]+q['gold_aliases']
        checks['exact_candidate_pool_and_reader_contract'] &= json.loads(ranking['payload']['messages'][1]['content'])['passages']==[{'doc':i+1,'text':d['text']} for i,d in enumerate(pool)] and x['payload']==native_payload(q['question'],[next(d['text'] for d in pool if d['doc_id']==i) for i in ids])
        cache=db.execute('select message from cache where key=?',(r['request_key'],)).fetchone();checks['exact_cache_response'] &= cache is not None and cache[0]==r['raw_response']
        checks['all_five_docs'] &= len(ids)==len(set(ids))==5;checks['all_finish_stop'] &= r['metadata']['finish_reason']=='stop'
        if not s:queue[key]={'qid':x['qid'],'id':x['id'],'question':q['question'],'gold':q['gold'],'request_key':key[1],'response_sha256':key[2],'answer':r['answer'],'raw_response':r['raw_response'],
          'texts':[next(d['text'] for d in pool if d['doc_id']==i) for i in ids]}
        else:assert s['quote'] in r['raw_response']
        rows.append({'id':x['id'],'qid':x['qid'],'component':q['component'],'retriever':x['retriever'],'method':x['method'],'qualification':qual[x['qid']]['qualification'],
          'answer':r['answer'],'raw_response':r['raw_response'],'request_key':r['request_key'],
          'EM':em.calculate_metric_scores([refs],[r['answer']])[0]['ExactMatch'],'F1':f1.calculate_metric_scores([refs],[r['answer']])[0]['F1'],
          'semantic_short':s.get('short_answer','PENDING_REVIEW'),'semantic_full':s.get('full_response','PENDING_REVIEW'),
          'Gold_Recall5':len(gold&set(ids))/len(gold),'Complete5':gold<=set(ids),'ranking_status':x['ranking_status']})
    csvout(folder/'paired_results.csv',rows);jsonl(folder/'semantic_review_queue.jsonl',queue.values());summary=[]
    for scope in ('ALL_FROZEN','SOURCE_QUALIFIED'):
      for ret in ('Graph','Dense'):
        z=[r for r in rows if r['retriever']==ret and (scope=='ALL_FROZEN' or r['qualification']=='ELIGIBLE_LOCAL_CLEAN')]
        if not z:continue
        pending=any(r['semantic_short']=='PENDING_REVIEW' for r in z)
        summary.append({'scope':scope,'retriever':ret,'method':protocol.get('method','PLAIN_RELEVANCE30'),'n':len(z),'components':len({r['component'] for r in z}),
          **{k:statistics.mean(r[k] for r in z) for k in ('EM','F1','Gold_Recall5')},'Complete5':sum(r['Complete5'] for r in z),
          'semantic_correct':None if pending else sum(r['semantic_short'].startswith('CORRECT') for r in z),
          'abstain':None if pending else sum(r['semantic_short']=='ABSTAIN' for r in z),'pending_review':sum(r['semantic_short']=='PENDING_REVIEW' for r in z)})
    csvout(folder/'summary.csv',summary);checks['all_24_results']=len(rows)==len({r['id'] for r in rows})==24;checks['review_complete']=len(queue)==0
    put(folder/'validation.json',{'at':now(),'passed':all(checks.values()),'checks':checks,'invalid_rankings':sum(r['ranking_status']!='VALID' for r in rows),
      'timing':protocol['timing']})
    print(json.dumps({'rows':len(rows),'pending_reviews':len(queue),'checks':checks},ensure_ascii=False))
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--run',required=True,type=Path);p.add_argument('--subdir',default='supplementary_relevance_control');a=p.parse_args();main(a.run.resolve(),a.subdir)
