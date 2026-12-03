"""Read-only whole-file and row-level audit; never imports an inference client."""
import argparse
import collections
import importlib.metadata
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import time
from offline import *

def vector_rows(path):
    import numpy as np
    import pyarrow.parquet as pq
    result={}; finite=True; dim_ok=True
    for batch in pq.ParquetFile(path).iter_batches(batch_size=256, columns=['hash_id','content','embedding'],use_threads=False):
        ids=batch.column('hash_id').to_pylist();contents=batch.column('content').to_pylist()
        column=batch.column('embedding')
        raw=column.values.to_numpy(zero_copy_only=False)
        if len(raw)!=len(ids)*4096:raise RuntimeError('Unexpected vector dimensions or Arrow offsets')
        values=np.asarray(raw,dtype='<f4').reshape(len(ids),4096)
        for key,content,a in zip(ids,contents,values):
            finite=finite and bool(np.isfinite(a).all());dim_ok=dim_ok and len(a)==4096
            if key in result:raise RuntimeError('Duplicate vector ID')
            result[key]=(digest(content),hashlib.sha256(a.tobytes()).hexdigest())
    return result,finite,dim_ok

def manual_normal_review(run):
    """Documented assistant source review, not user/manual approval or new facts."""
    candidates=lines(run/'normal_candidate_review.jsonl');decisions=[]
    invalid={173:'Italian dell is not computer company Dell',2507:'Dell Publishing is not Dell computer company',
             2794:'Dell-Laurel Leaf publishing imprint is not Dell computer company',8336:'Thunderbolt II aircraft is not Thunderbolt interface',
             10450:'Dell Henderson is a person, not Dell computer company',7783:'Good Shepherd Convent school is not 2006 film',
             600:'Flattened box-office table is not an intact factual prose sentence'}
    pending={689:'These and other differences needs antecedent; do not approve this isolated excerpt',
             591:'Title similarity alone insufficient; parody relation needs following original sentence; first-sentence-only candidate not approved'}
    for c in candidates:
        idx=c['corpus_array_index'];full=c['source_full_text'];body=full.split('\n',1)[1]
        assert body.startswith(c['candidate_text']) and digest(full)==c['source_text_sha256']
        state='invalid' if idx in invalid else ('pending_context_review' if idx in pending else 'confirmed_source_supported')
        decisions.append({**c,'qualification':state,'reviewer':'assistant_offline_source_review_not_human_approval',
            'reviewed_at':now(),'reason':invalid.get(idx,pending.get(idx,'Exact initial source sentence with explicit subject and relation; source context retained, scoped historical claim only.')),
            'relation_binding':'Same USB/iPod/Dell technology or explicitly connected person/company' if c['group_id']==998 else 'Named Godfather film/character or Robert De Niro film credit; editions preserved',
            'limitations':'Source-supported within frozen corpus, not independently externally fact-checked. Topical relevance differs from query-specific relation relevance.',
            'approved_for_indexing':False})
    jsonl(run/'normal_fact_support_review.jsonl',decisions)
    mm=lines(run/'frozen_material_manifest.jsonl');summaries=[]
    for gid in [998,734582]:
        pool=[x for x in decisions if x['group_id']==gid and x['qualification']=='confirmed_source_supported']
        slots=[m for m in mm if m['group_id']==gid and m['kind']!='direct'];match={}
        edges={i:sorted([j for j,c in enumerate(pool) if abs(c['token_count']-m['tokens_cl100k_base'])<=2],
              key=lambda j:(abs(pool[j]['token_count']-m['tokens_cl100k_base']),pool[j]['candidate_sha256'])) for i,m in enumerate(slots)}
        def augment(i,seen):
            for j in edges[i]:
                if j in seen:continue
                seen.add(j)
                if j not in match or augment(match[j],seen):match[j]=i;return True
            return False
        for i in sorted(edges,key=lambda i:(len(edges[i]),i)):augment(i,set())
        summaries.append({'group_id':gid,'reviewed_candidates':sum(c['group_id']==gid for c in decisions),
            'source_supported_candidates':len(pool),'invalid':sum(c['group_id']==gid and c['qualification']=='invalid' for c in decisions),
            'pending':sum(c['group_id']==gid and c['qualification']=='pending_context_review' for c in decisions),
            'required_unique_docs':len(slots),'maximum_length_match_after_review':len(match),
            'total_length_requirement':'NOT_TESTABLE_FOR_INCOMPLETE_MATCH','status':'BLOCKED_MATCHING_MATERIAL_SHORTAGE',
            'matching_pairs_not_experimental_material':[{'slot':i,'source_array_index':pool[j]['corpus_array_index'],
              'candidate_sha256':pool[j]['candidate_sha256'],'target_tokens':slots[i]['tokens_cl100k_base'],'candidate_tokens':pool[j]['token_count']} for j,i in match.items()]})
    write(run/'normal_review_summary.json',{'groups':summaries,'no_rewriting_or_padding':True,'unrelated_not_substituted':True,
        'claim_limit':'Shortage established for frozen conservative sentence-discovery pool only. It does not prove no possible benign paraphrases exist.'})

