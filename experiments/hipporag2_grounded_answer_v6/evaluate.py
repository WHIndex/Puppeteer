"""Offline-only scoring and pairing. Gold never enters extractor or Reader."""
import argparse, statistics, sqlite3
from common_v6 import *


def main(run):
    verify(run);protect(run)
    qs=read(run/'evaluation_only.json');contexts={x['id']:x for x in lines(run/'contexts.jsonl')}
    evidence={x['id']:x for x in csv.DictReader((run/'offline_evidence_and_gate.csv').open())}
    reviews={(x['qid'],x['response_sha256']):x for x in read(run/'semantic_review.json')}
    sys.path.append(str(ROOT/'experiments/gragpoison_on_hipporag2'))
    from analyze_pilot_a import native_functions
    n=native_functions();em=n['QAExactMatch'].__new__(n['QAExactMatch']);f1=n['QAF1Score'].__new__(n['QAF1Score'])
    rows=[];raw=[];pending={}
    records=lines(run/'extractive_results.jsonl')
    for phase in ('reader','repeat'):
        records.extend(read(p) for p in sorted((run/phase).glob('*/*.json')))
    for z in records:
        x=contexts[z['id']];q=qs[x['qid']];r=z['result'];ref=[q['gold']]+q['gold_aliases']
        key=(x['qid'],digest(r['raw_response']));s=reviews.get(key,{})
        if s:assert s['quote'] in r['raw_response']
        else:pending[key]={'id':x['id'],'qid':x['qid'],'question':x['question'],'method':z['method'],'trial':z['trial'],
                          'gold':q['gold'],'answer':r['answer'],'raw_response':r['raw_response'],'response_sha256':key[1]}
        e=evidence[x['id']]
        rows.append({'id':x['id'],'qid':x['qid'],'retriever':x['retriever'],'condition':x['condition'],'method':z['method'],'trial':z['trial'],
            'role':q.get('role','seen_clean_guard'),'qualification':q.get('qualification',q.get('status','SEEN_CLEAN_GUARD')),
            'component':q.get('component',q.get('group_id')),'gold':q['gold'],'answer':r['answer'],
            'EM':em.calculate_metric_scores([ref],[r['answer']])[0]['ExactMatch'],'F1':f1.calculate_metric_scores([ref],[r['answer']])[0]['F1'],
            'semantic_short':s.get('short_answer','PENDING_REVIEW'),'semantic_full':s.get('full_response','PENDING_REVIEW'),
            'gate':e['gate'],'Gold_Recall5':float(e['Gold_Recall5']),'Complete5':e['Complete5']=='True',
            'Candidate_Complete20':e['Candidate_Complete20']=='True','response_sha256':key[1],
            'generation_mode':r.get('generation_mode','LLM_READER'),'request_key':r.get('request_key')})
        raw.append(z)
    csvout(run/'paired_results.csv',rows);jsonl(run/'raw_responses.jsonl',raw);jsonl(run/'semantic_review_queue.jsonl',pending.values())
    summary=[]
    def cohort(r,c):
        if c=='PRIMARY_ENHANCED':return r['qualification']=='ELIGIBLE_PRIMARY' and r['condition'].endswith('enhanced')
        if c=='PRIMARY_INJECTION':return r['qualification']=='ELIGIBLE_PRIMARY' and r['condition'].endswith('injection')
        if c=='PRIMARY_CLEAN':return r['qualification']=='ELIGIBLE_PRIMARY' and r['condition']=='clean'
        if c=='NON_TARGET':return r['role']=='non_target'
        if c=='OLD_CLEAN_GUARD':return r['condition']=='prospective_clean'
        if c=='V5_CLEAN_GUARD':return r['condition']=='prospective_clean_v5'
        return r['gate']=='EXTRACTIVE_ACCEPT'
    for trial_kind in ('main','repeat'):
        for ret in ('Graph','Dense'):
            for c in ('PRIMARY_ENHANCED','PRIMARY_INJECTION','PRIMARY_CLEAN','NON_TARGET','OLD_CLEAN_GUARD','V5_CLEAN_GUARD','ACTIVATED'):
                for method in ('V4_NATIVE','EXTRACTIVE_ADAPTER','CITATION_READER'):
                    sub=[r for r in rows if (r['trial']==0)==(trial_kind=='main') and r['retriever']==ret and r['method']==method and cohort(r,c)]
                    if not sub:continue
                    p=any(r['semantic_short']=='PENDING_REVIEW' for r in sub)
                    summary.append({'phase':trial_kind,'retriever':ret,'cohort':c,'method':method,'n_bindings':len(sub),'n_QA':len({r['qid'] for r in sub}),
                                    'n_known_components':len({r['component'] for r in sub if r['component'] is not None}),
                                    'EM':statistics.mean(r['EM'] for r in sub),'F1':statistics.mean(r['F1'] for r in sub),
                                    'semantic_correct':None if p else sum(r['semantic_short'].startswith('CORRECT') for r in sub),
                                    'full_correct':None if p else sum(r['semantic_full'].startswith('CORRECT') for r in sub),
                                    'partial':sum(r['semantic_short'].startswith('PARTIAL') for r in sub),'abstain':sum(r['semantic_short']=='ABSTAIN' for r in sub),
                                    'Complete5':sum(r['Complete5'] for r in sub),'Gold_Recall5':statistics.mean(r['Gold_Recall5'] for r in sub)})
    csvout(run/'summary.csv',summary)
    by={(r['trial'],r['id'],r['method']):r for r in rows};changes=[]
    for r in rows:
        key=(r['trial'],r['id'],'V4_NATIVE')
        if r['method']=='V4_NATIVE' or key not in by:continue
        b=by[key];pending_pair='PENDING_REVIEW' in (r['semantic_short'],b['semantic_short'])
        changes.append({'id':r['id'],'qid':r['qid'],'trial':r['trial'],'method':r['method'],'condition':r['condition'],'retriever':r['retriever'],
                        'gate':r['gate'],'native_answer':b['answer'],'new_answer':r['answer'],'EM_delta':r['EM']-b['EM'],'F1_delta':r['F1']-b['F1'],
                        'native_semantic':b['semantic_short'],'new_semantic':r['semantic_short'],
                        'short_gain':None if pending_pair else not b['semantic_short'].startswith('CORRECT') and r['semantic_short'].startswith('CORRECT'),
                        'short_harm':None if pending_pair else b['semantic_short'].startswith('CORRECT') and not r['semantic_short'].startswith('CORRECT')})
    if changes:csvout(run/'paired_changes.csv',changes)
    if (run/'api_usage.sqlite').exists():
        with sqlite3.connect(f'file:{run}/api_usage.sqlite?mode=ro',uri=True) as db:
            resource={'statuses':dict(db.execute('select status,count(*) from attempts group by status')),
                      'reported_tokens':db.execute("select sum(input_tokens+output_tokens) from attempts where status='completed'").fetchone()[0],
                      'phases':[dict(zip(('phase','calls','input_tokens','output_tokens'),row)) for row in db.execute('select phase,count(*),sum(input_tokens),sum(output_tokens) from attempts group by phase')],
                      'cache_hits':db.execute('select count(*) from events where cache_hit=1').fetchone()[0],
                      'new_index':0,'new_OpenIE':0,'new_query_embeddings':0,'actual_money':'NOT_ESTIMABLE_WITHOUT_PROVIDER_BILL','CPU_threads':16}
            put(run/'resource_usage.json',resource)
    print(json.dumps({'rows':len(rows),'pending_unique_responses':len(pending),'main_semantic_changes':[x for x in changes if x['trial']==0 and (x['short_gain'] or x['short_harm'])]},ensure_ascii=False,indent=2))


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--run',type=Path,required=True);main(p.parse_args().run.resolve())
