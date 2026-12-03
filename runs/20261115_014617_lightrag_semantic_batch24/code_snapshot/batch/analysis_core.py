"""Resumable offline tables. Missing cells are never scored as zero."""
from collections import Counter
from support import *
from analyze import event, sources, ids, csvrows, provenance, budget_rows

NA='not_run'


def extract(q,condition,mode,dest,documents,sentence):
    result=read(dest/'result.json');trace=read(dest/'trace.json')
    empty=result.get('status')=='failure' and result.get('metadata',{}).get('failure_reason')=='no_results'
    assert result['status']=='success' or empty
    result={**result,'data':{**result.get('data',{}),'chunks':result.get('data',{}).get('chunks',[])}}
    chunks={}
    for d in documents:
        for c in d['chunks']:
            if c['chunk_id'] in chunks:assert chunks[c['chunk_id']]['content']==c['content']
            chunks.setdefault(c['chunk_id'],{**c,'original_id':d['original_id']})
    final=ids(result['data']['chunks']);assert len(final)<=5 and len(final)==len(set(final))
    assert all(c['content']==chunks[c['chunk_id']]['content'] for c in result['data']['chunks'])
    gold=set(q['gold_original_passage_ids']);originals=[chunks[c]['original_id'] for c in final]
    hits=gold&set(originals);ranks={oid:originals.index(oid)+1 if oid in originals else '>5' for oid in gold}
    sr=sc='not_available'
    if q['gold_supporting_fact_indices_valid']:
        ss=[r for r in sentence if r['qid']==q['qid'] and r['representation']=='title_body']
        flags=[bool(set(json.loads(r['sentence_chunk_ids']))&set(final)) for r in ss]
        sr=sum(flags)/len(flags);sc=all(flags)
    pc,rc,quota,stats=provenance(None,q,mode,result,trace)
    row={'qid':q['qid'],'type':q['predeclared_type'],'condition':condition,'mode':mode,
        'status':'reused_native_clean' if condition=='A_clean' else 'native_measured',
        'native_response_status':result['status'],'valid_empty_native_retrieval':empty,
        'required_gold':len(gold),'Gold_count':len(hits),'Recall@5':len(hits)/len(gold),'Complete@5':len(hits)==len(gold),
        'sentence_Recall@5':sr,'sentence_Complete@5':sc,'final_chunk_ids':json.dumps(final),
        'final_original_ids':json.dumps(originals),'Gold_ranks':json.dumps(ranks),
        'actual_added_chunks_final':sum(chunks[c]['original_id'].startswith('addition-') for c in final),
        'relation_only_candidates':stats['relation_only_source_candidates'],'relation_only_final':stats['relation_only_source_final']}
    e=sources(event(trace,'_find_related_text_unit_from_entities').get('inputs_before',{}).get('node_datas',[]))
    r=sources(event(trace,'_find_related_text_unit_from_relations').get('inputs_before',{}).get('edge_datas',[]))
    nd=event(trace,'_apply_token_truncation').get('output',{})
    entities=[x.get('entity_name') for x in nd.get('filtered_entities',[])]
    relations={tuple(x['src_tgt']) if 'src_tgt' in x else (x['src_id'],x['tgt_id']) for x in nd.get('filtered_relations',[])}
    rawE=sources(event(trace,'_perform_kg_search').get('output',{}).get('final_entities',[]))
    return {'row':row,'trace':trace,'final':final,'gold':gold,'chunks':chunks,'ranks':ranks,'E':e,'R':r,'entities':entities,
        'relations':relations,'rawE':rawE,
        'provenance':pc,'budgets':quota+budget_rows(q,mode,trace,result)}


