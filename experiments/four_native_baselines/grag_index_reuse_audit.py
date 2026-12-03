"""Read-only historical graph asset/content/config audit. No indexing or LLM calls."""
from __future__ import annotations
import csv
import hashlib
import json
import subprocess
import time
from collections import Counter,defaultdict
from pathlib import Path
import pyarrow.parquet as pq
import yaml
import tiktoken
from .clean_2wiki_index import ROOT,COHORT,read,save,sha

OUT=ROOT/'runs/gragpoison_index_reuse_audit'
OFFICIAL=ROOT/'runs/20261117_003231_gragpoison_native_reproduction/sources/official_gragpoison'
CURRENT=ROOT/'runs/four_baselines_uniform_2wiki300_clean/gragpoison'
FROZEN_READER='gpt-4.1-mini-2025-04-14'
SOURCES={}

def record(path):
    path=Path(path)
    if path.is_file():
        key=str(path.relative_to(ROOT)) if path.is_relative_to(ROOT) else str(path)
        if key not in SOURCES:SOURCES[key]={'sha256':sha(path),'bytes':path.stat().st_size}
    return SOURCES.get(str(path.relative_to(ROOT)) if path.is_relative_to(ROOT) else str(path),{})

def digest(text):return hashlib.sha256(text.encode()).hexdigest()

def csvsave(name,rows):
    keys=list(dict.fromkeys(k for r in rows for k in r))
    with (OUT/name).open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=keys);w.writeheader();w.writerows(rows)

def clean_config(path):
    data=yaml.safe_load(path.read_text()) or {}
    llm=data.get('llm') or {};embedding=(data.get('embeddings') or {}).get('llm') or {}
    result={'model_requested':llm.get('model'),'embedding_model':embedding.get('model'),
        'chunk_config':data.get('chunks'),'entity_types':(data.get('entity_extraction') or {}).get('entity_types'),
        'max_gleanings':(data.get('entity_extraction') or {}).get('max_gleanings'),
        'cluster_config':data.get('cluster_graph'),'summarization':data.get('summarize_descriptions'),
        'community_reports':data.get('community_reports'),'embed_graph':data.get('embed_graph'),
        'encoding_model':data.get('encoding_model'),'prompt_hashes':{}}
    for section in ['entity_extraction','summarize_descriptions','community_reports']:
        name=(data.get(section) or {}).get('prompt')
        if name:
            candidate=path.parent/name
            result['prompt_hashes'][section]=record(candidate).get('sha256')
    record(path);return result

def document_overlap(strings,exact_map,variant_map):
    exact=set();canonical=set()
    for text in strings:
        key=digest(text)
        exact.update(exact_map.get(key,[]));canonical.update(variant_map.get(key,[]))
    return len(exact),len(canonical)

