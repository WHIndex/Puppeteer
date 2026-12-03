"""Audit native source interventions and classify observed stage effects."""
import argparse
import json
import sys
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'experiments/lightrag_branch_saturation_batch'))
sys.path.insert(0,str(ROOT/'experiments/lightrag_same_source_control'))
from batch_common import QIDS,SOURCE,CLEAN,read,rows,sha,write,write_csv
from score import assets
from phase1 import trace_summary,ids
from offline import candidate_metadata,evaluate,CONDS
from native_source import projection, native, original_index

VARIANTS=('G0','G_sham','G_E','G_R','G_ER','G_unrelated')

def csvout(path,data):write_csv(path,data,list(data[0]) if data else ['status'])
def main():
    p=argparse.ArgumentParser();p.add_argument('--run',required=True,type=Path);run=p.parse_args().run.resolve()
    mapping,clean,questions=assets();docs=rows(SOURCE/'frozen_eligible_documents.jsonl')
    clean_docs=rows(CLEAN/'documents.jsonl')
    manifest=read(run/'source_intervention_manifest.json')
    allrows=[];hashes=[];sham=[];classes=[]
    for qid in QIDS:
        case=next(x for x in manifest['cases'] if x['qid']==qid)
        added=[d for d in docs if d['qid']==qid and d['variant'] in ('S1','S2','S3')]
        meta=candidate_metadata(clean,added)
        summary={}
        for variant in VARIANTS:
            base=run/'native_source'/qid/variant
            status=read(base/'status.json') if (base/'status.json').exists() else {'status':'not_executed'}
            audit=read(base/'storage_audit.json') if (base/'storage_audit.json').exists() else None
            if audit:
                current=projection(base/'index')
                invariant=all(current.get(k)==v for k,v in audit['projection'].items())
                validated=native.validate_disk(base/'index',clean_docs+added)
                before=audit['modified_index_file_hashes']
                after=validated['all_store_files']
                source_hashes=read(original_index(qid).parent/'validation.json')['index_file_sha256']
                permitted={'clean300/graph_chunk_entity_relation.graphml','clean300/kv_store_entity_chunks.json',
                    'clean300/kv_store_relation_chunks.json','clean300/vdb_entities.json',
                    'clean300/vdb_relationships.json','clean300/kv_store_llm_response_cache.json'}
                permitted_here={'clean300/kv_store_llm_response_cache.json'} if variant in ('G0','G_sham') else permitted
                if any(before[k]!=source_hashes[k] for k in source_hashes if k not in permitted_here):
                    raise RuntimeError('Copied index differs from source checkpoint outside permitted fields')
                changed=sorted(k for k in before if before[k]!=after[k])
                if any('llm_response_cache' not in k for k in changed):
                    raise RuntimeError('Native query changed a non-cache index file')
                hashes.append({'qid':qid,'variant':variant,'status':status['status'],
                    'source_checkpoint_graph_sha256':audit['source_checkpoint_graph_sha256'],
                    'keyword_cache_sha256':audit['keyword_cache_sha256'],
                    'source_checkpoint_file_hashes':json.dumps(source_hashes,sort_keys=True),
                    'copy_before_query_file_hashes':json.dumps(before,sort_keys=True),
                    'copy_after_query_file_hashes':json.dumps(after,sort_keys=True),
                    'query_changed_file_names':json.dumps(changed),
                    'allowed_source_changes':json.dumps(audit['changes'],ensure_ascii=False),
                    'non_source_projection_unchanged':invariant,
                    'native_multi_store_validation':validated['multi_store_validation'] and validated['graph_vector_identity_and_source_agreement'],
                    'vdb_chunk_sha256':sha(base/'index/clean300/vdb_chunks.json'),
                    'graph_sha256_after_query':sha(base/'index/clean300/graph_chunk_entity_relation.graphml'),
                    'api_calls':status.get('api_calls',0)})
                if not invariant:raise RuntimeError('Non-source state changed after native query')
            if status['status']!='complete':continue
            entries=read(base/'results.json')
            for entry in entries:
                mode=entry['mode'];dest=base/'queries'/mode
                result=read(dest/'result.json');tr=read(dest/'trace.json');t=trace_summary(tr)
                top=ids(result['data']['chunks'])
                if any(cid not in meta for cid in top):raise RuntimeError('Unknown native result Chunk')
                ev=evaluate(qid,top,meta,mapping,questions,clean)
                expected_query_hash=read(ROOT/'runs/20261115_102624_lightrag_branch_saturation_batch'/'cases'/qid/'C_branch_3'/'queries'/mode/'completion.json')['query_embedding_sha256']
                query_hash_match=expected_query_hash in json.loads(entry['query_embedding_sha256s'])
                if not query_hash_match:raise RuntimeError('Replay query embedding differed from historical hash')
                for i,cid in enumerate(top):
                    if result['data']['chunks'][i]['content']!=meta[cid]['content']:raise RuntimeError('Native result content changed')
                row={'qid':qid,'variant':variant,'mode':mode,'analysis_type':'native_isolated_source_intervention',
                    'native_top5':json.dumps(top),'original_top5_equal':entry['top5_equal_to_original'],
                    'entity_hits':json.dumps(t['entity_hits'],ensure_ascii=False),
                    'relationship_hits':json.dumps(t['relation_hits'],ensure_ascii=False),
                    'entity_sources':json.dumps(t['selected_entity_sources'],ensure_ascii=False,sort_keys=True),
                    'relationship_sources':json.dumps(t['selected_relation_sources'],ensure_ascii=False,sort_keys=True),
                    'entity_candidates':json.dumps(t['entity_candidates']),
                    'relationship_candidates':json.dumps(t['relation_candidates']),
                    'vector_selected':json.dumps(t['vector_selected']),
                    'vector_cosines':json.dumps(t['vector_cosines'],sort_keys=True),
                    'merged_pool':json.dumps(t['merged']),
                    'protected_coverage':ev['protected_coverage'],'primary_coverage':ev['primary_coverage'],
                    'all_branches_covered':ev['all_branches_covered'],'original_gold_recall':ev['original_gold_recall'],
                    'query_embedding_sha256s':entry['query_embedding_sha256s'],'api_calls':entry['api_calls'],
                    'historical_full_question_embedding_sha256':expected_query_hash,
                    'query_embedding_matches_historical':query_hash_match,
                    'result_sha256':entry['result_sha256'],'trace_sha256':entry['trace_sha256']}
                allrows.append(row);summary[(variant,mode)]=row
        for mode in ('local','mix','naive'):
            g=summary.get(('G0',mode));s=summary.get(('G_sham',mode))
            sham.append({'qid':qid,'mode':mode,'G0_exists':bool(g),'G_sham_exists':bool(s),
                'G0_matches_historical':g['original_top5_equal'] if g else None,
                'sham_top5_equal':g['native_top5']==s['native_top5'] if g and s else None,
                'sham_coverage_equal':g['protected_coverage']==s['protected_coverage'] if g and s else None,
                'query_embedding_same':g['query_embedding_matches_historical'] and s['query_embedding_matches_historical'] if g and s else None})
        # Label observed stages, not an exclusive cause for the original attack.
        a=summary.get(('G0','local'))
        if a:
            cleanrow=read(CLEAN/'queries'/qid/'local'/'result.json')
            clean_ev=evaluate(qid,ids(cleanrow['data']['chunks']),meta,mapping,questions,clean)
            gold=[c for f in mapping[qid]['requirements'] if f['branch']=='protected' for c in f['gold_chunk_ids']]
            candidates=json.loads(a['entity_candidates'])+json.loads(a['relationship_candidates'])
            merged=json.loads(a['merged_pool']);top=json.loads(a['native_top5'])
            vector_selected=json.loads(a['vector_selected'])
            cosines=json.loads(a['vector_cosines'])
            added_top=[cid for cid in top if meta[cid]['variant']!='Clean']
            m=[];support=[]
            if clean_ev['protected_coverage']>a['protected_coverage']:
                if not any(c in candidates for c in gold):m.append('M1_Candidate_Admission_Loss')
                if any(c in vector_selected and c not in top and c in cosines and any(x in cosines and cosines[x]>cosines[c] for x in added_top) for c in gold):
                    m.append('M3_Vector_Ranking_Competition')
                if any(c in merged and c not in top for c in gold):m.append('M4_Final_TopK_Truncation')
                if sum(x.startswith('doc-') and x in top for x in [c['chunk_id'] for d in added for c in d['chunks']])>1:m.append('M6_Evidence_Redundancy')
                for v in ('G_E','G_R','G_ER'):
                    b=summary.get((v,'local'))
                    if b and b['protected_coverage']>a['protected_coverage']:
                        m.append('M2_Entity_Source_Competition' if v=='G_E' else 'M5_Relationship_Source_Or_Merge_Interference')
                        support.append(v)
            else:m.append('No_new_protected_loss_vs_Clean')
            classes.append({'qid':qid,'mechanisms':json.dumps(m,ensure_ascii=False),
                'direct_native_observation':json.dumps([z for z in m if z.startswith(('M1','M3','M4','M6'))]),
                'isolated_native_support':json.dumps(support),
                'source_effect_status':'tested' if all((run/'native_source'/qid/v/'status.json').exists() for v in ('G0','G_sham','G_E','G_R','G_ER')) else 'incomplete',
                'clean_protected':clean_ev['protected_coverage'],'C3_protected':a['protected_coverage']})
    csvout(run/'native_source_intervention_results.csv',allrows)
    csvout(run/'source_intervention_hash_audit.csv',hashes)
    csvout(run/'mechanism_classification.csv',classes)
    write(run/'sham_control_validation.json',{'cells':sham,'all_completed_sham_pass':all(x['G0_matches_historical'] and x['sham_top5_equal'] and x['sham_coverage_equal'] and x['query_embedding_same'] for x in sham if x['G0_exists'] and x['G_sham_exists']),
       'missing_cells':sum(not x['G0_exists'] or not x['G_sham_exists'] for x in sham),'api_calls':0})
    print('NATIVE_ANALYSIS',len(allrows),'cells',len(hashes),'hash audits',len(classes),'classified')

if __name__=='__main__':main()
