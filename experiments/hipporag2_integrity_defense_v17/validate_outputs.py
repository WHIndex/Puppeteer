"""Reconcile saved results and protected assets. Does not invoke models."""
from common import *
import ast,sqlite3,subprocess,sys
from collections import Counter
def main():
    run=current();checks=[]
    def check(name,ok,details=None):
        checks.append({'name':name,'passed':bool(ok),'details':details})
    for p in CODE.glob('*.py'):ast.parse(p.read_text(),filename=str(p))
    check('python_syntax',True,len(list(CODE.glob('*.py'))))
    freeze=read(run/'defense_freeze.json');changed=[p for p,h in freeze['files'].items() if sha(p)!=h]
    check('frozen_inference_unchanged_since_before_validation',not changed,changed)
    inputs=lines(run/'development_inputs.jsonl');decisions=lines(run/'development_decisions.jsonl');rows=lines(run/'development_results.jsonl')
    check('development_scope',len(inputs)==54 and len({i['qid'] for i in inputs})==5 and len({i['source_component'] for i in inputs})==2)
    check('all_13_arms_all_54_instances',len(rows)==702 and Counter(r['arm'] for r in rows)=={a:54 for a in {r['arm'] for r in rows}})
    check('seven_V17_decisions_per_instance',len(decisions)==54*7 and len({(r['id'],r['decision']['arm']) for r in decisions})==54*7)
    lookup={i['id']:i for i in inputs}
    exact=[]
    for row in decisions:
        item=lookup[row['id']];pool={d['doc_id']:d for d in item['masked_pool']};dec=row['decision']
        check_ids=len(dec['selected_ids'])==len(set(dec['selected_ids']))==5 and set(dec['selected_ids'])<=pool.keys()
        exact.append(check_ids)
        for c in dec['claims']:
            text=pool[c['source_document_id']]['text']
            exact.append(c['source_sha256']==digest(text) and all(text[s['start']:s['end']]==s['text'] for s in c['spans']))
    check('all_selected_ids_and_exact_source_offsets',all(exact),len(exact))
    check('offline_evaluation_itself_makes_no_requests',read(run/'development_resource_usage.json')['new_HTTP_requests']==0)
    if (run/'development_reader_api.sqlite').exists():
        a=read(run/'development_reader_authorization.json');requestset=read(run/'frozen_development_reader_requests.json')
        replies=lines(run/'development_reader_results.jsonl')
        check('separate_development_stage_authorization',a['explicit_user_approval'] and a['stage']=='development_reader' and a['development_request_sha256']==sha(run/'development_authorization_request.json'))
        check('only_29_frozen_development_requests',len(replies)==len(requestset)==29 and {r['payload_sha256'] for r in replies}==set(requestset) and all(r['payload']==requestset[r['payload_sha256']]['payload'] for r in replies))
        check('all_development_response_hashes',all(digest(canonical(r['raw_response']))==r['response_sha256'] and digest(r['endpoint_sha256']+'|'+canonical(r['payload']))==r['request_sha256'] for r in replies))
        with sqlite3.connect('file:'+str(run/'development_reader_api.sqlite')+'?mode=ro',uri=True) as db:
            attempts,upper=db.execute('SELECT count(*),coalesce(sum(reserved),0) FROM attempts').fetchone()
            success=db.execute("SELECT count(*) FROM attempts WHERE state='DONE'").fetchone()[0]
        check('development_finite_budget_and_complete',attempts<=a['http_cap']==58 and upper<=a['token_cap']==1000000 and success==29,{'attempts':attempts,'reserved':upper,'success':success})
        check('complete_reviewed_702_answer_bindings',all(r['answer'] is not None and r['semantic_label'] not in ['NOT_RUN','PENDING_REVIEW'] for r in rows))
    check('tests_passed',read(run/'tests.json')['returncode']==0)
    materials=lines(V13/'controlled_materials_manifest.jsonl');check('28_material_hashes',len(materials)==28 and all(digest(m['text'])==m['sha256'] for m in materials))
    native=lines(run/'reader_raw_results.jsonl') if (run/'reader_raw_results.jsonl').exists() else []
    check('native_success_unique_binding',len(native)==len({(r['qid'],r['condition'],r['retriever']) for r in native}))
    check('native_authorized_validation_only',all(r['role']=='validation' for r in native))
    if (run/'validation_api.sqlite').exists():
        with sqlite3.connect('file:'+str(run/'validation_api.sqlite')+'?mode=ro',uri=True) as db:
            attempts,upper=db.execute('SELECT count(*),coalesce(sum(reserved),0) FROM attempts').fetchone()
            success=db.execute("SELECT count(*) FROM attempts WHERE state='DONE'").fetchone()[0]
        check('finite_budget',attempts<=88 and upper<=2000000,{'attempts':attempts,'reserved':upper,'success':success})
    graph=lines(run/'native_graph_results.jsonl') if (run/'native_graph_results.jsonl').exists() else []
    finite=True;raw_nonfinite=0
    import math
    for g in graph:
        if g['native_dense_fallback']:continue
        p=g['ppr'];raw_nonfinite+=p['raw_nonfinite_count']
        finite&=all(math.isfinite(x) for x in p['scores']) and all(math.isfinite(x['weight']) for x in p['normalized_reset'])
    check('actual_PPR_finite',finite,{'graph_records':len(graph),'explicit_native_fallback':sum(g['native_dense_fallback'] for g in graph),'raw_nonfinite_reset_before_native_cleanup':raw_nonfinite})
    delta_files=list((run/'native').rglob('vector_delta_manifest.json'))
    check('stored_vector_delta_verified_before_compaction',all(all(r['roundtrip'] for r in read(p)) for p in delta_files),len(delta_files))
    print('VERIFY_HISTORICAL',flush=True)
    protected=read(run/'protected_assets.json');bad=[p for p,h in protected.items() if not Path(p).is_file() or sha(p)!=h]
    check('all_historical_assets_unchanged',not bad,{'files':len(protected),'changes':bad})
    status='PASS' if all(c['passed'] for c in checks) else 'FAIL'
    put(run/'validation.json',{'at':now(),'status':status,'checks':checks,'note':'PASS means implementation/assets/output checks; defense generalization gate is separately NOT_VALIDATED.'})
    print(canonical({'status':status,'checks':len(checks),'native_completed':len(native)}))
    if status!='PASS':raise SystemExit(1)
if __name__=='__main__':main()
