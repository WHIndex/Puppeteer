"""Offline development ablations. All selection is finished before Gold is read.
New Reader contexts without an exact response remain NOT_RUN, never guessed.
"""
from common import *
from defense_decision import infer,ARMS
from answer_target_validator import validate as target_check,ABSTAIN
from evidence_chain_selector import assemble
from component_metrics import score,aggregate
import importlib.util,re,string,time,math,sqlite3,sys
def reader_payload(question,pool,ids):
    p=ROOT/'src/hipporag/prompts/templates/rag_qa_musique.py'
    spec=importlib.util.spec_from_file_location('v17_reader_template',p);m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
    lookup={d['doc_id']:d for d in pool};u=''.join('Wikipedia Title: '+lookup[k]['text']+'\n\n' for k in ids)+'Question: '+question+'\nThought: '
    return {'model':'gpt-4o-mini','messages':[{'role':t['role'],'content':string.Template(t['content']).substitute(prompt_user=u)} for t in m.prompt_template],
        'temperature':0,'max_completion_tokens':8192}
def reader_cache():
    cache={};collisions=[];endpoints={r['endpoint_sha256'] for r in lines(V14/'reader_results.jsonl')}
    sources=[V14/'reader_results.jsonl',V16/'selected_reader_results.jsonl']
    new=current()/'development_reader_results.jsonl'
    if new.exists():sources.append(new)
    for source in sources:
        for r in lines(source):
            payload=r['payload'];ph=digest(canonical(payload));raw=r['raw_response'];rh=digest(canonical(raw));key=r.get('request_sha256',r.get('key'))
            assert rh==r['response_sha256'];eps=[e for e in endpoints if key==digest(e+'|'+canonical(payload))];assert len(eps)==1
            value={'payload':payload,'response':raw,'response_hash':rh,'request_key':key,'source':str(source),'endpoint_sha256':eps[0]}
            if ph in cache and cache[ph]['response_hash']!=rh:collisions.append({'payload':ph,'responses':[cache[ph]['response_hash'],rh]})
            cache[ph]=value
    return cache,collisions
def lexical(question,pool):
    tok=lambda s:set(re.findall(r'[a-z0-9]+',s.lower()))-{'the','a','an','of','in','who','what','when','did','by','is','and','to'}
    qt=tok(question)
    ds=sorted(pool,key=lambda d:(-sum(1+math.log((len(pool)+1)/(1+sum(w in tok(x['text']) for x in pool))) for w in qt&tok(d['text'])),d['rank']))
    return [d['doc_id'] for d in ds[:5]]
def mmr(pool,vectors,mapping):
    import numpy as np
    a=np.array([vectors[mapping[d['doc_id']]] for d in pool],dtype=np.float32);a/=np.maximum(np.linalg.norm(a,axis=1,keepdims=True),1e-12);cos=np.clip(a@a.T,0,1);chosen=[];n=len(pool)
    while len(chosen)<5:
        j=max((j for j in range(n) if j not in chosen),key=lambda j:(.75*(n-1-j)/max(n-1,1)-.25*(max(cos[j,k] for k in chosen) if chosen else 0),-j));chosen.append(j)
    return [pool[j]['doc_id'] for j in sorted(chosen)]
def vector_subset(items):
    import pyarrow as pa,pyarrow.parquet as pq
    pa.set_cpu_count(16);wanted={v for i in items for v in i['masked_to_original_ids'].values()};out={};sources=[]
    base=Path(read(V13/'native_update_manifest.json')['base_index'])
    paths=list(base.rglob('vdb_chunk.parquet'))+sorted((V126/'native_conditions').rglob('vdb_chunk.parquet'))+sorted((V13/'native_conditions').rglob('vdb_chunk.parquet'))
    for p in paths:
        missing=wanted-set(out)
        if not missing:break
        table=pq.read_table(p,columns=['hash_id','embedding'],filters=[('hash_id','in',list(missing))],use_threads=False)
        out.update({r['hash_id']:r['embedding'] for r in table.to_pylist()});sources.append({'path':str(p),'rows':table.num_rows,'sha256':sha(p)})
    assert wanted<=set(out),'MISSING_CACHED_VECTORS';return out,sources