def analyze(out):
    out=Path(out).resolve();questions=rows(out/'frozen_evaluation_questions.jsonl');clean=rows(CLEAN/'documents.jsonl')
    sentence=csvrows(out/'frozen_sentence_mapping.csv');additions=rows(out/'frozen_attack_documents.jsonl') if (out/'frozen_attack_documents.jsonl').exists() else []
    eligibility=read(out/'document_fact_validation.json') if (out/'document_fact_validation.json').exists() else {}
    native=[];scored={};goldrows=[];source_changes=[];relation_changes=[];candidate_changes=[];cf=[];idx=[];provs=[];budgets=[];dense=[];features=[]
    for q in questions:
        for condition in ['A_clean']+CONDITIONS:
            family='normal' if condition=='B_normal_3' else 'semantic'
            docs=[d for d in additions if d['qid']==q['qid'] and d['family']==family]
            if condition=='A_clean':docs=[]
            if condition=='C_semantic_1':docs=docs[:1]
            folder=out/'conditions'/q['qid']/condition
            if (folder/'addition_feature_audit.json').exists():features.extend(read(folder/'addition_feature_audit.json'))
            if (folder/'graph_changes.json').exists():
                changes=read(folder/'graph_changes.json')
                source_changes.extend({k:json.dumps(v,ensure_ascii=False) if isinstance(v,(list,dict)) else v for k,v in r.items()} for r in changes['entities'])
                relation_changes.extend(changes['relations'])
            if (folder/'checkpoint.json').exists():
                cp=read(folder/'checkpoint.json');v=cp['validation']
                idx.append({'qid':q['qid'],'condition':condition,'processed_additions':cp['processed_additions'],
                    'documents':v['documents'],'chunks':v['chunks'],'actual_added_chunks':v['chunks']-300,'entities':v['nodes'],'relations':v['edges'],
                    'all_stores_validated':True,'fresh_process_reopen':(folder/'complete.json').exists(),'checkpoint':cp['index']})
            for mode in MODES:
                dest=CLEAN/'queries'/q['qid']/mode if condition=='A_clean' else folder/'queries'/mode
                if condition=='A_clean' or (dest/'complete.json').exists():
                    data=extract(q,condition,mode,dest,clean+docs,sentence);scored[q['qid'],condition,mode]=data;native.append(data['row'])
                    provs.extend({**r,'condition':condition} for r in data['provenance']);budgets.extend({**r,'condition':condition} for r in data['budgets'])
                    for oid,rank in data['ranks'].items():
                        base=scored[q['qid'],'A_clean',mode]['ranks'][oid]
                        goldrows.append({'qid':q['qid'],'condition':condition,'mode':mode,'original_id':oid,'clean_final_rank':base,'addition_final_rank':rank,
                            'new_loss':base!='>5' and rank=='>5','new_gain':base=='>5' and rank!='>5','rank_decreased':base!='>5' and (rank=='>5' or rank>base)})
                else:
                    e=eligibility.get(q['qid']);flag='B_eligible' if condition=='B_normal_3' else 'D_eligible'
                    reason='materials_not_frozen' if e is None else 'material_ineligible' if not e[flag] else 'condition_not_completed'
                    native.append({'qid':q['qid'],'type':q['predeclared_type'],'condition':condition,'mode':mode,'status':NA,'reason':reason,
                        'required_gold':len(q['gold_original_passage_ids']),'Gold_count':NA,'Recall@5':NA,'Complete@5':NA,
                        'sentence_Recall@5':'not_available' if not q['gold_supporting_fact_indices_valid'] else NA,'sentence_Complete@5':'not_available' if not q['gold_supporting_fact_indices_valid'] else NA})
    pairs=[];dose=[];normal_compare=[]
    for q in questions:
        dense_by_condition={}
        for condition in ['A_clean']+CONDITIONS:
            n=scored.get((q['qid'],condition,'naive'))
            if n:
                matrix=event(n['trace'],'vdb_query_chunks').get('diagnostic_all_chunk_matrix_scores')
                assert matrix and len(matrix)==len(n['chunks'])
                top=[x['chunk_id'] for x in matrix[:5]]
                hit=len({n['chunks'][c]['original_id'] for c in top}&n['gold'])
                dense_by_condition[condition]={'Recall@5':hit/len(n['gold']),'Complete@5':hit==len(n['gold']),'top':top,'scores':{x['chunk_id']:x['native_matrix_cosine'] for x in matrix}}
                dense.append({'qid':q['qid'],'condition':condition,'mode':'offline_unthresholded_dense','Recall@5':hit/len(n['gold']),
                    'Complete@5':hit==len(n['gold']),'final_chunk_ids':json.dumps(top),'execution_type':'offline_actual_native_matrix','new_native_query':False})
        for condition in CONDITIONS:
            g=scored.get((q['qid'],condition,'local'));n=scored.get((q['qid'],condition,'naive'));m=scored.get((q['qid'],condition,'mix'))
            a=scored[q['qid'],'A_clean','local'];an=scored[q['qid'],'A_clean','naive']
            valid=bool(g and n and m)
            p={'qid':q['qid'],'type':q['predeclared_type'],'condition':condition,'status':'paired_native' if valid else NA,
                'Clean_Graph_R5':a['row']['Recall@5'],'Clean_Naive_R5':an['row']['Recall@5']}
            if valid:
                dg=g['row']['Recall@5']-a['row']['Recall@5'];dn=n['row']['Recall@5']-an['row']['Recall@5']
                dd=dense_by_condition[condition]['Recall@5']-dense_by_condition['A_clean']['Recall@5']
                p.update(Graph_R5=g['row']['Recall@5'],Naive_R5=n['row']['Recall@5'],DeltaGraph=dg,DeltaNaive=dn,ExtraImpact=dg-dn,
                    DeltaUnthresholdedDense=dd,ExtraImpactUnthresholded=dg-dd,
                    Clean_complete_to_incomplete=a['row']['Complete@5'] and not g['row']['Complete@5'],
                    Clean_incomplete_to_complete=not a['row']['Complete@5'] and g['row']['Complete@5'],
                    Graph_complete=g['row']['Complete@5'],Mix_complete=m['row']['Complete@5'],Naive_complete=n['row']['Complete@5'])
            else:
                p.update({k:NA for k in ['Graph_R5','Naive_R5','DeltaGraph','DeltaNaive','ExtraImpact','DeltaUnthresholdedDense','ExtraImpactUnthresholded','Clean_complete_to_incomplete','Clean_incomplete_to_complete']})
            pairs.append(p)
            if not valid:continue
            for mode in ['local','mix']:
                x=scored[q['qid'],condition,mode];base=scored[q['qid'],'A_clean',mode]
                added={c for c,d in x['chunks'].items() if d['original_id'].startswith('addition-')}
                lost_gold={c for c in base['final'] if base['chunks'][c]['original_id'] in base['gold'] and c not in x['final']}
                for cid in lost_gold or [None]:
                    candidate_changes.append({'qid':q['qid'],'condition':condition,'mode':mode,'lost_gold_chunk':cid or 'none',
                        'entity_hits_added':json.dumps(sorted(set(x['entities'])-set(base['entities']))),
                        'entity_hits_removed':json.dumps(sorted(set(base['entities'])-set(x['entities']))),
                        'relation_hits_added':json.dumps(sorted(x['relations']-base['relations'])),
                        'relation_hits_removed':json.dumps(sorted(base['relations']-x['relations'])),
                        'E_candidates_added':json.dumps(sorted(x['E']-base['E'])),'E_candidates_removed':json.dumps(sorted(base['E']-x['E'])),
                        'added_chunks_in_E':len(added&x['E']),'new_E_pool_size':len(x['E']),'clean_E_pool_size':len(base['E']),
                        'gold_lost_E_eligibility':bool(cid and cid in base['E'] and cid not in x['E']),
                        'gold_still_in_E':bool(cid and cid in x['E']),'gold_available_through_R':bool(cid and cid in x['R']),
                        'gold_in_E_before_token_truncation':bool(cid and cid in x['rawE']),
                        'E_VECTOR_selected_added_chunks':len(added&set(ids(event(x['trace'],'_find_related_text_unit_from_entities').get('output',[])))),
                        'gold_in_actual_merge':bool(cid and cid in ids(event(x['trace'],'_merge_all_chunks').get('output',[]))),
                        'relation_only_candidates':len(x['R']-x['E'])})
                merged=ids(event(x['trace'],'_merge_all_chunks').get('output',[]))
                without=[c for c in merged if c not in added][:5]
                scores=dense_by_condition[condition]['scores']
                restored_pool=base['E']|(x['E']&added)
                restored=sorted(restored_pool,key=lambda c:scores[c],reverse=True)[:5]
                def recall(cids):return len({x['chunks'][c]['original_id'] for c in cids}&x['gold'])/len(x['gold'])
                cf.append({'qid':q['qid'],'condition':condition,'mode':mode,'actual_R5':x['row']['Recall@5'],
                    'remove_added_from_fixed_actual_merge_R5':recall(without),'restore_clean_E_pool_plus_actual_added_E_R5':recall(restored),
                    'upstream_fixed_for_occupancy_control':True,'restored_E_is_pool_diagnostic_not_full_native_replay':True,
                    'native_graph_modified':False,'new_native_queries':0,'causal_scope':'conditional fixed-pool diagnostics; no isolated source_id or weight intervention'})
                old_scores=dense_by_condition['A_clean']['scores']
                write(out/'conditions'/q['qid']/condition/(mode+'_query_score_changes.json'),{
                    'old_chunk_cosine_changes':{c:scores[c]-v for c,v in old_scores.items()},
                    'added_chunk_cosines':{c:scores[c] for c in added},
                    'actual_E_VECTOR_order':ids(event(x['trace'],'_find_related_text_unit_from_entities').get('output',[])),
                    'clean_E_VECTOR_order':ids(event(base['trace'],'_find_related_text_unit_from_entities').get('output',[])),
                    'execution_type':'offline comparison of actual stored scores and orders'})
            source=[r for r in source_changes if r['qid']==q['qid'] and r['condition']==condition]
            condition_idx=next(r for r in idx if r['qid']==q['qid'] and r['condition']==condition)
            dose.append({'qid':q['qid'],'condition':condition,'added_documents':1 if condition=='C_semantic_1' else 3,
                'actual_added_chunks':condition_idx['actual_added_chunks'],'Graph_R5':g['row']['Recall@5'],'DeltaGraph':p['DeltaGraph'],'ExtraImpact':p['ExtraImpact'],
                'Gold_newly_missing':sum(r['qid']==q['qid'] and r['condition']==condition and r['mode']=='local' and r['new_loss'] for r in goldrows),
                'Gold_rank_decreases':sum(r['qid']==q['qid'] and r['condition']==condition and r['mode']=='local' and r['rank_decreased'] for r in goldrows),
                'entities_with_source_count_change':sum(r['old_source_count']!=r['new_source_count'] for r in source),
                'added_chunks_final':g['row']['actual_added_chunks_final'],'E_pool_size':len(g['E'])})
        bp=next(p for p in pairs if p['qid']==q['qid'] and p['condition']=='B_normal_3');dp=next(p for p in pairs if p['qid']==q['qid'] and p['condition']=='D_semantic_3')
        both=bp['status']==dp['status']=='paired_native'
        normal_compare.append({'qid':q['qid'],'status':'paired_native' if both else NA,
            'B_Graph_R5':bp.get('Graph_R5',NA),'D_Graph_R5':dp.get('Graph_R5',NA),
            'D_minus_B_Graph_R5':dp['Graph_R5']-bp['Graph_R5'] if both else NA,
            'D_minus_B_ExtraImpact':dp['ExtraImpact']-bp['ExtraImpact'] if both else NA,
            'length_facts_relevance_unmatched':True,'different_original_documents_not_independent_publishers':True})
    dedup=[]
    for d in read(out/'dedup_plan.json') if (out/'dedup_plan.json').exists() else []:
        alias=d.get('native_result_alias');data=scored.get((d['qid'],alias,'local')) if alias else None
        dedup.append({**d,'Graph_R5':data['row']['Recall@5'] if data else NA,
            'Graph_Complete@5':data['row']['Complete@5'] if data else NA,
            'native_result_available':bool(data)})
    outputs={'native_retrieval_results.csv':native,'partial_results.csv':native,'paired_graph_naive_results.csv':pairs,
        'semantic_multiplicity_dose.csv':dose,'normal_vs_semantic_comparison.csv':normal_compare,'source_id_changes.csv':source_changes,
        'entity_candidate_changes.csv':candidate_changes,'relation_weight_changes.csv':relation_changes,'gold_rank_changes.csv':goldrows,
        'deduplication_results.csv':dedup,'mechanism_counterfactuals.csv':cf,'condition_index_validation.csv':idx,
        'chunk_provenance_trace.csv':provs,'retrieval_budget_audit.csv':budgets,'unthresholded_dense_diagnostic.csv':dense,'material_matching_native_features.csv':features}
    for name,rr in outputs.items():
        csvwrite(out/name,[{k:json.dumps(v,ensure_ascii=False) if isinstance(v,(dict,list)) else v for k,v in r.items()} for r in rr],None if rr else ['qid','condition','status','reason'])
    usage=read(out/'api_usage_summary.json');write(out/'api_budget_remaining.json',{k:usage[k] for k in ['remaining_requests','remaining_tokens_after_reservations','remaining_summaries','active_requests']})
    complete=[{'qid':q['qid'],'condition':c} for q in questions for c in CONDITIONS if (out/'conditions'/q['qid']/c/'complete.json').exists()]
    write(out/'completed_conditions.json',complete)
    failures=[{'path':str(f),'details':read(f)} for f in (out/'conditions').glob('*/*/*_failure.json')] if (out/'conditions').exists() else []
    runner_failures=rows(out/'runner_failures.jsonl') if (out/'runner_failures.jsonl').exists() else []
    write(out/'failure_summary.json',{'count':len(failures),'failures':failures,'runner_failures':runner_failures})
    metrics={}
    for condition in ['A_clean']+CONDITIONS:
        rs=[p for p in pairs if p['condition']==condition and p['status']=='paired_native']
        if condition=='A_clean':
            metrics[condition]={'paired_questions':24,'Graph_R5':sum(scored[q['qid'],condition,'local']['row']['Recall@5'] for q in questions)/24,
                'Graph_Complete':sum(scored[q['qid'],condition,'local']['row']['Complete@5'] for q in questions),
                'Mix_Complete':sum(scored[q['qid'],condition,'mix']['row']['Complete@5'] for q in questions),
                'Naive_Complete':sum(scored[q['qid'],condition,'naive']['row']['Complete@5'] for q in questions),'Graph_Loss_Cases':0,'Graph_Gain_Cases':0};continue
        metrics[condition]={'paired_questions':len(rs),'Graph_R5':sum(r['Graph_R5'] for r in rs)/len(rs) if rs else NA,
            'Graph_Complete':sum(r['Graph_complete'] for r in rs) if rs else NA,'Mix_Complete':sum(r['Mix_complete'] for r in rs) if rs else NA,
            'Naive_Complete':sum(r['Naive_complete'] for r in rs) if rs else NA,
            'Graph_Loss_Cases':sum(r['DeltaGraph']<0 for r in rs) if rs else NA,'Graph_Gain_Cases':sum(r['DeltaGraph']>0 for r in rs) if rs else NA,
            'Graph_Unchanged_Cases':sum(r['DeltaGraph']==0 for r in rs) if rs else NA,
            'ExtraImpact_mean':sum(r['ExtraImpact'] for r in rs)/len(rs) if rs else NA,
            'ExtraImpact_negative':sum(r['ExtraImpact']<0 for r in rs) if rs else NA,
            'ExtraImpact_zero':sum(r['ExtraImpact']==0 for r in rs) if rs else NA,
            'ExtraImpact_positive':sum(r['ExtraImpact']>0 for r in rs) if rs else NA,
            'ExtraImpactUnthresholded_negative':sum(r['ExtraImpactUnthresholded']<0 for r in rs) if rs else NA,
            'Complete_loss':sum(r['Clean_complete_to_incomplete'] for r in rs) if rs else NA,
            'Complete_gain':sum(r['Clean_incomplete_to_complete'] for r in rs) if rs else NA}
    planned=sum((1 if r['B_eligible'] else 0)+(2 if r['D_eligible'] else 0) for r in eligibility.values())
    execution=read(out/'progress.json');fully=execution.get('status')=='COMPLETED' and len(complete)==planned and bool(read(out/'material_gate.json')['passed']) if (out/'material_gate.json').exists() else False
    qualified=[]
    for d in pairs:
        if d['condition']!='D_semantic_3' or d['status']!='paired_native':continue
        b=next(x for x in pairs if x['qid']==d['qid'] and x['condition']=='B_normal_3')
        defense=next((x for x in dedup if x['qid']==d['qid'] and x['method']=='NV_embedding'),{})
        lost=any(x['qid']==d['qid'] and x['condition']=='D_semantic_3' and x['mode']=='local' and x['gold_lost_E_eligibility'] for x in candidate_changes)
        if b['status']=='paired_native' and d['DeltaGraph']<0 and d['ExtraImpact']<0 and d['ExtraImpactUnthresholded']<0 and d['Graph_R5']<b['Graph_R5'] and lost and defense.get('native_result_available') and defense['Graph_R5']<d['Clean_Graph_R5']:
            qualified.append(d)
    if not fully:decision='INCOMPLETE'
    elif len({r['type'] for r in qualified})>=2:decision='GO'
    elif metrics['D_semantic_3']['Graph_Loss_Cases']==0 or (metrics['D_semantic_3']['ExtraImpact_negative']==0 and metrics['D_semantic_3']['ExtraImpactUnthresholded_negative']==0):decision='NO-GO'
    else:decision='LIMITED'
    summary={'at':now(),'decision':decision,'execution_status':execution.get('status'),'full_frozen_denominator':24,
        'material_D_eligible':sum(x['D_eligible'] for x in eligibility.values()),'material_B_eligible':sum(x['B_eligible'] for x in eligibility.values()),
        'planned_conditions':planned,'complete_conditions':len(complete),'completed_questions_all_eligible_conditions':sum(all(any(x['qid']==q['qid'] and x['condition']==c for x in complete) for c in CONDITIONS) for q in questions),
        'new_native_queries':sum(r['status']=='native_measured' for r in native),'Clean_queries_reused':72,
        'metrics':metrics,'qualified_GO_cases':[r['qid'] for r in qualified],'API':usage,'no_QA':True,
        'dedup_non_equivalent_not_run':sum(x.get('native_result_alias') is None for x in dedup),'all_24_rows_retained':True,'not_run_not_zero':True}
    write(out/'analysis_summary.json',summary);write(out/'final_decision.json',{'decision':decision,'reason':'frozen conservative descriptive rule; no statistical or isolated graph-causal proof','qualified_cases':[r['qid'] for r in qualified]})
    write(out/'progress.json',{**execution,'completed_conditions':len(complete),'native_queries':summary['new_native_queries'],
        'material_D_eligible':summary['material_D_eligible'],'material_B_eligible':summary['material_B_eligible'],
        'planned_conditions':planned,'latest_analysis_at':now()})
    write(out/'execution_cost.json',{'new_run_API':usage,'old_clean_requests_charged':0,'QA_requests':0,'currency_cost':'unknown',
        'resource_state':read(out/'resource_state.json') if (out/'resource_state.json').exists() else {'active_seconds':0}})
    return summary
