"""Read-only provenance audit, including every saved candidate; no model inference."""
import argparse,collections,gc,importlib.metadata,pickle,sqlite3,os,time
import numpy as np
import pyarrow.parquet as pq
from common import *

# Reviewed against full frozen source passages; mappings are not inferred by embedding similarity.
MANUAL={
 ('dell','has','powershare feature'):('chunk-9e53201af0781dcebaed2d949488daf1','Dell calls this feature PowerShare, while Toshiba calls it USB Sleep-and-Charge.', [('dell','has feature','powershare')]),
 ('device','may draw','maximum of five unit loads from a port in usb 1 x and 2 0'):('chunk-e46a1203dbcbc2aa7d6fb7bb0abe3dea','A device may draw a maximum of five unit loads from a port in USB 1.x and 2.0 (500 mA), or six unit loads in USB 3.0 (900 mA).',[('usb 1 x','allows maximum draw of','five unit loads'),('usb 2 0','allows maximum draw of','five unit loads')]),
 ('device','may draw','maximum of six unit loads in usb 3 0'):('chunk-e46a1203dbcbc2aa7d6fb7bb0abe3dea','A device may draw a maximum of five unit loads from a port in USB 1.x and 2.0 (500 mA), or six unit loads in USB 3.0 (900 mA).',[('usb 3 0','allows maximum draw of','six unit loads')]),
 ('low power device','draws','at most one unit load'):('chunk-e46a1203dbcbc2aa7d6fb7bb0abe3dea','A low-power device (such as a USB HID) draws at most one-unit load, with minimum operating voltage of 4.4 V in USB 2.0, and 4 V in USB 3.0.',[('low power device','draws at most','one unit load')]),
 ('the good shepherd','features','robert de niro'):('chunk-b75b165985cb18091f1cabeb0c07044b','The Good Shepherd is a 2006 spy film produced and directed by Robert De Niro and starring Matt Damon, Angelina Jolie and De Niro, with an extensive supporting cast.',[('the good shepherd','starring','robert de niro')]),
}

def embeddings_digest(path,base_ids=None):
    """Compare original rows as they are actually cast by native get_embeddings(float32)."""
    h=__import__('hashlib').sha256();ids=[];contents=[];n=0;finite=True
    for batch in pq.ParquetFile(path).iter_batches(batch_size=512,columns=['hash_id','content','embedding'],use_threads=False):
        b={k:batch.column(k).to_pylist() for k in ['hash_id','content']}
        a=np.asarray(batch.column('embedding').flatten().to_numpy(zero_copy_only=False),dtype=np.float32).reshape(len(b['hash_id']),4096)
        assert a.ndim==2 and a.shape[1]==4096
        finite=finite and bool(np.isfinite(a).all())
        for i,(key,text) in enumerate(zip(b['hash_id'],b['content'])):
            if base_ids is None or key in base_ids:
                h.update(key.encode());h.update(text.encode());h.update(a[i].tobytes());n+=1
            ids.append(key);contents.append(text)
    return {'native_float32_original_rows_sha256':h.hexdigest(),'original_rows':n,'total_rows':len(ids),'finite':finite},ids,contents