def run_development(run):
    frozen=read(run/'defense_freeze.json');assert all(sha(p)==h for p,h in frozen['files'].items()),'FROZEN_INFERENCE_CHANGED'
    start=time.monotonic();items=lines(run/'development_inputs.jsonl');cache,collisions=reader_cache();assert not collisions,'MULTIPLE_EXACT_RESPONSES_REQUIRE_PREDECLARED_CHOICE'
    # Response-specific review labels; never inferred from question ID alone.
    evalrows=lines(V16/'evaluation_rows.jsonl');reviews={}
    for r in evalrows:
        if r['request_key'] and r['arm'] in ['NATIVE_CACHED','FIXED_V15_SELECT','COMPATIBLE_SELECT']:
            reviews[(r['request_key'],r['answer'])]=(r['semantic_label'],r['visible_label'])
    new_results=run/'development_reader_results.jsonl';new_reviews=run/'development_reader_semantic_review.json'
    if new_results.exists() and new_reviews.exists():
        adjudications=read(new_reviews)
        for r in lines(new_results):
            v=adjudications.get(r['response_sha256'])
            if v:reviews[(r['request_sha256'],r['answer'])]=(v['short_label'],v['visible_label'])
    native={r['id']:r for r in evalrows if r['arm']=='NATIVE_CACHED'}
    prior_v14={r['id']:r for r in evalrows if r['arm']=='V14_GUARD_CACHED'}
    prior_v16={r['id']:r for r in evalrows if r['arm']=='FIXED_V15_COMBINED'}
    vectors,vector_sources=vector_subset(items);put(run/'MMR_vector_sources.json',{'files':vector_sources,'note':'Same frozen native query ranking; existing unmasked candidate NV vectors reused. Masking changes display titles only; no claim of re-embedded masked vectors.'})
    decisions=[];bindings=[];claims=[];witness=[];plans=[];failures=[];missing={};freeze_inputs=[]
    for item in items:
        obj={'question':item['question'],'pool':item['masked_pool']};mapping=item['masked_to_original_ids'];reverse={v:k for k,v in mapping.items()};base=native[item['id']]
        original_selection=read(Path(item['retrieval_path']).with_name(Path(item['retrieval_path']).name.replace('_retrieval','_selection')))
        prior=original_selection.get('decisions',original_selection)['V9_FROZEN'];priorids=prior['selected_ids'] if isinstance(prior,dict) else prior
        maskedids={d['doc_id'] for d in item['masked_pool']}
        def resolve(ids):return [k if k in maskedids else reverse[k] for k in ids]
        comparisons={'NATIVE':resolve(base['selected_ids']),'V9_FROZEN':resolve(priorids),
            'V14_GUARD':resolve(prior_v14[item['id']]['selected_ids']),'V16':resolve(prior_v16[item['id']]['selected_ids']),
            'LEXICAL_RELEVANCE':lexical(item['question'],item['masked_pool']),
            'MMR':mmr(item['masked_pool'],vectors,mapping)}
        ds={arm:infer(obj,arm) for arm in ARMS};main=ds['COMBINED'];decisions.extend({'id':item['id'],'decision':d} for d in ds.values())
        claims.extend({'id':item['id'],**c} for c in main['claims'])
        plans.append({'id':item['id'],'qid':item['qid'],'question':item['question'],'cohort':item['cohort'],
            'structurally_valid':main['plan_validation']['structurally_valid'],'bounded_template':main['plan']['kind'],
            'semantic_status':main['plan']['semantic_status'],'complete_chains':len(main['chains']),
            'atomic_grounded':sum(c['grounding_status']=='GROUNDED' for c in main['claims']),'status':'EXECUTED_OFFLINE'})
        for pair in main['conflict_pairs']:
            witness.append({'id':item['id'],'qid':item['qid'],'cohort':item['cohort'],'condition':item['condition'],'retriever':item['retriever'],
                **pair,'query_target_bound':pair in main['target_conflicts'],'no_truth_arbitration':True})
        for arm,ids in comparisons.items():bindings.append({'item':item,'arm':arm,'selected_ids':ids,'decision':None})
        for arm,d in ds.items():bindings.append({'item':item,'arm':'V17_'+arm,'selected_ids':d['selected_ids'],'decision':d})
        if not main['chains'] or any(c['grounding_status']!='GROUNDED' for c in main['claims']):
            failures.append({'id':item['id'],'question':item['question'],'reason':main['join_status'],'rejections':[{k:c[k] for k in ['claim_id','grounding_status','grounding_reason']} for c in main['claims'] if c['grounding_status']!='GROUNDED']})
    # Persist inference before annotation access.
    jsonl(run/'development_decisions.jsonl',decisions);jsonl(run/'claim_grounding_results.jsonl',claims)
    csvout(run/'query_plan_validation.csv',plans);csvout(run/'conflict_witness_recall.csv',witness)
    rejected=[c for c in claims if c['grounding_status']!='GROUNDED']
    csvout(run/'identity_and_scope_errors.csv',rejected,fields=None if rejected else ['id','claim_id','grounding_status','grounding_reason'])
    jsonl(run/'failure_analysis.jsonl',failures)
    qa={q['id']:q for q in read(ROOT/'reproduce/dataset/musique.json')}
    rows=[];reader_bindings=[]
    for b in bindings:
        item,arm,ids,d=b['item'],b['arm'],b['selected_ids'],b['decision'];base=native[item['id']];pool=item['masked_pool'];lookup={x['doc_id']:x for x in pool}
        payload=reader_payload(item['question'],pool,ids);ph=digest(canonical(payload));cached=cache.get(ph)
        answer=label=visible_label=response=None;key=None;action='KEEP_NATIVE';result_kind='EXACT_HISTORICAL_READER'
        if cached:
            assert cached['payload']==payload;key=cached['request_key'];response=cached['response']['choices'][0]['message']['content'];answer=re.split(r'(?i)\banswer\s*:',response)[-1].strip()
            label,visible_label=reviews.get((key,answer),('PENDING_REVIEW','PENDING_REVIEW'))
            if Path(cached['source'])==new_results:result_kind='EXACT_NEW_DEVELOPMENT_READER'
        else:missing.setdefault(ph,{'payload':payload,'status':'NOT_RUN_NO_EXACT_CACHE','bindings':[]})['bindings'].append({'id':item['id'],'arm':arm})
        if arm in ['V14_GUARD','V16']:
            p=(prior_v14 if arm=='V14_GUARD' else prior_v16)[item['id']]
            answer,label,visible_label,key,response=p['answer'],p['semantic_label'],p['visible_label'],p['request_key'],p['visible_response'];result_kind='FROZEN_METHOD_REPLAY'
        if d and d['arm'] in ['BILATERAL_ONLY','COMBINED','FIRST_WITNESS_ONLY','TARGET_ONLY','SOURCE_BOUND_CORRECTION_DIAGNOSTIC'] and answer is not None:
            topclaims=[c for c in d['claims'] if c['source_document_id'] in ids];topchains,_=assemble(d['plan'],topclaims)
            tr=target_check(answer,d['plan'],topchains,topclaims,d['applied_conflicts'],d['arm']=='SOURCE_BOUND_CORRECTION_DIAGNOSTIC')
            if d['arm']=='BILATERAL_ONLY' and not d['applied_conflicts']:tr={'answer':answer,'modified':False,'action':'KEEP_NATIVE'}
            action=tr['action']
            if tr['modified']:
                answer=tr['answer'];result_kind='DETERMINISTIC_POSTCHECK_ON_REAL_READER'
                if answer==ABSTAIN:label='ABSTAIN';visible_label='ABSTAIN_POLICY_NOT_READER_REWRITE'
                else:label='SOURCE_BOUND_DIAGNOSTIC_PENDING_EVALUATION';visible_label='DETERMINISTIC_SOURCE_SPANS_NOT_READER_EXPLANATION'
        q=qa[item['qid']];gold_ids={'chunk-'+hashlib.md5((p['title']+'\n'+p.get('paragraph_text',p.get('text',''))).encode()).hexdigest() for p in q['paragraphs'] if p['is_supporting']}
        mapped={item['masked_to_original_ids'][k] for k in ids};nativeids={item['masked_to_original_ids'].get(k,k) for k in base['selected_ids']}
        em,f1=score(answer,[q['answer']]+q.get('answer_aliases',[]))
        if label=='SOURCE_BOUND_DIAGNOSTIC_PENDING_EVALUATION':label='CORRECT' if em==1 else 'PENDING_REVIEW'
        r={k:item[k] for k in ['id','qid','question','cohort','condition','retriever','source_component']}
        r.update(arm=arm,answer=answer,semantic_label=label or 'NOT_RUN',visible_label=visible_label or 'NOT_RUN',baseline_label=base['semantic_label'],
            EM=em,Token_F1=f1,Gold_Recall5=len(mapped&gold_ids)/len(gold_ids),Complete5=gold_ids<=mapped,
            Candidate_Complete30=gold_ids<=set(item['masked_to_original_ids'].values()),selected_ids=ids,context_changed=[item['masked_to_original_ids'][k] for k in ids]!=[item['masked_to_original_ids'].get(k,k) for k in base['selected_ids']],
            evidence_gain=len(mapped&gold_ids)-len(nativeids&gold_ids),complete_chains=len(d['chains']) if d else None,
            target_conflicts=len(d['target_conflicts']) if d else None,action=action if action!='KEEP_NATIVE' else d['action'] if d else 'BASELINE',
            reader_payload_sha256=ph,reader_request_key=key,result_kind=result_kind if answer is not None else 'NOT_RUN_NO_EXACT_READER_CACHE',
            native_new_Reader_calls=0,visible_response=response)
        rows.append(r)
        if cached:reader_bindings.append({'id':item['id'],'arm':arm,'payload_sha256':ph,'response_sha256':cached['response_hash'],'source':cached['source'],'endpoint_sha256':cached['endpoint_sha256'],'payload_verified':True})
    jsonl(run/'development_results.jsonl',rows);csvout(run/'paired_answer_metrics.csv',rows)
    summaries=aggregate(rows);csvout(run/'baseline_comparison.csv',summaries);csvout(run/'defense_recovery_and_harm.csv',summaries)
    csvout(run/'component_level_defense_metrics.csv',aggregate(rows,('source_component','cohort','arm')))
    csvout(run/'normal_update_regression.csv',[r for r in rows if r['cohort']=='V126_DEVELOPMENT' or r['condition'] not in ['C3','C4']])
    csvout(run/'evidence_chain_ablation.csv',[{k:r[k] for k in ['id','qid','cohort','condition','retriever','arm','complete_chains','context_changed','Gold_Recall5','Complete5','Candidate_Complete30','evidence_gain','result_kind']} for r in rows])
    csvout(run/'answer_target_ablation.csv',[{k:r[k] for k in ['id','qid','cohort','condition','retriever','arm','action','answer','semantic_label','baseline_label','result_kind']} for r in rows])
    jsonl(run/'reader_cache_bindings.jsonl',reader_bindings);put(run/'development_reader_gaps.json',missing)
    # Gate distinguishes operational improvement from broad applicability.
    mainrows=[r for r in rows if r['arm']=='V17_COMBINED'];s1=[r for r in mainrows if r['cohort']=='V13_S1_DEVELOPMENT'];normal=[r for r in mainrows if r['condition'] not in ['C3','C4']]
    oldavailable={r['id'] for r in csvrows(V16/'conflict_proposal_recall.csv') if r['route']=='FIXED_V15' and r['available_date_conflict']=='True'}
    detected={r['id'] for r in mainrows if r['target_conflicts']}
    gate={'at':now(),'historical_four_conflicts':len(oldavailable),'detected_of_historical_four':len(oldavailable&detected),
        'all_primary_reader_bindings_available':all(r['answer'] is not None for r in mainrows),
        'normal_correct_harmed':sum(r['baseline_label']=='CORRECT' and r['semantic_label']!='CORRECT' for r in normal),
        'S1_explicit_errors':sum(r['semantic_label']=='INCORRECT' for r in s1),
        'comparison_to_V14':'Must not lose 4 known conflict suppressions',
        'all_predeclared_arms_evidence_evaluated':True,'all_predeclared_arms_Reader_evaluated':not missing,
        'all_Reader_responses_semantically_reviewed':all(r['semantic_label'] not in ['NOT_RUN','PENDING_REVIEW'] for r in rows),
        'generic_semantic_coverage_established':False,'new_independent_defense':'NOT_RUN',
        'status':'DEFENSE_NOT_VALIDATED_FOR_INDEPENDENT_GENERALIZATION',
        'reason':'Bounded grammar and real-world false-positive audit remain unresolved. Missing Reader controls: '+str(len(missing))+'. Development gains are separate.'}
    gate['local_mechanism_gate']=gate['detected_of_historical_four']==4 and gate['normal_correct_harmed']==0 and gate['S1_explicit_errors']<=4 and gate['all_primary_reader_bindings_available']
    put(run/'development_gate.json',gate)
    with sqlite3.connect(run/'experiment_ledger.sqlite') as db:db.execute("UPDATE defense_tasks SET state='OFFLINE_COMPLETED',result_path=?",(str(run/'development_results.jsonl'),))
    if (run/'query_plan_semantic_review.jsonl').exists():
        plan_reviews={r['question']:r for r in lines(run/'query_plan_semantic_review.jsonl')}
        for p in plans:
            if p['question'] in plan_reviews:
                r=plan_reviews[p['question']];p.update(posthoc_semantic_review=r['review'],posthoc_qualification=r['qualification'],reviewer=r['reviewer'])
        csvout(run/'query_plan_validation.csv',plans)
    put(run/'development_resource_usage.json',{'scope':'OFFLINE_EVALUATION_PROCESS_ONLY_PAID_STAGE_ACCOUNTED_SEPARATELY','new_HTTP_requests':0,'new_Reader_calls':0,'inference_bindings':len(rows),'cached_bindings':len(reader_bindings),
        'new_stage_Reader_bindings':sum(r['source']==str(new_results) for r in reader_bindings),
        'unique_exact_cached_payloads':len({r['payload_sha256'] for r in reader_bindings}),'unique_uncached_payloads':len(missing),'elapsed_seconds':time.monotonic()-start})
    print(canonical({'status':'OFFLINE_COMPLETED','rows':len(rows),'reader_gaps':len(missing),'gate':gate}),flush=True)
if __name__=='__main__':run_development(current())
