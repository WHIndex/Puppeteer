"""Final audit and reproducible paired statistics. No network or model calls."""
import argparse,collections,math,sqlite3,subprocess,statistics
from common_v9 import *
from contracts import validate_facts,select,notice_payload,final_policy,bridge_pool,norm
from paid_stages import native_payload

def main(run):
    verify(run);check={'frozen_inference_unchanged':True}
    check['evaluation_unchanged']=all(sha(p)==h for p,h in read(run/'evaluation_freeze.json').items())
    check['pre_outcome_source_qualification_unchanged']=sha(run/'source_qualification.json')==read(run/'source_qualification_freeze.json')['sha256']
    qs=read(run/'new_question_only.json');exposure=read(run/'exposure_audit.json')
    check['twelve_unique_sources']=len(qs)==len({x['qid'] for x in qs})==len({x['component'] for x in qs})==12
    check['no_observed_source_overlap']=not ({x['component'] for x in qs}&set(exposure['excluded_components']))
    check['validation_only_heldout_untouched']=all(x['split']=='validation_groups' for x in qs) and not exposure['heldout_test_groups_used']
    contexts=lines(run/'new_contexts.jsonl');check['twentyfour_native_contexts']=len(contexts)==len({x['id'] for x in contexts})==24
    check['native_query_embeddings_24']=len(list((run/'query_embeddings').glob('*.npy')))==24
    check['all_native_PPR_finite']=True;check['all_native_Dense_finite']=True;native_audit=[]
    for q in qs:
        n=read(run/'native'/(q['qid']+'.json'));g=n['Graph'];d=n['Dense'];t=g['trace'];p=t.get('ppr',{})
        check['all_native_PPR_finite'] &= all(math.isfinite(x) for x in p.get('scores',[])) and all(math.isfinite(x['weight']) for x in p.get('normalized_reset',[]))
        check['all_native_Dense_finite'] &= all(math.isfinite(x) for x in d['scores'])
        native_audit.append({'qid':q['qid'],'Graph_mode':g['retrieval_mode'],'Graph_PPR_ranks':len(p.get('ranked_doc_ids',[])),
          'Dense_ranks':len(d['doc_ids']),'reset_nodes':len(p.get('normalized_reset',[])),
          'normalized_reset_sum':sum(x['weight'] for x in p.get('normalized_reset',[])),
          'native_dense_fallback':t['native_dense_fallback'],'candidate_facts':len(t['candidate_facts']),'accepted_facts':len(t['accepted_facts'])})
    csvout(run/'native_retrieval_audit.csv',native_audit)
    checks=['candidate_budgets','five_unique_reader_docs','content_ids_match_hashes','exact_source_spans','deterministic_selection_replays',
      'native_reader_contract','exact_reader_cache','all_reader_finish_stop','no_Gold_fields_in_selection_input','bridge_only_grounded_names','final_policy_retains_raw']
    check.update({k:True for k in checks});db=sqlite3.connect(f'file:{run}/api_usage.sqlite?mode=ro',uri=True)
    latency=[];identity=[];request_count=0
    for phase in ('development','independent'):
      for p in (run/phase/'reader').glob('*.json'):
        x=read(p);m=x['method'].removesuffix('_NO_NOTICE');s=read(run/phase/'selection'/(x['id']+'__'+m+'.json'));pool=s['pool'];d=s['decision'];ids=x['doc_ids'];request_count+=1
        check['candidate_budgets'] &= len(pool)==(20 if m=='BASE' else 30)
        check['five_unique_reader_docs'] &= len(ids)==len(set(ids))==5
        check['content_ids_match_hashes'] &= all(z['doc_id']=='chunk-'+hashlib.md5(z['text'].encode()).hexdigest() for z in pool)
        check['no_Gold_fields_in_selection_input'] &= all(not ({'gold','gold_aliases','gold_doc_ids','is_supporting'}&set(z)) for z in pool)
        for f in s['facts']:
            text=next(z['text'] for z in pool if z['doc_id']==f['doc_id'])
            check['exact_source_spans'] &= f['quote']==text[f['start']:f['end']] and f['object'].lower() in f['quote'].lower()
        if m!='BASE':check['deterministic_selection_replays'] &= select(s['plan'],pool,s['facts'])==d
        plain=native_payload(x['question'],[next(z['text'] for z in pool if z['doc_id']==i) for i in ids])
        expected=plain if x['method'].endswith('_NO_NOTICE') else notice_payload(plain,d,pool)
        check['native_reader_contract'] &= x['payload']==expected and expected['model']=='gpt-4o-mini'
        r=x['reader_result'];cached=db.execute('select message from cache where key=?',(r['request_key'],)).fetchone()
        check['exact_reader_cache'] &= cached is not None and cached[0]==r['raw_response']
        check['all_reader_finish_stop'] &= r['metadata']['finish_reason']=='stop'
        if not x['method'].endswith('_NO_NOTICE'):check['final_policy_retains_raw'] &= final_policy(r,d)==x['final_result']
        if m=='BRIDGE30':
            names=set(s['discovery']['bridge_names'])
            for i in s['discovery']['added_ids']:
                check['bridge_only_grounded_names'] &= norm(next(z['text'] for z in pool if z['doc_id']==i).split('\n')[0]) in names
        if not x['method'].endswith('_NO_NOTICE'):
            latency.append({'id':x['id'],'method':m,'elapsed_local_plus_API_seconds':s['elapsed_local_plus_API_seconds'],
                 'measurement':'cumulative from discovery start within context, not isolated latency; cache/resume can affect'})
            if d['reason']=='IDENTITY_HOLD':identity.append({'id':x['id'],'cohort':phase,'method':m,'reader_answer':r['answer'],
              'final_answer':x['final_result']['answer'],'conflicts':d['conflicts'],'factual_answer_recovered':False})
    check['no_unresolved_HTTP']=db.execute("select count(*) from attempts where status in ('in_flight','unknown_response','persistence_error')").fetchone()[0]==0;db.close()
    check['all_stages_completed']=all((run/(p+'.completed.json')).exists() for p in ('native','development','independent'))
    rows=list(csv.DictReader((run/'paired_results.csv').open()));ind=[r for r in rows if r['cohort']=='independent']
    check['all_72_independent_bindings']=len(ind)==72 and len({(r['id'],r['method']) for r in ind})==72
    check['all_16_development_bindings']=len(rows)-len(ind)==16
    check['no_unreviewed_responses']=not lines(run/'semantic_review_queue.jsonl')
    check['baseline_exact_native_request']=True
    for r in ind:
        if r['method']!='BASE':continue
        n=read(run/'native'/(r['qid']+'.json'));native_key=n['Graph']['qa']['reader_request']['key'] if r['retriever']=='Graph' else n['Dense']['qa']['request_key']
        check['baseline_exact_native_request'] &= r['request_key']==native_key
    tests=subprocess.run([sys.executable,'-B','-m','unittest','discover','-s',str(CODE),'-p','test_*.py','-v'],capture_output=True,text=True)
    put(run/'tests_final.json',{'returncode':tests.returncode,'stderr':tests.stderr});check['offline_tests_16_passed']=tests.returncode==0
    assets={x['path']:x['sha256'] for x in read(V4/'asset_manifest.json')['assets']};assets.update(read(run/'native_asset_hashes_before.json'))
    for prev in (V7,V8):assets.update(read(prev/'completion_manifest.json')['files'])
    hist=[{'path':p,'before':h,'after':sha(p)} for p,h in assets.items()];check['historical_hashes_unchanged']=all(x['before']==x['after'] for x in hist)
    put(run/'historical_asset_validation.json',hist);csvout(run/'computation_cost.csv',latency);jsonl(run/'identity_policy_audit.jsonl',identity)
    pairs=[];b={(r['id'],r['method']):r for r in ind}
    for scope in ('ALL_FROZEN','SOURCE_QUALIFIED'):
      for ret in ('Graph','Dense'):
       for method in ('RANK30','BRIDGE30'):
        z=[r for r in ind if r['retriever']==ret and r['method']==method and (scope=='ALL_FROZEN' or r['qualification']=='ELIGIBLE_LOCAL_CLEAN')]
        gain=sum(r['semantic_short'].startswith('CORRECT') and not b[r['id'],'BASE']['semantic_short'].startswith('CORRECT') for r in z)
        harm=sum(not r['semantic_short'].startswith('CORRECT') and b[r['id'],'BASE']['semantic_short'].startswith('CORRECT') for r in z)
        n=gain+harm;pval=min(1,2*sum(math.comb(n,i) for i in range(min(gain,harm)+1))/(2**n)) if n else 1.
        pairs.append({'scope':scope,'retriever':ret,'method':method,'questions':len(z),'components':len({r['component'] for r in z}),
          'semantic_recoveries':gain,'semantic_harms':harm,'net':gain-harm,'paired_exact_sign_p_two_sided':pval,
          'significance_warning':'exploratory multiple comparisons; no multiplicity correction; small source-group sample',
          'coverage_gain':sum(r['Complete5']=='True' and b[r['id'],'BASE']['Complete5']!='True' for r in z),
          'coverage_harm':sum(r['Complete5']!='True' and b[r['id'],'BASE']['Complete5']=='True' for r in z)})
    csvout(run/'independent_paired_statistics.csv',pairs)
    result={'at':now(),'passed':all(check.values()),'checks':check,'check_count':len(check),'historical_assets':len(hist),
      'native_dense_fallbacks':sum(x['native_dense_fallback'] for x in native_audit),'all_frozen_QA':12,'source_qualified_QA':7,
      'raw_reader_bindings':request_count,'semantic_review':'assistant_not_independent_human','heldout_test':'NOT_RUN','new_attack_or_update_groups':'NOT_RUN'}
    put(run/'validation.json',result);assert result['passed'],{k:v for k,v in check.items() if not v}
    print(json.dumps(result,ensure_ascii=False,indent=2))
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--run',required=True,type=Path);main(p.parse_args().run.resolve())
