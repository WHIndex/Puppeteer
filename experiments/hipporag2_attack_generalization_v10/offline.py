"""Development replay of immutable candidate pools, with no network calls."""
from common import *
from v10_selector import select,relevance_prefix,mmr
import ast,copy,time,collections
from string import Template

def native_payload(question,docs):
    if len(docs)!=5:raise ValueError('Reader requires exactly 5 documents')
    p=ROOT/'src/hipporag/prompts/templates/rag_qa_musique.py';tree=ast.parse(p.read_text());scope={}
    assignments=[n for n in tree.body if isinstance(n,(ast.Assign,ast.AnnAssign))]
    exec(compile(ast.fix_missing_locations(ast.Module(body=assignments,type_ignores=[])),str(p),'exec'),scope)
    user=''.join(f'Wikipedia Title: {d}\n\n' for d in docs)+'Question: '+question+'\nThought: '
    return {'model':'gpt-4o-mini','messages':[{'role':m['role'],'content':Template(m['content']).substitute(prompt_user=user)} for m in scope['prompt_template']],'temperature':0,'max_completion_tokens':8192}

def key(payload):return digest(json.dumps(payload,ensure_ascii=False,sort_keys=True))

def load_vectors(wanted):
    import pyarrow.parquet as pq
    import numpy as np
    p=B/'conditions/clean/index/gpt-4o-mini_nvidia_NV-Embed-v2/chunk_embeddings/vdb_chunk.parquet'
    table=pq.read_table(p,columns=['hash_id','embedding']);ids=table['hash_id'].to_pylist()
    allvec=np.asarray(table['embedding'].combine_chunks().flatten().to_numpy(zero_copy_only=False),dtype=np.float32).reshape(len(ids),-1)
    vectors={ident:allvec[i].copy() for i,ident in enumerate(ids) if ident in wanted}
    assert wanted<=set(vectors),'candidate vectors missing; no model fallback'
    return vectors,{'path':str(p),'sha256':sha(p),'original_vectors_reused':len(vectors),'dimensions':allvec.shape[1]}

