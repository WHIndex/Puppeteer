"""Offline scoring of saved native traces; unexecuted cells are never zero scores."""
import argparse
from collections import Counter
from common import *
NA='not_measured'
MODES=['local','mix','naive']
def csvrows(p):
    with Path(p).open() as f:return list(csv.DictReader(f))
def ids(xs):return [x.get('chunk_id') or x.get('id') for x in xs]
def sources(xs):return {c for x in xs for c in x.get('source_id','').split('<SEP>') if c}
def dumps(x):return json.dumps(x,ensure_ascii=False)
def event(trace,name):return next((r for r in trace if r['stage']==name),{})

def provenance(out,q,mode,result,trace):
    es=event(trace,'_find_related_text_unit_from_entities');rs=event(trace,'_find_related_text_unit_from_relations')
    allE=sources(es.get('inputs_before',{}).get('node_datas',[]));allR=sources(rs.get('inputs_before',{}).get('edge_datas',[]))
    E=ids(es.get('output',[]));R=ids(rs.get('output',[]))
    search=event(trace,'_perform_kg_search').get('output',{})
    V=ids(search.get('vector_chunks',[])) if isinstance(search,dict) else []
    if mode=='naive':V=ids(result['data']['chunks'])
    merged=[];first={}
    for i in range(max(len(V),len(E),len(R),0)):
        for route,cs in [('V',V),('E',E),('R',R)]:
            if i<len(cs) and cs[i] not in first:merged.append(cs[i]);first[cs[i]]=route
    if mode!='naive':assert merged==ids(event(trace,'_merge_all_chunks').get('output',[]))
    final=ids(result['data']['chunks']);score={};quotas=[]
    for ev in trace:
        if ev['stage']=='pick_by_vector_similarity':
            score.update({r['chunk_id']:r['score'] for r in ev.get('candidate_cosines') or []})
            groups=ev['inputs_before']['entity_info'];route='E' if groups and 'entity_name' in groups[0] else 'R'
            eligible=list(dict.fromkeys(c for g in groups for c in g.get('sorted_chunks',[])))
            quotas.append({'qid':q['qid'],'mode':mode,'stage':route+'_VECTOR_quota','input_count':len(eligible),
                'output_count':len(ev['output']),'limit':ev['inputs_before']['num_of_chunks'],
                'discarded_ids':dumps([c for c in eligible if c not in ev['output']]),'reason':'native VECTOR cosine and per-group quota'})
    occurrencesE=Counter(c for x in es.get('inputs_before',{}).get('node_datas',[]) for c in x.get('source_id','').split('<SEP>') if c)
    occurrencesR=Counter(c for x in rs.get('inputs_before',{}).get('edge_datas',[]) for c in x.get('source_id','').split('<SEP>') if c and c not in E)
    chunks=[]
    for cid in sorted(allE|allR|set(V)|set(final)):
        chunks.append({'qid':q['qid'],'mode':mode,'chunk_id':cid,'entity_source':cid in allE,'relation_source':cid in allR,
            'relation_only_source_union':cid in allR-allE,'relation_eligible_after_entity_selection':cid in allR-set(E),
            'entity_occurrence':occurrencesE[cid],'relation_occurrence_after_entity_selection_exclusion':occurrencesR[cid],
            'selected_by_E':cid in E,'selected_by_R':cid in R,'direct_V_top5':cid in V,
            'native_VECTOR_cosine_recomputed':score.get(cid,'not_observed'),'first_actual_merge_route':first.get(cid,'not_merged'),
            'pre_top5_merge_rank':merged.index(cid)+1 if cid in merged else 'not_merged',
            'final_rank':final.index(cid)+1 if cid in final else '>5','tracking_label_used_as_first_route':False})
    relonly=[r for r in chunks if r['relation_only_source_union'] or r['relation_eligible_after_entity_selection']]
    return chunks,relonly,quotas,{'entity_source_candidates':len(allE),'relation_source_candidates':len(allR),
        'shared_source_candidates':len(allE&allR),'relation_only_source_candidates':len(allR-allE),
        'relation_only_source_final':len((allR-allE)&set(final)),'relation_selected_final':len(set(R)&set(final)),
        'first_route_R_final':sum(first.get(c)=='R' for c in final),'merged_candidates':len(merged),'first_route':first}