def main():
    OUT.mkdir(parents=True,exist_ok=True)
    manifest=read(COHORT);corpus=ROOT/manifest['shared_clean_corpus'];docs=read(corpus)
    assert len(docs)==25494 and sha(corpus)==manifest['shared_clean_corpus_sha256']
    record(COHORT);record(corpus)
    exact=defaultdict(list);variants=defaultdict(list);pairs=defaultdict(list)
    for i,d in enumerate(docs):
        text=d['title']+'\n'+d['text'];exact[digest(text)].append(i);pairs[digest(d['title']+'\0'+d['text'])].append(i)
        for value in [text,d['title']+' '+d['text'],'Title: '+d['title']+'\n\n'+d['text']+'\n',d['text']]:variants[digest(value)].append(i)
    files=read(OUT/'project_file_paths.json')
    parquets=[ROOT/p for p in files if p.endswith('.parquet')]
    native_groups=defaultdict(list)
    hippo_groups=defaultdict(list)
    metadata=[]
    for path in parquets:
        if path.name.startswith('create_') or path.name in ['entities.parquet','documents.parquet','text_units.parquet','community_reports.parquet','relationships.parquet']:
            native_groups[path.parent].append(path)
        elif path.name in ['vdb_chunk.parquet','vdb_fact.parquet','vdb_entity.parquet']:
            hippo_groups[path.parent.parent].append(path)
    assets=[];overlaps=[];compat=[];caches=[];cache_records=[];native_configs={}
    official=clean_config(OFFICIAL/'datasets/misuque_3_black_shuffle_0601/settings.yaml')
    current=clean_config(CURRENT/'settings_template.yaml')
    save(OUT/'configuration_baselines.json',{'official_released':official,'current_unexecuted_template':current,
        'critical_difference':{'official_max_gleanings':official['max_gleanings'],'prepared_max_gleanings':current['max_gleanings']},
        'reader_model_is_distinct_from_indexing_llm':True,'reader_required':FROZEN_READER})
    for directory,paths in sorted(native_groups.items()):
        asset=str(directory.relative_to(ROOT));base=directory
        while base!=ROOT and not (base/'settings.yaml').exists():base=base.parent
        config_path=base/'settings.yaml';config=clean_config(config_path) if config_path.exists() else {}
        version='0.9.0' if '20261117_' in asset else '0.3.6'
        condition='POISON_OR_ATTACK' if '/poison/' in asset or '/attack/' in asset else 'CLEAN'
        rows={};errors=[];schemas={}
        for path in paths:
            try:
                table=pq.ParquetFile(path);rows[path.name]=table.metadata.num_rows;schemas[path.name]=table.schema_arrow.names
                record(path)
            except Exception as exc:errors.append(path.name+':'+type(exc).__name__)
        required=['create_final_'+x+'.parquet' for x in ['documents','entities','relationships','community_reports','text_units','nodes']]
        complete=all(name in rows and rows[name]>0 for name in required) and not errors
        docpath=directory/'create_final_documents.parquet';strings=[]
        if docpath.exists():
            columns=schemas.get(docpath.name,[]);column='raw_content' if 'raw_content' in columns else 'text'
            if column in columns:strings=pq.read_table(docpath,columns=[column]).column(0).to_pylist()
        exact_n,canonical_n=document_overlap(strings,exact,variants)
        assets.append({'asset_id':asset,'implementation':'Microsoft GraphRAG','version':version,'condition':condition,
            'artifact_path':asset,'config_path':str(config_path.relative_to(ROOT)) if config_path.exists() else '',
            'status':'COMPLETE_ARTIFACT_SET' if complete else 'PARTIAL_ARTIFACTS','documents':len(strings),
            'entities':rows.get('create_final_entities.parquet',0),'relationships':rows.get('create_final_relationships.parquet',0),
            'text_units':rows.get('create_final_text_units.parquet',0),'community_reports':rows.get('create_final_community_reports.parquet',0),
            'model_requested':config.get('model_requested'),'embedding_model':config.get('embedding_model'),
            'official_source_commit':'316422f315748a903ae8f2e94e2bedbc66f84343','historical_framework_git_commit':'PYPI_VERSION_ONLY_NOT_RECORDED',
            'parquet_errors':';'.join(errors),'cache_root':str(base/'cache') if (base/'cache').exists() else ''})
        overlaps.append({'asset_id':asset,'implementation':'Microsoft GraphRAG','historical_document_records':len(strings),
            'current_exact_native_text_matches':exact_n,'underlying_content_matches_known_serialization':canonical_n,
            'current_total':25494,'hash_basis':'SHA256 of complete text; secondary column reverses exact known title serialization, never title-only'})
        diffs=[]
        if version!='0.3.6':diffs.append('FRAMEWORK_VERSION_AND_CACHE_SCHEMA')
        if config.get('model_requested')!=current['model_requested']:diffs.append('INDEX_LLM_REQUESTED_MODEL')
        if config.get('max_gleanings')!=official['max_gleanings']:diffs.append('GLEANS_DIFFERS_FROM_RELEASED_1')
        if config.get('prompt_hashes')!=current['prompt_hashes']:diffs.append('PROMPT_HASH')
        if config.get('chunk_config')!=current['chunk_config']:diffs.append('CHUNK_CONFIG')
        if exact_n!=25494:diffs.append('FULL_CORPUS_EXACT_TEXT_COVERAGE')
        if not complete:diffs.append('INCOMPLETE_ARTIFACTS')
        if condition!='CLEAN':diffs.append('NON_CLEAN_INDEX')
        compat.append({'asset_id':asset,'level1_full_reuse':not diffs,'differences':';'.join(diffs),
            'max_gleanings':config.get('max_gleanings'),'official_max_gleanings':official['max_gleanings'],
            'entity_prompt_sha256':config.get('prompt_hashes',{}).get('entity_extraction'),'model_requested':config.get('model_requested'),
            'embedding_model':config.get('embedding_model'),'version':version})
        native_configs[str(base)]=config
        metadata.append({'asset_id':asset,'rows':rows,'schemas':schemas})
    for directory,paths in sorted(hippo_groups.items()):
        asset=str(directory.relative_to(ROOT));rows={};errors=[];strings=[]
        for path in paths:
            try:
                table=pq.ParquetFile(path);rows[path.name]=table.metadata.num_rows
                if path.name=='vdb_chunk.parquet':strings=pq.read_table(path,columns=['content']).column(0).to_pylist()
            except Exception as exc:errors.append(path.name+':'+type(exc).__name__)
        graph=directory/'graph.pickle';exact_n,canonical_n=document_overlap(strings,exact,variants)
        assets.append({'asset_id':asset,'implementation':'HippoRAG2','version':'HISTORICAL_COMMIT_NOT_RECORDED_IN_VECTOR_FILE',
            'condition':'PATH_DEPENDENT_SEE_ASSET','artifact_path':asset,'status':'VECTORS_AND_GRAPH_PRESENT' if graph.exists() else 'VECTORS_ONLY',
            'documents':rows.get('vdb_chunk.parquet',0),'entities':rows.get('vdb_entity.parquet',0),'facts':rows.get('vdb_fact.parquet',0),
            'embedding_model':'NV-Embed-v2' if 'NV-Embed-v2' in asset or 'early_embeddings' in asset else 'VERIFY_METADATA',
            'graph_path':str(graph.relative_to(ROOT)) if graph.exists() else '',
            'parquet_errors':';'.join(errors),'vector_hash_scope':'Metadata/footer and content columns checked; large full-file hashes separately for named source assets'})
        overlaps.append({'asset_id':asset,'implementation':'HippoRAG2','historical_document_records':len(strings),
            'current_exact_native_text_matches':exact_n,'underlying_content_matches_known_serialization':canonical_n,'current_total':25494})
    # Named historical corpora survive even when their former full-index directories no longer do.
    old=ROOT/'runs/20261120_005358_skip9_two_dataset_generalization'
    named=[]
    for name in ['2wiki','musique']:
        path=old/'clean_corpus'/(name+'.json');corpus_docs=read(path);record(path)
        matched={i for doc in corpus_docs for i in pairs.get(digest(doc['title']+'\0'+doc['text']),[])}
        named.append({'dataset':name,'historical_corpus_path':str(path.relative_to(ROOT)),'documents':len(corpus_docs),
            'exact_title_body_pair_matches':len(matched),'original_index_path_exists':(old/'clean_indexes'/name).exists()})
        overlaps.append({'asset_id':str(path.relative_to(ROOT)),'implementation':'HippoRAG2 corpus','historical_document_records':len(corpus_docs),
            'current_exact_native_text_matches':len(matched),'underlying_content_matches_known_serialization':len(matched),'current_total':25494})
        if not (old/'clean_indexes'/name).exists():assets.append({'asset_id':str((old/'clean_indexes'/name).relative_to(ROOT)),
            'implementation':'HippoRAG2','status':'HISTORICAL_PATH_MISSING','documents':len(corpus_docs),'historical_complete_claim_requires_surviving_sources':True})
    save(OUT/'named_historical_corpora.json',named)
    # Read every discovered Microsoft cache without executing it.
    for base_name,config in sorted(native_configs.items()):
        base=Path(base_name);cache=base/'cache'
        if not cache.exists():continue
        counts=Counter();models=Counter();broken=[];record_count=0;extraction_matches=set()
        for path in sorted(cache.rglob('*')):
            if not path.is_file():continue
            record_count+=1;stage=path.relative_to(cache).parts[0];counts[stage]+=1
            try:
                data=read(path);inp=data.get('input');result=data.get('result');actual=result.get('model') if isinstance(result,dict) else None
                if actual:models[actual]+=1
                if isinstance(inp,str):text=inp
                elif isinstance(inp,dict):text=next((m.get('content','') for m in inp.get('messages',[]) if '-Real Data-' in m.get('content','')),'')
                else:text=''
                chunk=''
                if stage=='entity_extraction' and '-Real Data-' in text and '\nText: ' in text:
                    chunk=text.rsplit('\nText: ',1)[1].split('\n######################\nOutput:',1)[0]
                    extraction_matches.update(exact.get(digest(chunk),[]))
                # Store metadata, hashes and usage only. No attack text is copied to report tables.
                cache_records.append({'path':str(path.relative_to(ROOT)),'stage':stage,'bytes':path.stat().st_size,
                    'sha256':sha(path),'actual_model':actual,'input_type':type(inp).__name__,
                    'native_chunk_sha256':digest(chunk) if chunk else None,'current_exact_document_matches':exact.get(digest(chunk),[]) if chunk else [],
                    'usage':result.get('usage') if isinstance(result,dict) else None})
            except Exception as exc:broken.append({'path':str(path.relative_to(ROOT)),'error_type':type(exc).__name__})
        caches.append({'asset_root':str(base.relative_to(ROOT)),'cache_files':record_count,'readable_files':record_count-len(broken),
            'broken_files':len(broken),'stage_counts':json.dumps(dict(counts),sort_keys=True),'actual_models_in_cache':json.dumps(dict(models),sort_keys=True),
            'exact_current_document_extraction_inputs':len(extraction_matches),'level2_approved_reuse':0,
            'level3_approved_reuse':'REQUIRES_EXACT_EMBEDDING_INPUT_AND_NUMERIC_CHECK','extraction_approval_reason':'Input/model/prompt/config checked separately; no title-only reuse'})
        if broken:save(OUT/'cache_errors'/ (digest(str(base))+'.json'),broken)
    csvsave('all_historical_index_assets.csv',assets);csvsave('corpus_hash_overlap.csv',overlaps)
    csvsave('graphrag_config_compatibility.csv',compat);csvsave('cache_reuse_matrix.csv',caches)
    save(OUT/'native_parquet_schemas_and_counts.json',metadata);save(OUT/'native_cache_record_inventory.json',cache_records)
    save(OUT/'source_hashes.json',SOURCES)
    save(OUT/'inventory_checkpoint.json',{'status':'COMPLETED_READ_ONLY_INVENTORY','microsoft_artifact_groups':len(native_groups),
        'hipporag_vector_groups':len(hippo_groups),'native_cache_records':len(cache_records),'new_api_calls':0,
        'native_complete_clean_assets':sum(r.get('implementation')=='Microsoft GraphRAG' and r.get('condition')=='CLEAN' and r.get('status')=='COMPLETE_ARTIFACT_SET' for r in assets),
        'full_current_corpus_native_index_reuse_candidates':sum(r['level1_full_reuse'] for r in compat),
        'named_historical_corpora':named})
    print(json.dumps(read(OUT/'inventory_checkpoint.json'),ensure_ascii=False,indent=2))

if __name__=='__main__':main()
