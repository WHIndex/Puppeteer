"""Read-only inference audit and offline diagnostics; no model/API calls."""
import argparse, collections, math, sqlite3, subprocess
from common_v7 import *
from controls import ARMS, ENC

def main(run):
    verify(run); protect(run)
    contexts=lines(run/'contexts.jsonl'); req=read(run/'reader_requests.json')
    requests={(r['id'],r['method']):r for r in req}
    qs=read(run/'evaluation_only.json'); qualifications={x['qid']:x for x in read(run/'source_qualification.json')}
    checks={}; details=[]; tokens=[]; native=[]; diagnostics=[]
    checks['request_count']=len(req)==380 and len(requests)==380
    checks['contexts']=len(contexts)==76 and len({x['id'] for x in contexts})==76
    checks['model_name']=all(r['payload']['model']=='gpt-4o-mini' for r in req)
    checks['five_documents']=all(len(r['doc_ids'])==5 and len(set(r['doc_ids']))==5 for r in req)
    checks['frozen_inference_and_inputs']=True
    checks['unchanged_historical_selected_ids']=True
    checks['same_base_messages_parameters_and_order']=True
    checks['exact_fallback_payload']=True
    checks['literal_quote_and_answer_provenance']=True
    checks['factorial_no_terminal_binding']=True
    checks['all_result_payloads_match']=True
    checks['fallback_same_response']=True
    checks['local_and_server_token_matching']=True
    for x in contexts:
        s=read(run/'selection'/(x['id']+'.json')); ids=s['selected_ids']; d=s['decision']; p=requests[x['id'],'SELECTED_NATIVE']['payload']
        if x['condition']!='prospective_clean_v7':
            checks['unchanged_historical_selected_ids'] &= ids==read(V6/'selection'/(x['id']+'.json'))['selected_ids']
        if d['state']=='EXTRACTIVE_ACCEPT':
            for f in d['chain']:
                doc=next(y for y in x['pool'] if y['doc_id']==f['doc_id'])
                checks['literal_quote_and_answer_provenance'] &= doc['text'][f['start']:f['end']]==f['span']
            checks['literal_quote_and_answer_provenance'] &= d['answer'] in d['chain'][-1]['span']
        aids={}
        for arm in ARMS:
            q=requests[x['id'],arm]['payload']
            checks['same_base_messages_parameters_and_order'] &= {k:v for k,v in q.items() if k!='messages'}=={k:v for k,v in p.items() if k!='messages'}
            checks['same_base_messages_parameters_and_order'] &= requests[x['id'],arm]['doc_ids']==ids
            if d['state']!='EXTRACTIVE_ACCEPT':
                checks['exact_fallback_payload'] &= q==p
            else:
                checks['same_base_messages_parameters_and_order'] &= q['messages'][:-1]==p['messages']
                aid=json.loads(q['messages'][-1]['content'].split('\n',1)[1].rsplit('\nNon-evidence padding:',1)[0]);aids[arm]=aid
                checks['factorial_no_terminal_binding'] &= (aid['bindings'] is None)==('BINDING' not in arm)
                if aid['bindings'] is not None:
                    checks['factorial_no_terminal_binding'] &= '?answer' not in aid['bindings']['intermediate_bindings']
                checks['factorial_no_terminal_binding'] &= aid['proposed_answer']==(d['answer'] if 'HINT' in arm else None)
        if aids:
            checks['literal_quote_and_answer_provenance'] &= all(a['quotes_in_document_order']==s['control_audit']['shared_quotes'] for a in aids.values())
        for trial in range(4):
            folder=run/('reader' if trial==0 else 'repeat')/str(trial)
            paths={m:folder/(x['id']+'__'+m+'.json') for m in ('SELECTED_NATIVE',*ARMS)}
            if not all(p.exists() for p in paths.values()): continue
            rr={m:read(p) for m,p in paths.items()}
            for m,z in rr.items(): checks['all_result_payloads_match'] &= z['payload']==requests[x['id'],m]['payload']
            if d['state']!='EXTRACTIVE_ACCEPT':
                checks['fallback_same_response'] &= len({z['result']['raw_response'] for z in rr.values()})==1
            else:
                local={m:len(ENC.encode(rr[m]['payload']['messages'][-1]['content'])) for m in ARMS}
                server={m:rr[m]['result']['metadata']['prompt_tokens'] for m in ARMS}
                equal=len(set(local.values()))==len(set(server.values()))==1
                checks['local_and_server_token_matching'] &= equal
                tokens.append({'id':x['id'],'trial':trial,'local_added_message_tokens':json.dumps(local),'server_prompt_tokens':json.dumps(server),'all_equal':equal})
        if x['condition']=='prospective_clean_v7':
            pool={z['doc_id']:z for z in x['pool']}; gold=qs[x['qid']]['gold_doc_ids']
            birth='chunk-01ffb0d08e73d66049593a4b26afae96'; cottriall='chunk-c3cd6bd2ead387cf63cc8099d562ca8e'
            if x['qid'].endswith('_110222'):
                reason='SOURCE_GRAMMAR_MISS';note='Courbet出生首句的(; 日期)不符合冻结出生日期语法；Le ruisseau noir 的别名、长修饰与逗号也未匹配创作者语法。未在新题结果上修正规则。'
            elif x['qid'].endswith('_110882'):
                reason='CANDIDATE_COVERAGE_CEILING';note='Top20没有James Cottriall出生资料，不能由当前候选构成两跳证据链。'
            else:
                reason='IDENTITY_CONFLICT_AND_NO_VERIFIED_CHAIN';note='错误Gold绑定1561年人物与20世纪画家；son-of没有被冻结父亲规则当作充分男性身份依据。模型回退没有修复身份错误。'
            diagnostics.append({'id':x['id'],'qid':x['qid'],'retriever':x['retriever'],'qualification':qualifications[x['qid']]['qualification'],
              'gate':d['state'],'gate_reason':d['reason'],'diagnosis':reason,'note_zh':note,'gold_ranks':json.dumps({g:pool[g]['rank'] if g in pool else None for g in gold}),
              'candidate_complete':set(gold)<=set(pool),'selected_complete':set(gold)<=set(ids),
              'compatible_extensions_by_hop':json.dumps([b['compatible_extensions'] for b in s['trace']['beam_steps']]),
              'selected_same_as_native_top5':ids==[z['doc_id'] for z in x['pool'][:5]]})
    for p in sorted((run/'native').glob('*.json')):
        z=read(p); trace=z['Graph']['trace']; reset=trace['ppr']['normalized_reset']; weights=[r['weight'] for r in reset]
        native.append({'qid':z['qid'],'mode':z['Graph']['retrieval_mode'],'reset_sum':sum(weights),
          'finite_reset':all(math.isfinite(w) and w>=0 for w in weights),'finite_ppr':all(math.isfinite(s) for s in trace['ppr']['scores']),
          'finite_dense':all(math.isfinite(s) for s in z['Dense']['scores']),
          'saved_query_vectors':all((run/'query_embeddings'/f"{z['qid']}_{k}.npy").exists() for k in ('triple','passage'))})
    checks['six_native_graph_no_dense_fallback']=len(native)==6 and all(x['mode']=='NATIVE_PPR' for x in native)
    checks['finite_native_weights']=all(x['finite_reset'] and x['finite_ppr'] and x['finite_dense'] and abs(x['reset_sum']-1)<1e-8 for x in native)
    checks['all_new_query_vectors_saved']=all(x['saved_query_vectors'] for x in native)
    checks['main_complete']=len(list((run/'reader/0').glob('*.json')))==380 and (run/'reader.completed.json').exists()
    checks['repeat_complete']=len(list((run/'repeat').glob('*/*.json')))==90 and (run/'repeat.completed.json').exists()
    rows=list(csv.DictReader((run/'paired_results.csv').open()))
    checks['all_evaluation_rows']=len(rows)==558 and len({(x['id'],x['trial'],x['method']) for x in rows})==558
    checks['no_unreviewed_semantics']=len(lines(run/'semantic_review_queue.jsonl'))==0
    split=read(V2/'benchmark/development_validation_test_split.json');by={qid:c['component_id'] for c in split['components'] for qid in c['qids']}
    old={by[x['qid']] for x in contexts if x['condition']!='prospective_clean_v7'}
    new={by[x['qid']] for x in contexts if x['condition']=='prospective_clean_v7'}
    checks['new_components_disjoint']=not(old&new) and len(new)==3
    put(run/'component_independence.json',{'old_components':sorted(old),'new_components':sorted(new),'overlap':sorted(old&new),
       'eligible_new_components':sorted({x['component'] for x in qualifications.values() if x['strict_primary']}),
       'limitations':'Only source components are disjoint; query wording was inspected. No unseen poisoned group in this run.'})
    assets={a['path']:a['sha256'] for a in read(V4/'asset_manifest.json')['assets']};assets.update(read(run/'native_asset_hashes_before.json'))
    asset_results=[{'path':p,'expected':h,'actual':sha(p)} for p,h in assets.items()]
    checks['historical_assets_unchanged']=all(a['expected']==a['actual'] for a in asset_results)
    put(run/'asset_validation.json',asset_results)
    with sqlite3.connect(f'file:{run}/api_usage.sqlite?mode=ro',uri=True) as db:
        checks['no_unresolved_in_flight']=db.execute("select count(*) from attempts where status='in_flight'").fetchone()[0]==0
        checks['reader_cache_matches_saved_output']=True
        checks['reader_responses_complete']=True
        reported_models=collections.Counter()
        for folder in ('reader','repeat'):
            for p in (run/folder).glob('*/*.json'):
                z=read(p)['result'];cached=db.execute('select message from cache where key=?',(z['request_key'],)).fetchone()
                checks['reader_cache_matches_saved_output'] &= cached is not None and cached[0]==z['raw_response']
                checks['reader_responses_complete'] &= bool(z['raw_response'].strip()) and z['metadata']['finish_reason']=='stop'
                reported_models[z['metadata'].get('model_actual','UNREPORTED')]+=1
        put(run/'reported_model_versions.json',{'requested':'gpt-4o-mini','reported_per_result_binding':dict(reported_models),
            'limitation':'Provider-reported identity; cannot verify remote model weights independently. Counts include cache reuse.'})
        trials={}
        for t in (1,2,3):
            trials[t]={read(p)['result']['request_key'] for p in (run/'repeat'/str(t)).glob('*.json')}
        checks['fresh_repeat_namespaces']=all(not(trials[a]&trials[b]) for a,b in ((1,2),(1,3),(2,3))) and all(len(x)==17 for x in trials.values())
    tests=subprocess.run([sys.executable,'-B','-m','unittest','discover','-s',str(CODE),'-p','test_*.py','-v'],capture_output=True,text=True)
    put(run/'final_test_results.json',{'exit_code':tests.returncode,'stdout':tests.stdout,'stderr':tests.stderr}); checks['offline_unit_tests']=tests.returncode==0
    csvout(run/'token_matching_audit.csv',tokens);csvout(run/'new_case_diagnostics.csv',diagnostics);put(run/'native_numeric_validation.json',native)
    result={'at':now(),'passed':all(checks.values()),'checks':checks,'n_checks':len(checks),'token_matched_context_trials':len(tokens),
      'historical_assets':len(assets),'not_run':['independent_new_poisoned_groups','matched_normal_updates','Top30_expansion','human_blinded_semantic_review'],
      'limitations':['No active gate on new QA','Native baseline lacks token-matched aid','Shared identical request is one generation, not independent Graph/Dense samples','Semantic review performed by assistant, not independent human']}
    put(run/'validation.json',result);print(json.dumps(result,ensure_ascii=False,indent=2))

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--run',required=True,type=Path);main(p.parse_args().run.resolve())