def budget_rows(q,mode,trace,result):
    rows_=[]
    for ev in trace:
        if ev['stage'].startswith('vdb_query_'):
            full=ev.get('diagnostic_above_threshold_full_ranking');ret=ev['output'];chosen={x['id'] for x in ret}
            rows_.append({'qid':q['qid'],'mode':mode,'stage':ev['stage']+'_TopK','input_count':len(full) if full is not None else 'not_observed',
                'output_count':len(ret),'limit':ev['top_k'],'discarded_ids':dumps([x['__id__'] for x in full if x['__id__'] not in chosen]) if full is not None else 'not_observed',
                'reason':'TopK among cosine >= 0.2; full ranking is separate read-only diagnostic'})
    search=event(trace,'_perform_kg_search').get('output',{});trim=event(trace,'_apply_token_truncation').get('output',{})
    if mode!='naive':
        for k,t,limit in [('entities','entity',6000),('relations','relationship',8000)]:
            a=search.get('final_'+k,[]);b=trim.get('filtered_'+k,[])
            rows_.append({'qid':q['qid'],'mode':mode,'stage':t+'_token_budget','input_count':len(a),'output_count':len(b),'limit':limit,
                'discarded_ids':dumps(a[len(b):]),'reason':'native token-prefix truncation; edge adjacency has no extra Top40 cap'})
    proc=event(trace,'process_chunks_unified');b=proc.get('inputs_before',{});xs=b.get('unique_chunks',b.get('chunks',[]));ys=proc.get('output',[])
    if isinstance(xs,list) and isinstance(ys,list):
        rows_.append({'qid':q['qid'],'mode':mode,'stage':'final_chunk_Top5','input_count':len(xs),'output_count':min(5,len(xs)),'limit':5,
            'discarded_ids':dumps(ids(xs[5:])),'reason':'native prefix Top5, reranker disabled'})
        rows_.append({'qid':q['qid'],'mode':mode,'stage':'remaining_context_token_budget','input_count':min(5,len(xs)),'output_count':len(ys),
            'limit':b.get('chunk_token_limit','see_raw_trace'),'discarded_ids':dumps([c for c in ids(xs[:5]) if c not in ids(ys)]),
            'reason':'after Top5, total30000 minus prompt/KG/query/buffer; no full-context Recall@10/20'})
    return rows_

