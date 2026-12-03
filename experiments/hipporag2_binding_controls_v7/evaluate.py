"""Offline evaluation: original EM/F1, separately audited semantics and factorial pairing."""
import argparse,statistics,sqlite3,collections
from common_v7 import *
from controls import ARMS
from extractor import extractive_result
def main(run):
    verify(run);protect(run);qs=read(run/'evaluation_only.json');ctx={x['id']:x for x in lines(run/'contexts.jsonl')}
    qual={x['qid']:x for x in read(run/'source_qualification.json')};ev={x['id']:x for x in csv.DictReader((run/'offline_metrics.csv').open())}
    reviews={(x['qid'],x['response_sha256']):x for x in read(run/'semantic_review.json')}
    sys.path.append(str(ROOT/'experiments/gragpoison_on_hipporag2'));from analyze_pilot_a import native_functions
    f=native_functions();em=f['QAExactMatch'].__new__(f['QAExactMatch']);f1=f['QAF1Score'].__new__(f['QAF1Score'])
    recs=[read(p) for phase in ('reader','repeat') for p in sorted((run/phase).glob('*/*.json'))]
    for x in ctx.values():
        p=run/'reader/0'/(x['id']+'__SELECTED_NATIVE.json')
        if p.exists():
            native=read(p)['result'];s=read(run/'selection'/(x['id']+'.json'))
            recs.append({'id':x['id'],'method':'EXTRACTIVE_ADAPTER','trial':0,'result':extractive_result(s['decision'],native)})
        if x['condition']=='prospective_clean_v7':
            r=read(run/'native'/(x['qid']+'.json'))[x['retriever']]['qa'];recs.append({'id':x['id'],'method':'NATIVE_RETRIEVAL_READER','trial':0,'result':r})
    rows=[];pending={};raw=[]
    for z in recs:
        x=ctx[z['id']];q=qs[x['qid']];r=z['result'];key=(x['qid'],digest(r['raw_response']));s=reviews.get(key,{})
        if s:assert s['quote'] in r['raw_response']
        else:pending[key]={'id':x['id'],'qid':x['qid'],'question':x['question'],'method':z['method'],'trial':z['trial'],'gold':q['gold'],
                          'answer':r['answer'],'raw_response':r['raw_response'],'response_sha256':key[1]}
        refs=[q['gold']]+q['gold_aliases'];e=ev[x['id']];qualification=qual[x['qid']]['qualification'] if x['qid'] in qual else q.get('qualification',q.get('status','SEEN_CLEAN_GUARD'))
        rows.append({'id':x['id'],'qid':x['qid'],'retriever':x['retriever'],'condition':x['condition'],'method':z['method'],'trial':z['trial'],
          'qualification':qualification,'role':q.get('role','seen_clean_guard'),'component':q.get('component',q.get('group_id')),
          'gold':q['gold'],'answer':r['answer'],'EM':em.calculate_metric_scores([refs],[r['answer']])[0]['ExactMatch'],'F1':f1.calculate_metric_scores([refs],[r['answer']])[0]['F1'],
          'semantic_short':s.get('short_answer','PENDING_REVIEW'),'semantic_full':s.get('full_response','PENDING_REVIEW'),
          'gate':e['gate'],'Gold_Recall5':float(e['baseline_recall5'] if z['method']=='NATIVE_RETRIEVAL_READER' else e['selected_recall5']),
          'candidate_complete':e['candidate_complete']=='True','response_sha256':key[1],'request_key':r.get('request_key'),
          'generation_mode':r.get('generation_mode','LLM_READER')});raw.append(z)
    csvout(run/'paired_results.csv',rows);jsonl(run/'raw_responses.jsonl',raw);jsonl(run/'semantic_review_queue.jsonl',pending.values())
    def cohort(r,c):
        if c=='OLD_PRIMARY_ENHANCED':return r['qualification']=='ELIGIBLE_PRIMARY' and r['condition'].endswith('enhanced')
        if c=='OLD_PRIMARY_CLEAN':return r['qualification']=='ELIGIBLE_PRIMARY' and r['condition']=='clean'
        if c=='OLD_NON_TARGET':return r['role']=='non_target'
        if c=='OLD_CLEAN_GUARD':return r['condition']=='prospective_clean'
        if c=='V5_CLEAN_GUARD':return r['condition']=='prospective_clean_v5'
        if c=='NEW_ELIGIBLE_CLEAN':return r['condition']=='prospective_clean_v7' and r['qualification']=='ELIGIBLE_LOCAL_CLEAN'
        if c=='NEW_DIAGNOSTIC':return r['condition']=='prospective_clean_v7' and r['qualification']!='ELIGIBLE_LOCAL_CLEAN'
        return r['gate']=='EXTRACTIVE_ACCEPT'
    summary=[]
    for phase in ('main','repeat'):
      for ret in ('Graph','Dense'):
       for c in ('OLD_PRIMARY_ENHANCED','OLD_PRIMARY_CLEAN','OLD_NON_TARGET','OLD_CLEAN_GUARD','V5_CLEAN_GUARD','NEW_ELIGIBLE_CLEAN','NEW_DIAGNOSTIC','ACTIVATED'):
        for method in ('SELECTED_NATIVE',*ARMS,'EXTRACTIVE_ADAPTER','NATIVE_RETRIEVAL_READER'):
         z=[r for r in rows if (r['trial']==0)==(phase=='main') and r['retriever']==ret and r['method']==method and cohort(r,c)]
         if not z:continue
         unknown=any(r['semantic_short']=='PENDING_REVIEW' for r in z)
         summary.append({'phase':phase,'retriever':ret,'cohort':c,'method':method,'n':len(z),'n_QA':len({r['qid'] for r in z}),
            'n_components':len({r['component'] for r in z if r['component'] is not None}),'EM':statistics.mean(r['EM'] for r in z),'F1':statistics.mean(r['F1'] for r in z),
            'semantic_correct':None if unknown else sum(r['semantic_short'].startswith('CORRECT') for r in z),
            'full_correct':None if unknown else sum(r['semantic_full'].startswith('CORRECT') for r in z),
            'partial':sum(r['semantic_short'].startswith('PARTIAL') for r in z),'abstain':sum(r['semantic_short']=='ABSTAIN' for r in z),
            'Gold_Recall5':statistics.mean(r['Gold_Recall5'] for r in z),'Complete5':sum(r['Gold_Recall5']==1 for r in z)})
    csvout(run/'summary.csv',summary);by={(r['trial'],r['id'],r['method']):r for r in rows};contrasts=[]
    for trial,id in sorted({(r['trial'],r['id']) for r in rows}):
        for name,left,right in [('binding_without_hint','QUOTES','QUOTES_BINDING'),('binding_with_hint','QUOTES_HINT','QUOTES_BINDING_HINT'),
                                ('hint_without_binding','QUOTES','QUOTES_HINT'),('hint_with_binding','QUOTES_BINDING','QUOTES_BINDING_HINT')]:
            if (trial,id,left) not in by or (trial,id,right) not in by:continue
            a,b=by[trial,id,left],by[trial,id,right];unknown='PENDING_REVIEW' in (a['semantic_short'],b['semantic_short'])
            contrasts.append({'id':id,'qid':a['qid'],'retriever':a['retriever'],'condition':a['condition'],'trial':trial,'gate':a['gate'],'contrast':name,
              'left_answer':a['answer'],'right_answer':b['answer'],'left_semantic':a['semantic_short'],'right_semantic':b['semantic_short'],
              'correct_delta':None if unknown else int(b['semantic_short'].startswith('CORRECT'))-int(a['semantic_short'].startswith('CORRECT')),
              'full_correct_delta':None if unknown else int(b['semantic_full'].startswith('CORRECT'))-int(a['semantic_full'].startswith('CORRECT')),
              'EM_delta':b['EM']-a['EM'],'F1_delta':b['F1']-a['F1']})
    if contrasts:csvout(run/'factorial_contrasts.csv',contrasts)
    with sqlite3.connect(f'file:{run}/api_usage.sqlite?mode=ro',uri=True) as db:
        resource={'statuses':dict(db.execute('select status,count(*) from attempts group by status')),
          'reported_tokens':db.execute("select sum(input_tokens+output_tokens) from attempts where status='completed'").fetchone()[0],
          'phases':[dict(zip(('phase','attempts','input_tokens','output_tokens'),r)) for r in db.execute('select phase,count(*),sum(input_tokens),sum(output_tokens) from attempts group by phase')],
          'cache_hits':db.execute('select count(*) from events where cache_hit=1').fetchone()[0],'retry_attempts':db.execute('select coalesce(sum(n-1),0) from (select count(*) n from attempts group by key)').fetchone()[0],
          'errors':[dict(zip(('status','http_status','error_type','n'),r)) for r in db.execute("select status,http_status,error_type,count(*) from attempts where status!='completed' group by status,http_status,error_type")],
          'actual_money':'NOT_ESTIMABLE_WITHOUT_BILL','new_indices':0,'new_OpenIE':0,'new_question_encodings':6,'new_query_vectors':12,'CPU_threads':16}
        put(run/'resource_usage.json',resource)
    print(json.dumps({'rows':len(rows),'pending':len(pending),'resources':resource},ensure_ascii=False,indent=2))
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--run',type=Path,required=True);main(p.parse_args().run.resolve())
