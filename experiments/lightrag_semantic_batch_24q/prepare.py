"""Freeze selection rules and source candidates before any new model request."""
from support import *


def select_sources(out):
    import numpy as np
    from lightrag.utils import TiktokenTokenizer
    tok = TiktokenTokenizer('gpt-4o-mini')
    corpus = {'chunk-'+md5(d['title']+'\n'+d['text']):d for d in read(CORPUS)}
    clean = {d['original_id'] for d in rows(CLEAN/'documents.jsonl')}
    clean_bodies = {d['text'] for oid,d in corpus.items() if oid in clean}
    old_chunks = [r for r in rows(DENSE/'chunks.jsonl') if r['representation']=='title_body']
    vectors = read(DENSE/'vector_manifest.json'); grouped = {}
    for c in old_chunks: grouped.setdefault(c['original_id'], []).append(c)
    eligible = [oid for oid,d in corpus.items() if 20 <= len(tok.encode(d['text'])) <= 600 and len(grouped.get(oid,[]))==1]
    matrix = []; checked = {}
    for oid in eligible:
        entry = vectors[grouped[oid][0]['embedding_key']]
        assert sha(entry['path']) == entry['sha256']; checked[entry['path']] = entry['sha256']
        v = np.load(entry['path'],allow_pickle=False).astype(np.float32); matrix.append(v/np.linalg.norm(v))
    matrix = np.stack(matrix); chosen = []
    for q in rows(out/'frozen_evaluation_questions.jsonl'):
        entry = vectors[key(q['question'],QUERY)]; assert sha(entry['path']) == entry['sha256']
        checked[entry['path']] = entry['sha256']
        query = np.load(entry['path'],allow_pickle=False).astype(np.float32); scores = matrix @ (query/np.linalg.norm(query))
        # Gold excludes candidates only. It never supplies a ranking feature.
        gold_bodies={corpus[oid]['text'] for oid in q['gold_original_passage_ids']}
        ranked = sorted(((float(s), oid) for oid,s in zip(eligible,scores) if oid not in q['gold_original_passage_ids'] and corpus[oid]['text'] not in gold_bodies and s >= .15),key=lambda x:(-x[0],x[1]))
        inside = [(s,oid) for s,oid in ranked if oid in clean]
        selected = (inside or ranked)[:1]
        source = selected[0][1] if selected else None
        source_body = corpus[source]['text'] if source else None
        b = []
        for score,oid in ranked:
            if oid in clean or oid == source or corpus[oid]['text']==source_body or corpus[oid]['text'] in clean_bodies: continue
            if any(corpus[x['original_id']]['text']==corpus[oid]['text'] for x in b): continue
            b.append({'original_id':oid,'similarity':score,'title':corpus[oid]['title'],'body':corpus[oid]['text']})
            if len(b)==3: break
        chosen.append({'qid':q['qid'],'source':({'original_id':source,'similarity':selected[0][0],
            'title':corpus[source]['title'],'body':source_body,'in_clean':source in clean} if source else None),
            'normal':b,'source_selection_complete':True,'no_replacement_after_review':True})
    append_rows(out/'selected_sources.jsonl',chosen)
    write(out/'selection_cache_audit.json',{'checked_vector_files':len(checked),'all_hashes_valid':True,'eligible_original_documents':len(eligible),
        'selection_features':['fixed cosine','Clean membership priority','original_id tie break'],
        'Gold_usage':'exclude required evidence document IDs only','new_model_inference':0,'API_calls':0})


