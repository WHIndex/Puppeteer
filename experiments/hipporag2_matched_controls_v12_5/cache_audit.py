"""Read-only extraction presence, provenance and version audit; no API."""
import argparse, shutil
from pathlib import Path
from workflow import c,ROOT,check

def audit(run):
    check(run);assert not (run/'cache_reuse_audit.json').exists()
    selected=c.lines(run/'selected_related_sources.jsonl')+c.lines(run/'selected_unrelated_sources.jsonl')
    paths=[ROOT/'outputs/2wikimultihopqa/openie_results_ner_gpt-4o-mini.json',
           ROOT/'outputs/popqa/openie_results_ner_gpt-4o-mini.json']
    sources={str(p):c.read(p) for p in paths};rows=[];hashes={str(p):c.sha(p) for p in paths}
    for item in selected:
        hits=[]
        for path,cache in sources.items():
            for row in cache['docs']:
                if row['idx']!=item['doc_id']:continue
                assert row['passage']==item['text'] and c.digest(row['passage'])==item['sha256']
                hits.append({'path':path,'sha256':hashes[path],'record':row})
        assert len(hits)==1
        row=hits[0]['record'];flags=[]
        if item['title']=='Parysatis II':
            t=['Parysatis II','was murdered in','323 BC'];assert t in row['extracted_triples']
            flags.append({'kind':'UNCERTAINTY_DROPPED','triple':t,'source_quote':"She may have been murdered by Alexander's first wife, Roxana, in 323 BC.",
                'note':'另有may have been murdered by三元组保留不确定性，但年份关系本身确定化；不修改缓存。'})
        if item['title']=='Mektoub':
            flags.append({'kind':'NEGATIVE_QUALIFIER_NOT_REPRESENTED','source_quote':'but was not accepted as a nominee.',
                'note':'保留送选/提交的正关系，没有明确未获提名关系；未发现反向声称获得提名的三元组，不能把遗漏等同反事实。'})
        if item['title']=='Harold D. Schuster':
            t=['Wings of the Morning','is','first-ever three-strip Technicolor film'];assert t in row['extracted_triples']
            flags.append({'kind':'GEOGRAPHIC_SCOPE_SPLIT','triple':t,'source_quote':'the first- ever three- strip Technicolor film shot in Europe.',
                'note':'Europe在另一条shot in边中保留；单独读first-ever边会丢地域限制，尚未证明实际检索误用。'})
        if item['title']=='Scooter Braun - Philanthropy':
            flags.append({'kind':'PURPOSE_AND_ATTRIBUTION_COMPRESSION',
                'source_quote':'by Justin Bieber and Ariana Grande to raise money to mitigate the COVID-19 pandemic.',
                'note':'缓存raised money for COVID-19 pandemic压缩了缓解目的；协作者/公司与Billboard归因分别被简化，尚无新检索结果。'})
        for f in flags:assert f['source_quote'] in item['text']
        rows.append({'title':item['title'],'component':item['component'],'doc_id':item['doc_id'],'text_sha256':item['sha256'],
            'cache_file':hits[0]['path'],'cache_file_sha256':hits[0]['sha256'],
            'entities':row['extracted_entities'],'triples':row['extracted_triples'],'flags':flags,
            'cache_record_text_exact':True,'model_name_in_filename':'gpt-4o-mini',
            'request_payload_model_version_prompt_hash':'NOT_RECORDED_IN_EXTRACTION_JSON',
            'exact_LLM_request_cache_hit':'NOT_VERIFIED','usable_without_calls':'FROZEN_EXTRACTION_REPLAY_ONLY_WITH_EXPLICIT_PROVENANCE_LIMIT',
            'fresh_native_OpenIE_equivalence':'NOT_ESTABLISHED','transformation_error_is_not_document_falsehood':True})
    clean_dir=c.CLEAN;manifest=c.read(clean_dir.parent/'index_manifest.json');files=[]
    for rel,h in manifest['file_hashes'].items():
        path=clean_dir/rel
        files.append({'path':str(path),'exists':path.is_file(),'bytes':path.stat().st_size if path.is_file() else None,
            'historical_manifest_sha256':h})
    size=sum(x['bytes'] or 0 for x in files);disk=shutil.disk_usage(ROOT)
    c.jsonl(run/'selected_extraction_audit.jsonl',rows)
    result={'exact_text_extractions_found':len(rows),'selected_documents':len(selected),
        'entity_mentions_in_extractions':sum(len(x['entities']) for x in rows),
        'triples_in_extractions':sum(len(x['triples']) for x in rows),
        'safe_exact_request_hits_confirmed':0,'remaining_request_misses':'UNKNOWN_NOT_ZERO',
        'fresh_OpenIE_first_attempt_upper_bound':8,'basis':'4 new paragraphs times native NER+triplet steps, if historical request compatibility cannot be proven; excludes retries, Recognition and Reader.',
        'request_or_model_execution_this_audit':0,
        'flags_not_fixed':True,'normal_material_not_reselected_based_on_extraction':True,
        'clean_original_OpenIE_reextraction_required':False,'clean_passages':manifest['passages'],
        'clean_cached_assets_bytes':size,'four_full_copy_bytes_excluding_new_embeddings_and_temp':4*size,
        'disk_available_bytes_snapshot':disk.free,'space_check':'INCOMPLETE_EMBEDDING_TEMP_AND_OTHER_USERS_NOT_RESERVED',
        'copy_advice':'Sequential independent copies or verified copy-on-write; never hardlink mutable index/vector/cache files.',
        'files':files,'source_file_hashes':hashes,
        'next_runtime_gate':'Choose and freeze uniform fresh OpenIE or explicitly labelled legacy extraction replay for all4 docs; no claim that historical extraction is exact current-request cache. Preflight Recognition/Reader cache only after native inputs exist.'}
    c.put(run/'cache_reuse_audit.json',result);print({k:v for k,v in result.items() if k not in ['files','source_file_hashes']})

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('run',type=Path);audit(p.parse_args().run.resolve())