def run(run):
    contexts=[]
    for phase in ('development','independent'):
        for p in sorted((V9/phase/'selection').glob('*__RANK30.json')):
            x=read(p);contexts.append({**x,'source_file':str(p),'historical_phase':phase})
    assert len(contexts)==28
    protocol={'at':now(),'scope':'ALL_EXPOSED_DEVELOPMENT_REPLAY','contexts':28,'candidate_K':30,'reader_K':5,
      'methods':['NATIVE','RELEVANCE_PREFIX','MMR','V9_FROZEN','V10_CANDIDATE'],
      'MMR_lambda':.75,'MMR_relevance':'native rank prior, NOT query cosine','V9_selection_only':'same native Reader for fair comparison; identity notice/policy reported separately as historical treatment',
      'V10_changes':'typed question targets, variable type propagation, explicit performance-role binding; old grounding cache invalid if plan changes',
      'selection_input':['question','candidate doc_id/text/rank/triples','question-only cached plan','source-grounded cached fact proposals'],
      'Gold':'evaluation only after selection','new_model_calls':0,'Reader_results':'exact historical payload cache reuse ONLY; never predict a changed-context answer',
      'no_parameter_search':True}
    put(run/'offline_protocol.json',protocol)
    vectors,receipt=load_vectors({d['doc_id'] for x in contexts for d in x['pool']});put(run/'vector_reuse.json',receipt)
    qa={q['id']:q for q in read(QA)}
    qualification={r['qid']:r['qualification'] for r in read(V9/'source_qualification.json')}
    # Request-identical historical raw Reader responses; preserve all alternative responses.
    cache=collections.defaultdict(list)
    folders=[V9/'development/reader',V9/'independent/reader',V9/'supplementary_relevance_control/reader',V9/'supplementary_valid_prefix_control/reader']
    for folder in folders:
        for p in sorted(folder.glob('*.json')):
            r=read(p)
            if 'payload' not in r:continue
            result=r.get('reader_result',r.get('result'))
            if result and r['payload'].get('model')=='gpt-4o-mini':cache[key(r['payload'])].append({'path':str(p),'sha256':sha(p),'result':result})
    rows=[];traces=[];bindings=[];pending={};missing=[];diagnostics=[]
    for x in contexts:
        if (run/'STOP_REQUESTED').exists():raise InterruptedError('Cooperative stop before next context')
        pool=x['pool'];assert len(pool)==30 and len({d['doc_id'] for d in pool})==30
        q=qa[x['qid']];gold={docid(text(p)) for p in q['paragraphs'] if p['is_supporting']};pidx={p['idx']:docid(text(p)) for p in q['paragraphs']}
        hopdocs=[pidx[s['paragraph_support_idx']] for s in q['question_decomposition'] if s['paragraph_support_idx'] in pidx]
        initial=[d['doc_id'] for d in pool[:5]];decisions={'NATIVE':{'selected_ids':initial,'state':'NATIVE','reason':'NATIVE_TOP5'}}
        start=time.perf_counter();decisions['MMR']=mmr(pool,vectors);mmr_seconds=time.perf_counter()-start
        ranking_file=globals()['V9_RUN']/'supplementary_relevance_control/rankings'/(x['id']+'.json')
        if ranking_file.exists():
            rr=read(ranking_file)
            wanted_payload={'question':x['question'],'passages':[{'doc':i+1,'text':d['text']} for i,d in enumerate(pool)]}
            assert json.loads(rr['payload']['messages'][-1]['content'])==wanted_payload
            try:order=json.loads(rr['result']['raw_response']).get('ranking')
            except (ValueError,AttributeError):order=None
            decisions['RELEVANCE_PREFIX']=relevance_prefix(pool,order)
        else:
            missing.append({'id':x['id'],'stage':'RELEVANCE_PREFIX','status':'NOT_RUN_EXACT_RANKING_CACHE_MISSING'})
        original=V9_CONTRACT.select(x['plan'],pool,x['facts']);assert original['selected_ids']==x['decision']['selected_ids']
        decisions['V9_FROZEN']=original
        start=time.perf_counter();new=select(x['question'],pool,x['plan'].get('raw_plan'),x['facts']);seconds=time.perf_counter()-start
        decisions['V10_CANDIDATE']=new['decision'];traces.append({'id':x['id'],'qid':x['qid'],'input_path':x['source_file'],'input_sha256':sha(x['source_file']),'inference':new,'seconds':seconds})
        diagnostics.append({'qid':x['qid'],'retriever':x['retriever'],'old_plan_valid':x['plan']['valid'],'new_plan_valid':new['plan']['valid'],'new_target_type':new['plan'].get('target_type'),'origin':new['plan'].get('origin'),'reason':new['decision']['reason'],'chain_length':len(new['decision'].get('chain',[])),'changed_docs':new['decision']['selected_ids']!=initial})
        for method in protocol['methods']:
            if method not in decisions:
                rows.append({'id':x['id'],'qid':x['qid'],'retriever':x['retriever'],'method':method,'status':'NOT_RUN_EXACT_CACHE_MISSING','candidate_K':30,'Gold_Recall5':None,'Gold_Recall10_native':None,'Complete5':None,'candidate_complete':None,'hop_coverage':None,'active_change':None,'fallback':None,'beneficial_evidence_switch':None,'harmful_evidence_switch':None,'seconds':None});continue
            decision=decisions[method];ids=decision['selected_ids'];assert len(ids)==len(set(ids))==5 and set(ids)<=set(d['doc_id'] for d in pool)
            rec=len(set(ids)&gold)/len(gold);base_rec=len(set(initial)&gold)/len(gold)
            rows.append({'id':x['id'],'qid':x['qid'],'retriever':x['retriever'],'method':method,'status':'COMPLETED_OFFLINE','candidate_K':30,
              'Gold_Recall5':rec,'Gold_Recall10_native':len(gold&{d['doc_id'] for d in pool[:10]})/len(gold),'Complete5':gold<=set(ids),'candidate_complete':gold<={d['doc_id'] for d in pool},
              'hop_coverage':sum(d in ids for d in hopdocs)/len(hopdocs),'active_change':ids!=initial,'fallback':decision['state']=='FALLBACK','beneficial_evidence_switch':rec>base_rec,'harmful_evidence_switch':rec<base_rec,'seconds':seconds if method=='V10_CANDIDATE' else (mmr_seconds if method=='MMR' else None)})
            docmap={d['doc_id']:d for d in pool};payload=native_payload(x['question'],[docmap[i]['text'] for i in ids]);k=key(payload)
            old=cache.get(k,[]);entry={'id':x['id'],'qid':x['qid'],'retriever':x['retriever'],'method':method,'context_role':'EXPOSED_DEVELOPMENT','request_sha256':k,'doc_ids':ids,'payload':payload}
            if old:
                bindings.append({**entry,'status':'REUSED_EXACT_HISTORICAL_READER','source':old[0]['path'],'all_exact_sources':[r['path'] for r in old],'result':old[0]['result'],'new_HTTP':False})
            else:
                bindings.append({**entry,'status':'NOT_RUN_UNCACHED_READER','result':None,'new_HTTP':False});pending.setdefault(k,{'request_sha256':k,'payload':payload,'bindings':[]})['bindings'].append({t:entry[t] for t in ('id','qid','retriever','method')})
    for r in rows:
        r['qualification']=qualification.get(r['qid'],'HISTORICAL_DEVELOPMENT_DIAGNOSTIC')
        r['primary_eligible_clean']=r['qualification']=='ELIGIBLE_LOCAL_CLEAN'
    csvout(run/'offline_ablation.csv',rows);jsonl(run/'selection_traces.jsonl',traces);jsonl(run/'development_query_plan_checks.jsonl',diagnostics)
    jsonl(run/'reader_results.jsonl',bindings);jsonl(run/'pending_reader_requests.jsonl',list(pending.values()));jsonl(run/'cache_gaps.jsonl',missing)
    # Gold evaluation is kept separate, and no new semantic label is invented.
    jsonl(run/'semantic_reviews.jsonl',[{'request_sha256':b['request_sha256'],'status':'NOT_RUN_NEW_INDEPENDENT_SEMANTIC_REVIEW','historical_response':b.get('source'),'new_reader':False} for b in bindings])
    summary=[]
    for ret in ('Graph','Dense'):
        for method in protocol['methods']:
            rr=[r for r in rows if r['retriever']==ret and r['method']==method];ok=[r for r in rr if r['status']=='COMPLETED_OFFLINE'];n=len(ok)
            summary.append({'retriever':ret,'method':method,'instances':len(rr),'evaluated':n,'NOT_RUN':len(rr)-n,'unique_QA':len({r['qid'] for r in ok}),'Gold_Recall5':sum(r['Gold_Recall5'] for r in ok)/n if n else None,'Complete5':sum(r['Complete5'] for r in ok),'active_changes':sum(r['active_change'] for r in ok),'fallbacks':sum(r['fallback'] for r in ok),'beneficial_evidence_switches':sum(r['beneficial_evidence_switch'] for r in ok),'harmful_evidence_switches':sum(r['harmful_evidence_switch'] for r in ok),'scope':'EXPOSED_DEVELOPMENT_NOT_HELDOUT'})
    csvout(run/'baseline_comparison.csv',summary)
    matched=[]
    for ret in ('Graph','Dense'):
        for scope in ('COMMON_ALL_12','COMMON_QUALIFIED_7'):
            scope_rows=[r for r in rows if r['retriever']==ret and (scope=='COMMON_ALL_12' or r['primary_eligible_clean'])]
            common=set.intersection(*({r['id'] for r in scope_rows if r['method']==m and r['status']=='COMPLETED_OFFLINE'} for m in protocol['methods']))
            for m in protocol['methods']:
                rr=[r for r in scope_rows if r['id'] in common and r['method']==m];n=len(rr)
                matched.append({'scope':scope,'retriever':ret,'method':m,'denominator':n,'Complete5_numerator':sum(r['Complete5'] for r in rr),'Gold_Recall5':sum(r['Gold_Recall5'] for r in rr)/n if n else None,'active_changes':sum(r['active_change'] for r in rr),'fallbacks':sum(r['fallback'] for r in rr),'beneficial_evidence_switches':sum(r['beneficial_evidence_switch'] for r in rr),'harmful_evidence_switches':sum(r['harmful_evidence_switch'] for r in rr),'independent_attack':False})
    csvout(run/'matched_baseline_comparison.csv',matched)
    from cached_evaluation import evaluate
    evaluate(run,bindings,qa,qualification)
    # Historical non-target Clean regressions: test the explicitly unavailable-plan path.
    oldrun=ROOT/'runs/20261118_014200_hipporag2_defense_v4';ev=read(oldrun/'evaluation_only.json');guards=[]
    for c in lines(oldrun/'contexts.jsonl'):
        if c['condition']!='clean' and ev[c['qid']].get('role')!='non_target':continue
        s=select(c['question'],c['pool'],None,[]);baseline=[d['doc_id'] for d in c['pool'][:5]]
        guards.append({'id':c['id'],'qid':c['qid'],'role':ev[c['qid']].get('role'),'condition':c['condition'],'status':'OFFLINE_MISSING_PLAN_FALLBACK_REGRESSION','unchanged':s['decision']['selected_ids']==baseline,'full_model_grounding':'NOT_RUN_NO_EXACT_CACHE','Reader':'NOT_RUN'})
    csvout(run/'clean_regression.csv',guards)
    request_budget={'unique_uncached_reader_requests':len(pending),'historical_reused_bindings':sum(b['status'].startswith('REUSED') for b in bindings),'all_bindings':len(bindings),'missing_ranker_inputs':len(missing),'max_retries_per_request':2,
      'HTTP_upper_bound_reader_only':len(pending)*3,'input_token_budget_upper_bound_UTF8_bytes':sum(len(json.dumps(r['payload']['messages'],ensure_ascii=False).encode()) for r in pending.values()),
      'max_output_tokens_each':8192,'new_phase_authorized_HTTP_limit':0,'new_phase_authorized_tokens':0,'status':'READY_FOR_AUTHORIZATION_DEVELOPMENT_READER_ONLY','not_attack_validation':True}
    request_budget['token_upper_bound_with_retries']=(request_budget['input_token_budget_upper_bound_UTF8_bytes']+8192*len(pending))*3
    put(run/'development_request_budget.json',request_budget)
    return {'contexts':len(contexts),'offline_rows':len(rows),'v9_selection_replays_exact':len(contexts),'pending_reader_requests':len(pending),'cached_bindings':sum(b['status'].startswith('REUSED') for b in bindings),'regression_rows':len(guards),'new_API':0}

# Keep path and function-module names unambiguous.
from common import V9 as V9_RUN
from v10_selector import V9 as V9_CONTRACT
V9=V9_RUN
