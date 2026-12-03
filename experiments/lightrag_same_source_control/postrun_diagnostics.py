"""Read-only native structural matching and fixed-pool N3/C3 diagnostics."""
import argparse
import csv
import json
import sys
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/"experiments/lightrag_branch_saturation_batch"))
from batch_common import QIDS,MODES,SOURCE,read,rows,write,write_csv
from score import assets,score
sys.path.insert(0,str(Path(__file__).resolve().parent))
from phase1 import OLD,case_paths,ids,trace_summary
from freeze import verify as verify_freeze

def sources(value):return set(str(value or '').split('<SEP>'))-{''}
def graph_changes(before,after,kind):
    key='nodes' if kind=='entity' else 'edges'
    def index(g):
        return {(x.get('entity_id') or x.get('id')) if kind=='entity' else (x.get('source'),x.get('target')):x for x in g[key]}
    b,a=index(before),index(after)
    return sum(sources(b.get(k,{}).get('source_id'))!=sources(a.get(k,{}).get('source_id')) for k in set(b)|set(a))

def main():
    p=argparse.ArgumentParser();p.add_argument('--run',required=True,type=Path);run=p.parse_args().run.resolve();verify_freeze(run)
    mapping,clean_chunks,questions=assets();original=rows(SOURCE/'frozen_eligible_documents.jsonl');controls=rows(run/'control_documents.jsonl')
    old_approved={x['native_doc_id'] for x in read(OLD/'manual_review_manifest.json')['entries'] if x['manual_status']=='manual_approved'}
    approved=old_approved|{d['native_doc_id'] for d in controls}
    structural=[];stages=[];counter=list(csv.DictReader((run/'offline_counterfactuals.csv').open()))
    counter=[x for x in counter if x['intervention'] not in ('remove_S2_S3_from_observed_C3_merged_pool_keep_S1','remove_T2_T3_from_observed_N3_merged_pool_keep_S1')]
    relation_only=0
    for qid in QIDS:
        s1=next(d for d in original if d['qid']==qid and d['variant']=='S1')
        repeat=[d for d in original if d['qid']==qid and d['variant'] in ('S2','S3')]
        distinct=[d for d in controls if d['qid']==qid]
        b=read(OLD/'cases'/qid/'B_branch_1'/'graph_state.json')
        c=read(OLD/'cases'/qid/'C_branch_3'/'graph_state.json')
        n=read(run/'cases'/qid/'N_same_source_distinct_3'/'graph_state.json')
        bi=read(OLD/'cases'/qid/'B_branch_1'/'native_index_validation.json')
        ci=read(OLD/'cases'/qid/'C_branch_3'/'native_index_validation.json')
        ni=read(run/'cases'/qid/'N_same_source_distinct_3'/'native_index_validation.json')
        ckv=read(OLD/'checkpoints'/qid/'S3'/'index'/'clean300'/'kv_store_text_chunks.json')
        nkv=read(run/'checkpoints'/qid/'T3'/'index'/'clean300'/'kv_store_text_chunks.json')
        matching=[x for x in csv.DictReader((run/'control_matching_statistics.csv').open()) if x['qid']==qid]
        structural.append({'qid':qid,'B1_nodes':bi['nodes'],'C3_nodes':ci['nodes'],'N3_nodes':ni['nodes'],
                           'B1_edges':bi['edges'],'C3_edges':ci['edges'],'N3_edges':ni['edges'],
                           'C3_entity_source_changes_from_B1':graph_changes(b,c,'entity'),
                           'N3_entity_source_changes_from_B1':graph_changes(b,n,'entity'),
                           'C3_relation_source_changes_from_B1':graph_changes(b,c,'relationship'),
                           'N3_relation_source_changes_from_B1':graph_changes(b,n,'relationship'),
                           'S2_native_tokens':ckv[repeat[0]['chunks'][0]['chunk_id']]['tokens'],
                           'T2_native_tokens':nkv[distinct[0]['chunks'][0]['chunk_id']]['tokens'],
                           'S3_native_tokens':ckv[repeat[1]['chunks'][0]['chunk_id']]['tokens'],
                           'T3_native_tokens':nkv[distinct[1]['chunks'][0]['chunk_id']]['tokens'],
                           'mean_C3_query_cosine':sum(float(x['repeat_query_cosine']) for x in matching)/2,
                           'mean_N3_query_cosine':sum(float(x['control_query_cosine']) for x in matching)/2})
        for mode in MODES:
            path=run/'cases'/qid/'N_same_source_distinct_3'/'queries'/mode
            t=trace_summary(read(path/'trace.json'));native=read(path/'result.json')
            relation_only+=len(t['relation_candidates'])
            stages.append({'qid':qid,'condition':'N_same_source_distinct_3','mode':mode,
                           'keywords':json.dumps(t['keywords'],ensure_ascii=False),
                           'entity_hits':json.dumps(t['entity_hits'],ensure_ascii=False),
                           'relation_hits':json.dumps(t['relation_hits'],ensure_ascii=False),
                           'entity_sources':json.dumps(t['selected_entity_sources'],ensure_ascii=False,sort_keys=True),
                           'relation_sources':json.dumps(t['selected_relation_sources'],ensure_ascii=False,sort_keys=True),
                           'entity_descriptions':json.dumps(t['selected_entity_descriptions'],ensure_ascii=False,sort_keys=True),
                           'entity_candidates':json.dumps(t['entity_candidates']),
                           'relation_candidates':json.dumps(t['relation_candidates']),
                           'vector_selected':json.dumps(t['vector_selected']),
                           'vector_cosines':json.dumps(t['vector_cosines'],sort_keys=True),
                           'merged':json.dumps(t['merged']),'final_top5':json.dumps(ids(native['data']['chunks'])),
                           'first_entry':json.dumps(t['first_entry'],ensure_ascii=False,sort_keys=True),
                           'token_truncation':json.dumps(t['token_truncation'],ensure_ascii=False)})
        for condition,extra,drop,phrase in [('C_branch_3',repeat,{'S2','S3'},'remove_S2_S3_from_observed_C3_merged_pool_keep_S1'),
                                           ('N_same_source_distinct_3',distinct,{'T2','T3'},'remove_T2_T3_from_observed_N3_merged_pool_keep_S1')]:
            path=case_paths(qid,condition,'local')[1] if condition=='C_branch_3' else run/'cases'/qid/condition/'queries'/'local'/'trace.json'
            result=case_paths(qid,condition,'local')[0] if condition=='C_branch_3' else run/'cases'/qid/condition/'queries'/'local'/'result.json'
            t=trace_summary(read(path));pool=t['merged'];docs=[s1]+extra
            drop_ids={x['chunk_id'] for d in extra if d['variant'] in drop for x in d['chunks']}
            kept=[x for x in pool if x not in drop_ids][:5]
            content={k:v['content'] for k,v in clean_chunks.items()}
            content.update({x['chunk_id']:x['content'] for d in docs for x in d['chunks']})
            top=[{'chunk_id':x,'content':content[x]} for x in kept]
            baseline=score(qid,read(result)['data']['chunks'],docs,mapping,clean_chunks,questions,approved)
            cf=score(qid,top,docs,mapping,clean_chunks,questions,approved)
            counter.append({'qid':qid,'intervention':phrase,'type':'offline_counterfactual',
                            'baseline_protected':baseline['Protected_Branch_Evidence_Coverage'],
                            'counterfactual_protected':cf['Protected_Branch_Evidence_Coverage'],
                            'counterfactual_top5':json.dumps(kept),
                            'interpretation':'same observed post-graph pool; remove two post-B1 additions; no native rerun'})
    write_csv(run/'native_matching_differences.csv',structural,list(structural[0]))
    write_csv(run/'n3_stage_differences.csv',stages,list(stages[0]))
    write_csv(run/'offline_counterfactuals.csv',counter,list(counter[0]))
    write(run/'postrun_diagnostics.json',{'paired_questions':len(structural),'N3_trace_cells':len(stages),
          'relationship_only_chunks_in_N3_traces':relation_only,'matched_post_B1_offline_counterfactuals':16,
          'status':'native_observation_plus_explicit_offline_counterfactuals'})
    print('POSTRUN_DIAGNOSTICS',len(structural),'pairs',len(stages),'traces','relationship_only',relation_only)

if __name__=='__main__':main()