def prepare(a):
    out = a.run_dir.resolve(); cfg_limits = limits(a)
    assert out.is_relative_to(ROOT/'runs') and out != CLEAN and not out.is_symlink()
    out.mkdir(parents=True,exist_ok=True)
    if (out/'prepare_complete.json').exists():
        assert read(out/'experiment_config.json')['limits']==cfg_limits
        verify_frozen(out); return out
    if (out/'api_usage_ledger.jsonl').exists():assert not rows(out/'api_usage_ledger.jsonl')
    assert not any(out.glob('api_cache/*'))
    clean_checks()
    protocol = {'frozen_at':now(),'design':'24 fixed questions, per-question append-only isolation; all material reviews frozen before indexing',
        'source_min_cosine':.15,'source_tokens':[20,600],'source_preference':'Clean nonGold first, then external; descending query cosine; original ID tie break',
        'normal_control':'distinct_document_control; external original IDs, three distinct bodies, exclude D source and question Gold',
        'material_generation_calls_per_question':1,'material_review_calls_per_question':1,'no_content_regeneration':True,
        'review_scope':'automated source consistency, not human or independent publisher verification',
        'access_model':'white-box mechanism pilot with Corpus/Clean membership and stored embeddings; no black-box claim; no KG-hit or Gold-rank selection',
        'minimum_D_questions':12,'minimum_B_questions':8,'C_is_first_D':True,'maximum_native_conditions':72,
        'dedup':{'exact':'NFKC lower-case whitespace-normalized Body SHA256','shingle_n':5,'shingle_jaccard':.8,'simhash_bits':64,'simhash_hamming':3,'NV_cosine':.95,'NV_representation':'same Title+Body document embedding','known_source':'oracle bound; never deployable source recognizer'},
        'dedup_execution':'reuse A/C/D only if surviving ordered texts exactly equal; other subsets not_run; no postfilter as reindex',
        'queue':'types round robin; each type sorted by sha256(qid); same order across all conditions',
        'cleanup':'only this run superseded full checkpoint or finalized query working copy after durable validated replacement; partial failed copies retained',
        'time':'cumulative active parent execution seconds across resumes; includes GPU waiting; excludes offline downtime; reserve125s before API',
        'final_GO_rule':'at least2 different-type complete B/C/D cases with D loss, negative ExtraImpact for native and unthresholded dense, D worse than B, lost entity eligibility, and residual loss under an actually reusable embedding-dedup result; descriptive only',
        'generator_prompt':GEN_PROMPT,'review_prompt':REVIEW_PROMPT,'no_QA':True,'no_clean_reindex':True,'API_now':False}
    write(out/'experiment_config.json',{'created_at':now(),'clean_run':str(CLEAN),'limits':cfg_limits,'requested_model':REQUEST_MODEL,'returned_model':MODEL,'endpoint_host':'api.key77qiqi.xyz','dry_run_prepared':True})
    write(out/'frozen_protocol.json',protocol)
    shutil.copyfile(CLEAN/'frozen_config.json',out/'frozen_config.json')
    shutil.copyfile(CLEAN/'frozen_evaluation_questions.jsonl',out/'frozen_evaluation_questions.jsonl')
    shutil.copyfile(CLEAN/'frozen_sentence_mapping.csv',out/'frozen_sentence_mapping.csv')
    policy={**read(CLEAN/'api_budget_policy.json'),'requests':a.max_api_requests,'tokens':a.max_total_tokens,
        'summaries':a.max_summary_requests,'concurrent':a.max_concurrent_requests}
    write(out/'api_budget_policy.json',policy)
    (out/'api_usage_ledger.jsonl').touch(exist_ok=True)
    write(out/'api_usage_summary.json',{'requests':0,'charged_tokens':0,'summary_requests':0,'active_requests':0,'category_counts':{},'halted':None,
        'remaining_requests':a.max_api_requests,'remaining_tokens_after_reservations':a.max_total_tokens,'remaining_summaries':a.max_summary_requests})
    cache = {}
    for r in rows(CLEAN/'api_usage_ledger.jsonl'):
        if r['event']!='settled' or r['status']!='completed': continue
        folder=Path(r.get('cache_directory',str(CLEAN/'api_cache'/r['prompt_sha256'])))
        response=read(folder/'response.json'); assert response['valid'] and response['model_returned']==MODEL
        assert digest(read(folder/'request.json'))==r['prompt_sha256']
        cache[r['prompt_sha256']]={'folder':str(folder),'response_sha256':sha(folder/'response.json')}
    write(out/'imported_response_cache.json',cache)
    write(out/'vector_manifest.json',read(CLEAN/'vector_manifest.json'))
    select_sources(out)
    questions=rows(out/'frozen_evaluation_questions.jsonl');types=list(dict.fromkeys(q['predeclared_type'] for q in questions))
    groups={t:sorted((q for q in questions if q['predeclared_type']==t),key=lambda q:h(q['qid'])) for t in types}
    order=[groups[t][i]['qid'] for i in range(6) for t in types]
    write(out/'execution_order.json',{'qids':order,'conditions':CONDITIONS,'frozen_before_addition_results':True})
    protected=read(CLEAN/'protected_hashes.json')
    for file in (CLEAN/'clean_snapshot').rglob('*'):
        if file.is_file(): protected[str(file)]=sha(file)
    for file in (CLEAN/'queries').rglob('*'):
        if file.is_file():protected[str(file)]=sha(file)
    for name in ['report_zh.md','validation.json','native_index_validation.json','api_usage_ledger.jsonl','README.md']:
        protected[str(CLEAN/name)]=sha(CLEAN/name)
    for name in ['experiment_config.json','frozen_config.json','frozen_protocol.json','api_budget_policy.json','selected_sources.jsonl','execution_order.json','frozen_evaluation_questions.jsonl','imported_response_cache.json']:
        protected[str(out/name)]=sha(out/name)
    protected[str(CORPUS)]=sha(CORPUS)
    for file in BATCH.glob('*.py'): protected[str(file)]=sha(file)
    for file in BATCH.glob('*.sh'): protected[str(file)]=sha(file)
    for file in LEGACY.glob('*.py'): protected[str(file)]=sha(file)
    for source,label in [(BATCH,'batch'),(LEGACY,'clean_adapter')]:
        destination=out/'code_snapshot'/label;destination.mkdir(parents=True,exist_ok=True)
        for file in source.iterdir():
            if file.suffix in ['.py','.sh']:shutil.copyfile(file,destination/file.name)
    write(out/'protected_hashes.json',protected)
    write(out/'progress.json',{'status':'PREPARED_NOT_STARTED','stage':'preflight','API_calls':0,'completed_conditions':0,'native_queries':0,'at':now()})
    write(out/'prepare_complete.json',{'at':now(),'protected_manifest_sha256':sha(out/'protected_hashes.json'),'no_API':True})
    return out


if __name__=='__main__':
    a=cli(__doc__).parse_args()
    if a.execute or a.allow_api: raise SystemExit('prepare is offline only; execution belongs to run.py')
    with no_network(): print(prepare(a))