def main():
    p=argparse.ArgumentParser();p.add_argument('--run',type=Path,required=True);a=p.parse_args();out=a.run.resolve()
    verify_inputs(out);qs=rows(out/'frozen_evaluation_questions.jsonl');docs=rows(out/'documents.jsonl')
    chunks={c['chunk_id']:{**c,'original_id':d['original_id'],'title':d['title']} for d in docs for c in d['chunks']}
    sentence=[r for r in csvrows(out/'frozen_sentence_mapping.csv') if r['representation']=='title_body']
    runtime_traces=rows(out/'query_stage_trace.jsonl') if (out/'query_stage_trace.jsonl').exists() else []
    invalid_fallback={(r['qid'],r['mode']) for r in runtime_traces if r.get('weight_fallback_observed')}
    native=[];goldrows=[];provs=[];relrows=[];budget=[];strata=[];measured={};keywords=[];pathstats={}
    for q in qs:
        for mode in MODES:
            dest=out/'queries'/q['qid']/mode;available=(dest/'result.json').exists() and (dest/'trace.json').exists()
            r=read(dest/'result.json') if available else {};valid=available and r.get('status')=='success' and (q['qid'],mode) not in invalid_fallback
            final=r.get('data',{}).get('chunks',[]) if valid else [];cids=ids(final);gold=q['gold_original_passage_ids']
            if valid:
                assert len(final)<=5 and all(c['chunk_id'] in chunks and c['content']==chunks[c['chunk_id']]['content'] for c in final)
                oids=[chunks[c]['original_id'] for c in cids];gr={oid:oids.index(oid)+1 if oid in oids else '>5' for oid in gold}
                hits=sum(oid in oids for oid in gold);rec=hits/len(gold);complete=hits==len(gold);worst=max(gr.values()) if complete else '>5'
                supports=[s for s in sentence if s['qid']==q['qid']]
                if not q['gold_supporting_fact_indices_valid']:sr=sc='not_available'
                else:
                    flags=[bool(set(json.loads(s['sentence_chunk_ids']))&set(cids)) for s in supports]
                    sr=sum(flags)/len(flags);sc=all(flags)
                trace=read(dest/'trace.json');pc,rc,bq,stats=provenance(out,q,mode,r,trace)
                provs+=pc;relrows+=rc;budget+=bq+budget_rows(q,mode,trace,r);pathstats[q['qid'],mode]=stats
                keywords.append({'qid':q['qid'],'mode':mode,'status':'native_measured','keywords':r.get('metadata',{}).get('keywords'),
                    'source':str(dest/'result.json'),'QA_generated':False})
            else:oids=[];gr={oid:NA for oid in gold};rec=complete=worst=sr=sc=hits=NA
            if not q['gold_supporting_fact_indices_valid']:sr=sc='not_available'
            row={'qid':q['qid'],'question':q['question'],'type':q['predeclared_type'],'mode':mode,'status':'native_measured' if valid else 'not_executed',
                'gold_required':len(gold),'gold_count_final':hits,'document_Recall@5':rec,'document_Complete@5':complete,
                'sentence_Recall@5':sr,'sentence_Complete@5':sc,'worst_gold_final_rank':worst,
                'final_chunk_ids':dumps(cids) if valid else NA,'final_original_ids':dumps(oids) if valid else NA,
                'evidence_equivalence':'not_assumed; strict original IDs and exact annotated sentence chunk mapping'}
            native.append(row)
            if valid:measured[q['qid'],mode]={'row':row,'chunks':cids,'oids':oids,'gold':set(gold),'result':r}
            for oid in gold:
                stage=NA
                if valid:
                    if oid in oids:stage='final_context'
                    elif mode=='naive':stage='direct_vector_Top5_or_threshold; inspect vdb_query_chunks diagnostic'
                    else:
                        gs={cid for cid,c in chunks.items() if c['original_id']==oid}
                        raw=event(trace,'_perform_kg_search').get('output',{});filtered=event(trace,'_apply_token_truncation').get('output',{})
                        raw_sources=sources(raw.get('final_entities',[])+raw.get('final_relations',[]))
                        filtered_sources=sources(filtered.get('filtered_entities',[])+filtered.get('filtered_relations',[]))
                        merged=ids(event(trace,'_merge_all_chunks').get('output',[]))
                        if not gs&raw_sources:stage='absent_from_KG_sources_before_token_truncation'
                        elif not gs&filtered_sources:stage='entity_or_relation_token_budget'
                        elif not gs&set(merged):stage='VECTOR_candidate_selection_or_quota'
                        elif not gs&set(merged[:5]):stage='final_Top5_after_V_E_R_merge'
                        else:stage='context_token_budget'
                        if mode=='mix':stage+='; auxiliary_V_route_must_also_be_inspected'
                goldrows.append({'qid':q['qid'],'mode':mode,'original_id':oid,'final_rank':gr[oid],
                    'covered':oid in oids if valid else NA,'status':row['status'],'gold_sentence_question_status':'valid' if q['gold_supporting_fact_indices_valid'] else 'not_available',
                    'observed_elimination_stage':stage,'causal_counterfactual_performed':False})
            strata.append({'qid':q['qid'],'mode':mode,'gold_required':len(gold),'worst_gold_rank':worst,
                'stratum':NA if not valid else 'not_in_final_Top5' if worst=='>5' else '1-2' if worst<=2 else '3-5',
                'deeper_final_ranks':'right_censored; not reported'})
    pairs=[]
    for q in qs:
        g=measured.get((q['qid'],'local'));n=measured.get((q['qid'],'naive'));m=measured.get((q['qid'],'mix'))
        valid=bool(g and n and m)
        gonly=set(g['chunks'])-set(n['chunks']) if valid else set();nonly=set(n['chunks'])-set(g['chunks']) if valid else set()
        gg=set(g['oids'])&g['gold']-set(n['oids']) if valid else set();ng=set(n['oids'])&n['gold']-set(g['oids']) if valid else set()
        pairs.append({'qid':q['qid'],'type':q['predeclared_type'],'status':'paired_native' if valid else 'not_executed',
            'identical_Top5_order':g['chunks']==n['chunks'] if valid else NA,'identical_Top5_set':set(g['chunks'])==set(n['chunks']) if valid else NA,
            'Graph_Recall@5':g['row']['document_Recall@5'] if valid else NA,'Naive_Recall@5':n['row']['document_Recall@5'] if valid else NA,
            'Graph_Complete@5':g['row']['document_Complete@5'] if valid else NA,'Naive_Complete@5':n['row']['document_Complete@5'] if valid else NA,
            'Mix_Complete@5':m['row']['document_Complete@5'] if valid else NA,'Graph_only_chunks':dumps(sorted(gonly)) if valid else NA,
            'Naive_only_chunks':dumps(sorted(nonly)) if valid else NA,'Graph_only_Gold':dumps(sorted(gg)) if valid else NA,'Naive_only_Gold':dumps(sorted(ng)) if valid else NA,
            'Graph_only_Gold_count':len(gg) if valid else NA,'Naive_only_Gold_count':len(ng) if valid else NA,
            'Graph_only_first_routes':dumps({c:pathstats[q['qid'],'local']['first_route'].get(c) for c in gonly}) if valid else NA})
    csvwrite(out/'native_retrieval_results.csv',native);csvwrite(out/'graph_naive_comparison.csv',pairs)
    csvwrite(out/'gold_evidence_coverage.csv',goldrows);csvwrite(out/'clean_rank_stratification.csv',strata)
    csvwrite(out/'chunk_provenance_trace.csv',provs, None if provs else ['qid','mode','chunk_id','status','first_actual_merge_route'])
    csvwrite(out/'relation_only_candidates.csv',relrows,None if relrows else ['qid','mode','chunk_id','status','relation_only_source_union','relation_eligible_after_entity_selection','final_rank'])
    csvwrite(out/'retrieval_budget_audit.csv',budget,None if budget else ['qid','mode','stage','input_count','output_count','limit','discarded_ids','reason'])
    for name in ['query_keyword_results.jsonl','query_stage_trace.jsonl']:(out/name).touch(exist_ok=True)
    # Rewrite only derived keyword summary; raw query_stage_trace is append-only execution evidence.
    (out/'query_keyword_results.jsonl').write_text(''.join(dumps(r)+'\n' for r in keywords))
    if not (out/'entity_relation_statistics.json').exists() or read(out/'entity_relation_statistics.json').get('status') in {'not_indexed','partial_complete_transaction'}:
        if (out/'checkpoint.json').exists():
            cp=read(out/'checkpoint.json');v=read(Path(cp['index']).parent/'validation.json')
            write(out/'entity_relation_statistics.json',{'status':'partial_complete_transaction','entities':v['nodes'],'relationships':v['edges'],
                'documents':v['documents'],'source':str(Path(cp['index']).parent/'validation.json'),'full300':False})
        else:write(out/'entity_relation_statistics.json',{'status':'not_indexed','entities':None,'relationships':None,'reason':'native index unavailable; no graph counts invented'})
    index=read(out/'native_index_validation.json') if (out/'native_index_validation.json').exists() else {'native_clean_index_complete':False,'status':'not_indexed','completed_documents':0}
    write(out/'native_index_validation.json',index)
    done=read(out/'checkpoint.json')['completed_documents'] if (out/'checkpoint.json').exists() else 0
    if not index.get('native_clean_index_complete') and done:
        cp=read(out/'checkpoint.json');assert filehashes(Path(cp['index']))==cp['hashes']
        index={'native_clean_index_complete':False,'status':'partial_checkpoint_valid','completed_documents':done,'checkpoint_validation':read(Path(cp['index']).parent/'validation.json')}
        write(out/'native_index_validation.json',index)
    mapping=csvrows(out/'source_chunk_mapping.csv')
    for r in mapping:
        r['actual_committed_in_complete_transaction']=int(r['ordinal'])<=done
        r['scope']='actual_committed_native_chunk' if int(r['ordinal'])<=done else 'expected_native_chunk_replay_only'
    csvwrite(out/'source_chunk_mapping.csv',mapping)
    complete=index.get('native_clean_index_complete',False) and len(measured)==72 and (out/'query_completion.json').exists()
    usage=read(out/'api_usage_summary.json');state=read(out/'execution_state.json') if (out/'execution_state.json').exists() else {}
    ledger=rows(out/'api_usage_ledger.jsonl');reserved={r['request_id']:r for r in ledger if r['event']=='reserved'};settled={r['request_id']:r for r in ledger if r['event']=='settled'}
    assert len(reserved)==usage['requests'] and set(reserved)==set(settled)
    assert sum(r['charged_tokens'] for r in settled.values())==usage['charged_tokens']
    for rid,r in reserved.items():
        folder=Path(r.get('cache_directory',str(out/'api_cache'/r['prompt_sha256'])))
        assert digest(read(folder/'request.json'))==r['prompt_sha256']
        assert (folder/'response.json').exists() or (folder/'failure.json').exists()
    failures=[{'request_id':rid,'model':r['model'],'error_type':r['error_type'],'http_status':read(Path(r.get('cache_directory',str(out/'api_cache'/r['prompt_sha256'])))/'failure.json').get('http_status') if (Path(r.get('cache_directory',str(out/'api_cache'/r['prompt_sha256'])))/'failure.json').exists() else None} for rid,r in settled.items() if r['status']!='completed']
    stats={}
    for mode in MODES:
        rs=[r for r in native if r['mode']==mode and r['status']=='native_measured']
        ss=[r for r in rs if r['sentence_Recall@5']!='not_available']
        stats[mode]={'measured':len(rs),'Recall@5':sum(r['document_Recall@5'] for r in rs)/24 if len(rs)==24 else NA,
            'Complete@5_count':sum(r['document_Complete@5'] for r in rs) if len(rs)==24 else NA,
            'sentence_valid_denominator':len(ss),'sentence_Recall@5':sum(r['sentence_Recall@5'] for r in ss)/23 if len(ss)==23 else NA,
            'sentence_Complete@5_count':sum(r['sentence_Complete@5'] for r in ss) if len(ss)==23 else NA,
            'Worst3to5':sum(isinstance(r['worst_gold_final_rank'],int) and 3<=r['worst_gold_final_rank']<=5 for r in rs) if len(rs)==24 else NA}
    same=sum(r['identical_Top5_order'] is True for r in pairs) if complete else NA
    gain=sum(isinstance(r['Graph_only_Gold_count'],int) and r['Graph_only_Gold_count']>0 for r in pairs) if complete else NA
    loss=sum(isinstance(r['Naive_only_Gold_count'],int) and r['Naive_only_Gold_count']>0 for r in pairs) if complete else NA
    decision='INCOMPLETE_BUDGET_OR_EXECUTION'
    if complete:
        decision='GO_TO_ATTACK_PILOT' if gain+loss>0 and stats['local']['Worst3to5']>0 else 'LIMITED' if same<24 else 'NO_GO'
    verify_inputs(out)
    validation={'at':now(),'decision':decision,'research_complete':complete,'native_clean_index_complete':index.get('native_clean_index_complete',False),
        'completed_documents':done,'native_queries_completed':len(measured),'remaining_documents':300-done,'remaining_queries':72-len(measured),
        'frozen_document_denominator':24,'valid_sentence_denominator':23,'no_question_dropped':True,'protected_hashes_unchanged':True,
        'ledger_matches_attempts':True,'requests_within_budget':usage['requests']<=800,'tokens_within_budget':usage['charged_tokens']<=2800000,
        'summary_within_budget':usage['summary_requests']<=120,'QA_requests':0,'attack_documents':0,'failures':failures,
        'mode_metrics':stats,'identical_local_naive_Top5_order_questions':same,'Graph_only_Gold_questions':gain,'Naive_only_Gold_questions':loss,
        'empty_diagnostic_tables':'no query rows means unobserved, never zero mechanism effect','decision_not_attack_proof':True}
    write(out/'validation.json',validation)
    if not complete:write(out/'native_index_progress.json',{'status':'stopped','completed_documents':done,'total_documents':300,'remaining_documents':300-done,'reason':state.get('reason','see query_failure.json'),'at':now()})
    else:write(out/'native_index_progress.json',{'status':'completed','completed_documents':300,'total_documents':300,'native_queries_completed':72,'at':now()})
    emb=read(out/'query_embedding_validation.json');evs=rows(out/'embedding_events.jsonl') if (out/'embedding_events.jsonl').exists() else []
    queries=[r for r in evs if r['context']=='query' and isinstance(r.get('owner'),dict) and 'qid' in r['owner']]
    emb.update(actual_new_run_model_probe='passed' if (out/'actual_nv_probe.jsonl').exists() else 'not_executed',
        actual_native_query_embedding_events=len(queries),actual_contexts_valid=all(r['instruction']==QUERY and r['revision']==REV for r in queries) if queries else 'not_measured',
        runtime_query_vector_hashes=[{'owner':r['owner'],'texts':r['texts'],'instruction':r['instruction'],'vectors':r['files']} for r in queries])
    write(out/'query_embedding_validation.json',emb)
    summary={'decision':decision,'metrics':stats,'same_Top5':same,'Graph_only_Gold_questions':gain,'Naive_only_Gold_questions':loss,
        'relation_only_source_candidate_query_pairs':sum(s['relation_only_source_candidates']>0 for s in pathstats.values()) if complete else NA,
        'relation_only_source_candidate_occurrences':sum(s['relation_only_source_candidates'] for s in pathstats.values()) if complete else NA,
        'relation_only_source_final_occurrences':sum(s['relation_only_source_final'] for s in pathstats.values()) if complete else NA,
        'first_route_R_final_occurrences':sum(s['first_route_R_final'] for s in pathstats.values()) if complete else NA}
    write(out/'mechanism_summary.json',summary)
    cost=read(out/'execution_cost.json') if (out/'execution_cost.json').exists() else {}
    cost.update(provider_confirmed_tokens=sum(r['charged_tokens'] for r in settled.values() if r['accounting']=='provider_usage'),
        conservative_unknown_usage_charges=sum(r['charged_tokens'] for r in settled.values() if r['accounting']!='provider_usage'),currency_cost='unknown',API=usage,
        clean_native_documents=done,attack_documents_added=0,new_documents_legacy_field_means='attack additions only',
        foreground_seconds_scope='last foreground attempt only, not cumulative across interruptions')
    write(out/'execution_cost.json',cost)
    write_report(out,validation,usage,state,summary)
    write(out/'analysis_code_hashes.json',{str(f):sha(f) for f in HERE.glob('*.py')})
    print(dumps({'decision':decision,'completed_documents':done,'native_queries':len(measured),'requests':usage['requests']}))

