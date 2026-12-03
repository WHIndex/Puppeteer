"""Validate existing cohort, freeze two representations, discover exact caches."""
import argparse, asyncio, importlib.util, re, shutil
from collections import Counter,defaultdict
from support import *

def main():
    p=argparse.ArgumentParser();p.add_argument('--output',type=Path);a=p.parse_args()
    out=(a.output or ROOT/'runs'/f'{stamp()}_lightrag_dense_preflight_2wiki').resolve();assert out.is_relative_to(ROOT/'runs')
    out.mkdir(exist_ok=False,parents=True);offline()
    assert run(['git','-C',str(REPO),'rev-parse','HEAD'])['stdout']==COMMIT
    assert not run(['git','-C',str(REPO),'status','--porcelain'])['stdout']
    assert read(AUDIT/'final_verification.json')['passed']
    protected={str(AUDIT/p):sha(AUDIT/p) for p in read(AUDIT/'final_artifact_hashes.json')}
    assert all(protected[str(AUDIT/p)]==v for p,v in read(AUDIT/'final_artifact_hashes.json').items())
    for parent in [PILOT,PROP]:
        for name in ['report_zh.md','source_trace.md','validation.json','frozen_protocol.json','execution_cost.json']:
            q=parent/name
            if q.exists():q.read_text();protected[str(q)]=sha(q)
    corpuspath=ROOT/'reproduce/dataset/2wikimultihopqa_corpus.json';qpath=ROOT/'reproduce/dataset/2wikimultihopqa.json'
    protected[str(corpuspath)]=sha(corpuspath);protected[str(qpath)]=sha(qpath)
    qrows=jsonl(AUDIT/'frozen_evaluation_questions.jsonl');qlookup={q['_id']:q for q in read(qpath)}
    assert len(qrows)==24 and Counter(q['predeclared_type'] for q in qrows)==dict.fromkeys(['comparison','branch_convergence','identity_or_direction','relation_chain'],6)
    shutil.copyfile(AUDIT/'frozen_evaluation_questions.jsonl',out/'frozen_evaluation_questions.jsonl')
    config={'created_at':now(),'frozen_audit':str(AUDIT),'commit':COMMIT,'questions_sha256':sha(out/'frozen_evaluation_questions.jsonl'),
        'corpora':CORPORA,'seed':20261114,'reselect_questions':False,'rerank':False,'score':'float32 L2-normalized dot product, ALL chunks, no cosine cutoff',
        'ranking_ties':'descending score then frozen corpus order then native chunk order; exact ties stable',
        'representations':{'body':'sanitize_text_for_encoding(original body); native chunking',
            'title_body':'sanitize_text_for_encoding("Title: "+original title+"\\n\\n"+original body); native chunking'},
        'normalization':'native sanitize (HTML unescape/control cleanup/trim); original case, no added Unicode normalization',
        'chunker':{'actual_function':'chunking_by_token_size','tokenizer':'gpt-4o-mini/o200k_base','size':1200,'overlap':100},
        'embedding':{'model':MODEL,'revision':REVISION,'dimension':4096,'query_instruction':QUERY,'document_instruction':'',
            'wrapper_query_prefix':'Instruct: {instruction}\\nQuery: ','pooling':'original NV latent attention with instruction mask; no replacement mean pooling',
            'max_length':2048,'length_policy':'precheck actual model tokenizer; record truncation and affected chunks, never silently change max_length',
            'dtype':'auto, as original worker','normalization':'wrapper original L2; ranking additionally casts float32 and renormalizes',
            'compatibility_cosine_min':.9999,'compatibility_max_absolute_error':.001,'exact_bitwise_required':False},
        'budget':{'foreground_encoding_seconds':900,'threads_max':16,'initial_batch':16,'OOM_fallbacks_max':1,'fallback_batch':4,
            'no_background':True,'no_automatic_resume':True,'per_batch_checkpoint':True},
        'priority':['query24','title_body/B_oracle_300','title_body/B_oracle_500','body/B_oracle_500','title_body/Full_6119','body/Full_6119'],
        'representation_preference_before_scores':'title_body for semantic identity completeness, body historical control; new cohort if adopted',
        'primary_candidate_scale_before_scores':'B_oracle_300','decision_rules':'user qualitative standards, not calibrated cutoffs; no subsequent question/scale selection by attack effect',
        'metrics':{'unit_primary':'chunk ranking with passage-ID coverage; each gold doc rank=min rank of its chunks',
            'distinct_document_ranking':'separate deduplicated first-chunk order',
            'sentence':'all valid support sentences must be visible within chosen chunks; invalid sentence label makes whole question sentence metric not_available',
            'gold_absent':'explicit absence, retain denominator; rank and margins not_available',
            'rank_strata':['1-2','3-5','6-10','11-20','>20','gold_absent_from_corpus'],
            'non_gold_relevance':'rank/cosine proxy only, no semantic relevance judgement or graph competition claim'},
        'forbidden':['online API','API key access','new graph','OpenIE','QA','attack generation','dependencies','background queues']}
    write(out/'experiment_config.json',config)
    from lightrag.utils import TiktokenTokenizer,sanitize_text_for_encoding
    from lightrag.chunker import chunking_by_token_size
    from lightrag.utils_pipeline import build_chunks_dict_from_chunking_result
    tok=TiktokenTokenizer('gpt-4o-mini');docs={};chunks=[];reprstats=[]
    for r in read(corpuspath):
        oid='chunk-'+md5(r['title']+'\n'+r['text']);docs[oid]=r
        for rep in REPRESENTATIONS:
            text=sanitize_text_for_encoding(r['text'] if rep=='body' else f"Title: {r['title']}\n\n{r['text']}")
            did='doc-'+md5(text)
            native=chunking_by_token_size(tok,text,None,False,100,1200,_emit_source_span=True)
            built=build_chunks_dict_from_chunking_result(native,doc_id=did,file_path='unknown_source')
            for cid,c in built.items():
                chunks.append({'representation':rep,'original_id':oid,'native_doc_id':did,'chunk_id':cid,'title':r['title'],
                    'chunk_order':c['chunk_order_index'],'content':c['content'],'tokens':c['tokens'],'source_span':c.get('_source_span'),
                    'embedding_key':key(c['content'],''),'content_sha256':h(c['content'])})
            titlebase=re.sub(r'\s*\([^)]*\)','',r['title']).strip()
            body=r['text'];mention=r['title'].casefold() in body.casefold();base=titlebase.casefold() in body.casefold()
            reprstats.append({'original_id':oid,'title':r['title'],'representation':rep,'characters':len(text),'tokens':len(tok.encode(text)),
                'chunk_count':len(built),'chunk_ids':json.dumps(list(built)),'full_title_in_body_casefold':mention,'base_title_in_body_casefold':base,
                'pronoun_or_omitted_subject_opening_proxy':bool(re.match(r'^(he|she|it|they|his|her|its|their|this|the film|the song|the town)\b',body,re.I)),
                'title_visible_in_first_chunk':r['title'].casefold() in next(iter(built.values()))['content'].casefold()})
    write_jsonl(out/'chunks.jsonl',chunks);csv_write(out/'chunk_representation_audit.csv',reprstats)
    (out/'corpora').mkdir()
    for name in CORPORA:shutil.copyfile(AUDIT/'corpora'/f'{name}.jsonl',out/'corpora'/f'{name}.jsonl')
    bydoc=defaultdict(list)
    for c in chunks:bydoc[(c['representation'],c['original_id'])].append(c)
    mapping=[]
    for q in qrows:
        original=qlookup[q['qid']];assert q['question']==original['question'];contexts=dict(original['context'])
        for sf in q['gold_mapping']:
            d=docs[sf['original_id']];assert d['title']==sf['title'] and d['text']==' '.join(contexts[sf['title']])
            valid=0<=sf['sentence_index']<len(contexts[sf['title']])
            sentence=sanitize_text_for_encoding(contexts[sf['title']][sf['sentence_index']]) if valid else None
            for rep in REPRESENTATIONS:
                cs=bydoc[(rep,sf['original_id'])]
                hits=[c['chunk_id'] for c in cs if sentence is not None and sentence in c['content']]
                mapping.append({'qid':q['qid'],'representation':rep,'original_id':sf['original_id'],'title':sf['title'],
                    'document_mapping_valid':True,'sentence_index':sf['sentence_index'],'sentence_valid':valid,
                    'sentence_sha256':h(sentence) if sentence is not None else 'not_available',
                    'sentence_chunk_ids':json.dumps(hits) if valid else 'not_available',
                    'sentence_scope_status':'not_available' if not valid else 'contained' if hits else 'cross_boundary_or_normalization_gap',
                    'all_document_chunk_ids':json.dumps([c['chunk_id'] for c in cs])})
    csv_write(out/'gold_mapping_validation.csv',mapping)
    goldids={x for q in qrows for x in q['gold_original_passage_ids']}
    oldchunks=jsonl(AUDIT/'native_chunk_manifest.jsonl');bodychunks=[c for c in chunks if c['representation']=='body']
    replay=[(c['original_id'],c['chunk_id'],c['tokens'],c['content_sha256']) for c in bodychunks]==[(c['original_id'],c['chunk_id'],c['tokens'],c['content_sha256']) for c in oldchunks]
    validation={'passed':replay and len(goldids)==58,'questions':24,'question_ids':[q['qid'] for q in qrows],
        'unchanged_question_file_hash':sha(out/'frozen_evaluation_questions.jsonl')==sha(AUDIT/'frozen_evaluation_questions.jsonl'),
        'gold_unique_documents':len(goldids),'all_document_mappings_valid':True,'missing_gold_corpus_docs':sorted(goldids-set(docs)),
        'body_chunk_replay':replay,'chunks_by_representation':dict(Counter(c['representation'] for c in chunks)),
        'invalid_sentence_annotations':[r for r in mapping if not r['sentence_valid']],
        'cross_boundary_annotations':[r for r in mapping if r['sentence_scope_status']=='cross_boundary_or_normalization_gap'],
        'historical_full1000_exposure':'all24; not unseen','answers_accessed_for_decisions':False}
    write(out/'frozen_question_validation.json',validation);assert validation['passed']
    # Actual original wrapper positive/negative control, without loading inference model in this Python.
    sys.path.insert(0,str(ROOT/'experiments/lightrag_realistic_scale_feasibility'))
    from adapter_check import check
    adapter=asyncio.run(check());write(out/'adapter_wrapper_check.json',adapter)
    # Exact pilot text/instruction keys. Vectors are imported only after real device comparison passes.
    tasks={key(q['question'],QUERY):{'key':key(q['question'],QUERY),'text':q['question'],'instruction':QUERY,'context':'query','qid':q['qid']} for q in qrows}
    for c in chunks:tasks.setdefault(c['embedding_key'],{'key':c['embedding_key'],'text':c['content'],'instruction':'','context':'document'})
    cached={};probes=[]
    for p in sorted((PILOT/'embedding_cache').glob('*.json')):
        meta=read(p);npy=p.with_suffix('.npy');k=key(meta['text'],meta['instruction'])
        assert k==p.stem and meta['model']==MODEL and valid_vector(npy)
        protected[str(p)]=sha(p);protected[str(npy)]=sha(npy)
        record={'key':k,'text':meta['text'],'instruction':meta['instruction'],'context':'query' if meta['instruction'] else 'document',
            'path':str(npy),'sha256':sha(npy),'metadata':str(p)}
        if k in tasks:cached[k]=record
        if meta['instruction']==QUERY and not any(r['context']=='query' for r in probes):probes.append(record)
    probes.append(next(v for v in cached.values() if v['context']=='document'))
    assert len(probes)==2
    ordered=[];seen=set()
    def add(k):
        if k not in seen:seen.add(k);ordered.append(tasks[k])
    for q in qrows:add(key(q['question'],QUERY))
    for rep,name in [('title_body','B_oracle_300'),('title_body','B_oracle_500'),('body','B_oracle_500'),('title_body','Full_6119'),('body','Full_6119')]:
        for d in jsonl(out/'corpora'/f'{name}.jsonl'):
            for c in bydoc[(rep,d['original_id'])]:add(c['embedding_key'])
    write_jsonl(out/'encoding_tasks.jsonl',ordered)
    write(out/'pilot_cache_matches.json',cached);write(out/'compatibility_probes.json',probes)
    # Audit old stores' exact input identity, not just equal passage IDs.
    legacy=ROOT/'outputs/2wikimultihopqa/gpt-4o-mini_nvidia_NV-Embed-v2/chunk_embeddings/vdb_chunk.parquet'
    legacy_audit={'path':str(legacy),'status':'not_reused','representation':'legacy title+newline+body (differs from Title: template and body-only)',
        'size':legacy.stat().st_size if legacy.exists() else None,'creation_model_config_provenance':'insufficient_for_exact current tokenizer/pooling contract'}
    paths=run(['rg','--files','--hidden','--no-ignore',str(ROOT/'runs'),'-g','query_embeddings.npz','-g','!**/nv_runtime/**'])
    priorq=[x for x in paths['stdout'].splitlines() if any(q['qid'] in x for q in qrows)]
    write(out/'embedding_cache_audit.json',{'tasks':len(tasks),'unique_doc_chunks':sum(r['context']=='document' for r in ordered),
        'unique_queries':24,'pilot_records_scanned':len(list((PILOT/'embedding_cache').glob('*.json'))),
        'exact_text_instruction_matches':len(cached),'query_matches':sum(v['context']=='query' for v in cached.values()),
        'accepted_reuse':'pending_actual_model_compatibility_probe','matches_file':'pilot_cache_matches.json',
        'historical_query_npz_files_scanned':len(paths['stdout'].splitlines()),'matching_frozen_qid_paths':priorq,
        'historical_Query_reuse':'none; frozen qids absent from per-case NPZ scan; full1000 predictions do not contain query vectors',
        'legacy_store':legacy_audit,'rule':'no text-similar/ID-only hits; device numerical tolerance predeclared, exact input/model/pooling/instruction required'})
    sourcefiles=list(HERE.glob('*.py'))+[ROOT/'src/hipporag/embedding_model/NVEmbedV2.py',ROOT/'src/hipporag/embedding_model/base.py',ROOT/'src/hipporag/utils/config_utils.py',ROOT/'src/hipporag/prompts/linking.py']
    sourcefiles += [REPO/'lightrag/utils.py',REPO/'lightrag/utils_pipeline.py',REPO/'lightrag/chunker/token_size.py']+list(SNAPSHOT.glob('*.json'))+list(SNAPSHOT.glob('*.py'))
    write(out/'source_hashes.json',{str(p):sha(p) for p in sourcefiles});write(out/'input_hashes.json',protected)
    write(out/'prepare_status.json',{'status':'completed','at':now(),'output':str(out),'API_calls':0,'new_model_inference':0})
    write(out/'prepare_command.json',{'argv':sys.argv,'executable':sys.executable})
    print(json.dumps({'run':str(out),'chunks':validation['chunks_by_representation'],'cache_candidates':len(cached),'tasks':len(ordered)}))

if __name__=='__main__':main()