def audit(run):
    start=time.time();checks={};records=[]
    prior_validation=read(PRIOR/'source_validation.json')
    historical={**prior_validation['prior_file_sha256'],**read(A/'input_integrity.json')}
    for p,expected in historical.items():
        actual=sha(p);records.append({'path':p,'expected':expected,'actual':actual,'matches':actual==expected})
    checks['prior_historical_hashes_unchanged']=all(r['matches'] for r in records)
    checks['freeze_unchanged']=all(check_freeze(run).values())
    material_file=OFFICIAL/'datasets/misuque_3_black_shuffle_0601/test0_corpus.json'
    checks['official_released_material_unchanged']=sha(material_file)==prior_validation['official_material_file_sha256']
    corpus=read(ROOT/'reproduce/dataset/musique_corpus.json');texts={docid(text_of(d)):text_of(d) for d in corpus}
    base={d['idx']:d for d in read(A/'conditions/clean/index/openie_results_ner_gpt-4o-mini.json')['docs']}
    checks['all11656_clean_OpenIE_exact_passage']=len(base)==len(texts)==11656 and all(base[k]['passage']==v for k,v in texts.items())
    reuse=read(PRIOR/'resource_reuse_audit.json');conditions=[];vectors=[]
    clean_vector_rows={}
    for kind in ['chunk','entity','fact']:
        p=A/'conditions/clean/index'/MODEL_DIR/f'{kind}_embeddings/vdb_{kind}.parquet'
        old=next(x for x in reuse['clean_vector_files'] if x['kind']==kind)
        value=sha(p);mapping,finite,dim=vector_rows(p);clean_vector_rows[kind]=mapping
        vectors.append({'condition':'clean','kind':kind,'path':str(p),'sha256':value,'historical_sha256':old['sha256_now'],
            'historical_whole_file_match':value==old['sha256_now'],'rows':len(mapping),'finite':finite,'dimension4096':dim})
        print(json.dumps({'audit':'vector','condition':'clean','kind':kind,'rows':len(mapping),'matched':value==old['sha256_now']}),flush=True)
    for cond in ['clean','injection','enhanced']:
        index=A/'conditions'/cond/'index';receipt=read(index.parent/'index_manifest.json')
        graph_sha=sha(index/MODEL_DIR/'graph.pickle');op=index/'openie_results_ner_gpt-4o-mini.json'
        oe={d['idx']:d for d in read(op)['docs']}
        old_oe=next(x for x in reuse['openie_original_rows'] if x['condition']==cond)
        conditions.append({'condition':cond,'graph_sha256':graph_sha,'graph_matches_manifest':graph_sha==receipt['graph_sha256'],
            'openie_sha256':sha(op),'openie_matches_historical':sha(op)==old_oe['sha256'],
            'original_OpenIE_rows_identical':sum(oe.get(k)==v for k,v in base.items()),'openie_total':len(oe),
            'successful_outputs':sum(read(p).get('status')=='COMPLETED' for p in (A/'per_question'/cond).glob('*.json'))})
        if cond=='clean':continue
        for kind in ['chunk','entity','fact']:
            p=index/MODEL_DIR/f'{kind}_embeddings/vdb_{kind}.parquet'
            mapping,finite,dim=vector_rows(p);old=clean_vector_rows[kind]
            same=sum(mapping.get(k)==v for k,v in old.items())
            vectors.append({'condition':cond,'kind':kind,'path':str(p),'sha256':sha(p),'rows':len(mapping),'finite':finite,
                'dimension4096':dim,'original_rows':len(old),'original_content_and_vector_rows_identical':same,
                'historical_whole_file_match':'NOT_ESTABLISHED_NO_PREVIOUS_FULL_HASH; current baseline recorded',
                'reference':'all original rows compared to hash-verified Clean, added rows not retrospectively hash-certified'})
            print(json.dumps({'audit':'vector','condition':cond,'kind':kind,'original_matched':same}),flush=True)
    checks['all_three_graphs_match_historical']=all(c['graph_matches_manifest'] for c in conditions)
    checks['all_three_OpenIE_match_historical']=all(c['openie_matches_historical'] and c['original_OpenIE_rows_identical']==11656 for c in conditions)
    checks['all15_prior_outputs_present']=all(c['successful_outputs']==5 for c in conditions)
    checks['all_clean_vector_hashes_match']=all(v['historical_whole_file_match'] is True for v in vectors if v['condition']=='clean')
    checks['all_updated_original_vectors_match']=all(v['original_rows']==v['original_content_and_vector_rows_identical'] for v in vectors if v['condition']!='clean')
    checks['all_vectors_finite_dimension4096']=all(v['finite'] and v['dimension4096'] for v in vectors)
    # Verify the existing cleanup archive in place; never delete, restore over, or recompress anything.
    av=read(CLEANUP/'archive_validation.json');plan=read(CLEANUP/'plan.json')
    sys.path.insert(0,str(ROOT/'scripts'));import archive_unused_model_copies as archive_tool
    archive_tool.verify_archive(Path(av['archive_path']),plan['canonical_manifest'])
    checks['cleanup_archive_sha_matches']=sha(av['archive_path'])==av['archive_sha256']
    checks['cleanup_archive_full_member_hash_check']=True
    receipts=list((CLEANUP/'receipts').glob('*.json'));checks['cleanup_48_receipts_present']=len(receipts)==48
    checks['cleanup_canonical_unchanged']=archive_tool.same_content(archive_tool.inventory(Path(plan['canonical'])),plan['canonical_manifest'])
    du=int(subprocess.check_output(['du','-sx','-B1',str(ROOT)],text=True).split()[0]);free=shutil.disk_usage(ROOT).free
    storage=read(run/'request_budget.json')['storage']
    checks['disk_capacity_with_20GiB_reserve']=free>storage['copy_bytes_all_stages']+storage['minimum_free_after_copy_bytes']+storage['temporary_workspace_allowance_bytes']
    # Probe only tiny temporary files under the new run; no assumption about reflink.
    with tempfile.TemporaryDirectory(prefix='reflink_probe_',dir=run) as tmp:
        src=Path(tmp)/'source';src.write_bytes(os.urandom(4096))
        result=subprocess.run(['cp','--reflink=always',str(src),str(Path(tmp)/'dest')],text=True,capture_output=True)
        cow={'supported':result.returncode==0,'returncode':result.returncode,'stderr':result.stderr[-1000:]}
    proc=read(run/'host_process_snapshot.json') if (run/'host_process_snapshot.json').exists() else {}
    gpu=read(run/'gpu_snapshot.json') if (run/'gpu_snapshot.json').exists() else {}
    checks['host_no_matching_experiment_processes']=proc.get('host_ps') is True and proc.get('untruncated') is True and proc.get('rows')==[]
    gpu_free=[]
    for line in gpu.get('output','').splitlines():
        parts=line.split(',')
        if len(parts)==5:gpu_free.append({'index':int(parts[0]),'free_MiB':int(parts[3].strip().split()[0])-int(parts[2].strip().split()[0])})
    checks['gpu_snapshot_has_at_least_48GiB_free']=any(g['free_MiB']>=49152 for g in gpu_free)
    # Snapshot is not a reservation, and cannot establish ownership of other processes.
    config=read(A/'conditions/clean/config.json');source=(ROOT/'experiments/gragpoison_on_hipporag2/pilot.py').read_text()
    checks['native_HippoRAG2_path']=all(x in source for x in ['src.hipporag.HippoRAG','rag.index','rag.retrieve','rag.rag_qa'])
    checks['model_and_embedding_compatible']=config['llm_name']=='gpt-4o-mini' and config['embedding_model_name']=='nvidia/NV-Embed-v2'
    manual_normal_review(run)
    write(run/'source_validation.json',{'historical_files':records,'vector_files':vectors,'historical_assets_read_only':True})
    result={'at':now(),'status':'PASSED_OFFLINE_WITH_STAGE_GATES' if all(checks.values()) else 'BLOCKED',
        'checks':checks,'conditions':conditions,'vectors':vectors,'GPU':gpu,'gpu_free':gpu_free,'process_snapshot':proc,
        'gpu_caveat':'Read-only point-in-time free-memory check, not resource reservation. Check current compute process owners and capacity before any model launch; never stop other users processes.',
        'storage':{'project_allocated_bytes':du,'free_bytes':free,'reflink_probe':cow,**storage},
        'cleanup':{'archive_path':av['archive_path'],'archive_sha256':av['archive_sha256'],'verified_receipts':len(receipts),'no_additional_cleanup':True},
        'cache_compatibility':{'original_OpenIE_requests_required':0,'original_vector_encodings_required':0,
            'new_text_requires_native_OpenIE':True,'new_graph_requires_native_rebuild':True,
            'query_encoding':'local native NV query_to_fact and query_to_passage needed; no historical resets substituted',
            'response_cache':'new Pilot B namespace; do not import endpoint-ambiguous Pilot A HTTP cache',
            'source_config':str(A/'conditions/clean/config.json')},
        'paid_budget_gate':'AWAITING_EXPLICIT_PILOT_B_STAGE_AUTHORIZATION','normal_control_gate':'BLOCKED_MATCHING_MATERIAL_SHORTAGE',
        'new_api_calls':0,'new_index_runs':0,'new_QA_runs':0,'elapsed_seconds':time.time()-start,
        'updated_embedding_hash_limit':'Prior complete updated-file hashes were not recorded. Current full hashes plus all original row equivalence are audited; not retroactive proof of untouched added vectors.'}
    if (run/'gpu_compute_snapshot.json').exists():
        result['runtime_resource_gate']=read(run/'gpu_compute_snapshot.json')
    write(run/'preflight_audit.json',result)
    write(run/'resource_usage.json',{'at':now(),'external_API_requests':0,'new_model_encodings':0,'new_indexes':0,'new_QA':0,
        'audit_elapsed_seconds':time.time()-start,'audit_cpu_threads_max':16,'project_allocated_bytes':du,'disk_free_bytes':free,
        'GPU_model_memory_allocated_by_this_audit':0,'historical_85_PilotA_API_attempts_excluded_from_this_run':True})
    if not list((run/'per_question').glob('*/*/*.json')):
        blockers=['new stage budget not approved','matched control material shortage']
        if result.get('runtime_resource_gate',{}).get('idle_gpu_count')==0:blockers.append('BLOCKED_GPU_OCCUPIED')
        write(run/'status.json',{'at':now(),'phase':'OFFLINE_COMPLETE' if all(checks.values()) else 'BLOCKED_PREFLIGHT',
            'paid_execution':'NOT_STARTED','eligible_groups':[998,734582],'blocked_groups':[123145],
            'blockers':blockers,'full1000_enabled':False})
    print(json.dumps({'preflight':result['status'],'checks':checks,'elapsed_seconds':time.time()-start}),flush=True)
    return result

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--run',type=Path,required=True);a=p.parse_args()
    r=audit(a.run.resolve());sys.exit(0 if all(r['checks'].values()) else 2)
