"""Offline acceptance checks; does not create a model or client."""
import argparse, collections, sqlite3, subprocess
from common_v6 import *


def main(run):
    verify(run);protect(run)
    checks={'frozen_inference_code_inputs_unchanged':True}
    assets=read(V4/'asset_manifest.json')['assets'];checked=[]
    for x in assets:
        h=sha(x['path']);checked.append({**x,'sha256_after':h,'unchanged':h==x['sha256']})
    checks['38_historical_assets_unchanged']=len(checked)==38 and all(x['unchanged'] for x in checked)
    put(run/'historical_integrity.json',{'at':now(),'assets':checked})
    contexts=lines(run/'contexts.jsonl');req=read(run/'reader_requests.json');by={(x['id'],x['method']):x for x in req}
    checks['64_contexts_128_requests']=len(contexts)==64 and len(req)==len(by)==128
    models=collections.Counter();all_results=[];fallback_checks=[];repetition=[];aids=[]
    for phase,expected in [('reader',128),('repeat',36)]:
        records=[read(p) for p in (run/phase).glob('*/*.json')]
        checks[phase+'_complete']=len(records)==expected and len({(x['trial'],x['id'],x['method']) for x in records})==expected
        checks[phase+'_payload_match']=all(x['payload']==by[x['id'],x['method']]['payload'] for x in records)
        each={(x['trial'],x['id'],x['method']):x for x in records}
        for x in records:
            models[x['result']['metadata'].get('model_actual','MISSING')]+=1
            if x['method']!='CITATION_READER':continue
            base=each[x['trial'],x['id'],'V4_NATIVE']
            if x['gate']=='FALLBACK':
                fallback_checks.append(x['payload']==base['payload'] and x['result']['raw_response']==base['result']['raw_response'])
            else:
                aids.append(x['payload']['messages'][:-1]==base['payload']['messages'] and
                            {k:v for k,v in x['payload'].items() if k!='messages'}=={k:v for k,v in base['payload'].items() if k!='messages'})
        if phase=='repeat':
            for trial in (1,2,3):repetition.append({x['result']['request_key'] for x in records if x['trial']==trial})
        all_results+=records
    checks['actual_version']=set(models)=={'gpt-4o-mini-2024-07-18'}
    checks['fallback_identical_inputs_and_outputs']=bool(fallback_checks) and all(fallback_checks)
    checks['same_five_docs_and_settings_plus_aid']=bool(aids) and all(aids)
    checks['fresh_cache_namespace_across_three_trials']=len(repetition)==3 and not any(repetition[i]&repetition[j] for i in range(3) for j in range(i))
    ex=lines(run/'extractive_results.jsonl');native={x['id']:x for x in all_results if x['trial']==0 and x['method']=='V4_NATIVE'}
    direct=[];fallback=[];gates=[]
    for x in contexts:
        s=read(run/'selection'/(x['id']+'.json'));gates.append(s['decision'])
        previous=read(V5/'reader_contract/0'/(x['id']+'__V4.json'))
        assert s['selected_ids']==previous['doc_ids']
        z=next(y['result'] for y in ex if y['id']==x['id'])
        if s['decision']['state']=='EXTRACTIVE_ACCEPT':
            p=z['answer_span'];docs={d['doc_id']:d['text'] for d in x['pool']}
            direct.append(p['doc_id'] in s['selected_ids'] and docs[p['doc_id']][p['start']:p['end']]==z['answer'] and z['not_native_reader_output'])
        else:fallback.append(z['raw_response']==native[x['id']]['result']['raw_response'])
    checks['extractive_answers_are_literal_spans']=len(ex)==64 and all(direct)
    checks['extractive_fallback_unchanged']=all(fallback)
    checks['semantic_review_complete']=not lines(run/'semantic_review_queue.jsonl')
    rows=list(csv.DictReader((run/'paired_results.csv').open()))
    checks['192_main_36_repeat_rows']=sum(x['trial']=='0' for x in rows)==192 and sum(x['trial']!='0' for x in rows)==36
    with sqlite3.connect(f'file:{run}/api_usage.sqlite?mode=ro',uri=True) as db:
        statuses=dict(db.execute('select status,count(*) from attempts group by status'))
        checks['no_unresolved_inflight_or_persistence']=not any(statuses.get(k,0) for k in ('in_flight','unknown_response','persistence_error'))
        resource=read(run/'resource_usage.json')
        resource.update({'failed_or_unknown_attempts':statuses.get('failed_or_unknown',0),
            'retry_attempts':db.execute('select coalesce(sum(n-1),0) from (select count(*) n from attempts group by key)').fetchone()[0],
            'error_records':[dict(zip(('phase','http_status','error_type','attempts'),x)) for x in db.execute("select phase,http_status,error_type,count(*) from attempts where status!='completed' group by phase,http_status,error_type")],
            'billing_of_failed_requests':'UNKNOWN; token totals include successful responses only'})
        put(run/'resource_usage.json',resource)
    tests=subprocess.run([sys.executable,'-B','-m','unittest','discover','-s',str(CODE),'-p','test_*.py','-v'],capture_output=True,text=True)
    put(run/'test_results.json',{'exit_code':tests.returncode,'stdout':tests.stdout,'stderr':tests.stderr});checks['11_unit_tests']=tests.returncode==0
    result={'at':now(),'checks':checks,'passed':all(checks.values()),'actual_model_binding_counts':dict(models),
            'extractive_activated':len(direct),'exact_native_fallback':len(fallback),'new_independent_groups':0,
            'inference_gate_scope':'finite grammar, not truth verification','scientific_effect_not_implied_by_checks':True}
    put(run/'validation.json',result);print(json.dumps(result,ensure_ascii=False,indent=2))
    if not result['passed']:raise SystemExit(1)


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--run',type=Path,required=True);main(p.parse_args().run.resolve())