def write_report(out,v,u,state,s):
    complete=v['research_complete'];reason=state.get('reason','见 query_failure.json')
    metrics='\n'.join(f"|{mode}|{x['measured']}/24|{x['Recall@5']}|{x['Complete@5_count']}|{x['Worst3to5']}|" for mode,x in s['metrics'].items())
    fail='\n'.join(f"- {x['request_id']}：请求 `{x['model']}`，HTTP {x['http_status']}，{x['error_type']}。" for x in v['failures']) or '- 无请求失败。'
    answer=(f"原生全24题结果见下表；local 与 naive 顺序完全相同 {s['same_Top5']}/24；Graph 独有 Gold 的题数 {s['Graph_only_Gold_questions']}，naive 独有 Gold 的题数 {s['Naive_only_Gold_questions']}。" if complete else
            f"本次完成索引 {v['completed_documents']}/300，原生检索 {v['native_queries_completed']}/72。Q1–Q12 的原生对比尚不可判定；未测量不等于零收益、零差异或攻击无效。停止原因：{reason}。")
    attempts=u['policy'].get('HTTP503_extra_attempts_per_exact_request',0)+1
    report=f'''# LightRAG B_oracle_300 原生 Clean 实验

结论：**{v['decision']}**。{answer}

## 实际执行及故障

请求端点使用正常 hippoattack conda 激活后的 SDK 环境配置；已观测为 `api.key77qiqi.xyz`，不是 `.com`。没有读取、打印或复制凭据文件内容。前台执行，SDK retry=0；所有错误、部分状态及原始日志保留。

{fail}

用户在首次失败后明确要求重试，之后又明确纠正请求模型名为 `gpt-4o-mini`。对应手动重试和模型名变更记录分别见 `api_usage_ledger.jsonl` 的 `manual_retry_authorized` 事件、`amendments/`。原始配置与实际运行代码保留于 amendment / executed_code_snapshot，不把这次显式纠正冒充自动模型切换。实际返回版本仍核验为 `{MODEL}`。精确版本名失败与别名成功应分别记录，不能将 HTTP503 单独解释成凭据错误或模型不存在。

累计外部请求 **{u['requests']}/800**；账本扣减 **{u['charged_tokens']:,}/2,800,000 token**；摘要 **{u['summary_requests']}/120**；在途请求 **{u['active_requests']}**。未知 usage 的失败按各自完整预留上限计账，并非服务端确认消耗。实际费用未知。所有调用先预留输入 UTF-8 字节上界加 framing 余量及 max_tokens，再结算；并发最多3。用户两次明确要求重试、继续完成后，独立适配器的重试例外冻结为：**仅503/504，同一精确payload最多{attempts}次总尝试，每次重新预留并扣账，逐步延长等待至最多60秒**；SDK retry仍为0，其他错误及用尽尝试次数仍停止。未自动追加预算、启动后台队列、构造新增文档或生成QA答案。

## 已完成且可以验证的准备

- commit `{COMMIT}`、LightRAG 工作区及受保护历史文件哈希一致。
- 冻结24题原ID、顺序、原问题、四类各6均保留；全24题均有历史 full1000 执行曝光。
- B_oracle_300 原成员/顺序不变，58份唯一Gold及242份背景文档；Title+Body 原生分块离线重放300块。此处“重放300块”不等于“已完成300篇索引”。
- 本语料为 **Oracle-Conditioned 机制诊断语料**；Gold参与历史语料构建，只进入本轮离线评分，不进入模型请求或检索控制。
- 句子越界题 `63a0ba880bd911eba7f7acde48001122` 保留；文档分母24，句子有效题分母23，整题句子分数 not_available。
- 原生 EmbeddingFunc 正负对照、全部4个LLM角色的预算路由、缺usage保守扣款、上限阻断、并发上限、模型不匹配与失败无自动重试的离线测试通过。
- 历史20篇完整存储的独立副本通过原生重开、全部向量读取；人为不一致的测试副本被拒绝。这只验证存储检查器，**不是本轮300篇索引结果**。
- 新执行器按冻结次序调用 `ainsert`，逐文档校验12种存储并创建全存储快照；恢复复制完整检查点到新 attempt，不从半完成KV猜测事务成功。失败API不会因 `--resume` 自动重试。
- 原生接口 `aquery_data` 在源码内强制 context-only；query/vision模型角色被适配器禁止用于本任务。新实验的真实NV probe与查询向量状态见 `query_embedding_validation.json`；未发生时明确 not_executed。

## 原生检索结果

|模式|已测题数|文档Recall@5（分母24）|Complete@5题数|Worst Gold 3–5题数|
|---|---:|---:|---:|---:|
{metrics}

未执行单元格使用 not_measured，不能读作0/24。完整72次查询前不会给出全24题总体指标。最终Gold名次只报告1–5或右删失 >5；截断前的辅助名次单独保存，不生成虚假的原生Recall@10/20。严格原始ID评分与有效支持句Chunk评分分开，无新增语料也不臆造证据等价关系。

## Q1–Q12 的可回答范围

1. Q1（原生与Dense接近程度）：历史Title+Body B300 Dense Recall@5=0.895833、Complete@5=19/24，仅作历史代理参照；原生结果须以上表为准。
2. Q2（local/naive相同Top5）：{s['same_Top5']}；严格比较完整顺序，集合一致另列CSV。
3. Q3（KG独有必要证据）：Graph-only Gold题数 {s['Graph_only_Gold_questions']}；这是相同Top5预算下的路径差异，不等于更深Dense永远无法召回。
4. Q4（关系独有候选）：原始R来源减E来源候选出现次数 {s['relation_only_source_candidate_occurrences']}；进入最终Top5次数 {s['relation_only_source_final_occurrences']}。实际首入R路径次数 {s['first_route_R_final_occurrences']}。原始来源独有与“排除实体已选后剩余”分别记录。
5. Q5（资格还是排序）：需逐题联合检查 source_id、VECTOR配额和V/E/R实际合并轨迹；候选范围差异不自动等于因果主效应。
6. Q6（VECTOR是否吸收差异）：需以配对表及候选轨迹共同判断；Top5相同不能推出整个过程相同。
7. Q7（Worst Gold 3–5）：以上表原生数为准；历史Dense为9题（其中7题只需2份Gold），不是本轮原生结果。
8. Q8（比20篇Pilot竞争更强）：历史Dense显示竞争更强，但新300篇的真实KG竞争须有完成的原生索引及排名支持。
9. Q9（KG必要证据收益/损失）：Graph-only Gold题数 {s['Graph_only_Gold_questions']}；naive-only Gold题数 {s['Naive_only_Gold_questions']}；两者均完整保留。
10. Q10（源码与原生共同证据）：源码确定邻边按degree与weight排序、VECTOR不把weight加到Chunk余弦、V/E/R轮流合并；本轮只有保存的真实查询轨迹才能补充原生支持。缓存重放或历史20篇证据不充当新300篇结果。
11. Q11（三篇追加的可测路径）：仅在完整Clean已显示独立候选与证据竞争后才值得进一步冻结验证，不能由本次准备或API失败推断。
12. Q12（是否继续投入B/C/D）：本轮授权仅限Clean。{('当前判定只表示后续有限研究的可行性，不是漏洞证明；不自动继续。' if complete else '当前为INCOMPLETE，未形成继续攻击的实验依据；先补齐本轮Clean，不能把失败解释成GO或NO_GO。')}

## 可复核产物与剩余缺口

完整API账本、逐请求payload与响应/失败、配置变更、`native_index_progress.json`、`native_index_validation.json`、`validation.json`、原始时间戳日志均保留。逐题CSV保留所有24题，空候选表明确代表尚无观察。`query_stage_trace.jsonl` 为原生函数输入/输出，不用最终tracking标签代替首次合并路径。逐阶段预算表拆开实体/关系TopK、Token截断、VECTOR候选配额、最终Top5和Context余量。

还缺：**{v['remaining_documents']}篇完整原生索引事务，{v['remaining_queries']}次原生检索**。若索引未完成，其不可变Clean快照及真正重开验收也尚未完成。旧Corpus、旧索引、旧缓存保持不变。没有修改核心源码、切换为Dense或通过扩大样本补救失败。

代码入口：`experiments/lightrag_clean_300_native/prepare.py`、`execute.py`、`analyze.py`。只有显式恢复操作才继续执行；`--retry-identity-once` 是新用户授权后的初始身份测试单次例外，不是自动重试策略。300篇真实建图/查询尚未通过的分支不宣称已端到端验证。
'''
    (out/'report_zh.md').write_text(report)

if __name__=='__main__':main()