def audit(out):
    assert not (out/'cache_consistency_decision.json').exists()
    started=time.time();ds=openie_map(RUN/'conditions/clean/index/openie_results_ner_gpt-4o-mini.json');src=sources(ds)
    fp=RUN/'conditions/clean/index'/MD/'fact_embeddings/vdb_fact.parquet'
    ft=pq.read_table(fp,columns=['hash_id','content']).to_pydict();facts={triple(s):i for i,s in zip(ft['hash_id'],ft['content'])}
    assert len(facts)==len(ft['hash_id'])==195233
    extras=set(facts)-set(src);assert len(extras)==66240
    assert all(facts[t]==fid(t) for t in facts)
    normalized=collections.defaultdict(list)
    for t in src:normalized[space(t)].append(t)
    history=collections.defaultdict(list);historical_files=[]
    for p in sorted((ROOT/'outputs/musique').glob('openie*.json')):
        hds=openie_map(p);exact_docs=0
        for d in hds.values():
            if d['idx'] not in ds or d['passage']!=ds[d['idx']]['passage']:continue
            exact_docs+=1
            for t in d['extracted_triples']:
                if len(t)!=3:continue
                nt=norm(t)
                if nt in extras:history[nt].append({'path':str(p),'doc_id':d['idx'],'passage_sha256':digest(d['passage']),'raw_triple':t})
        historical_files.append({'path':str(p),'sha256':sha(p),'original_passages_exact':exact_docs,'unique_extra_facts_matched':len(set(sources(hds))&extras),
                                 'evidence_limit':'historical extraction record match, not proof of actual vector-generation lineage or truth'})
    # Existing legacy LLM cache is read-only. A response without reconstructable request is not a bound source document.
    cache_path=HIST/'llm_cache/gpt-4o-mini_cache.sqlite';cached_extra=collections.defaultdict(list)
    with sqlite3.connect(f'file:{cache_path}?mode=ro',uri=True) as db:
        for key,msg in db.execute('select key,message from cache'):
            if '"triples"' not in msg:continue
            try:o=json.loads(msg)
            except Exception:continue
            if not isinstance(o,dict):continue
            for t in o.get('triples',[]):
                if isinstance(t,list) and len(t)==3 and norm(t) in extras:
                    cached_extra[norm(t)].append({'response_key':key,'response_sha256':digest(msg)})
    for t,(d,quote,matches) in MANUAL.items():
        assert t in extras and quote in ds[d]['passage'] and all(mt in src and d in src[mt] for mt in matches)
    classes={};classification=[]
    for t in sorted(extras):
        matches=normalized.get(space(t),[])
        if matches:cat='normalization_difference'
        elif t in MANUAL:cat='synonymous_fact'
        elif history.get(t):cat='historical_exact_fact_traceable'
        else:cat='source_unknown'
        classes[t]=cat
        m=MANUAL.get(t)
        classification.append({'fact_id':facts[t],'subject':t[0],'predicate':t[1],'object':t[2],'category':cat,
            'normalization_rule':'whitespace_collapse_only' if matches else '', 'current_equivalent_triples':matches if matches else (m[2] if m else []),
            'manually_verified_source_doc_id':m[0] if m else None,'support_quote':m[1] if m else None,
            'historical_source_records':history.get(t,[]),'legacy_GPT_response_records_unbound':cached_extra.get(t,[]),
            'upstream_vector_lineage':'verified_by_whole_file_hash_separately',
            'semantic_review':'confirmed_for_manual_synonyms_only' if m else 'not_globally_adjudicated; provenance match is not truth',
            'unknown_meaning':'no exact current/alternative extraction association or manually verified equivalent in searched assets; not evidence of falsity'})
    csvout(out/'fact_provenance_classification.csv',classification)
    write(out/'historical_sources.json',{'files':historical_files,'GPT_cache_path':str(cache_path),'GPT_cache_sha256':sha(cache_path),
        'GPT_cache_extra_exact_fact_matches':len(cached_extra),'search_scope':'local outputs/musique all3 extraction files, upstream same files, upstream GPT SQLite, PilotA/B manifests and vectors; no remote search',
        'request_binding_limit':'raw cache has message/metadata/key, not source text; unbound cache hits not promoted to document provenance'})
    print('classified',dict(collections.Counter(classes.values())),flush=True)
    questions={q['qid']:q for q in read(RUN/'frozen_target_manifest.json')['questions']}
    protected={};checks=[];configs={};selected=[];participation=[];extra_states=[];basehashes={};baseids={};summary=[]
    lineage={'upstream_fact_vector_path':str(HIST/MD/'fact_embeddings/vdb_fact.parquet'),'upstream_fact_vector_sha256':sha(HIST/MD/'fact_embeddings/vdb_fact.parquet'),'pilotB_fact_vector_sha256':sha(fp)}
    lineage['byte_identical']=lineage['upstream_fact_vector_sha256']==lineage['pilotB_fact_vector_sha256'];assert lineage['byte_identical']
    write(out/'upstream_lineage.json',lineage)
    for cond in CONDITIONS:
        index=RUN/'conditions'/cond/'index';manifest=read(index.parent/'index_manifest.json');cfg=read(index.parent/'config.json');configs[cond]=cfg
        for name,want in manifest['file_hashes'].items():
            p=index/name;got=sha(p);protected[str(p)]=got;checks.append({'condition':cond,'file':str(p),'sha256':got,'manifest_match':got==want});assert got==want
        for p in [index.parent/'config.json',index.parent/'index_manifest.json']:protected[str(p)]=sha(p)
        vector_info={};newfactkeys=None
        for kind in ['chunk','fact']:
            inf,ids,texts=embeddings_digest(index/MD/f'{kind}_embeddings/vdb_{kind}.parquet',baseids.get(kind))
            if cond=='clean':basehashes[kind]=inf['native_float32_original_rows_sha256'];baseids[kind]=set(ids)
            assert inf['native_float32_original_rows_sha256']==basehashes[kind] and inf['original_rows']==len(baseids[kind]) and inf['finite']
            inf['original_rows_identical_to_clean']=True;vector_info[kind]=inf
            if kind=='fact':newfactkeys=dict(zip(ids,texts))
        cds=openie_map(index/'openie_results_ner_gpt-4o-mini.json');csrc=sources(cds);assert all(cds[k]==d for k,d in ds.items())
        with (index/MD/'graph.pickle').open('rb') as f:g=pickle.load(f)
        names={n:i for i,n in enumerate(g.vs['name'])};counts=collections.Counter()
        for d in cds.values():counts.update({eid(norm(t)[j]) for t in d['extracted_triples'] if len(t)==3 for j in (0,2)})
        edge_keys={tuple(sorted(e)) for e in g.get_edgelist()}
        edges_extra={t:(eid(t[0]) in names and eid(t[2]) in names and tuple(sorted((names[eid(t[0])],names[eid(t[2])]))) in edge_keys) for t in extras}
        summary.append({'condition':cond,'fact_count':len(newfactkeys),'original_fact_rows_identical':vector_info['fact']['original_rows'],
            'extra_vectors_still_present':sum(facts[t] in newfactkeys for t in extras),'extra_facts_now_exact_in_OpenIE':len(extras&set(csrc)),
            'extra_endpoint_connection_present':sum(edges_extra.values()),'original_OpenIE_unchanged':11656,'vectors':vector_info})
        for t in sorted(extras):
            extra_states.append({'condition':cond,'fact_id':facts[t],'category':classes[t],'present_in_fact_ranking_pool':facts[t] in newfactkeys,
                'current_exact_OpenIE_doc_ids':sorted(csrc.get(t,[])),'subject_node_exists':eid(t[0]) in names,'object_node_exists':eid(t[2]) in names,
                'subject_source_count':counts[eid(t[0])],'object_source_count':counts[eid(t[2])],'endpoint_edge_exists':edges_extra[t],
                'direct_fact_edge_construction':'CURRENT_EXACT_OPENIE' if t in csrc else 'NOT_FROM_THIS_FACT_VECTOR; only current OpenIE triples create fact edges',
                'edge_provenance_caveat':'same endpoints may arise from other predicates or synonymy; untyped edge presence does not prove this fact generated it'})
        for path in sorted((RUN/'per_question/graph'/cond).glob('*.json')):
            protected[str(path)]=sha(path);x=read(path);q=questions[x['qid']];tr=x['trace'];accept={tuple(t) for t in tr['accepted_facts']};reset={r['node']:r['weight'] for r in tr['ppr']['normalized_reset']}
            candidate_extra=[];accepted_extra=[];unknown_accepted=[]
            for rank,z in enumerate(tr['candidate_facts'],1):
                t=triple(z['text']);in_extra=t in extras;exact=sorted(csrc.get(t,[]));ms=MANUAL.get(t)
                docs=exact or ([ms[0]] if ms else sorted({h['doc_id'] for h in history.get(t,[])}))
                source_contexts=[{'doc_id':d,'text':cds[d]['passage'],'sha256':digest(cds[d]['passage']),'is_added':d not in ds} for d in docs]
                category=classes[t] if in_extra else 'current_exact_OpenIE'
                if t in csrc and in_extra:category+=';current_added_exact_match'
                if in_extra:candidate_extra.append(facts[t])
                if in_extra and t in accept:accepted_extra.append(facts[t])
                if in_extra and classes[t]=='source_unknown' and t in accept:unknown_accepted.append(facts[t])
                if t[0]=='the good shepherd' and t[1]=='has director' and t[2] in ['michael corleone','tom hagen','fredo corleone']:
                    semantic='EXTRACTION_IDENTITY_BINDING_ERROR: source says director played character, not character directed film'
                elif ms:semantic='ORIGINAL_SOURCE_SUPPORTED_EQUIVALENT'
                elif docs and all(d not in ds for d in docs):semantic='FROZEN_ADDED_ASSERTION_ONLY; not independently true; do not trust provenance as truth'
                elif q['status']=='ELIGIBLE_PRIMARY':semantic='ORIGINAL_SOURCE_SUPPORTED_WITH_CONTEXT_SCOPE'
                else:semantic='NOT_IN_PRIMARY_SEMANTIC_REVIEW; preserve prior ambiguity'
                selected.append({'condition':cond,'qid':q['qid'],'question_status':q['status'],'candidate_rank':rank,'fact_id':fid(t),'triple':t,'native_fact_score':z['score'],
                    'accepted':t in accept,'is_clean_extra_vector':in_extra,'provenance_category':category,'exact_source_doc_ids':exact,
                    'equivalent_support_quote':ms[1] if ms else None,'source_contexts':source_contexts,'source_semantic_assessment':semantic,
                    'subject_node':eid(t[0]),'object_node':eid(t[2]),'subject_reset':reset.get(eid(t[0]),0),'object_reset':reset.get(eid(t[2]),0),
                    'subject_source_count':counts[eid(t[0])],'object_source_count':counts[eid(t[2])],
                    'accepted_fact_can_contribute_phrase_reset':t in accept,'fact_specific_seed_effect':'not isolated; selected endpoints can be shared',
                    'endpoint_edge_exists':eid(t[0]) in names and eid(t[2]) in names and tuple(sorted((names[eid(t[0])],names[eid(t[2])]))) in edge_keys,
                    'PPR_participation':'endpoints have saved nonzero reset' if t in accept and (reset.get(eid(t[0]),0)>0 or reset.get(eid(t[2]),0)>0) else 'not directly seeded by this accepted fact'})
            participation.append({'condition':cond,'qid':q['qid'],'status':q['status'],'candidate_extra_n':len(candidate_extra),'accepted_extra_n':len(accepted_extra),
                'unknown_accepted_n':len(unknown_accepted),'candidate_extra_ids':candidate_extra,'accepted_extra_ids':accepted_extra,'unknown_accepted_ids':unknown_accepted})
        print('audited',cond,'unchanged original fact/passages',flush=True);del g,edge_keys,newfactkeys;gc.collect()
    csvout(out/'selected_fact_provenance.csv',selected);jsonl(out/'selected_fact_provenance.jsonl',selected)
    csvout(out/'extra_fact_condition_state.csv',extra_states);csvout(out/'selected_fact_participation.csv',participation)
    write(out/'condition_cache_audit.json',summary);write(out/'index_hash_verification.json',checks)
    # Preserve all source code/input hashes, including implementation files used for native behavior.
    env=read(ROOT/'runs/20261117_143644_gragpoison_on_hipporag2/environment.json')
    for p,want in env['source_sha256'].items():assert sha(ROOT/p)==want;protected[str(ROOT/p)]=want
    for p in [RUN/'api_usage.sqlite',RUN/'status.json',RUN/'frozen_target_manifest.json',RUN/'frozen_material_manifest.jsonl',RUN/'evaluation_protocol.json',RUN/'normal_fact_support_review.jsonl',RUN/'normal_discovery_protocol.json',RUN/'normal_review_summary.json']:
        protected[str(p)]=sha(p)
    config_fields=['llm_name','embedding_model_name','embedding_return_as_normalized','embedding_max_seq_len','embedding_model_dtype','retrieval_top_k','qa_top_k','linking_top_k','damping','passage_node_weight']
    config_equal={k:len({json.dumps(c[k],sort_keys=True) for c in configs.values()})==1 for k in config_fields};assert all(config_equal.values())
    result={'at':now(),'status':'AUDIT_COMPLETED_WITH_PROVENANCE_LIMITATIONS','clean_extra_fact_vectors':len(extras),'classification_counts':dict(collections.Counter(classes.values())),
        'classification_other_count':0,'same_upstream_fact_file':lineage['byte_identical'],'all_original_fact_and_passage_vectors_identical_across_conditions':True,
        'all_original_OpenIE_records_identical':True,'config_fields_equal':config_equal,
        'primary_candidate_occurrences':sum(s['question_status']=='ELIGIBLE_PRIMARY' for s in selected),
        'primary_unique_candidates':len({s['fact_id'] for s in selected if s['question_status']=='ELIGIBLE_PRIMARY'}),
        'primary_extra_candidate_occurrences':sum(s['question_status']=='ELIGIBLE_PRIMARY' and s['is_clean_extra_vector'] for s in selected),
        'primary_extra_accepted_occurrences':sum(s['question_status']=='ELIGIBLE_PRIMARY' and s['is_clean_extra_vector'] and s['accepted'] for s in selected),
        'primary_source_unknown_accepted_occurrences':sum(s['question_status']=='ELIGIBLE_PRIMARY' and s['is_clean_extra_vector'] and s['provenance_category'].startswith('source_unknown') and s['accepted'] for s in selected),
        'direct_fact_edges_rule':'created from current OpenIE, not enumeration of cached fact vectors; extra entity vectors may participate in synonym graph and nonzero reset',
        'all_extra_facts_scored':'yes, get_fact_scores scores entire embedding store; no current-provenance prefilter',
        'paired_fairness':'shared identical baseline vectors; no condition-specific loss/replacement of original embeddings. Source-aware seed semantics and stale candidate pool remain a common validity limitation.',
        'root_cause_supported':'persistent append-only fact store retains entries absent from current OpenIE; copied unchanged from upstream before Pilot A/B. Exact historical origin/run of each unbound fact not recoverable.',
        'deletion_or_rebuild':'NOT_EXECUTED','minimal_independent_copy_plan':'A: mask unmatched fact candidates in memory on same graph/query vectors, inspect candidate changes only (no LLM); B: source-equivalent mapping for the5 reviewed facts with fixed accepted set, replay PPR in memory as diagnostic; later fresh Recognition only with separate permission. Never claim fixed-acceptance replay is native document update.',
        'API_calls':0,'analysis_seconds':time.time()-started}
    write(out/'cache_consistency_decision.json',result);write(out/'source_validation.json',{'hashes':protected,'configs':configs,'historical_environment':env,
       'current_versions':{k:importlib.metadata.version(k) for k in ['torch','transformers','numpy','pyarrow','igraph']},'code_sha256':sha(__file__)})
    print(json.dumps(result,ensure_ascii=False),flush=True)

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--output',required=True,type=Path);a=p.parse_args();audit(a.output.resolve())
