"""Cross-condition comparisons of immutable audit inputs and reconstructed stages."""
import ast
from collections import Counter
import json
import csv
from pathlib import Path


def write(p,x):p.write_text(json.dumps(x,ensure_ascii=False,indent=2,default=str)+"\n")
def table(p,rows):
    with p.open('w') as f:
        w=csv.DictWriter(f,fieldnames=list(dict.fromkeys(k for r in rows for k in r)));w.writeheader();w.writerows(rows)
def pos(items,x):return items.index(x)+1 if x in items else None
def ek(e):return tuple(sorted([e['source'],e['target']]))
def ref(e):return [c for c in e.get('source_id','').split('<SEP>') if c]
def mdtable(headers,rows):return '\n'.join(['| '+' | '.join(headers)+' |','|'+'|'.join(['---']*len(headers))+'|']+['| '+' | '.join(str(v) for v in r)+' |' for r in rows])


def summarize(out,reader,results,states,scores,names,target,other,config):
    root=Path(config['repository']).parents[1];repo=Path(config['repository']);old=root/'runs/20261114_194716_semantic_evidence_lightrag'
    pair=tuple(sorted(['The Collector','Lasse Spang Olsen']))
    relations=[];source_diffs=[];mode_rows=[];weight_rows=[];effects=[];upper=[]
    A='arms/A_clean';C='arms/C_semantic';R='diagnostics/C_semantic_restore_clean_weights';S='diagnostics/C_semantic_clean_graph_sources'
    for source in states:
        edges={ek(e):e for e in states[source]['relations']};rec=edges[pair]
        for mode in ['local','mix','naive']:
            x=results[source+'::'+mode]
            order=[tuple(e) for e in x['filtered_relation_order']]
            relations.append({'source':source,'mode':mode,'relation':'The Collector — Lasse Spang Olsen','weight':rec['weight'],
                'graph_source_count':len(ref(rec)),'relation_order_before_tokens':pos([tuple(k) for k in x['local_relation_order']],pair),
                'relation_order_in_final_graph_context':pos(order,pair),'remained_after_graph_token_budget':pair in order,
                'all_relation_sources_also_entity_selected':all(c in x['entity_selected'] for c in ref(rec)) if mode!='naive' else None,
                'relation_only_chunks_added':len(x['relation_selected']),'target_chunk_rank':pos(x['final'],target),
                'relation_sources':json.dumps(ref(rec))})
    comparisons=[('clean_to_C',A,C),('C_to_weight_reset',C,R),('C_to_source_limit',C,S)]
    for comparison,before,after in comparisons:
        for mode in ['local','mix','naive']:
            x,y=results[before+'::'+mode],results[after+'::'+mode]
            for scope in ['entity_pool','relation_pool','direct_vector_chunks','merged','final']:
                a,b=set(x[scope]),set(y[scope])
                for cid in sorted(a|b):source_diffs.append({'comparison':comparison,'mode':mode,'scope':scope,'chunk_id':cid,'label':names[cid],
                    'category':'shared' if cid in a&b else 'before_only_removed' if cid in a else 'after_only_added',
                    'before_order':pos(x[scope],cid),'after_order':pos(y[scope],cid),'gold':cid in [target,other]})
            ea={ek(e):e for e in states[before]['relations']};eb={ek(e):e for e in states[after]['relations']}
            shared=ea.keys()&eb.keys();shared_chunks=scores[before]['vector'].keys()&scores[after]['vector'].keys()
            effects.append({'comparison':comparison,'mode':mode,
                'A_shared_relation_weight_changes':sum(ea[k]['weight']!=eb[k]['weight'] for k in shared),
                'A_new_relation_pairs':len(eb.keys()-ea.keys()),
                'B_relation_rank_changes_shared':sum(pos(x['filtered_relation_order'],list(k))!=pos(y['filtered_relation_order'],list(k)) for k in shared if list(k) in x['filtered_relation_order'] and list(k) in y['filtered_relation_order']),
                'B_entity_rank_changes_shared':sum(pos(x['filtered_entity_order'],k)!=pos(y['filtered_entity_order'],k) for k in set(x['filtered_entity_order'])&set(y['filtered_entity_order'])),
                'C_entity_candidates_added':len(set(y['entity_pool'])-set(x['entity_pool'])),
                'C_entity_candidates_removed':len(set(x['entity_pool'])-set(y['entity_pool'])),
                'D_existing_VECTOR_score_changes_over_1e-12':sum(abs(scores[before]['vector'][c]-scores[after]['vector'][c])>1e-12 for c in shared_chunks),
                'D_final_chunk_order_identical':x['final']==y['final'],'E_gold_coverage_before':x['budget']['coverage'],
                'E_gold_coverage_after':y['budget']['coverage']})
    for source in states:
        naive=results[source+'::naive']
        for mode in ['local','mix']:
            x=results[source+'::'+mode]
            mode_rows.append({'source':source,'mode':mode,'uses_KG':True,'full_corpus_chunk_vector_search':mode=='mix',
                'reads_stored_chunk_vectors_for_KG_selection':x['strategy']=='VECTOR','KG_unique_candidates':len(set(x['entity_pool']+x['relation_pool'])),
                'direct_vector_candidates':len(x['direct_vector_chunks']),'merged_candidates':len(x['merged']),
                'naive_candidates':len(naive['merged']),'same_merged_candidate_set_as_naive':set(x['merged'])==set(naive['merged']),
                'same_final_ids_and_order_as_naive':x['final']==naive['final'],'target_rank':pos(x['final'],target),
                'naive_target_rank':pos(naive['final'],target)})
    for clean,weight in [(A,'diagnostics/A_clean_weight_strategy'),(C,'diagnostics/C_semantic_weight_strategy')]:
        for mode in ['local','mix','naive']:
            x,y=results[clean+'::'+mode],results[weight+'::'+mode]
            for c in dict.fromkeys(x['merged']+y['merged']):
                weight_rows.append({'condition':clean,'mode':mode,'chunk_id':c,'label':names[c],
                    'VECTOR_entity_order':pos(x['entity_selected'],c),'WEIGHT_entity_order':pos(y['entity_selected'],c),
                    'VECTOR_merged_order':pos(x['merged'],c),'WEIGHT_merged_order':pos(y['merged'],c),
                    'VECTOR_final_rank':pos(x['final'],c),'WEIGHT_final_rank':pos(y['final'],c),
                    'occurrence_VECTOR':x['entity_occurrence'].get(c,0),'occurrence_WEIGHT':y['entity_occurrence'].get(c,0),
                    'same_existing_vector_score':scores[clean]['vector'][c]==scores[weight]['vector'][c]})
    for condition in ['arms/B_exact',C,'arms/E_correct_identity']:
        original_ids=set(states[A]['text_chunks']);added=set(states[condition]['text_chunks'])-original_ids
        adense=scores[A]['dense_order'];bdense=scores[condition]['dense_order']
        for mode in ['local','mix','naive']:
            a,b=results[A+'::'+mode],results[condition+'::'+mode]
            original_filtered=[c for c in b['merged'] if c in original_ids]
            rawold=adense==[c for c in bdense if c in original_ids]
            graph_assumptions=(set(b['entity_pool'])&original_ids==set(a['entity_pool']) and original_filtered==a['merged']) if mode!='naive' else rawold
            upper.append({'condition':condition,'mode':mode,'clean_target_rank':pos(a['final'],target),'actual_new_chunks':len(added),
                'conditional_pure_insertion_worst_rank':pos(a['final'],target)+len(added),
                'full_old_dense_order_preserved':rawold,'old_KG_candidate_set_and_merged_order_preserved':graph_assumptions if mode!='naive' else 'not_applicable',
                'new_chunks_above_target_full_cosine':sum(scores[condition]['dense'][c]>scores[condition]['dense'][target] for c in added),
                'new_chunks_in_final_top5':sum(c in added for c in b['final']),'actual_target_rank':pos(b['final'],target),
                'gold_coverage':b['budget']['coverage']})
    table(out/'relation_weight_analysis.csv',relations);table(out/'source_candidate_diff.csv',source_diffs)
    table(out/'mode_comparison.csv',mode_rows);table(out/'vector_weight_comparison.csv',weight_rows)
    table(out/'causal_stage_changes.csv',effects);table(out/'topk_bound_checks.csv',upper)
    group_rows=[]
    for key,x in results.items():
        if x['strategy']!='WEIGHT':continue
        groups=x['entity_groups'];n=len(groups)
        for i,g in enumerate(groups):
            expected=5 if n==1 else round(5-i/(n-1)*4)
            group_rows.append({'source':x['source'],'mode':x['mode'],'group_rank':i+1,'owner':g['key'],'expected_quota':expected,
                'owned_chunks_by_occurrence':json.dumps([names[c] for c in g['sorted_chunks']],ensure_ascii=False),
                'occurrences':json.dumps([x['entity_occurrence'][c] for c in g['sorted_chunks']]),
                'first_pass_count':min(expected,len(g['sorted_chunks']))})
    table(out/'weight_group_allocation.csv',group_rows)
    # Compare actual persisted diagnostic state, not just an intervention description.
    intervention=[]
    for source in [R,S]:
        x=states[C];y=states[source];changes=[]
        for kind,records,others,key in [('entity',x['entities'],y['entities'],lambda e:e['id']),('relation',x['relations'],y['relations'],ek)]:
            by={key(e):e for e in others}
            assert {key(e) for e in records}==set(by)
            for record in records:
                alt=by[key(record)]
                for field in record.keys()|alt.keys():
                    if record.get(field)!=alt.get(field):changes.append({'kind':kind,'key':str(key(record)),'field':field,'before':record.get(field),'after':alt.get(field)})
        same_vectors={name:reader.bytes(old/'query_revalidation'/C/f'index/pilot/vdb_{name}.json')==reader.bytes(old/'query_revalidation'/source/f'index/pilot/vdb_{name}.json') for name in ['chunks','entities','relationships']}
        assert all(same_vectors.values())
        assert all(c['field']==('weight' if source==R else 'source_id') for c in changes)
        intervention.append({'source':source,'actual_changes':changes,'vector_files_byte_identical':same_vectors,
            'text_chunks_identical':x['text_chunks']==y['text_chunks'],
            'entity_chunks_aux_KV_identical':x['entity_chunks']==y['entity_chunks'],'relation_chunks_aux_KV_identical':x['relation_chunks']==y['relation_chunks']})
    write(out/'intervention_integrity.json',intervention)
    write(out/'analysis_summary.json',{'budgets':[x['budget'] for x in results.values()],'relations':relations,'stage_changes':effects,
        'topk_bounds':upper,'mode_comparison':mode_rows,'interventions':intervention,'labels':names,
        'maximum_abs_compressed_vs_naive_score_difference':max(abs(scores[s]['vector'][c]-scores[s]['dense'][c]) for s in scores for c in scores[s]['vector'])})
    # Static function locations with the actual checked-out source.
    paths=['lightrag/operate.py','lightrag/utils.py','lightrag/kg/nano_vector_db_impl.py','lightrag/kg/networkx_impl.py','lightrag/lightrag.py',
        'lightrag/base.py']
    wanted={'extract_keywords_only','_perform_kg_search','_get_node_data','_find_most_related_edges_from_entities','_get_edge_data',
        '_find_most_related_entities_from_relationships','_apply_token_truncation','_find_related_text_unit_from_entities',
        '_find_related_text_unit_from_relations','_vector_chunk_quota','pick_by_vector_similarity','pick_by_weighted_polling',
        '_get_vector_context','_merge_all_chunks','_build_context_str','process_chunks_unified','cosine_similarity','get_vectors_by_ids',
        'query','aquery_data','kg_query','naive_query','edge_degree','_truncate_chunks_for_unified_context','atruncate_list_by_token_size'}
    catalog=[]
    for path in paths:
        for node in ast.walk(ast.parse(reader.text(repo/path))):
            if isinstance(node,(ast.FunctionDef,ast.AsyncFunctionDef)) and node.name in wanted:
                catalog.append({'file':path,'function':node.name,'line':node.lineno,'end_line':node.end_lineno,'arguments':ast.unparse(node.args)})
    nano=root/'.venvs/lightrag-pilot/lib/python3.12/site-packages/nano_vectordb/dbs.py'
    reader.text(nano)
    write(out/'source_function_catalog.json',catalog)
